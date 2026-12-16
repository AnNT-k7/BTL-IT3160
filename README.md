# BTL IT3160 (HUST): Ứng dụng Trí tuệ Nhân tạo cho Bài toán Xếp Thời khóa biểu & Đánh giá Lựa chọn Thuật toán

Hệ thống **ứng dụng Trí tuệ Nhân tạo (AI) và Tối ưu Tổ hợp** để giải bài toán xếp thời khóa biểu học phần đại học, triển khai và đánh giá có hệ thống **6 hướng tiếp cận thuật toán** (**LNS/ALNS**, **Tabu Search**, **CP-SAT**, **`dom/wdeg`**, **MILP**, và **CSP Backtracking cổ điển**) trên bộ dữ liệu chuẩn quốc tế **Curriculum-Based Course Timetabling (ITC-2007 Track 3 / UD2)** từ nghiên cứu *Ceschia et al. (2026)* (`iolab-uniud/cb-ctt`), nhằm xác định thuật toán phù hợp nhất cho từng nhu cầu thực tế của người sử dụng.

---

## Tài liệu & Kết quả chính

- **Báo cáo kỹ thuật đầy đủ (kèm ma trận khuyến nghị theo nhu cầu người dùng)**: [docs/Bao_cao_ky_thuat_IT3160.md](file:///d:/BTL-IT3160/docs/Bao_cao_ky_thuat_IT3160.md)
- **Bảng tổng hợp số liệu & Kiểm định Wilcoxon**: [docs/results/report.md](file:///d:/BTL-IT3160/docs/results/report.md)
- **Demo TKB trực quan (HTML tương tác trên `comp01`)**: [docs/demo_comp01.html](file:///d:/BTL-IT3160/docs/demo_comp01.html)

---

## Kiến trúc dự án

```text
.
├── timetable_ai/               # Bộ giải CSP gọn nhẹ bằng Python thuần cho dữ liệu tuần học nhỏ (data/)
├── data/                       # Dữ liệu tuần học mẫu + metadata CB-CTT & bộ biến thể tight_csp
│   └── cb_ctt/
│       ├── instances_summary.csv
│       ├── bks_reference.json
│       ├── manifest.json
│       └── tight/              # 8 biến thể ràng buộc siết chặt (đã xác nhận FEASIBLE/UNSAT bằng CP-SAT)
├── cb_ctt/                     # Gói Python: parser .ectt, evaluator UD2 độc lập, model_spec, CP-SAT, MILP, CSP cổ điển
├── cpp/
│   ├── include/ud2_core.hpp    # Lõi C++20: loader .in, Hungarian O(R^3), UD2DeltaState
│   └── src/                    # csp_solver.cpp (mrv_degree / dom_wdeg), tabu_solver.cpp, lns_solver.cpp
├── benchmarks/                 # Tải dữ liệu, tạo tight_csp, chạy thực nghiệm song song, phân tích & demo HTML
├── tests/                      # Bộ kiểm thử tự động Gate 1 & Gate 2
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

## Chạy Demo, Kiểm thử & Tái lập Thực nghiệm

```powershell
# Demo 2 phút: chạy so sánh các thuật toán trên comp01 và xuất thời khóa biểu HTML tương tác
.\.venv\Scripts\python.exe benchmarks/demo_timetable.py --instance comp01 --time-limit 4.0 --out docs/demo_comp01.html

# Kiểm thử tự động toàn hệ thống (Gate 1 + Gate 2 + kiểm thử timetable_ai)
.\cpp\bin\tabu_solver.exe --selftest data/cb_ctt/processed/comp01.in
.\.venv\Scripts\python.exe -m pytest tests/test_phase1.py tests/test_cb_ctt.py -v
.\.venv\Scripts\python.exe -m timetable_ai --data data --no-optimize

# Chạy lại toàn bộ thực nghiệm và sinh bảng + biểu đồ phân tích
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tight --out results/tight --workers 10
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tier1 --out results/tier1 --workers 10 --resume
.\.venv\Scripts\python.exe benchmarks/run_suite.py --profile tier2 --out results/tier2 --workers 10 --resume
.\.venv\Scripts\python.exe benchmarks/analyze_results.py --tier1 results/tier1 --tier2 results/tier2 --tight results/tight --out results/final_report
```

---

## Khuyến nghị nhanh chọn thuật toán theo nhu cầu (Tier 1 — 21 `comp` × 60s)

| Thuật toán | Khả thi (%) | Tối ưu (%) | Mean Best | Avg Rank | Phù hợp nhất cho nhu cầu |
| :--- | :---: | :---: | ---: | :---: | :--- |
| **LNS (ALNS C++20)** | **100.0%** | 0.0% | **81.57** | **1.64** | Lịch toàn trường chất lượng cao nhất trên 1 CPU |
| **Tabu Search (C++20)** | **100.0%** | 0.0% | 89.57 | 2.02 | Hội tụ cực nhanh (15–60s) và ổn định trên bài lớn |
| **CP-SAT (8 workers)** | **100.0%** | **33.3% (7/21)** | 116.90 | 2.33 | Quy mô nhỏ–vừa có máy đa nhân, cần chứng minh `OPTIMAL` |
| **`dom/wdeg` (C++20)** | **100.0%** | 0.0% | 402.71 | 4.14 | Kiểm tra khả thi / sửa lịch khẩn cấp khi thiếu phòng |
| `CSP MRV+Degree` (C++20) | 95.2% | 0.0% | 789.50 | 5.43 | Đối chứng tác động của phân rã Period–Room |
| CP-SAT (1 worker) | 100.0% | 0.0% | 4290.19 | 6.14 | Đối chứng công bằng 1 CPU cho CP-SAT |
| **MILP (SCIP, 1 worker)** | 38.1% | 0.0% | 2127.12 | 7.05 | Tìm cận dưới toán học (Dual Bound) & bài toán nhỏ |
| `CSP (p,r) + LS` (Python) | 81.0% | 0.0% | 5772.65 | 7.24 | Mô hình trực tiếp trên Python cho dữ liệu nhỏ |
