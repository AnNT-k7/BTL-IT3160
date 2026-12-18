# So sánh 27 cấu hình thuật toán bằng C++ trên CB-CTT/UD2

Thư mục này gom vào một chỗ:

- **19 cấu hình của nhóm** (module `algorithm-comparison`, vốn viết bằng Python), nay viết lại bằng C++20 trong [`cpp/src/ours_solver.cpp`](cpp/src/ours_solver.cpp).
- **8 cấu hình của Trung Anh**, lấy nguyên từ nhánh `origin/feat/cb-ctt-benchmarks` (commit `64924a3`): `cpp/`, `cb_ctt/`, `benchmarks/`, `tests/`, `data/cb_ctt/`.

Quy trình đo giữ đúng như nhánh của Trung Anh: cùng 21 bài comp, cùng 8 biến thể ràng buộc chặt, cùng giới hạn thời gian (60 s, 180 s, 30 s), cùng quy tắc seed, cùng 10 lượt chạy song song và cùng bộ chấm độc lập `cb_ctt/evaluator.py`.

## Ngôn ngữ của từng cấu hình

| Cấu hình | Nguồn | Cài đặt |
|---|---|---|
| 19 cấu hình của nhóm | Viết lại từ Python | C++20, `cpp/src/ours_solver.cpp` |
| `csp_direct_ls` (Trung Anh) | Viết lại từ Python (`cb_ctt/solvers/csp_direct_ls.py`) | C++20, cùng tệp, `--algo csp_direct_ls` |
| `csp_period_mrv`, `dom_wdeg` | Của Trung Anh | C++20, `cpp/src/csp_solver.cpp` |
| `tabu`, `lns` | Của Trung Anh | C++20, `cpp/src/tabu_solver.cpp`, `lns_solver.cpp` |
| `cpsat_1t`, `cpsat_8t`, `milp` | Của Trung Anh | Lõi giải là OR-Tools (C++), được gọi qua API Python |

CP-SAT và MILP chưa được viết lại bằng C++. Bản OR-Tools C++ cho Windows chỉ dựng sẵn cho MSVC, còn máy này chỉ có MinGW g++ 15.2. Lõi giải của hai cấu hình này vốn đã là C++, phần Python chỉ dựng mô hình.

## Mức độ trung thành khi viết lại

Mỗi thuật toán giữ đúng logic của bản Python:

- thứ tự biến và thứ tự giá trị;
- cách phá hòa;
- các tham số mặc định: `max_steps = 10000`, `restarts = 10`, `beam_width = 10`, `population_size = 30`, `mutation_rate = 0.1`, `T0 = 1`, `cooling = 0.995`;
- cách cải thiện cục bộ: tối đa 10 lượt, mỗi lượt một bước;
- giới hạn bộ nhớ mềm 512 MiB.

Chỉ cấu trúc dữ liệu khác: dùng bitset và bộ đếm thay cho danh sách, và AC-3 kiểm tra hỗ trợ trong O(1). Hai điểm khác không tránh được:

- **Bộ sinh số ngẫu nhiên.** Bản C++ dùng `std::mt19937_64`, nên với cùng seed, các thuật toán ngẫu nhiên không đi đúng đường như bản Python.
- **Bộ nhớ.** Giới hạn 512 MiB đo theo bộ nhớ riêng của tiến trình (`PrivateUsage`), không phải RSS.

Đối chiếu với kết quả Python (cùng bài, cùng thuật toán tất định):

| Bài | Cấu hình | Python | C++ |
|---|---|---:|---:|
| comp04 | `current_feasibility`, `csp_mrv_fc` | 5423 | 5423 |
| comp04 | `csp_direct_ls` (Trung Anh, 60 s) | 5403 | 5403 |
| comp11 | `csp_direct_ls` (Trung Anh, 60 s) | 1468 | 1468 |

## Dữ liệu

- `data/cb_ctt/raw/`: 21 tệp `.ectt` lấy từ `data-collected/09-cbctt-ta-protocol/comp21/`.
  - 19 bài là bản sao từ `08-cbctt-2026`.
  - comp11 và comp15 được chuyển từ `.ctt` trên nhánh của Minh.
- `data/cb_ctt/processed/`: sinh bằng `python -m cb_ctt.preprocess`. Bảng thống kê khớp với Trung Anh, trừ cột `room_constraints` của comp11 và comp15, cột mà UD2 không dùng.
- `data/cb_ctt/tight/`: 8 biến thể ràng buộc chặt, lấy nguyên tệp `.in`/`.json` của Trung Anh.

## Chạy lại

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-cbctt.txt
New-Item -ItemType Directory -Force cpp\bin | Out-Null
g++ -O3 -std=c++20 -march=native -DNDEBUG -static -Icpp/include cpp/src/ours_solver.cpp -o cpp/bin/ours_solver.exe -lpsapi "-Wl,--stack,268435456"
foreach ($f in 'csp_solver','tabu_solver','lns_solver') { g++ -O3 -std=c++20 -march=native -DNDEBUG -static -Icpp/include cpp/src/$f.cpp -o cpp/bin/$f.exe }
.\.venv\Scripts\python.exe -m cb_ctt.preprocess
.\.venv\Scripts\python.exe benchmarks/run_all.py --out ../data-collected/05-results/cpp-comparison --workers 10
```

`run_all.py` chạy lần lượt `tight`, `tier1`, `tier2` bằng `run_suite.py`, có thể chạy tiếp nếu bị dừng giữa chừng, rồi sinh báo cáo vào `final_report/`.

Số lượt mỗi đợt:

| Đợt | Bài | Thời gian | Lượt của Trung Anh | Lượt của nhóm | Tổng |
|---|---|---:|---:|---:|---:|
| `tight` | 8 biến thể, dừng ở lịch hợp lệ đầu tiên | 30 s | 32 | 232 | 264 |
| `tier1` | 21 bài comp | 60 s | 294 | 609 | 903 |
| `tier2` | comp01, 02, 04, 05, 07, 11 | 180 s | 78 | 174 | 252 |

Quy tắc seed (giống Trung Anh):
- Thuật toán tất định chạy 1 seed (seed 0).
- Thuật toán ngẫu nhiên chạy 3 seed (0, 1, 2), gồm `dom_wdeg`, `tabu`, `lns`, leo đồi, Simulated Annealing, Local Beam, di truyền và Min-conflicts.
