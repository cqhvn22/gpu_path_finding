# Tìm đường GPU trên OpenStreetMap Việt Nam

Dự án kết hợp bộ giải C++/CUDA của `nmd-coder/pathfinding_gpu` với FastAPI và bản đồ Leaflet. Người dùng chọn hai điểm trên bản đồ, xem tuyến ô tô ngắn nhất, chỉ dẫn từng chặng và thời gian CPU/GPU. Backend chạy trên Google Colab. Giao diện chạy trên máy cá nhân.

## Dùng thử

- **[Demo bản đồ trên Vercel](https://gpupathfinding-frontend.vercel.app/)** — chọn điểm đi, điểm đến và xem tuyến đường.
- **[Demo backend trên Google Colab](https://colab.research.google.com/drive/1cYGZglaFCwBbWsTXAPGl7OVWl8f2AdRN?usp=sharing)** — chạy bộ giải CUDA, khởi động FastAPI và lấy URL cùng token ở mục **7**. Dán hai giá trị vào **Kết nối API** trên bản đồ Vercel.

[Mở notebook từ GitHub](https://colab.research.google.com/github/cqhvn22/gpu_path_finding/blob/main/Pathfinding_GPU_Colab.ipynb) · [Kiểm thử module](#kiểm-thử-module-cuda) · [Benchmark HPC](#benchmark-hpc-cho-bảng-34)

## Ảnh minh họa

**Tìm đường trên bản đồ Hà Nội** · Tuyến 44,079 km được tính bằng A* điểm–điểm với Delta-Stepping trên GPU. Giao diện hiển thị riêng thời gian CPU, GPU và HTTP.

![Giao diện tìm đường GPU trên bản đồ Hà Nội, kèm kết quả CPU và GPU](docs/images/giao-dien-tim-duong.png)

**Chỉ đường từng chặng** · Cùng tuyến đường với 56 chặng, kèm hướng rẽ, tên đường và quãng đường của từng chặng.

![Bảng chỉ đường từng chặng bên cạnh bản đồ tuyến đường Hà Nội](docs/images/chi-duong-tung-chang.png)

## Kiến trúc sau khi hợp nhất

```mermaid
flowchart LR
    OSM["Geofabrik · Vietnam PBF"] --> Prep["Chuẩn bị đồ thị"]
    Prep --> Data["CSR, tọa độ và tên đường"]
    Data --> API["FastAPI · Colab"]
    Data --> CUDA["C++/CUDA · CSR trong VRAM"]
    Map["Leaflet · localhost"] <-->|"Tọa độ / tuyến và chỉ dẫn"| API
    API <-->|"ID nút / kết quả CPU và GPU"| CUDA
```

FastAPI ghép hai tọa độ vào các nút đường gần nhất rồi gọi một tiến trình C++ tồn tại trong suốt phiên API. Tiến trình nạp CSR lên GPU một lần và tái sử dụng cho các truy vấn tiếp theo. Với mỗi tuyến, backend đối chiếu chi phí CPU/GPU, kiểm tra đường đi và bổ sung tọa độ, tên đường, hướng rẽ và thời gian lái xe ước tính.

| Thành phần | Vai trò |
| --- | --- |
| [Notebook Colab](Pathfinding_GPU_Colab.ipynb) | Chuẩn bị môi trường, biên dịch, dựng đồ thị, chạy API và benchmark |
| [backend/api.py](backend/api.py) và [backend/engine.cpp](backend/engine.cpp) | API tọa độ, giao tiếp với tiến trình C++ và đối chiếu kết quả |
| [backend/osm_graph.py](backend/osm_graph.py) và [backend/directions.py](backend/directions.py) | Đọc PBF, dựng CSR, lập chỉ mục tên đường và tính chỉ dẫn |
| [backend/cuda_setup.py](backend/cuda_setup.py) và [backend/colab_runtime.py](backend/colab_runtime.py) | Biên dịch bộ giải, khởi động FastAPI và tunnel |
| [backend/experiments.py](backend/experiments.py) | Thu thập các lần đo và xuất kết quả benchmark |
| [cuda/src](cuda/src), [cuda/include](cuda/include) | Thuật toán, cấu trúc đồ thị, CLI và bộ kiểm chứng CPU/GPU |
| [cuda/scripts](cuda/scripts), [CPU shim](cuda/tools/cpu_shim) | Script chạy thực nghiệm, tải dữ liệu phụ và mô phỏng logic CUDA trên CPU |
| [cuda/results/colab_T4](cuda/results/colab_T4) | Log, CSV và biểu đồ T4 được giữ từ repo nguồn |
| [frontend](frontend) | HTML, CSS và JavaScript cho bản đồ local |
| [docs/images](docs/images) | Ảnh minh họa giao diện |

Mã trong `cuda/` được lấy từ commit `e116115c9a898d1fa8718eebab91a85f354550d1`. Notebook clone repo dự án một lần và biên dịch trực tiếp từ thư mục này. [Commit nguồn của bộ giải CUDA](https://github.com/nmd-coder/pathfinding_gpu/tree/e116115c9a898d1fa8718eebab91a85f354550d1)

## Chạy trên Google Colab

Chọn **Runtime → Change runtime type → T4 GPU** rồi chạy các mục phù hợp với mục tiêu của bạn.

| Mục | Thao tác |
| --- | --- |
| **1** | Kiểm tra GPU, kiến trúc CUDA, driver, `nvcc` và CPU của phiên chạy. |
| **2.1–2.3** | Clone nhánh `main` của repo đã gộp, cài thư viện từ `backend/requirements.txt` và hiển thị commit nguồn của mã CUDA. |
| **3** | Biên dịch chương trình C++/CUDA dùng cho API và benchmark. |
| **4.1–4.2** | Tải hoặc lấy lại PBF, dựng CSR, tọa độ và chỉ mục chỉ đường. Bỏ qua hai mục này nếu chỉ kiểm thử CLI hoặc benchmark đồ thị tổng hợp. |
| **5.1** | Đối chiếu một số truy vấn trên đồ thị OSM giữa CPU và GPU. |
| **5.2** | Bật `RUN_MODULE_CHECKS = True` để biên dịch CLI gốc và chạy bộ kiểm thử từng module. |
| **6–8** | Mở FastAPI, bật tunnel nếu môi trường cho phép và kiểm tra API qua HTTP. |
| **9–10** | Chạy benchmark Grid/R-MAT và xuất kết quả cho báo cáo. |
| **11** | Dừng API và tunnel, giải phóng tài nguyên sau khi dùng. |

### Dữ liệu bản đồ và Google Drive

- **Dùng toàn bộ Việt Nam.** Giữ `BOUNDS = None` tại mục 4.2. Số nút và cạnh phụ thuộc vào phiên bản PBF và được in sau khi dựng đồ thị.
- **Thử nhanh với Hà Nội.** Đặt `BOUNDS = (20.85, 105.65, 21.16, 105.98)` theo thứ tự nam, tây, bắc, đông. Bộ lọc giới hạn đồ thị khi đọc tệp PBF Việt Nam.
- **Lưu và dùng lại PBF.** Mục 4.1 mặc định bật `USE_DRIVE = True` và lưu tệp vào `MyDrive/Pathfinding_GPU/data/vietnam-latest.osm.pbf`. Nếu Drive đã có bản lưu, phiên Colab mới chép tệp đó về ổ cục bộ. Nếu phiên hiện tại đã có PBF, notebook dùng tệp đang có và lưu lên Drive khi thiếu bản sao. Notebook chỉ tải từ Geofabrik khi cả hai nơi đều thiếu PBF. Có thể đặt `USE_DRIVE = False` để dùng bộ nhớ của phiên Colab. CSR và chỉ mục được dựng trong `/content/pathfinding_hpc`.
- **Chạy mã chỉnh sửa local.** Nén thư mục dự án thành ZIP, bật `USE_PROJECT_ZIP = True` tại mục 2.1 rồi chọn tệp ZIP. Gói cần có cả `backend/` và `cuda/`.

Đồ thị dùng các đường phù hợp với mô hình ô tô, giữ chiều đường một chiều và lấy chiều dài từng cạnh theo mét, làm tròn lên. Tuyến được tối ưu theo quãng đường. ETA dùng giới hạn tốc độ OSM hoặc tốc độ mặc định theo loại đường. Mô hình hiện chưa xử lý biển cấm rẽ, phà và giao thông thời gian thực. [PBF từ Geofabrik](https://download.geofabrik.de/asia/vietnam.html) · [Thẻ giới hạn tốc độ OSM](https://wiki.openstreetmap.org/wiki/Key:maxspeed)

## Mở bản đồ trên máy

Dùng Git để tải repo về máy.

```powershell
git clone https://github.com/cqhvn22/gpu_path_finding.git
cd gpu_path_finding
```

Từ thư mục gốc, phục vụ thư mục `frontend` trên cổng 8080 bằng một trong hai lệnh sau.

```powershell
python -m http.server 8080 --bind 127.0.0.1 --directory frontend
```

```powershell
npx.cmd --yes http-server frontend -a 127.0.0.1 -p 8080 -c-1
```

1. Chạy mục **6** trên Colab. Khi runtime cho phép tunnel, đặt `ENABLE_PUBLIC_API = True` ở mục **7** và lấy API URL cùng token. Mục **8** kiểm tra kết nối và phản hồi mẫu. [Quy định runtime Colab](https://research.google.com/colaboratory/faq.html)
2. Mở [http://localhost:8080](http://localhost:8080/), dán URL và token trong **Kết nối API**, rồi bấm **Kiểm tra kết nối**. URL và token gắn với phiên đang chạy.
3. Chọn hai vị trí trên bản đồ hoặc nhập theo dạng `vĩ độ, kinh độ`. Cặp thử trong Hà Nội là `21.0278, 105.8342` và `21.0203, 105.8477`.
4. Chọn **A* điểm–điểm** hoặc **Dijkstra (SSSP)** cùng **Naive**, **Frontier** hoặc **Delta-Stepping**, rồi bấm **Tìm đường**.
5. Bấm một chặng trong bảng **Chỉ đường** để tô nổi đoạn tương ứng hoặc bấm **Chạy xe** để xem mô phỏng. Tùy chọn **Hiện nút trên tuyến** giúp kiểm tra hình học của tuyến.

## API tìm đường

| Endpoint | Công dụng |
| --- | --- |
| `GET /health` | Trả về trạng thái CUDA, phiên bản dữ liệu, quy mô đồ thị và checksum. |
| `POST /findpath` | Nhận tọa độ, chạy bộ giải và trả tuyến, chỉ dẫn và số liệu đo. Yêu cầu header `Authorization: Bearer <API_TOKEN>`. |

Đây là nội dung JSON mẫu cho `POST /findpath`.

```json
{
  "source": [21.0278, 105.8342],
  "target": [21.0203, 105.8477],
  "algorithm": "delta",
  "mode": "astar"
}
```

- `source` và `target` có thứ tự `[vĩ độ, kinh độ]`. Mỗi điểm được ghép vào nút gần nhất trong bán kính 2 km. `snapped` chứa tọa độ sau khi ghép và `snap_m` chứa độ lệch tính bằng mét.
- `algorithm` nhận `naive`, `frontier` hoặc `delta`. `mode` nhận `astar` hoặc `sssp`. Mặc định là `delta` và `astar`.
- `found` cho biết có tuyến hay không. `cost` là tổng chi phí theo mét. `geometry` chứa các tọa độ theo thứ tự đi và `steps` chứa các chặng với chỉ số đầu/cuối trên `geometry`. `duration_s` là ETA tính bằng giây.
- `cpu_ms`, `gpu_ms` và `speedup` là số liệu tính toán. Giao diện đo thời gian HTTP riêng từ lúc gửi request đến khi đọc xong phản hồi.
- `401` báo token sai hoặc thiếu. `422` báo đầu vào không hợp lệ hoặc điểm quá xa mạng đường. `503` báo bộ giải bận hoặc chưa sẵn sàng. CORS mặc định cho `localhost:8080` và `127.0.0.1:8080`.

### Kết nối từ Vercel

FastAPI cần cho phép origin `https://gpupathfinding-frontend.vercel.app`. Trong notebook có biến `FRONTEND_ORIGIN` ở mục **6**, đặt biến đó thành domain Vercel rồi chạy cell. Bạn cũng có thể khai báo `PF_ORIGINS` trước mục **6** bằng cell sau.

```python
import os

os.environ["PF_ORIGINS"] = (
    "http://localhost:8080,http://127.0.0.1:8080,"
    "https://gpupathfinding-frontend.vercel.app"
)
```

Nếu nút **Kiểm tra kết nối** báo `Failed to fetch`, mở `<API URL>/health` trong một tab riêng. Nếu Cloudflare báo lỗi **1033**, chạy lại mục **7** để tạo tunnel và dán URL mới vào bản đồ. Nếu `/health` đã trả JSON, chạy mục **8** để kiểm tra quyền gọi từ tên miền frontend.

## Kiểm thử module CUDA

Trên Colab, chạy mục **1–3**, sau đó bật `RUN_MODULE_CHECKS = True` ở **mục 5.2**. Chỉnh `CLI_CASES` nếu muốn chạy một nhóm module. Kết quả nằm trong `/content/pathfinding_hpc/module_checks/<phiên>/<case>/`. Mỗi phép thử có `run.log` và các CSV do CLI tạo, nếu chế độ đó có xuất CSV.

| Chế độ | Nội dung |
| --- | --- |
| `info` | Ghi thông tin GPU và môi trường CUDA. |
| `verify` | Đối chiếu khoảng cách, cây cha và tuyến với CPU trên Grid và R-MAT. Bao gồm các biến thể của Naive, Frontier, Delta-Stepping, A* và truy vấn nhiều nguồn. |
| `single` | Chạy một truy vấn A* điểm–điểm với Delta-Stepping. |
| `atomic` | So sánh chiến lược cập nhật nguyên tử. |
| `delta` | Khảo sát kích thước bucket Delta. |
| `mapping` | So sánh phân công thread, warp và hybrid. |
| `sync` | Khảo sát số vòng giữa các lần đồng bộ host–device. |
| `compaction` | So sánh cách gom frontier bằng warp atomic và prefix-sum. |
| `multisource` | Chạy truy vấn nhiều nguồn theo lô. |
| `transfer` | Đo truyền dữ liệu với các kiểu bộ nhớ và stream. |

Có thể chạy CLI gốc trên Linux có CUDA từ thư mục `cuda/`. Ví dụ sau dùng kiến trúc của T4.

```bash
cd cuda
make -f linux.mk ARCH=-arch=sm_75
./pathfinder --mode verify --graph grid --n 4096 --queries 2
./pathfinder --mode compaction --graph rmat --n 4096
```

Trên Linux với GCC 11 trở lên, CPU shim cho phép kiểm thử logic khi thiếu GPU. Thời gian từ CPU shim phục vụ chẩn đoán, còn số liệu GPU được thu từ phiên chạy CUDA thật. [Các tuỳ chọn và script gốc](cuda/README.md)

```bash
cd cuda
make -f linux.mk shim
./build_shim/pathfinder_shim --mode verify --graph rmat --n 64 --block 32 --queries 1
```

## Benchmark HPC cho Bảng 3.4

Chạy mục **1–3**, sau đó chạy mục **9** và từng cell dữ liệu. Dùng mục **10** để in bảng và đóng gói kết quả. Có thể chạy benchmark riêng với API. Khi lấy số liệu chính thức, để GPU xử lý mỗi phép đo một cách độc lập.

| Bộ dữ liệu | Quy mô |
| --- | ---: |
| Grid | 10.000 đỉnh |
| Grid | 100.000 đỉnh |
| Grid | 1.000.000 đỉnh |
| R-MAT | 262.144 đỉnh |

CPU chạy Dijkstra tuần tự làm mốc. GPU chạy Naive, Frontier và Delta-Stepping trên cùng đồ thị, trọng số và nguồn. Notebook làm nóng từng biến thể, đối chiếu với CPU, rồi lấy trung vị của ít nhất 5 lượt đo. `SEED = 42` giúp tái lập dữ liệu và nguồn. `DELTA = 0` dùng giá trị tự chọn và ghi lại Delta thực tế. Speedup là `T_CPU / T_GPU`. Phép đo thuật toán tách riêng quá trình nạp đồ thị và độ trễ HTTP.

| Tệp | Nội dung |
| --- | --- |
| `bang_3_4.csv` | Bảng tóm tắt gồm bộ dữ liệu, thời gian CPU/GPU, speedup và nguồn xác minh. Mỗi dòng chọn biến thể GPU đã qua kiểm chứng có trung vị thấp nhất. |
| `benchmark_details.csv` | Trung vị của cả ba biến thể, số nút/cạnh, seed, số lượt, Delta, thời gian nạp và bộ nhớ GPU. |
| `benchmark.json` | Bảng tổng hợp, từng mẫu đo, cấu hình CPU/GPU/CUDA và commit của phiên chạy. |
| `*.log` và `*.jsonl` | Lệnh chạy, thông tin kiểm chứng và các mẫu đo gốc. |
| `benchmark.png` | Biểu đồ thời gian trung vị và speedup. |

Notebook lưu các lần đo mới trong `/content/pathfinding_hpc/results/<phiên>/` và báo đường dẫn ZIP ở mục **10**. Kết quả T4 nhập từ repo gốc nằm riêng trong [cuda/results/colab_T4](cuda/results/colab_T4).

## Khi gặp lỗi

| Triệu chứng | Kiểm tra |
| --- | --- |
| Colab thiếu GPU hoặc `nvcc` | Chọn runtime T4 và chạy lại mục 1. |
| `/health` chưa sẵn sàng | Xem `/content/pathfinding_hpc/server.log` và kiểm tra mục 4.2 đã tạo CSR cho phiên hiện tại. |
| Bản đồ báo lỗi kết nối | Chạy mục 8 để kiểm tra URL đang dùng. Nếu đã khởi động lại tunnel, dán URL và token của phiên mới. |
| `422` khi tìm đường | Kiểm tra thứ tự vĩ độ/kinh độ, chọn điểm gần đường ô tô và kiểm tra cấu hình `BOUNDS`. |
| Thiếu bộ nhớ hoặc muốn thử nhanh | Giới hạn `BOUNDS` rồi chạy lại mục 4.2, sau đó khởi động lại API để nạp đồ thị mới. |

## Nguồn và giấy phép

Mã viewer dùng [GNU AGPL v3](LICENSE). Dữ liệu OpenStreetMap thuộc [Open Database License](https://www.openstreetmap.org/copyright). Bản đồ nền sử dụng tile OpenStreetMap và giữ thông tin ghi công trên giao diện. [Chính sách sử dụng tile](https://operations.osmfoundation.org/policies/tiles/)

Mã CUDA, CLI, script và kết quả T4 đi kèm được ghi nguồn tại mục kiến trúc. [Tài liệu upstream](cuda/README.md)

## Bản sửa CUDA cho OSM Việt Nam (osm-cuda-audit-v1)

Xem [CUDA_AUDIT_VI.md](CUDA_AUDIT_VI.md) để biết sửa race, cấu hình Thread Mapping/adaptive grid, cách đo compute/end-to-end, chạy tự kiểm tra, và benchmark OSM thực tế. Notebook trong ZIP mặc định dùng ZIP local đã sửa thay vì clone nhánh GitHub chưa cập nhật. Các số liệu lịch sử trong cuda/results không đại diện cho hiệu năng bản này.
