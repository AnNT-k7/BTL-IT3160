# Xếp thời khóa biểu bằng trí tuệ nhân tạo — IT3160

Dự án môn Nhập môn trí tuệ nhân tạo: xếp thời khóa biểu học phần theo mô hình bài toán thỏa mãn ràng buộc (CSP), với giao diện React và API FastAPI.

Ứng dụng hỗ trợ tạo lịch mới, sửa lịch sau sự cố, khóa các buổi cần giữ nguyên, kiểm tra xung đột và xuất lịch CSV. Bộ giải gồm quay lui cơ bản và quay lui kết hợp MRV, degree heuristic, forward checking; có tìm kiếm cục bộ để giảm điểm phạt. Module riêng so sánh BFS, DFS, UCS, A* và Greedy với phương pháp của dự án. Module `algorithm-comparison/cbctt` đo CP-SAT, LNS, Tabu Search, dom/wdeg và MILP trên bộ chuẩn ITC-2007 CB-CTT; kết quả trong [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md).

## Yêu cầu

- Python **3.14** (môi trường kiểm tra của dự án).
- Node.js **24** và npm để cài thư viện, dựng giao diện hoặc chạy chế độ phát triển.
- Git để tải mã nguồn.

Thư viện Python chạy ứng dụng nằm trong `requirements.txt`; thư viện kiểm thử nằm trong `requirements-dev.txt`. Thư viện JavaScript được khai báo tại `frontend/package.json` và khóa phiên bản bằng `package-lock.json`. Bộ giải dòng lệnh chỉ dùng thư viện chuẩn Python.

## Cài đặt và chạy trên Windows PowerShell

```powershell
git clone https://github.com/AnNT-k7/BTL-IT3160.git
cd BTL-IT3160
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd du_an_xep_thoi_khoa_bieu
npm ci --prefix frontend
npm run build --prefix frontend
..\.venv\Scripts\python.exe run_app.py
```

Mở **http://127.0.0.1:8000**. Chọn bộ dữ liệu mẫu, kiểm tra dữ liệu và điều kiện, chạy xếp lịch, sau đó xem hoặc tải kết quả. Nhấn `Ctrl+C` trong terminal để dừng.

Không cần kích hoạt môi trường ảo hay thay đổi Execution Policy. Nếu máy dùng Python Launcher, có thể thay `python -m venv .venv` bằng `py -3.14 -m venv .venv`.

## Cài đặt và chạy trên Linux/macOS

```bash
git clone https://github.com/AnNT-k7/BTL-IT3160.git
cd BTL-IT3160
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd du_an_xep_thoi_khoa_bieu
npm ci --prefix frontend
npm run build --prefix frontend
../.venv/bin/python run_app.py
```

Các lệnh dưới đây chạy trong `du_an_xep_thoi_khoa_bieu`, dùng `python` của môi trường ảo. Trên Windows gọi `..\.venv\Scripts\python.exe`; trên Linux/macOS gọi `../.venv/bin/python`.

## Tùy chọn chạy web

```bash
python run_app.py --port 8610
python run_app.py --dev
```

`--dev` chạy đồng thời API và Vite, với giao diện tại **http://127.0.0.1:5173**. Chế độ này cần hoàn thành bước `npm ci`. Các biến cấu hình được mô tả trong [config.example.txt](du_an_xep_thoi_khoa_bieu/config.example.txt).

## Chạy bộ giải qua dòng lệnh

Từ thư mục `du_an_xep_thoi_khoa_bieu`:

```bash
python -m timetable_ai --help
python -m timetable_ai solve --data ../data-collected/03-application-data/demo --solver enhanced --output schedule.csv
python -m timetable_ai benchmark --data ../data-collected/03-application-data/backtracking
python -m timetable_ai repair --data ../data-collected/03-application-data/repair_demo --previous ../data-collected/03-application-data/repair_demo/previous.csv --output repaired.csv --changes changes.csv --time-limit 2
```

`--solver baseline` dùng quay lui cơ bản; `--solver enhanced` dùng MRV, degree và forward checking. `UNSAT` nghĩa là đã chứng minh không có lịch hợp lệ; `TIMEOUT` chỉ nghĩa là hết ngân sách thời gian. Kết quả sửa lịch chỉ được coi là tối ưu khi bộ giải đã chứng minh điều đó.

## Dữ liệu đầu vào

Repo chứa dữ liệu **mô phỏng**, không phải thời khóa biểu chính thức của trường. Các bộ `small`, `demo`, `large`, `tight_demo`, `backtracking`, `unsat`, `repair_demo` nằm trong `data-collected/03-application-data`.

| Tệp | Nội dung |
| --- | --- |
| `sessions.csv` | Buổi học, học phần, giảng viên, nhóm, sĩ số, thời lượng, loại phòng |
| `rooms.csv` | Phòng, sức chứa, loại phòng |
| `availability.csv` | Khung giờ giảng viên có thể dạy |
| `config.json` | Ngày học, số tiết, trọng số và giới hạn thời gian |
| `preferences.csv` | Ưu tiên giờ dạy, tùy chọn |
| `previous.csv` | Lịch cũ khi sửa lịch |

Các điều kiện khác như phòng bận và khóa buổi học được mô tả trong [DATA_FORMAT.md](du_an_xep_thoi_khoa_bieu/DATA_FORMAT.md).

## Kiểm thử

Cài từ thư mục gốc repo:

```bash
python -m pip install -r requirements-dev.txt
```

Từ `du_an_xep_thoi_khoa_bieu`:

```bash
python -m unittest discover -s tests -v
python -m pytest backend/tests
npm test --prefix frontend
npm run typecheck --prefix frontend
npm run build --prefix frontend
```

Kiểm thử xác minh số liệu thực nghiệm đã lưu sẽ bỏ qua khi chưa có kết quả đo tương ứng. Repo không chứa kết quả đo, báo cáo, PDF, môi trường ảo, `node_modules` hoặc bản dựng `dist`.

## Thực nghiệm và cấu trúc

```text
BTL-IT3160/
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── du_an_xep_thoi_khoa_bieu/
│   ├── timetable_ai/        # Bộ giải CSP, sửa lịch và chẩn đoán
│   ├── backend/             # FastAPI, API và kiểm thử backend
│   ├── frontend/            # React, TypeScript, Vite và kiểm thử
│   ├── content/             # Nội dung giao diện tiếng Việt
│   ├── tests/               # Kiểm thử thuật toán và nghiệp vụ
│   ├── run_app.py           # Khởi động ứng dụng
│   └── run_experiments.py   # Đo baseline và enhanced
├── algorithm-comparison/   # So sánh các thuật toán tìm kiếm
└── data-collected/         # Dữ liệu đầu vào để chạy và kiểm thử
```

Từ `du_an_xep_thoi_khoa_bieu`, có thể chạy `python run_experiments.py` hoặc `python run_repair_experiments.py --help` để thực nghiệm. Các script tự ghi kết quả dưới `data-collected/05-results`, được Git bỏ qua. Xem [hướng dẫn module so sánh](algorithm-comparison/README.md) cho BFS, DFS, UCS, A* và Greedy.

## Giới hạn

Ứng dụng xử lý một tuần học điển hình, chưa bao gồm tuần chẵn/lẻ hay đăng ký học phần theo từng sinh viên. Web chạy cục bộ trên `127.0.0.1`, không có đăng nhập; phiên làm việc nằm trong bộ nhớ và mất khi khởi động lại backend. Thời gian giải phụ thuộc dữ liệu và máy chạy; dữ liệu mẫu không chứng minh hiệu quả trên lịch vận hành thực tế.
