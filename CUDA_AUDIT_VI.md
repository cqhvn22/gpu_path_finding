# Bản sửa CUDA cho OSM Việt Nam — osm-cuda-audit-v1

## Phạm vi và trạng thái

Bản này sửa trực tiếp mã gốc của dự án, không thay đổi thuật toán đường đi ngắn nhất thành một thuật toán khác. Giữ CPU Dijkstra và A*, GPU Naive, Frontier, Delta-Stepping, dữ liệu CSR, định dạng đồ thị, API tuyến đường và giao diện Leaflet. Giao diện chỉ bổ sung tooltip thời gian và bảng chẩn đoán trong DevTools Console (F12), đồng thời tăng timeout. Không thay đổi HTML/CSS. Không cần dựng lại CSR chỉ vì bản sửa CUDA (trừ khi dữ liệu cũ không tương thích hoặc thiếu).

**Chưa xác nhận mức tăng tốc trên T4 hoặc bản đồ Việt Nam:** môi trường sửa mã không có nvcc/GPU NVIDIA. CPU shim kiểm thử ngữ nghĩa, không đại diện cho timing, scheduling đa SM, occupancy, CUDA memory model hay race trên thiết bị thật. Các kết quả cũ trong cuda/results là dữ liệu lịch sử của bản gốc; không dùng làm số liệu của bản sửa.

## 1. Các vấn đề và giải pháp

| Vấn đề | Bản sửa |
|---|---|
| Naive ghi trùng activeOut và changed không nguyên tử | Active bitset 32-bit, atomicOr khi đánh dấu, output được xóa trước mỗi vòng, input chỉ đọc. Cờ changed gộp theo warp. |
| Naive tốn nhiều luồng rỗng | Warp không có đỉnh active bỏ qua relaxation và thống kê; bộ nhớ hai active bitset giảm từ 2*n byte xuống khoảng n/4 byte. Vẫn quét toàn bộ n đỉnh mỗi vòng — đúng baseline, không chuyển thành Frontier. |
| Đọc volatile trong khi thread khác atomic-update | Dùng cuda::atomic_ref load relaxed ở device scope cho state/mask/counter; CPU shim dùng std::atomic_ref. Giữ atomicMin/CAS trên cặp dist-parent, trọng số dương. |
| PrefixScan ghi đồng thời vào cờ; Hybrid cạnh tranh s_owner | atomicOr cho cờ scan, atomicMin bầu owner CTA; không đổi cơ chế compaction/mapping. |
| Frontier/Delta lưới cố định theo GPU ngay cả khi frontier nhỏ, nhất là kernel rỗng trong batch | Adaptive grid = min(grid cũ, max(1, ceil(2*frontier quan sát / blockSize))). Grid-stride xử lý cả khi frontier phát triển vượt dự đoán. Block không có việc thoát sớm đồng nhất. Có thể tắt thích ứng để A/B. |
| Mapping Hybrid không phải lựa chọn chắc chắn tốt cho đường bộ bậc thấp | API mặc định Thread, block 128, syncEvery 8, MinRBA, WarpAtomic, adaptive grid; đây là cấu hình khởi đầu, chưa chứng minh tối ưu. CLI và benchmark tổng hợp giữ Hybrid, block 256 mặc định; có thể chọn từng cấu hình. |
| Delta không tính đủ chi phí phân loại cạnh, host sync | Thời gian chuẩn bị lightEnd được tính trong compute wall clock; sync lấy far minimum được đếm. Delta tự chọn được clamp an toàn trong phạm vi u32. |
| Chưa tách benchmark algorithm và end-to-end | API và benchmark engine trả wall-clock compute/end-to-end riêng, CUDA Event giữ làm chỉ số chẩn đoán, cùng các bộ đếm chi tiết. |
| Giới hạn scan CUB | Từ chối batch*n lớn hơn INT_MAX vì DeviceScan nhận số phần tử signed int. Kiểm tra lỗi khi truy vấn bộ nhớ tạm CUB. |

Naive và Frontier ở mode astar là relaxation song song có heuristic pruning, không phải bản sao hàng đợi ưu tiên của CPU A*. Delta dùng bucket theo f = g+h. Tất cả được đối chiếu chi phí và đường đi; so sánh là giữa các cách giải cùng bài toán, không phải giữa hai cách cài cùng một thuật toán. 

### Cách đọc timing

