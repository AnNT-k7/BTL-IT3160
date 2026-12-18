# So sánh 27 cấu hình thuật toán bằng Python trên CB-CTT/UD2

Thư mục này là bản Python của [`../cpp-comparison`](../cpp-comparison). Bộ đo, dữ liệu và quy trình giữ nguyên; chỉ khác là **cả 27 cấu hình đều chạy bằng Python**.

## Mã nguồn của từng cấu hình

| Cấu hình | Nguồn | Vị trí |
|---|---|---|
| 19 cấu hình của nhóm | Mã Python gốc, sao chép từ `BTL-IT3160/algorithm-comparison` (`common/`, `algorithms/`, `adapters/`) và `BTL-IT3160/du_an_xep_thoi_khoa_bieu/timetable_ai/` | `ours/` |
| `csp_period_mrv`, `dom_wdeg` | Viết lại bằng Python từ `cpp/src/csp_solver.cpp` của Trung Anh | `ta_py/csp_solver.py` |
| `tabu` | Viết lại bằng Python từ `cpp/src/tabu_solver.cpp` | `ta_py/tabu_solver.py` |
| `alns` | Viết lại bằng Python từ `cpp/src/lns_solver.cpp`. Tệp C++ tên là `lns` nhưng thuật toán thật là ALNS (LNS thích nghi) | `ta_py/alns_solver.py` |
| `lns` | LNS cổ điển, viết mới bằng Python (không có trong bản C++) | `ta_py/lns_solver.py` |
| Phần lõi chung của các bộ giải trong `ta_py/` | Viết lại bằng Python từ `cpp/include/ud2_core.hpp` | `ta_py/ud2_core.py` |
| `csp_direct_ls`, `cpsat_1t`, `cpsat_8t`, `milp` | Mã Python gốc của Trung Anh (nhánh `feat/cb-ctt-benchmarks`) | `cb_ctt/solvers/` |

`ours/ours_cli.py` chỉ là lớp nối: đọc tệp `.ectt` cùng tên với `--input` bằng bộ đọc của nhóm, gọi `common.api.solve` như `experiments/worker.py` gốc, rồi ghi `.sol` và tệp meta JSON theo định dạng `run_suite.py` cần.

So với mã gốc của nhóm, chỉ có 4 chỗ sửa, đều đánh dấu `python-comparison`:
- `ours/common/paths.py` trỏ đường dẫn import vào thư mục `ours/`.
- 3 chỗ thêm tùy chọn dừng ở lịch hợp lệ đầu tiên, dùng cho đợt `tight` (giống `--stop-first` của Trung Anh), ở `algorithms/extended.py`, `adapters/current_method.py` và `timetable_ai/repair.py`.

Khi không bật tùy chọn này, mã chạy y hệt bản gốc.

## ALNS và LNS

Cấu hình trước đây tên `lns` thực chất là **ALNS** nên đã đổi tên thành `alns`. Đặc điểm của ALNS:
- 4 toán tử phá (phạt cao nhất, khối chương trình học, khối ngày, ngẫu nhiên) và 3 toán tử sửa (tham lam, regret-2, đẩy Kempe);
- chọn toán tử theo trọng số, cập nhật trọng số sau mỗi 50 vòng;
- tỉ lệ phá ngẫu nhiên 10–28%, chấp nhận lời giải kém hơn theo kiểu luyện kim.

`lns` bây giờ là **LNS cổ điển** (Shaw 1998; Pisinger & Ropke 2010, thuật toán 1):
- một toán tử phá cố định: gỡ ngẫu nhiên 15% số buổi học;
- một toán tử sửa cố định: tham lam, xếp buổi khó nhất trước, chọn vị trí làm điểm phạt tăng ít nhất, rồi xếp lại phòng bằng Hungarian;
- chỉ nhận lời giải mới khi nó không tệ hơn lời giải hiện tại;
- không có trọng số thích nghi, không có luyện kim.

Hai cấu hình dùng chung bộ khởi tạo, cách sinh số ngẫu nhiên và định dạng đầu ra, nên khác biệt kết quả đến từ phần tìm kiếm.

## Mức độ trung thành của bản Python cho 4 bộ giải C++

