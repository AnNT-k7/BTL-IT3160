# BTL IT3160: Xếp thời khóa biểu bằng tìm kiếm lân cận lớn (LNS)

Bài tập lớn môn Nhập môn trí tuệ nhân tạo. Ứng dụng nhận danh sách buổi học, phòng và giờ rảnh giảng viên, rồi trả về
**nhiều thời khóa biểu khả thi khác nhau**. Mọi lịch đều thỏa ràng buộc cứng. Người dùng bật ràng buộc tùy chọn
(nghỉ buổi, giới hạn tiết/ngày, số ngày học, …) và so sánh các phương án trên lưới tuần.

- **Thuật toán lõi:** LNS ([Method-explain.md](Method-explain.md)): khởi tạo bằng quay lui MRV + min-conflicts,
  sau đó lặp gỡ ngẫu nhiên một phần lịch, chèn lại tham lam và chỉ nhận lịch không tệ hơn. Kết quả so sánh với các thuật toán cũ ở
  [docs/BENCHMARK-LNS.md](docs/BENCHMARK-LNS.md).
- **Phạm vi bài toán:** phía nhà trường, tức gán thứ, tiết, phòng cho từng buổi học. Người dùng chọn/loại học phần,
  nhóm-lớp, giảng viên, ghim buổi, ưu tiên phòng/tòa.
- **Chế độ chọn lớp (tùy chọn):** nếu `sessions.csv` có cột `section` và một học phần của một nhóm mở từ hai lớp trở lên,
  bộ giải chọn **đúng một lớp** cho mỗi (học phần, nhóm) và xếp mọi buổi của lớp đó.
- **Kiến trúc:** Encoder → Solver → Decoder (`pipeline.solve`). Catalog ánh xạ mã gốc ↔ ID số nguyên; kết quả xuất
  CSV, PDF, PNG dùng đúng mã/tên đầu vào ([docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)).
- **Website:** luồng **Dữ liệu → Ràng buộc → Kết quả** ([flow-explain.md](flow-explain.md)), chạy trên máy cục bộ.

## Cấu trúc thư mục

| Thư mục | Nội dung |
| --- | --- |
| `du_an_xep_thoi_khoa_bieu/` | Ứng dụng: lõi `timetable_ai` (LNS), backend FastAPI, frontend React, test |
| `data-collected/` | Dữ liệu và kết quả đo ([phân loại](data-collected/classify-explain.md)) |
| `python-comparison/` | Thực nghiệm so sánh 27 cấu hình thuật toán bằng Python trên CB-CTT/UD2, kèm kết quả trong `results/` |
| `cpp-comparison/` | Cùng thực nghiệm, cài đặt bằng C++ |
| `research/cbctt-2026/` | Script chạy lại bộ giải của tác giả bài báo CB-CTT 2026 và kiểm chứng lời giải UD2 |
| `docs/` | Kiến trúc và benchmark |

**Dữ liệu:** các bộ CB-CTT của bài *Revisiting local search for Curriculum-Based Course Timetabling* (Computers &
Operations Research, 2026; [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S030505482600239X)), lấy từ
[repo tác giả](https://github.com/iolab-uniud/cb-ctt) (CC-BY-4.0), ở `data-collected/08-cbctt-2026`; các biến thể thu hẹp
`tight` của nhóm ở `data-collected/09-cbctt-ta-protocol`; và bộ chuyển đổi từ thời khóa biểu dự kiến kỳ 20262 ở
`data-collected/10-tkb-20262-chuyen-doi` (giữ mã/tên học phần gốc). Nút mẫu trên web gồm năm tệp `.ectt`, một biến thể
`tight` vô nghiệm và mẫu CSV *TKB 20262 – TCNTT K71*.

## Chạy ứng dụng

Cần Python ≥ 3.11 (đã kiểm tra trên 3.14) và Node.js/npm để dựng giao diện. Từ thư mục `du_an_xep_thoi_khoa_bieu`:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.\.venv\Scripts\python.exe run_app.py          # http://127.0.0.1:8000
```

Thử nhanh: chọn mẫu *comp01 (ITC-2007)* (hoặc tải lên tệp Excel/CSV/.ectt) → *Tiếp tục* → chọn học phần cần xếp → tick
*Nghỉ sáng* một ngày và *Ít ngày đến trường* → *Xếp lịch*. Trang kết quả hiện danh sách lịch, lưới tuần và các nút xuất
CSV/PNG/PDF/In/sao chép. Hướng dẫn chi tiết, CLI và giới hạn có trong
[du_an_xep_thoi_khoa_bieu/README.md](du_an_xep_thoi_khoa_bieu/README.md); định dạng dữ liệu (CSV, Excel, CB-CTT) có trong
[DATA_FORMAT.md](du_an_xep_thoi_khoa_bieu/DATA_FORMAT.md).

## Kiểm thử

```powershell
cd du_an_xep_thoi_khoa_bieu
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend/tests
npm test --prefix frontend; npm run typecheck --prefix frontend
```

## Tài liệu

[Phương pháp LNS](Method-explain.md) · [Luồng website](flow-explain.md) · [Kiến trúc](docs/ARCHITECTURE.md) ·
[Benchmark](docs/BENCHMARK-LNS.md) · [Proposal](Proposal_bao_cao_thay_23-10-2026.md)
