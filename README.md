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
│   ├── cuda_setup.py        Clone và biên dịch bộ giải CUDA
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
├── docs/images/             Ảnh minh họa giao diện
├── .gitignore
├── LICENSE
└── README.md
```

Đưa **nội dung bên trong** thư mục `pathfinding-vietnam` lên thư mục gốc của repo GitHub mới. Notebook tải mã nguồn CUDA theo commit đã chốt và lấy dữ liệu OSM khi chạy. [Nguồn CUDA](https://github.com/nmd-coder/pathfinding_gpu) · [Dữ liệu Geofabrik Việt Nam](https://download.geofabrik.de/asia/vietnam.html)

## Chạy trên Google Colab

1. Tải [Pathfinding_GPU_Colab.ipynb](Pathfinding_GPU_Colab.ipynb) lên Colab và chọn **T4 GPU**.
2. Chạy mục **2.1** để clone backend từ `cqhvn22/gpu_path_finding`. Chạy mục **2.2** để cài thư viện Python từ `backend/requirements.txt`.
3. Chạy mục **2.3** để clone mã CUDA từ `nmd-coder/pathfinding_gpu`, rồi chạy mục **3** để biên dịch. Từng cell clone ghi rõ URL và commit sử dụng.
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

## Giấy phép

Mã viewer dùng [GNU AGPL v3](LICENSE). Dữ liệu bản đồ thuộc [Open Database License](https://www.openstreetmap.org/copyright).
