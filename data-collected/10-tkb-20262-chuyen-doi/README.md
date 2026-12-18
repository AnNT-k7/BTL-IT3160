# Dữ liệu chuyển đổi từ TKB dự kiến kỳ 20262

Nguồn: `TKB_ky_20262-du_kien_cap_nhat_ngay_04122026.xlsx` (cập nhật 04/12/2026, 4.617 dòng, 1.384 học phần, 4.313 lớp; tệp gốc không chép vào thư mục này).
Mỗi bộ dưới đây đúng định dạng đầu vào của dự án ([DATA_FORMAT.md](../../du_an_xep_thoi_khoa_bieu/DATA_FORMAT.md)) và kèm một lịch dự kiến mới không vi phạm ràng buộc cứng.
Script chuyển đổi giữ mã/tên học phần, mã/loại lớp,
phòng và nhãn nhóm từ nguồn. Chỉ giảng viên `GV-xxxx`, hậu tố nhóm con và loại/sức chứa phòng được suy ra.

**Trạng thái 18/12/2026:** cả ba bộ đã được **sinh lại** bằng script mới từ tệp gốc. `sessions.csv` và sheet
`sessions` của `du_lieu.xlsx` có thêm `course_name`, `class_code`, `class_type`. Mã học phần, mã lớp, phòng và nhãn
nhóm là giá trị thật. Cả ba bộ đều nạp được bằng `load_directory` và dựng `build_catalog` không lỗi. Lịch
`lich_du_kien_moi.csv` của mỗi bộ đạt `after repair failed 0` và `violations 0`. Ở bộ đầy đủ, bước gán tham lam
còn 2 buổi chưa có phòng, bước sửa sau đó xếp được hết.

| Bộ | Dòng gốc | Buổi | Nhóm | Giảng viên | Phòng (lab) | Dùng cho |
|---|---:|---:|---:|---:|---:|---|
| `tkb-20262-tcntt-k71/` | 106 | 179 | 76 | 17 | 28 (14) | **Web** (có `du_lieu.xlsx`) và CLI |
| `tkb-20262-tcntt/` | 351 | 569 | 187 | 57 | 61 (23) | CLI (vượt giới hạn 500 buổi của web) |
| `tkb-20262-day-du/` | 4.610 | 7.363 | 1.538 | 857 | 225 (160) | CLI/runner ngoại tuyến, toàn bộ file gốc |

Mỗi thư mục có `sessions.csv`, `rooms.csv`, `availability.csv`, `config.json` (12 tiết/ngày, T2-T7), `gio_goc.csv` (thứ/tiết của bản dự kiến, đã bỏ phòng) và `lich_du_kien_moi.csv`.

## Lịch dự kiến mới

`lich_du_kien_moi.csv` (định dạng xuất của dự án, nạp lại bằng `core.import_csv`) **giữ nguyên thứ và tiết của bản dự kiến, chỉ gán lại phòng**.
Bản dự kiến gốc có 583 cặp buổi trùng phòng cùng tuần và 106 dòng ghi phòng `x`; lịch mới hết trùng, mọi buổi đều có phòng đủ chỗ, đúng loại.
`validate_schedule` của dự án trả 0 vi phạm cho cả ba bộ.

## Kiểm chứng bằng chính mã của dự án

- `tcntt-k71` (bản sinh lại): tải `du_lieu.xlsx` lên server mới được nhận (201). Bảng dữ liệu và danh sách học phần
  hiện tên học phần. LNS 30 giây, seed 1, cho 3 lịch FEASIBLE; lịch đầu tiên có sau 13 giây. Dòng kết quả, `all.csv`,
  `sheet-1.csv`, `schedule-1.csv` và PDF chứa mã/tên gốc (ví dụ `JP1120, Tiếng Nhật 2, 176607, BT`), không có token
  nội bộ.
- `tcntt`: web từ chối vì quá 500 buổi. Với bước khởi tạo cũ, CLI chạy 180 giây (seed 1) cho TIMEOUT: 0 lịch.
  Profiling cho thấy nguyên nhân là MRV chấm toàn bộ buổi chưa xếp ở mỗi bước, và khi hết giờ thì vứt phần đã xếp;
  dữ liệu thì lỏng (phòng dùng khoảng 24%). Sau khi sửa bước khởi tạo (18/12/2026), cùng lệnh cho **FEASIBLE**: 5 lịch,
  chi phí tốt nhất 0, lịch đầu tiên sau 24–36 giây. Lượt chạy tự dừng ở giây 125 vì cả 5 lịch đã đạt chi phí 0.
- `day-du`: chỉ kiểm tra nạp, Catalog và lịch tham chiếu (0 vi phạm). Chưa chạy LNS vì 7.363 buổi × 225 phòng quá lớn
  cho một lượt giải thông thường.

```powershell
cd du_an_xep_thoi_khoa_bieu
.\.venv\Scripts\python.exe -m timetable_ai solve --data ..\data-collected\10-tkb-20262-chuyen-doi\tkb-20262-tcntt-k71 --time-limit 60 --output lich_lns.csv
```

Web: trang Dữ liệu, tải lên `tkb-20262-tcntt-k71/du_lieu.xlsx`.