- cpu_ms/gpu_ms: wall-clock compute từ lúc bắt đầu tính, gồm khởi tạo và xử lý. CPU A* không tính truy vết; GPU gồm chi phí chuẩn bị Delta nếu cần, heuristic toàn đồ thị, kernel, đồng bộ, nhưng chưa lấy kết quả về. CPU/GPU không tính khâu upload CSR, tạo solver, HTTP hoặc verification.
- cpu_e2e_ms/gpu_e2e_ms: wall-clock một lượt bộ giải trả kết quả, gồm compute, lấy kết quả và dựng đường. CPU Dijkstra mode sssp và GPU SSSP đều tính toàn bộ khoảng cách trước khi dựng đường tới đích. GPU SSSP truyền dist/parent về; A* vẫn sao chép state toàn đồ thị.
- gpu_event_ms: CUDA Event từ khởi tạo đến kết thúc vòng lặp, gồm khoảng trống chờ CPU trong stream nhưng không chuẩn bị lightEnd và readback. Không dùng riêng chỉ số này so với CPU wall time.
- gpu_prep_ms: chi phí chuẩn bị lightEnd (nếu Delta thay đổi); đã nằm trong gpu_ms, không cộng hai lần.
- speedup (compute), speedup_e2e = CPU/GPU theo từng phạm vi, trên benchmark tính từ trung vị các lượt. Nhỏ hơn 1 là GPU chậm hơn.
- server_ms: xử lý phía API, gồm snap, CPU, GPU, verification, geometry và directions, chưa tính trả JSON qua mạng. HTTP trên UI còn có độ trễ mạng. Không phải GPU end-to-end.
- upload_ms/device_bytes: thông tin đồ thị GPU resident, báo riêng.
- launches: số kernel relaxation (không phải tất cả kernel phụ như init/farMin/scatter); host_syncs: đồng bộ host-device trong vòng lặp, không gồm init/copyback; iterations: vòng relaxation có việc (Naive gồm vòng hội tụ cuối); buckets: số bucket Delta; edges_scanned, cpu_edges_scanned, cpu_settled, atomics (atomic cập nhật dist, không gồm mọi atomic mask/stat), updates, pushes. PrefixScan pushes đếm lần đặt cờ, không phải số phần tử duy nhất. Naive không có hàng đợi, pushes=0. Khi so sánh Naive, số lượt kiểm tra đỉnh xấp xỉ n*iterations, khác với edges_scanned.
- Warm-up mỗi thuật toán trước khi đo; ít nhất 5 lượt; ghi từng mẫu và trung vị. CPU chạy trước GPU để kiểm chứng từng truy vấn, không đo CPU và GPU đồng thời. Với OSM, thứ tự ba biến thể được xáo trộn cố định seed. GPU stats vẫn bật và có chi phí; không khẳng định overhead bằng 0.
- CLI pathfinder legacy (cuda/src/main.cpp) giữ các cột đo cũ cho tương thích script lịch sử; dùng engine benchmark mới nếu cần so sánh compute và end-to-end.

## 2. Chạy bản sửa trên Google Colab

1. Giải nén ZIP trên máy, mở Pathfinding_GPU_Colab.ipynb vào Colab.
2. Runtime -> Change runtime type -> T4 GPU. Dùng CUDA Toolkit có cuda/atomic (khuyến nghị CUDA 12). Chạy mục 1.
3. Mục 2.1 mặc định USE_PROJECT_ZIP=True. Upload chính ZIP đã sửa, không clone repo GitHub cũ.
4. Chạy mục 2.2–3. Notebook build native engine và chạy selftest tự động. Nếu native compile lỗi, gửi đầy đủ màn hình/log nvcc; không bỏ qua.
5. Dùng lại CSR/OSM theo mục 4. Chạy đúng đắn mục 5 và các mục API như trước.
6. Mở frontend/index.html bằng server local như hướng dẫn README. Chọn Naive/Frontier/Delta như cũ. Hover thời gian CPU/GPU để xem end-to-end; F12 -> Console để xem source_id, target_id và thống kê.
7. Nếu cần thời gian dài, backend PF_ROUTE_TIMEOUT mặc định 600 giây, UI 610 giây. Tunnel/proxy có thể có timeout riêng, khi đó dùng benchmark native thay HTTP.

## 3. Cấu hình GPU qua API

Request POST /findpath (Bearer token như cũ). Các field source, target, algorithm, mode vẫn tương thích client cũ; gpu_config là tùy chọn. Ví dụ:

```json
{
  "source": [21.0285,105.8542],
  "target": [16.0471,108.2068],
  "algorithm": "frontier",
  "mode": "astar",
  "gpu_config": {
    "mapping": "thread",
    "atomic": "min",
    "block_size": 128,
    "sync_every": 8,
    "delta": 0,
    "compaction": "warp",
    "adaptive_grid": true
  }
}
```

mapping: thread/warp/hybrid; atomic: min/cas/nocheck; block_size: một bội 32 được API hỗ trợ (32,64,96,128,160,192,224,256,320,384,512,768,1024); sync_every: 1..64; delta: 0=tự chọn, hoặc trọng số dương; compaction: warp/scan; adaptive_grid: true/false. Naive không dùng mapping, compaction, delta, sync_every/adaptive grid; Frontier không dùng delta; Delta không dùng compaction. Số liệu có ghi cấu hình và delta thực dùng.

Các cấu hình đề xuất thử độc lập, cùng cặp nguồn-đích và GPU:

| Cấu hình | mapping | block | sync | adaptive |
|---|---|---:|---:|---|
| Gần baseline cũ | hybrid | 256 | 8 | false |
| OSM mặc định | thread | 128 | 8 | true |
| Frontier hẹp | thread | 64 | 1, 4, 8 | true |
| Frontier rộng | thread | 256 | 8, 16 | true |

