# CB-CTT Benchmark Environment (ITC 2007 / UD2)

Thư mục này chứa **môi trường chạy thử nghiệm độc lập, có thể tái lập** cho bài toán **Curriculum-Based Course Timetabling (CB-CTT)** theo chuẩn **ITC 2007 Track 3 (UD2)**, sử dụng bộ dataset của bài báo:

> Sara Ceschia, Francesca Da Ros, Luca Di Gaspero, Andrea Schaerf (2026). *Revisiting local search for Curriculum-Based Course Timetabling*. Computers & Operations Research, 195, 107621. DOI: `10.1016/j.cor.2026.107621`. Kho gốc: `https://github.com/iolab-uniud/cb-ctt`.

## 1. Cấu trúc thư mục

```text
cb-ctt-benchmark/
├── README.md                     # Hướng dẫn cài đặt và tái lập thực nghiệm
├── requirements-benchmark.txt    # Thư viện Python cho bộ benchmark (OR-Tools, SciPy, Pytest)
├── datasets/                     # 35 bộ dữ liệu .ectt từ 7 họ benchmark của bài báo + LICENSE.txt
│   ├── comp/                     # Toàn bộ 19 bộ chuẩn ITC 2007 (comp01..comp21)
│   ├── test/                     # Toàn bộ 4 bộ test1..test4 (test4 có mật độ lấp đầy 100%)
│   ├── DDS/                      # 3 bộ đại diện (DDS2, DDS3, DDS6)
│   ├── EasyAcademy/              # 3 bộ đại diện (EA01, EA02, EA06)
│   ├── Udine/                    # 3 bộ đại diện (Udine1, Udine3, Udine4)
│   ├── Prishtina/                # 2 bộ đại diện (UP-FCEA-DA-AS2017, UP-FCEA-DA-SS2018)
│   └── Erlangen/                 # 1 bộ đại diện quy mô rất lớn (erlangen2012_1: 764 học phần)
├── cb_ctt/
│   ├── model.py                  # Parser .ectt chuẩn UD2, trạng thái cập nhật O(1), bộ kiểm chứng độc lập
│   ├── solvers.py                # Cài đặt 8 thuật toán từ compar_algor.md
│   └── runner.py                 # Trình chạy benchmark đa tiến trình, xuất CSV/JSON
├── tests/
│   └── test_cb_ctt.py            # Kiểm thử parser, độ khớp incremental delta và 8 thuật toán
└── reports/                      # Kết quả thực nghiệm đã đo và báo cáo tổng hợp
    ├── cb_ctt_results.csv
    ├── cb_ctt_summary.json
    ├── project_datasets_results.csv
    └── BENCHMARK_REPORT.md
```

## 2. Tám thuật toán được so sánh

| Mã thuật toán | Thuật toán | Nhóm |
| --- | --- | --- |
| `current_csp_hc` | Quay lui + MRV + Degree + Forward Checking + Leo đồi (lõi cũ của dự án) | Lõi hiện tại |
| `ac3_lcv_hc` | Quay lui + MRV + Degree + AC-3/MAC + LCV + Leo đồi | Trong chương trình IT3160 |
| `dom_wdeg_restart` | `dom/wdeg` + LCV + Luby Restarts + Leo đồi | Ngoài chương trình |
| `sa_lecture_kick` | Simulated Annealing với lân cận `LectureKick` + sampling biases + cut-off cooling | Trong chương trình IT3160 + bài báo 2026 |
| `tabu_search` | Tabu Search với danh sách cấm động + tiêu chí khát vọng | Ngoài chương trình |
| `lns` | Large Neighborhood Search (Destroy theo vi phạm/cụm + Repair MRV theo chi phí) | Ngoài chương trình |
| `cp_sat` | Google OR-Tools CP-SAT (1 luồng) | Ngoài chương trình (bộ giải có sẵn) |
| `milp` | Quy hoạch nguyên 0/1 qua OR-Tools HiGHS (1 luồng) | Ngoài chương trình (bộ giải có sẵn) |

## 3. Cài đặt môi trường & tái lập thực nghiệm

Từ thư mục gốc repo `BTL-IT3160`:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r cb-ctt-benchmark/requirements-benchmark.txt
```

Chạy kiểm thử xác minh parser, incremental state và các thuật toán:

```bash
cd cb-ctt-benchmark
python3 -m unittest discover -s tests -v
```

Chạy lại toàn bộ benchmark trên 35 bộ dữ liệu của bài báo (mỗi lượt 4 giây, seed=42):

```bash
python3 -m cb_ctt.runner --time-limit 4.0 --workers 4 --seed 42 --output reports
```

Hoặc chỉ chạy trên tập chuẩn ITC 2007 (`comp`):

```bash
python3 -m cb_ctt.runner --families comp --time-limit 4.0 --workers 4 --seed 42
```

## 4. Hàm mục tiêu chuẩn UD2

Mọi nghiệm đều được kiểm chứng độc lập bằng `cb_ctt.model.verify_solution()`:

- **Ràng buộc cứng (bắt buộc = 0):** đủ số buổi học mỗi môn, không vi phạm lịch bận (`Unavailability`), không trùng phòng (`RoomOccupancy`), không trùng giảng viên hoặc cùng chương trình đào tạo (`Conflicts`), không có 2 buổi cùng môn trong cùng tiết.
- **Ràng buộc mềm (cực tiểu hóa tổng phạt):**
  - `RoomCapacity` (trọng số `1`): tổng số sinh viên vượt sức chứa phòng.
  - `MinWorkingDays` (trọng số `5`): số ngày giảng dạy bị thiếu so với số ngày tối thiểu của học phần.
  - `IsolatedLectures` (trọng số `2`): số tiết học đứng cô lập trong ngày của từng chương trình đào tạo.
  - `RoomStability` (trọng số `1`): số phòng dư thừa ngoài phòng đầu tiên mà một học phần sử dụng.
