# Dữ liệu đầu vào IT3160

## Chế độ CB-CTT / UD2

CLI nhận trực tiếp file `.ectt` hoặc `.ctt` ở `--data`. Trên web, tải lên **một** file benchmark thay cho bộ CSV/JSON; không trộn hai định dạng trong cùng lượt tải. Các mục CSV bên dưới dùng mô hình riêng của dự án.

- Mỗi lecture là một buổi một tiết nội bộ; mã buổi là `course_id#lecture_index`. Không nhân bản lecture theo curriculum.
- Môn–curriculum là quan hệ nhiều–nhiều; thời điểm cấm được lưu theo môn, kể cả khi các môn cùng giảng viên.
- Ngày/tiết đầu vào bắt đầu từ 0. Loader đặt tên ngày `Ngày 1`, `Ngày 2`, … và tiết bắt đầu từ 1;
  Catalog chuyển định danh thành số nguyên cho solver. Xuất `.sol` trả về đúng chỉ số 0-based.
- Cứng: đủ lecture, không trùng phòng/giảng viên/curriculum, tôn trọng các thời điểm cấm.
- Mềm: thiếu chỗ + thêm phòng + 5 × thiếu ngày học + 2 × buổi cô lập. Trọng số UD2 cố định; không áp dụng ba trọng số CSV cho benchmark.
- Phòng, curricula và availability giữ đúng dữ liệu gốc. `ROOM_CONSTRAINTS`, daily bounds và double lectures của định dạng mở rộng không thuộc mô hình UD2.
- Nhãn curriculum trùng được cấp định danh nội bộ riêng, giữ **cả hai bản ghi**; không ghi đè một nhóm bằng nhóm khác. Ban lặp có nghĩa Boolean như một ban. Môn có 0 lecture không sinh biến; minimum working days lớn hơn số lecture được chặn theo cùng quy tắc của parser tác giả. Mọi chuẩn hóa được ghi ở `Problem.metadata['normalizations']`, manifest và raw result, không sửa file gốc.
- Web xếp lịch bằng LNS với cùng các ràng buộc tùy chọn; ba trọng số CSV không áp dụng (UD2 dùng trọng số cố định). Web giữ các giới hạn 500 lecture/500 môn, 100 phòng, 14 ngày, 24 tiết/ngày và domain product 1.000.000; bộ lớn dùng CLI/runner ngoại tuyến.
- CSV xuất vẫn có `session_id,day,start_period,room_id`. Với CLI, đặt `--output …/schedule.sol` để xuất chuẩn `course room day period`; worker so sánh tự lưu cả CSV và `.sol`. Lịch có nghiệm được kiểm tra độc lập và tính lại đủ bốn penalty trước khi xuất.

Kho benchmark: `data-collected/08-cbctt-2026/instances/` ở gốc workspace. Quy trình so sánh từng bước: [compar_algor.md, mục 4](../../compar_algor.md).

CSV dùng dấu phẩy, dòng đầu là tên cột, mã là chuỗi không rỗng. Chấp nhận UTF-8 và BOM ở file nạp từ thư mục; khuyến nghị UTF-8. Các mã phân biệt hoa/thường. Không ghi thông tin cá nhân thật vào bộ mô phỏng.

## Bộ dữ liệu bắt buộc