Cấu hình gần baseline vẫn có sửa race/bitset; không phải binary cũ. Để so trước/sau chính xác, giữ bản ZIP gốc, build riêng và ghi phiên bản; thời gian GPU cũ là CUDA Event nên đối chiếu gpu_event_ms với kết quả cũ, hoặc áp dụng cùng phạm vi wall-clock vào cả hai binary.

Delta: đọc auto_delta ở /health, thử 0.5x, 1x, 2x, 4x, không làm tròn về 0. Không chắc Delta lớn hơn sẽ nhanh hơn; có thể gây nhiều lần relax thừa. PrefixScan quét toàn bộ mảng flags, có thể chậm trên OSM frontier hẹp. 

## 4. Benchmark OSM native

Sau khi dừng server API để tránh tranh GPU, chạy trong notebook (SOURCE_ID/TARGET_ID lấy từ Console F12 hoặc /findpath). Ví dụ cell Python:

```python
SOURCE_ID, TARGET_ID = test_source, test_target
sp.run([ "python", str(BACKEND / "benchmark_osm.py"),
    "--engine", str(ENGINE), "--csr", str(CSR),
    "--pair", str(SOURCE_ID), str(TARGET_ID),
    "--mode", "astar", "--repeats", "5",
    "--mapping", "thread", "--block-size", "128",
    "--sync-every", "8", "--delta", "0",
    "--output", str(WORK / "bench_osm_thread128_s8")], check=True)
```

Dùng --pair nhiều lần để đo tuyến ngắn/vừa/dài; --mode sssp là bài toán khác, không gộp kết quả với A*. Thay --mapping, --block-size, --sync-every, --delta, --fixed-grid để A/B; mỗi run thư mục output mới. Script kiểm tra real_cuda, các thuật toán được verified và đồng nhất chi phí; không phát số liệu benchmark nếu là CPU shim. Sau tất cả lượt đạt, summary.csv lưu trung vị; samples.jsonl lưu mẫu, metadata.json có hash CSR và engine, config, seed; engine.log lưu stderr. Nếu bị gián đoạn, không có summary hoàn chỉnh, không lấy số mẫu dở dang làm benchmark chính thức.

## 5. Kiểm thử

Native GPU (Colab): 
```bash
/path/to/pathfinding_engine selftest
python backend/test_engine_contract.py /path/to/pathfinding_engine
```

CPU shim (Linux GCC C++20, không cần CUDA):
```bash
cd cuda
make -f linux.mk shim
cd ..
OMP_NUM_THREADS=2 python backend/test_engine_contract.py cuda/build_shim/engine_shim
```

Selftest đối chiếu dist của mọi đỉnh, parent, đường và chi phí A* với Dijkstra. Kiểm tra đồ thị có hướng, cạnh song song, nhiều đường bằng chi phí, chu trình trọng số dương, đỉnh không tới được, src==target, tràn uint32 distance, 3 mapping, các mode atomic, compaction, sync, delta, multi-source, hub CTA và cạnh nặng cùng f-bucket. Contract test kiểm tra request cũ/mới và trường timing/stats, không sinh benchmark. 

Khi có GPU, nên chạy thêm Compute Sanitizer (nếu có, native binary): memcheck và racecheck; racecheck chủ yếu phát hiện shared-memory hazard, không chứng minh mọi global memory access an toàn. Chạy correctness trên OSM nhiều tuyến/range, rồi benchmark T4. Không sử dụng CPU-shim để đo tốc độ GPU.

## 6. Các file sửa

- cuda/src/gpu_kernels.cuh, gpu_sssp.cu; cuda/include/gpu_sssp.h: race, mapping/grid, stats/timing.
- cuda/src/cpu_sssp.cpp, cuda/include/cpu_sssp.h: tách compute A*.
- cuda/src/verify.cpp: kiểm tra kích thước và ID đường trước truy cập.
- cuda/src/main.cpp: thêm --fixed-grid cho CLI.
- backend/engine.cpp, api.py, experiments.py, cuda_setup.py: protocol, config, metrics, benchmark, selftest, phiên bản.
- backend/benchmark_osm.py: benchmark OSM có warmup, mẫu/median, kiểm tra GPU thật.
- backend/test_engine_contract.py: kiểm thử native/shim.
- cuda/tools/cpu_shim: hỗ trợ atomic, build adapter.
- frontend/routing.js: tooltip và console; không sửa index.html/osm.css.
- Notebook và README: hướng dẫn bản ZIP, native selftest.

Các hạn chế còn lại: Naive full-scan theo thiết kế; Frontier và Delta vẫn launch từ host (không phải persistent kernel thực sự), Delta thao tác far pile còn có thể tốn chi phí; mode A* copy toàn bộ state về host. Không chuyển sang graph contraction, GPU bidirectional hay CUDA Graphs, vì đó là thay đổi lớn cần benchmark và kiểm chứng riêng. Không cam kết tất cả GPU nhanh hơn CPU.
