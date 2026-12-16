# So sánh thuật toán tìm kiếm cho bài toán thời khóa biểu

Module sử dụng mô hình dữ liệu và bộ kiểm tra của `../du_an_xep_thoi_khoa_bieu/timetable_ai`, so sánh BFS, DFS, UCS, A* và Greedy với bộ giải hiện tại. Các thuật toán cùng dùng không gian trạng thái gán vị trí cho từng buổi học.

- `common/`: trạng thái, chi phí, heuristic, ngân sách và schema kết quả.
- `algorithms/`: cài đặt từng thuật toán.
- `adapters/`: kết nối bộ giải CSP và sửa lịch của ứng dụng.
- `experiments/`: tạo manifest, chạy benchmark trong tiến trình riêng và tổng hợp.
- `tests/`: kiểm thử thuật toán.
- `verification/`, `diagnostics/`: mã kiểm tra và phân tích; các script kiểm toán lịch sử cần kết quả đo tương ứng, không đi kèm repo.
- `cbctt/`: benchmark riêng trên bộ chuẩn ITC-2007 CB-CTT (comp01–comp21) với CP-SAT, LNS, Tabu Search, dom/wdeg và MILP; cần thêm OR-Tools và HiGHS. Xem [cbctt/README.md](cbctt/README.md) và [BENCHMARK_REPORT.md](../BENCHMARK_REPORT.md).

Module dùng thư viện chuẩn Python. Từ thư mục `algorithm-comparison`:

```bash
python -m unittest discover -s tests -v
python experiments/prepare_manifest.py --output results/demo-manifest.json --tier tiny --task-type fresh --configs bfs dfs ucs astar_zero astar_informed greedy_informed current_feasibility --time-limit 0.5 --memory-limit-mb 128 --repeats 1
python experiments/run_benchmarks.py --manifest results/demo-manifest.json --output results/demo-run
```

Dữ liệu mô phỏng và catalog được cung cấp trong `../data-collected/04-algorithm-comparison`. Nếu tạo manifest lần nữa, chọn đường dẫn mới vì script không ghi đè tệp cũ. Kết quả sinh trong `results/` được Git bỏ qua. Dùng `--help` trên từng script để xem tùy chọn.

BFS/DFS/Greedy trả về nghiệm khả thi khi tìm được; UCS/A* có thể chứng minh tối ưu khi hoàn thành tìm kiếm và thỏa điều kiện số học của bộ giải. Phải xem trạng thái hết giờ, giới hạn bộ nhớ và tỷ lệ giải được khi so sánh thời gian.