| Tệp | Trường | Ý nghĩa/giới hạn |
|---|---|---|
| sessions.csv | session_id | Mã buổi duy nhất |
| | course_id | Mã môn không rỗng |
| | course_name (tùy chọn) | Tên học phần, tối đa 200 ký tự; các tên không rỗng của cùng mã học phần phải giống nhau |
| | class_code (tùy chọn) | Mã lớp để hiển thị, tối đa 200 ký tự; nếu trống thì dùng `section` khi trình bày; không tự bật chọn lớp |
| | class_type (tùy chọn) | Loại lớp như LT, BT, LT+BT, tối đa 200 ký tự; chỉ phục vụ hiển thị |
| | teacher_id | Mã giảng viên không rỗng, có khai báo giờ rảnh |
| | group_id | Mã nhóm không rỗng, một nhóm cho mỗi buổi |
| | size | Số nguyên không âm; cần ít nhất một phòng đủ chỗ |
| | duration | Số nguyên 1 hoặc 2, chiếm liên tiếp trong cùng ngày |
| | room_type | Loại phòng cần; để trống cho phép mọi loại |
| | weeks (tùy chọn) | Danh sách tuần học, ví dụ `1-8,10,12-15` (tuần 1-60). Để trống hoặc không có cột = học mọi tuần. Hai buổi có danh sách tuần **rời nhau** được dùng cùng phòng/giảng viên/nhóm ở cùng thứ-tiết |
| | section (tùy chọn) | Mã lớp, tối đa 64 ký tự. Trong một (học phần, nhóm), hoặc mọi buổi đều có `section`, hoặc không buổi nào có. Nếu có từ hai mã lớp, bộ giải chọn **đúng một** lớp và xếp mọi buổi của lớp đó (lớp phụ dùng chung mã lớp); buổi của lớp không được chọn không xuất hiện trong lịch. Một mã lớp duy nhất = bắt buộc học |
| rooms.csv | room_id | Mã phòng duy nhất, không rỗng |
| | capacity | Số nguyên không âm |
| | room_type | Loại phòng không rỗng |
| availability.csv | teacher_id,day,period | Mã giảng viên hiện có, ngày trong config, tiết 1..periods_per_day; bộ khóa không trùng |
| | available | true/false hoặc 1/0; chữ true/false không phân biệt hoa/thường |
| config.json | days | Danh sách ngày khác nhau, không rỗng |
| | periods_per_day | Số nguyên 1..24 |

Một tiết không khai báo trong availability là **không rảnh**, không được suy ra là được phép dạy. Một giảng viên phải có ít nhất một dòng khai báo. Buổi hai tiết cần cả hai tiết đều rảnh. Thiếu phòng đủ loại/sức chứa bị báo lỗi dữ liệu lúc nạp; hết miền do giờ rảnh/khóa/phòng bận là vấn đề khả thi khi giải.

Giá trị văn bản được trim và chuẩn hóa Unicode NFC trước khi nạp. Trong cùng loại thực thể, hai mã chỉ khác chữ
hoa/thường (ví dụ `P1` và `p1`) bị Catalog từ chối; mã buổi/phòng và mã lấy từ buổi học có số dòng nguồn khi có thể.
Tham chiếu trong tệp phải dùng đúng mã sau chuẩn hóa; không tự sửa mã tham chiếu sai. Tên nhập cho ràng buộc được
tra theo NFC, trim và không phân biệt hoa/thường; tên không tồn tại được trích nguyên văn trong thông báo lỗi.
Thiếu ba cột hiển thị tùy chọn vẫn hợp lệ; giá trị thiếu hiển thị rỗng, không được suy đoán tên.

## Tệp và cấu hình tùy chọn

- preferences.csv: `teacher_id,day,period,preference`. Mã/ngày/tiết hợp lệ, khóa không trùng, preference nguyên 0..1.000.000. Không khai báo coi phạt 0; cộng phạt từng tiết.
- config weights: `late_periods`, `student_gaps`, `preference_penalty`; mỗi giá trị hữu hạn không âm, mặc định 1.
- config time_limit_seconds: hữu hạn không âm, mặc định 10. CLI `--time-limit` có thể ghi đè. Giá trị 0 không cho phép suy ra vô nghiệm.
- config late_periods: danh sách tiết khác nhau trong ngày; mặc định hai tiết cuối. `[]` nghĩa là không phạt tiết muộn.
- room_unavailability.csv: `room_id,day,period`, một ô bị chặn mỗi dòng. Phòng/ngày/tiết phải tồn tại; không dòng trùng. Buổi dài hai tiết không được giao bất kỳ ô chặn nào.
- locked_sessions.csv: `session_id,day,start_period,room_id`. Mã buổi và vị trí phải tham chiếu đúng; khóa giữ cả ngày/tiết/phòng. Khóa ở vị trí không khả thi sau sự cố có thể làm UNSAT, không được tự gỡ.

## Tệp Excel (.xlsx)

Một workbook, mỗi sheet mang **tên tệp không có đuôi** (`sessions`, `rooms`, `availability`, tùy chọn `preferences`, `room_unavailability`, `locked_sessions`) và cùng các cột như CSV ở dòng 1. Sheet `config` gồm hai cột `key,value`:

| key | value |
|---|---|
| days | `T2,T3,T4,T5,T6` |
| periods_per_day | `6` |
| late_periods | `5,6` (tùy chọn) |
| time_limit_seconds | `10` (tùy chọn) |
| weight.late_periods / weight.student_gaps / weight.preference_penalty | số (tùy chọn) |

Lỗi được báo theo tên sheet (dưới dạng `<sheet>.csv`) và **số dòng của sheet** (tiêu đề là dòng 1). Mẫu `mau_du_lieu.xlsx` nằm trong tệp zip tải từ trang Dữ liệu. Tệp phải là `.xlsx` (không hỗ trợ `.xls` cũ); ô công thức được đọc theo giá trị đã lưu.

## Kiểm tra khi tải lên web

Web kiểm tra từng dòng và báo **mọi** lỗi tìm được (tối đa 60), mỗi lỗi kèm tệp, dòng, cột: thiếu cột, số không hợp lệ, `duration` ngoài 1-2, mã trùng, ngày không có trong config, tiết ngoài khoảng, giảng viên không có dòng giờ rảnh, buổi không có phòng đủ sức chứa/đúng loại, tham chiếu phòng/buổi không tồn tại, `weeks` sai cú pháp. Sau đó bộ nạp của lõi kiểm tra lần cuối.

## Ví dụ tối thiểu

```csv
session_id,course_id,teacher_id,group_id,size,duration,room_type
A,AI,TA,G,10,1,normal
```

```json
{"days":["T2"],"periods_per_day":3,"late_periods":[3],"time_limit_seconds":2}
```

Mẫu tích hợp gồm các tệp `.ectt` của bài báo CB-CTT 2026 ở `../data-collected/08-cbctt-2026/instances/` và mẫu CSV
*TKB 20262 – TCNTT K71* (`../data-collected/10-tkb-20262-chuyen-doi/tkb-20262-tcntt-k71`). Tệp mẫu CSV/Excel
tải từ web chỉ có tiêu đề cột. Hai bộ chuyển đổi lớn hơn của TKB kỳ 20262 chỉ dùng qua CLI; xem README của bộ 10 về
quy tắc chuyển đổi và kết quả kiểm chứng.

## Ví dụ lỗi và cách xử lý

- `rooms.csv` thiếu capacity: thêm cột theo đúng mẫu, không thay tên tùy ý.
- Hai dòng cùng session_id: sửa mã buổi, không tự xóa một dòng khi chưa rõ ý nghĩa.
- `available=yes`: đổi thành true/false hoặc 1/0.
- `duration=3`: ngoài phạm vi 1–2 tiết của dự án.
- `period=0` hoặc ngày không có trong config: sửa tham chiếu, không ép sang khung gần nhất.
- Buổi khóa ở phòng bận: UNSAT; trang kết quả nêu chứng minh, người dùng tự gỡ khóa hoặc mở phòng.

CLI trả mã 2 cho lỗi đọc/dữ liệu, 3 cho UNSAT đã chứng minh, 4 cho TIMEOUT chưa có nghiệm và 0 khi có lịch hợp lệ (không khẳng định tối ưu). Chỉ xuất/chấm điểm lịch đã qua bộ kiểm tra độc lập.

## Lịch xuất

- CSV nạp lại được: `session_id,day,start_period,room_id` (đọc bằng `core.import_csv`, kiểm tra bằng `validate_schedule`). Với dữ liệu chọn lớp, tệp chỉ chứa buổi của các lớp được chọn; `validate_schedule` kiểm tra mỗi (học phần, nhóm) có đúng một lớp đầy đủ.
- CSV cho Excel (`sheet-<k>.csv`, `all.csv`): `Lịch,Thứ,Tiết bắt đầu,Tiết kết thúc,Mã học phần,Tên học phần,Mã lớp,Loại lớp,Mã buổi,Nhóm,Phòng,Giảng viên,Tuần học`, có BOM UTF-8; ô bắt đầu bằng `= + - @` được thêm `'` để không thành công thức. Với `.ectt`, cột Mã buổi hiển thị `buổi i`, không phải `course#i`.
- `solve --table bang.csv` ghi bảng từ cùng `ScheduleView`; `.sol` và CSV nạp lại được giữ nguyên định dạng.
