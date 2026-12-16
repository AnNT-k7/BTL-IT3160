# BTL IT3160 (HUST): Xếp Thời khóa biểu Học phần — CSP & Tối ưu Tổ hợp trên Dataset CB-CTT (ITC-2007)

Dự án môn **Nhập môn Trí tuệ Nhân tạo (IT3160)** mở rộng từ bộ giải CSP ban đầu ([timetable_ai](file:///d:/BTL-IT3160/timetable_ai/__init__.py)) sang triển khai, kiểm chứng và đối chiếu toàn diện **5 thuật toán** (**CP-SAT**, **LNS/ALNS**, **Tabu Search**, **`dom/wdeg`**, **MILP**) với thuật toán hiện có trên bộ dữ liệu chuẩn quốc tế **Curriculum-Based Course Timetabling (ITC-2007 Track 3 / UD2)** từ nghiên cứu *Ceschia et al. (2026)* (`iolab-uniud/cb-ctt`).

---

## Tài liệu & Kết quả chính

- **Báo cáo kỹ thuật đầy đủ**: [docs/Bao_cao_ky_thuat_IT3160.md](file:///d:/BTL-IT3160/docs/Bao_cao_ky_thuat_IT3160.md)
- **Bảng tổng hợp số liệu & Kiểm định Wilcoxon**: [docs/results/report.md](file:///d:/BTL-IT3160/docs/results/report.md)
- **Demo TKB trực quan (HTML tĩnh đã tạo sẵn trên `comp01`)**: [docs/demo_comp01.html](file:///d:/BTL-IT3160/docs/demo_comp01.html)

---

## Kiến trúc dự án

```text
.
├── timetable_ai/               # Bộ giải CSP & Local Search gốc của project (giữ nguyên tương thích)
├── data/                       # Dữ liệu CSV/JSON cho timetable_ai + metadata CB-CTT
│   └── cb_ctt/
│       ├── instances_summary.csv
│       ├── bks_reference.json
│       ├── manifest.json
│       └── tight/              # 8 biến thể tight_csp (đã xác nhận FEASIBLE/UNSAT bằng CP-SAT)
├── cb_ctt/                     # Gói Python: parser .ectt, evaluator UD2 độc lập, model_spec, CP-SAT, MILP, existing_as_is
├── cpp/
│   ├── include/ud2_core.hpp    # Lõi C++20: loader .in, Hungarian O(R^3), UD2DeltaState
│   └── src/                    # csp_solver.cpp (mrv_degree / dom_wdeg), tabu_solver.cpp, lns_solver.cpp
├── benchmarks/                 # Tải dữ liệu, tạo tight_csp, chạy benchmark song song, phân tích & demo HTML
├── tests/                      # Bộ test tự động Gate 1 & Gate 2
└── docs/                       # Báo cáo kỹ thuật, bảng kết quả CSV/MD, 4 biểu đồ PNG và HTML demo
```

---

## Cài đặt môi trường (Windows PowerShell)

Yêu cầu: **Python 3.10+** (đã kiểm thử trên Python 3.14.4) và trình biên dịch **C++20** (`g++ 14.2` trong `C:\msys64\ucrt64\bin`).

```powershell
# 1. Tạo môi trường ảo và cài thư viện Python
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-cbctt.txt

# 2. Biên dịch 3 bộ giải C++20 (-O3)
New-Item -ItemType Directory -Force cpp\bin | Out-Null
C:\msys64\ucrt64\bin\g++.exe -O3 -std=c++20 -march=native -DNDEBUG -static-libgcc -static-libstdc++ -Icpp/include cpp/src/csp_solver.cpp -o cpp/bin/csp_solver.exe
C:\msys64\ucrt64\bin\g++.exe -O3 -std=c++20 -march=native -DNDEBUG -static-libgcc -static-libstdc++ -Icpp/include cpp/src/tabu_solver.cpp -o cpp/bin/tabu_solver.exe
C:\msys64\ucrt64\bin\g++.exe -O3 -std=c++20 -march=native -DNDEBUG -static-libgcc -static-libstdc++ -Icpp/include cpp/src/lns_solver.cpp -o cpp/bin/lns_solver.exe

# 3. Tải bộ dữ liệu chuẩn CB-CTT (19 comp từ iolab-uniud/cb-ctt + comp11, comp15, toy, validator.cc) & tiền xử lý
.\.venv\Scripts\python.exe benchmarks/download_dataset.py
.\.venv\Scripts\python.exe -m cb_ctt.preprocess
C:\msys64\ucrt64\bin\g++.exe -O3 -std=c++17 -static-libgcc -static-libstdc++ data/cb_ctt/validator/validator.cc -o data/cb_ctt/validator/validator.exe
```

---

## Chạy Demo, Kiểm thử & Tái lập Benchmark

```powershell
# Demo 2 phút: chạy so sánh trực tiếp trên comp01 và xuất thời khóa biểu HTML tương tác
.\.venv\Scripts\python.exe benchmarks/demo_timetable.py --instance comp01 --time-limit 4.0 --out docs/demo_comp01.html

# Kiểm thử tự động toàn hệ thống (Gate 1 + Gate 2 + hồi quy timetable_ai)
.\cpp\bin\tabu_solver.exe --selftest data/cb_ctt/processed/comp01.in
.\.venv\Scripts\python.exe -m pytest tests/test_phase1.py tests/test_cb_ctt.py -v
.\.venv\Scripts\python.exe -m timetable_ai --data data --no-optimize

# Chạy lại bộ benchmark và sinh báo cáo
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tight --out results/tight --workers 10
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tier1 --out results/tier1 --workers 10 --resume
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tier2 --out results/tier2 --workers 10 --resume
.\.venv\Scripts\python.exe benchmarks/analyze_results.py --tier1 results/tier1 --tier2 results/tier2 --tight results/tight --out results/final_report
```

---

## Tóm tắt kết quả thực nghiệm (Tier 1 — 21 `comp` × 60s)

| Thuật toán | Khả thi (%) | Tối ưu (%) | Mean Best Cost | Avg Rank |
| :--- | :---: | :---: | ---: | :---: |
| **LNS (ALNS C++20)** | **100.0%** | 0.0% | **81.57** | **1.64** |
| **Tabu Search (C++20)** | **100.0%** | 0.0% | 89.57 | 2.02 |
| **CP-SAT (8 workers)** | **100.0%** | **33.3% (7/21)** | 116.90 | 2.33 |
| **`dom/wdeg` (C++20)** | **100.0%** | 0.0% | 402.71 | 4.14 |
| `CSP MRV+Degree` (C++20) | 95.2% | 0.0% | 789.50 | 5.43 |
| CP-SAT (1 worker) | 100.0% | 0.0% | 4290.19 | 6.14 |
| **MILP (SCIP, 1 worker)** | 38.1% | 0.0% | 2127.12 | 7.05 |
| `Existing (as-is, Python)` | 81.0% | 0.0% | 5772.65 | 7.24 |
