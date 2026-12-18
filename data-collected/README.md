# Kho dữ liệu IT3160

Dự án dùng dữ liệu từ nguồn của bài báo *Revisiting local search for Curriculum-Based Course Timetabling*
(Computers & Operations Research, 2026, https://www.sciencedirect.com/science/article/pii/S030505482600239X),
cùng một bộ chuyển đổi từ thời khóa biểu dự kiến kỳ 20262.

| Thư mục | Nội dung |
|---|---|
| `08-cbctt-2026/instances/` | 76 bộ `.ectt` từ repo tác giả https://github.com/iolab-uniud/cb-ctt (CC-BY-4.0); nguồn, commit và SHA-256 ở `08-cbctt-2026/source.json`, giấy phép ở `LICENSE.txt`. Năm bộ là nút mẫu trên web. |
| `09-cbctt-ta-protocol/` | `comp21/`: bản chép các bộ comp của bài báo; `tight/`: 8 biến thể comp do nhóm thu hẹp (bớt phòng/tiết), trạng thái khả thi đã kiểm chứng ghi ở `source.json`. |
| `10-tkb-20262-chuyen-doi/` | Ba bộ CSV (TCNTT K71, TCNTT, đầy đủ) chuyển đổi từ thời khóa biểu dự kiến kỳ 20262, giữ mã/tên học phần gốc; script chuyển đổi và cách sinh lại ở `README.md` của thư mục. Bộ K71 là nút mẫu trên web. |
| `05-results/` | Kết quả chạy trên dữ liệu của bài báo: `cbctt-2026/` (bộ giải của tác giả) và `cbctt-comparison/` (ud2-comp-v1, ud2-all-10s-v1). |

Kết quả so sánh thuật toán chính (27 cấu hình, gồm LNS) nằm ở `../python-comparison/results/` và
`../cpp-comparison/results/`.

Test của ứng dụng cho định dạng CSV dựng dữ liệu trong bộ nhớ (`du_an_xep_thoi_khoa_bieu/tests/support.py`),
không ghi tệp vào đây. Đọc [classify-explain.md](classify-explain.md) để biết cách dùng từng loại.