## Quy tắc quy đổi

- **Tiết**: sáng 1-6 giữ nguyên, chiều 1-6 thành 7-12; `Thứ` 2-7 thành T2-T7. 7 dòng học tối (18:00, 17:45) bị loại vì ngoài khung 12 tiết.
- **Buổi dài**: dự án chỉ nhận `duration` 1 hoặc 2, nên buổi 3 tiết tách thành 2+1, buổi 4 tiết thành 2+2 (`...-B1a`, `...-B1b`). Tổng số tiết giữ nguyên.
- **Tuần**: giữ cột `Tuần` làm `weeks`. Một dòng gốc ghi `39-30`, được sửa thành `29-30` theo quy luật các đoạn kế bên. Cột `Tuần QS` của K71 đã được bản gốc tránh sẵn (không dòng nào trùng).
- **Sĩ số**: `size` = `SL_Max`. Buổi `Cần_TN` có `room_type` = `lab`, các buổi khác để trống (nhận mọi loại phòng).
- **Phòng**: lấy các phòng có trong bản dự kiến. Sức chứa là bậc thang nhỏ nhất (30, 40, ... 400) đủ cho lớp lớn nhất từng xếp ở đó. Phòng là `lab` nếu từng có buổi TN xếp vào, nên 160/225 phòng mang loại này.
- **Nhóm**: giữ nhãn `Ghi_chú` (chương trình-khóa-kíp). Các lớp cùng nhãn mà trùng giờ trong bản gốc được tách nhóm con (nhãn gốc thêm `-2`, `-3`, …), vì đó là các lớp song song cho tập sinh viên khác nhau.
- **Mã/tên gốc trong lần sinh lại**: `course_id` = `Mã_HP`, `course_name` = `Tên_HP`, `class_code` = `Mã_lớp`,
  `class_type` = `Loại_lớp`, `session_id` = `<Mã_lớp>-B<n>[a|b|c]`, `room_id` = `Phòng` thật (bỏ phòng `x`).
  Tên/mã được NFC và trim, không đổi hoa/thường. `class_code` chỉ hiển thị; không tự điền `section` vì đây là bài
  toán xếp mọi lớp phía nhà trường. CSV và sheet `sessions` của Excel đều chứa ba cột mới.
- **Giảng viên**: bản gốc không có, nên được gán theo lớp: mỗi khoa một nhóm giảng viên, không trùng giờ theo bản gốc, ưu tiên người đã dạy cùng học phần, tối đa 6 lớp và 3 học phần. Giờ rảnh là tất cả tiết T2-T6; T7 chỉ với giảng viên có lớp thứ 7.

## Hạn chế cần biết

- Giảng viên, giờ rảnh, nhóm con và loại/sức chứa phòng là suy ra; nhãn nhóm gốc không chứng minh được danh sách sinh viên. Không dùng để kết luận về lịch vận hành.
- Vì mỗi lớp gần như một nhóm riêng, điểm phạt tiết muộn và tiết trống của LNS đều bằng 0 trong các lần chạy ở trên.
- LNS không ép các mảnh của một buổi dài nằm liền nhau. Ở K71, chỉ 9/73 buổi bị tách còn cùng ngày trong lịch LNS; `lich_du_kien_moi.csv` thì giữ nguyên liền nhau vì dùng giờ gốc.

Tạo lại: `python chuyen_doi_tkb.py <tệp.xlsx> <thư_mục_ra> [--khoa TCNTT] [--khoa-hoc K71]` (cần pandas, openpyxl), rồi `python gan_phong.py <thư_mục_bộ> <lich_ra.csv>`.

Script gọi `load_text` + `build_catalog` trước khi ghi đầu ra: nếu mã gốc chỉ khác hoa/thường hoặc cùng học phần có
tên mâu thuẫn thì dừng để sửa/đối chiếu nguồn, không tự gộp mã. Các lệnh đã dùng để sinh lại (chạy từ thư mục này):

```powershell
$nguon = 'C:\Users\anngu\Downloads\TKB ky 20262-du kien cap nhat ngay 04122026.xlsx'
python chuyen_doi_tkb.py $nguon tkb-20262-tcntt-k71 --khoa TCNTT --khoa-hoc K71
python gan_phong.py tkb-20262-tcntt-k71 tkb-20262-tcntt-k71/lich_du_kien_moi.csv
python chuyen_doi_tkb.py $nguon tkb-20262-tcntt --khoa TCNTT
python gan_phong.py tkb-20262-tcntt tkb-20262-tcntt/lich_du_kien_moi.csv
python chuyen_doi_tkb.py $nguon tkb-20262-day-du
python gan_phong.py tkb-20262-day-du tkb-20262-day-du/lich_du_kien_moi.csv
```

Sau mỗi lần gán phòng phải có `after repair failed 0` và `violations 0`; chỉ dùng lịch mới khi cả hai điều kiện đạt.
Cuối cùng tải `tkb-20262-tcntt-k71/du_lieu.xlsx` lên web và kiểm tra ba cột hiển thị. Hai bộ lớn dùng CLI do giới hạn web.
