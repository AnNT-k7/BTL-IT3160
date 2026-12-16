# Benchmark CB-CTT (ITC-2007 Track 3): CP-SAT, LNS, Tabu Search, dom/wdeg, MILP

Module này so sánh 5 thuật toán trên bộ dữ liệu chuẩn Curriculum-Based Course Timetabling (comp01–comp21). Các thuật toán dùng chung **một hàm đánh giá** và **một giới hạn thời gian**. Bài toán ở đây khác mô hình CSV của `du_an_xep_thoi_khoa_bieu`: mỗi môn có nhiều tiết, xung đột được xác định theo curriculum và giảng viên, ràng buộc mềm theo công thức UD2. Vì vậy module có parser, hàm đánh giá và mô hình riêng, không dùng `timetable_ai`.

Kết quả và nhận xét: [BENCHMARK_REPORT.md](../../BENCHMARK_REPORT.md).

## Cấu trúc

| Tệp | Nội dung |
|---|---|
| `instance.py` | Đọc định dạng `.ctt`, tính sẵn quan hệ xung đột và lịch rảnh của từng môn |
| `evaluator.py` | **Hàm đánh giá chung**, viết lại từ validator chính thức ITC-2007: 4 ràng buộc cứng, 4 ràng buộc mềm (×1, ×5, ×2, ×1). Đọc/ghi lời giải theo định dạng ITC |
| `model.py` | Mô hình 0-1 tuyến tính chính xác (biến `x[c,p,r]`), dùng chung cho CP-SAT, MILP và LNS |
| `state.py` | Trạng thái tăng dần và hàm khởi tạo tham lam (dùng chung cho Tabu và LNS) |
| `solvers/cpsat.py` | OR-Tools CP-SAT trên toàn mô hình |
| `solvers/milp.py` | HiGHS branch-and-cut trên cùng mô hình |
| `solvers/lns.py` | Phá–sửa: lân cận theo curriculum, theo ngày, hoặc ngẫu nhiên; bước sửa là CP-SAT trên các biến được giải phóng |
| `solvers/tabu.py` | Tabu Search với lân cận Move/Swap/RoomMove có lấy mẫu, tabu trên (môn, tiết), aspiration, kick khi trì trệ |
| `solvers/domwdeg.py` | Quay lui với forward checking, chọn biến theo dom/wdeg, có restart, và nhánh cận sau khi có lời giải đầu tiên |
| `worker.py` | Chạy một cặp (instance, thuật toán) trong tiến trình riêng và ghi JSON |
| `run_benchmark.py` | Chạy toàn bộ, chạy tiếp được khi bị ngắt, gom kết quả vào `benchmark_results/results.csv` |
| `make_report.py` | Sinh `BENCHMARK_REPORT.md` từ CSV và `report_notes.md` |
| `tests/` | Kiểm thử hàm đánh giá (giá trị tính tay) và solver |

Dữ liệu: `data-collected/05-cbctt-itc2007/instances/*.ctt`. Nguồn và mã SHA-256 nằm trong `provenance.json`. Các bộ mở rộng cùng định dạng `.ctt` (DDS, Udine, EA, Erlangen, …) chạy được bằng `--instances-dir`.

## Cài đặt và chạy

Từ thư mục gốc repo:

```bash
python -m pip install -r algorithm-comparison/cbctt/requirements.txt
cd algorithm-comparison
python -m unittest discover -s cbctt/tests -t . -v
python -m cbctt.run_benchmark --time-limit 120 --jobs 3      # 105 lượt, khoảng 75 phút trên 4 nhân
python -m cbctt.make_report
```

Chạy thử nhanh: `python -m cbctt.run_benchmark --instances comp01 comp05 --time-limit 10 --out /tmp/cbctt-smoke`.

Các tùy chọn thường dùng:
- `--seeds 0 1 2`: chạy nhiều seed.
- `--threads N`: số luồng cho CP-SAT, LNS và MILP. Mặc định là 1 để công bằng với Tabu và dom/wdeg, vốn chạy đơn luồng.
- `--instances-dir`: thư mục chứa bộ `.ctt` khác.
- `--force`: chạy lại các lượt đã có kết quả.

Một lời giải có thể chấm lại độc lập bằng `evaluator.read_solution` + `evaluate`. Tệp `benchmark_results/solutions/*.sol` theo định dạng ITC (`môn phòng ngày tiết`) và cũng dùng được với validator C++ chính thức.

## Quy tắc công bằng

1. Mọi thuật toán chỉ trả về danh sách `(môn, phòng, tiết)`. Số liệu báo cáo do `evaluator.evaluate` tính, không lấy từ mục tiêu nội bộ của solver.
2. Đồng hồ bắt đầu sau khi đọc instance; thời gian dựng mô hình được tính vào ngân sách.
3. Mỗi lượt có 1 luồng và chạy trong tiến trình riêng. Lượt vượt giới hạn + 60 giây bị kill và ghi `KILLED`.
4. So sánh theo thứ tự từ điển: (vi phạm cứng, phạt mềm).
