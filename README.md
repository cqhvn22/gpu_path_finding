# Tìm đường GPU trên OpenStreetMap Việt Nam

Bản đồ chạy trên máy cá nhân. FastAPI và bộ giải C++/CUDA chạy trên Google Colab. Giao diện hỗ trợ chọn hai điểm, xem hướng rẽ, tên đường, ETA, mô phỏng xe và so sánh thời gian CPU/GPU.

## Ảnh minh họa

**Tìm đường trên bản đồ Hà Nội** · Tuyến 44,079 km được tính bằng A* điểm–điểm với Delta-Stepping trên GPU. Giao diện hiển thị riêng thời gian CPU, GPU và HTTP.

![Giao diện tìm đường GPU trên bản đồ Hà Nội, kèm kết quả CPU và GPU](docs/images/giao-dien-tim-duong.png)

**Chỉ đường từng chặng** · Cùng tuyến đường với 56 chặng, kèm hướng rẽ, tên đường và quãng đường của từng chặng.

![Bảng chỉ đường từng chặng bên cạnh bản đồ tuyến đường Hà Nội](docs/images/chi-duong-tung-chang.png)

## Cấu trúc

```text
pathfinding-vietnam/
├── Pathfinding_GPU_Colab.ipynb
├── backend/
│   ├── requirements.txt     Thư viện Python
│   ├── cuda_setup.py        Biên dịch bộ giải API và CLI CUDA
│   ├── colab_runtime.py     Khởi động API và tunnel
│   ├── engine.cpp          Giao tiếp với bộ giải C++/CUDA
│   ├── api.py              API tìm đường
│   ├── osm_graph.py        Đọc PBF và dựng đồ thị
│   ├── directions.py       Tên đường, hướng rẽ và ETA
│   └── experiments.py      Benchmark và xuất kết quả
├── frontend/
│   ├── index.html
│   ├── osm.css
│   └── routing.js
├── cuda/                    Mã nguồn CUDA, CLI, script và CPU shim
├── docs/images/             Ảnh minh họa giao diện
├── .gitignore
├── LICENSE
└── README.md
```

Đưa **nội dung bên trong** thư mục `pathfinding-vietnam` lên thư mục gốc của repo GitHub, gồm cả `cuda/`. Thư mục này lấy từ repo của `nmd-coder` ở commit `e116115c9a898d1fa8718eebab91a85f354550d1`. Kết quả T4 gốc được lưu trong `cuda/results/colab_T4/`. Notebook tải dữ liệu OSM khi chạy. [Nguồn CUDA](https://github.com/nmd-coder/pathfinding_gpu/tree/e116115c9a898d1fa8718eebab91a85f354550d1) · [Dữ liệu Geofabrik Việt Nam](https://download.geofabrik.de/asia/vietnam.html)

## Chạy trên Google Colab

1. Tải [Pathfinding_GPU_Colab.ipynb](Pathfinding_GPU_Colab.ipynb) lên Colab và chọn **T4 GPU**.
2. Chạy mục **2.1** để clone repo đã gộp. Để chạy từ bản local, nén thư mục `pathfinding-vietnam` thành ZIP, đặt `USE_PROJECT_ZIP = True` trong cell và chọn tệp ZIP. Chạy mục **2.2** để cài thư viện Python.
3. Mục **2.3** hiển thị commit nguồn CUDA đi kèm. Mục **3** biên dịch trực tiếp từ `cuda/`. Có thể chạy ngay **mục 5.2** với `RUN_MODULE_CHECKS = True` để kiểm thử các module bằng CLI trên đồ thị nhỏ.
4. Mục **4.1** tải tệp PBF. Đặt `USE_DRIVE = True` để dùng bản lưu ở `MyDrive/Pathfinding_GPU/data`. Mục **4.2** dựng đồ thị toàn quốc theo mặc định. Có thể đặt `BOUNDS = (20.85, 105.65, 21.16, 105.98)` để thử với Hà Nội.
5. Chạy mục **5–6** để kiểm chứng và mở API. Khi môi trường cho phép tunnel, bật `ENABLE_PUBLIC_API` ở mục **7** để lấy URL và token. Mục **8** kiểm thử kết nối. Khi dùng xong, chạy mục **11**. [Quy định runtime Colab](https://research.google.com/colaboratory/faq.html)

## Mở bản đồ trên máy

Từ thư mục gốc của repo, chạy một trong hai lệnh sau:

```powershell
python -m http.server 8080 --bind 127.0.0.1 --directory frontend
```

```powershell
npx.cmd --yes http-server frontend -a 127.0.0.1 -p 8080 -c-1
```

Mở [http://localhost:8080](http://localhost:8080/), dán URL và token vào **Kết nối API**, rồi chọn hai điểm gần đường. Bấm một chặng trong bảng **Chỉ đường** để tô nổi đoạn tương ứng. ETA được ước tính từ giới hạn tốc độ OSM hoặc tốc độ mặc định theo loại đường. [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)

## Benchmark HPC

Sau khi biên dịch, chạy mục **9** và các cell **Grid 10⁴**, **Grid 10⁵**, **Grid 10⁶** và **R-MAT 2¹⁸**. Mỗi phép đo làm nóng GPU, đối chiếu với Dijkstra CPU và lấy trung vị từ ít nhất năm lần chạy. Mục **10** xuất CSV, JSON, log và biểu đồ PNG, gồm `bang_3_4.csv` cho báo cáo.

## Kiểm thử module CUDA

Mục **5.2** chạy các chế độ `verify`, `single`, `atomic`, `delta`, `mapping`, `sync`, `compaction`, `multisource` và `transfer`. `verify` đối chiếu Dijkstra/A*, Naive, Frontier, Delta-Stepping và các biến thể với kết quả CPU. Mỗi lần chạy lưu log và các CSV mà CLI tạo trong thư mục `module_checks` của phiên Colab.

Để chạy CLI gốc trên Linux hoặc Colab có CUDA, mở terminal trong `cuda/`. Lệnh dưới đây chọn kiến trúc T4.

```bash
make -f linux.mk ARCH=-arch=sm_75
./pathfinder --mode verify --graph grid --n 4096 --queries 2
```

Trên Linux với GCC 11+, có thể dùng CPU shim để thử logic khi thiếu GPU.

```bash
make -f linux.mk shim
./build_shim/pathfinder_shim --mode verify --graph rmat --n 64 --block 32 --queries 1
```

CPU shim chỉ phục vụ kiểm thử logic. [Tài liệu CLI, đầy đủ tuỳ chọn và script gốc](cuda/README.md)

## Giấy phép

Mã viewer dùng [GNU AGPL v3](LICENSE). Dữ liệu bản đồ thuộc [Open Database License](https://www.openstreetmap.org/copyright). Nguồn và phiên bản của mã CUDA đi kèm được ghi ở trên.
