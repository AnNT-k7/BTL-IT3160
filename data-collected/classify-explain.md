# Phân loại dữ liệu của Project IT3160

Cập nhật: 18/12/2026. Gốc dữ liệu duy nhất trong workspace là **`data-collected/`**. Dự án chỉ giữ dữ liệu từ nguồn của
bài *Revisiting local search for Curriculum-Based Course Timetabling* (Computers & Operations Research, 2026).

| Thư mục | Phân loại và cách sử dụng |
|---|---|
| `08-cbctt-2026/instances/` | **Dữ liệu gốc của bài báo**: 76 tệp `.ectt` (comp, DDS, EasyAcademy, Erlangen, Prishtina, test, Udine) đúng bản của tác giả, có mã băm ở `source.json`. Ứng dụng đọc trực tiếp (web: các bộ trong giới hạn 500 buổi/100 phòng; CLI: mọi bộ). |
| `09-cbctt-ta-protocol/comp21/` | Bản chép các bộ comp của bài báo dùng cho protocol so sánh. |
| `09-cbctt-ta-protocol/tight/` | **Dẫn xuất** từ comp của bài báo: nhóm bớt phòng hoặc tiết để tạo bộ chặt/vô nghiệm. Không phải dữ liệu gốc của tác giả; dùng làm bộ khó và mẫu vô nghiệm. |
| `05-results/cbctt-2026/`, `05-results/cbctt-comparison/` | Kết quả chạy trên các bộ trên. Giữ từng đợt đo riêng, không ghi đè. |

## Đọc đúng dữ liệu

- `.ectt` là mô hình CB-CTT/UD2: mỗi lecture là một buổi một tiết; học phần thuộc nhiều curriculum; mục tiêu gồm thiếu
  chỗ, thêm phòng, thiếu ngày học, buổi cô lập. Các cột riêng của định dạng CSV dự án (`weeks`, `section`, giờ rảnh giảng
  viên theo tiết, buổi hai tiết) không có trong dữ liệu này.
- Không còn bộ CSV/Excel nào được lưu. Muốn dùng định dạng CSV thì tải tệp mẫu (chỉ có tiêu đề cột) từ trang web rồi
  điền dữ liệu của mình.
- Biến thể `tight` không được trình bày là dữ liệu của tác giả.

## Chạy từ thư mục ứng dụng

```powershell
.\.venv\Scripts\python.exe run_app.py
.\.venv\Scripts\python.exe -m timetable_ai solve --data ..\data-collected\08-cbctt-2026\instances\comp\comp01.ectt --time-limit 20 --output lich.csv
```
