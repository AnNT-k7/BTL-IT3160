# Dữ liệu đầu vào IT3160

CSV dùng dấu phẩy, dòng đầu là tên cột, mã là chuỗi không rỗng. Chấp nhận UTF-8 và BOM ở file nạp từ thư mục; khuyến nghị UTF-8. Các mã phân biệt hoa/thường. Không ghi thông tin cá nhân thật vào bộ mô phỏng.

## Bộ dữ liệu bắt buộc

| Tệp | Trường | Ý nghĩa/giới hạn |
|---|---|---|
| sessions.csv | session_id | Mã buổi duy nhất |
| | course_id | Mã môn không rỗng |
| | teacher_id | Mã giảng viên không rỗng, có khai báo giờ rảnh |
| | group_id | Mã nhóm không rỗng, một nhóm cho mỗi buổi |
| | size | Số nguyên không âm; cần ít nhất một phòng đủ chỗ |
| | duration | Số nguyên 1 hoặc 2, chiếm liên tiếp trong cùng ngày |
| | room_type | Loại phòng cần; để trống cho phép mọi loại |
| rooms.csv | room_id | Mã phòng duy nhất, không rỗng |
| | capacity | Số nguyên không âm |
| | room_type | Loại phòng không rỗng |
| availability.csv | teacher_id,day,period | Mã giảng viên hiện có, ngày trong config, tiết 1..periods_per_day; bộ khóa không trùng |
| | available | true/false hoặc 1/0; chữ true/false không phân biệt hoa/thường |
| config.json | days | Danh sách ngày khác nhau, không rỗng |
| | periods_per_day | Số nguyên 1..24 |

Một tiết không khai báo trong availability là **không rảnh**, không được suy ra là được phép dạy. Một giảng viên phải có ít nhất một dòng khai báo. Buổi hai tiết cần cả hai tiết đều rảnh. Thiếu phòng đủ loại/sức chứa bị báo lỗi dữ liệu lúc nạp; hết miền do giờ rảnh/khóa/phòng bận là vấn đề khả thi khi giải.

## Tệp và cấu hình tùy chọn

- preferences.csv: `teacher_id,day,period,preference`. Mã/ngày/tiết hợp lệ, khóa không trùng, preference nguyên 0..1.000.000. Không khai báo coi phạt 0; cộng phạt từng tiết.
- config weights: `late_periods`, `student_gaps`, `preference_penalty`; mỗi giá trị hữu hạn không âm, mặc định 1.
- config time_limit_seconds: hữu hạn không âm, mặc định 10. CLI `--time-limit` có thể ghi đè. Giá trị 0 không cho phép suy ra vô nghiệm.
- config late_periods: danh sách tiết khác nhau trong ngày; mặc định hai tiết cuối. `[]` nghĩa là không phạt tiết muộn.
- room_unavailability.csv: `room_id,day,period`, một ô bị chặn mỗi dòng. Phòng/ngày/tiết phải tồn tại; không dòng trùng. Buổi dài hai tiết không được giao bất kỳ ô chặn nào.
- locked_sessions.csv: `session_id,day,start_period,room_id`. Mã buổi và vị trí phải tham chiếu đúng; khóa giữ cả ngày/tiết/phòng. Khóa ở vị trí không khả thi sau sự cố có thể làm UNSAT, không được tự gỡ.
- previous.csv hoặc file truyền qua `--previous`: cùng bốn cột như lịch xuất. Mã buổi không trùng, ngày/phòng là chuỗi không rỗng, tiết bắt đầu nguyên dương. Buổi đã xóa và buổi mới được báo riêng. Lịch cũ không bắt buộc hợp lệ theo dữ liệu mới.

## Ví dụ tối thiểu

```csv
session_id,course_id,teacher_id,group_id,size,duration,room_type
A,AI,TA,G,10,1,normal
```

```json
{"days":["T2"],"periods_per_day":3,"late_periods":[3],"time_limit_seconds":2}
```

Bộ hoàn chỉnh có sẵn tại `../data-collected/03-application-data/repair_demo/`; previous.csv chứa A tiết 1, B tiết 2; phòng R bị chặn tiết 1 và B bị khóa. Sửa hợp lệ chuyển A sang tiết 3.

## Ví dụ lỗi và cách xử lý

- `rooms.csv` thiếu capacity: thêm cột theo đúng mẫu, không thay tên tùy ý.
- Hai dòng cùng session_id: sửa mã buổi, không tự xóa một dòng khi chưa rõ ý nghĩa.
- `available=yes`: đổi thành true/false hoặc 1/0.
- `duration=3`: ngoài phạm vi 1–2 tiết của dự án.
- `period=0` hoặc ngày không có trong config: sửa tham chiếu, không ép sang khung gần nhất.
- Lịch cũ chứa hai dòng A: từ chối nhập, không chọn ngầm một vị trí.
- Buổi khóa ở phòng hỏng: có thể UNSAT; người dùng cần chọn gỡ khóa/mở phòng nếu được phép.

CLI trả mã 2 cho lỗi đọc/dữ liệu, 3 cho UNSAT đã chứng minh, 4 cho TIMEOUT chưa có nghiệm và 0 khi có lịch hợp lệ. Một lịch sửa có thể trả 0 nhưng optimal=False nếu đã có nghiệm khi hết giờ. Chỉ xuất/chấm điểm lịch đã qua bộ kiểm tra độc lập.