Bản Python giữ nguyên thuật toán, tham số và thứ tự xét như bản C++:
- miền giá trị dạng bitmask (dùng số nguyên Python);
- trọng số dom/wdeg và chuỗi khởi động lại Luby;
- danh sách tabu, thời gian cấm, ngưỡng đứng yên;
- các toán tử phá và sửa của ALNS, cách cập nhật trọng số;
- thuật toán Hungarian xếp phòng;
- bộ khởi tạo MRV + FC.

Hai điểm khác không tránh được:
- **Bộ sinh số ngẫu nhiên.** Python dùng `random.Random`, C++ dùng `std::mt19937_64`, nên cùng seed vẫn đi đường khác.
- **Thứ tự các phần tử bằng nhau khi sắp xếp.** `std::sort` của C++ không giữ thứ tự ban đầu, còn `sorted` của Python thì giữ. Ví dụ, csp_period_mrv trên comp01 ra 340 ở bản Python, 342 ở bản C++.

Kiểm tra đúng đắn:
- Bài kiểm thử `test_ta_py_incremental_cost_selftest` là bản Python của `tabu_solver.exe --selftest`. Nó áp dụng 3.000 bước di chuyển ngẫu nhiên và so điểm phạt tính dần với điểm tính lại từ đầu.
- Trong mọi lượt chạy, lịch được chấm lại bằng `cb_ctt/evaluator.py`.

## Dữ liệu

Giống `../cpp-comparison`. Thêm vào `data/cb_ctt/tight/`: 8 tệp `.ectt` lấy từ `data-collected/09-cbctt-ta-protocol/tight/`, vì mã của nhóm đọc định dạng `.ectt`.

## Chạy lại

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-cbctt.txt
.\.venv\Scripts\python.exe -m cb_ctt.preprocess        # chỉ cần khi sinh lại data/cb_ctt/processed
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe benchmarks/run_all.py --out results --workers 10
```

Số lượt, số seed và thời gian giống hệt `../cpp-comparison`:

| Đợt | Bài | Thời gian mỗi lượt | Số lượt |
|---|---|---:|---:|
| `tight` | 8 biến thể, dừng ở lịch hợp lệ đầu tiên | 30 s | 264 |
| `tier1` | 21 bài comp | 60 s | 903 + 63 lượt `lns` = 966 |
| `tier2` | comp01, 02, 04, 05, 07, 11 | 180 s | 252 + 18 lượt `lns` = 270 |

Quy tắc seed:
- Thuật toán tất định chạy seed 0.
- Thuật toán ngẫu nhiên chạy seed 0, 1, 2: dom_wdeg, Tabu, ALNS, LNS, leo đồi, Simulated Annealing, Local Beam, di truyền, Min-conflicts.

Kết quả nằm trong `results/` (`tight/`, `tier1/`, `tier2/`, `final_report/`, `run.log`).

## Thuật toán cũ của ứng dụng vs lõi LNS (`benchmarks/lns_vs_old.py`)

So pipeline xếp lịch cũ của web (quay lui MRV + degree + forward checking rồi tìm kiếm cục bộ move/swap, lấy từ commit `80c8981` của `BTL-IT3160` bằng `git archive`) với lõi mới `timetable_ai.lns` trên 6 bộ mẫu của ứng dụng và 45 bộ `suite-v1` (họ room/time/linked/boundary/unsat_cut). Mỗi lượt chạy trong tiến trình riêng, 5 s; LNS 3 seed. Mọi lịch được kiểm tra lại và chấm bằng `core.validate_schedule`/`core.score` hiện tại.

```powershell
..\du_an_xep_thoi_khoa_bieu\.venv\Scripts\python.exe benchmarks/lns_vs_old.py --out results/lns_vs_old --time 5 --seeds 3 --workers 4
```

Kết quả (`results/lns_vs_old/summary.md`, `runs.csv`): có lịch cũ 33/51, LNS 41/51; chứng minh vô nghiệm cũ 7, LNS 10 (3 bộ `unsat_cut_L3` cũ hết giờ); chi phí trung vị LNS tốt hơn 37 bộ, bằng 4, kém 0; LNS trả 10 lịch khác nhau mỗi lượt (cũ 1); 0 lịch vi phạm ràng buộc cứng. Thời gian tới lịch đầu tiên: cũ nhanh hơn khi nó tìm được (trung vị 0,01 s so với 0,10 s), nhưng hết giờ ở 11 bộ.
