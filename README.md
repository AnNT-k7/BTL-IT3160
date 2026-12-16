# BTL IT3160: Thuật toán lõi xếp thời khóa biểu bằng CSP

Hệ thống xếp thời khóa biểu tuần học bằng bài toán thỏa mãn ràng buộc (**CSP**) kết hợp tìm kiếm cục bộ (**Local Search**), viết hoàn toàn bằng thư viện chuẩn Python (Python 3.10+, không phụ thuộc thư viện ngoài).

## Cấu trúc dự án

```text
.
├── data/
│   ├── availability.csv   # Giờ rảnh của giảng viên
│   ├── config.json        # Ngày học, số tiết/ngày, trọng số phạt, giới hạn thời gian
│   ├── preferences.csv    # Mức phạt ưu tiên giờ dạy (tùy chọn)
│   ├── rooms.csv          # Danh sách phòng học, sức chứa và loại phòng
│   └── sessions.csv       # Danh sách buổi học cần xếp
└── timetable_ai/
    ├── __init__.py        # Public API của package
    ├── __main__.py        # Giao diện dòng lệnh (CLI)
    ├── constraints.py     # Miền giá trị, ràng buộc cứng, kiểm tra hợp lệ và tính điểm phạt
    ├── io.py              # Đọc/kiểm tra dữ liệu đầu vào và xuất lịch CSV
    ├── models.py          # Định nghĩa Session, Room, Slot, Problem, InputError
    └── solver.py          # Bộ giải CSP (baseline, enhanced) và tối ưu cục bộ
```

## Thuật toán lõi

1. **Mô hình hóa CSP (`constraints.py`, `models.py`)**:
   - Biến là từng buổi học (`Session`); giá trị là bộ ba `(day, period, room_id)` (`Slot`).
   - Ràng buộc một ngôi (`domain`): phòng đủ sức chứa, đúng loại phòng (nếu yêu cầu), và giảng viên rảnh trong toàn bộ thời lượng buổi học (`duration` 1 hoặc 2 tiết).
   - Ràng buộc hai ngôi (`conflict`): hai buổi trùng thời gian không được dùng chung phòng, chung giảng viên hoặc chung nhóm sinh viên.
2. **Giải CSP (`solve` trong `solver.py`)**:
   - `baseline`: quay lui (backtracking) theo thứ tự buổi mặc định.
   - `enhanced` (mặc định): chọn biến theo **MRV** (Minimum Remaining Values), phá vỡ hòa bằng **Degree Heuristic** trên đồ thị ràng buộc và cắt tỉa miền bằng **Forward Checking**.
3. **Tối ưu điểm phạt (`improve_schedule` trong `solver.py`)**:
   - Tìm kiếm cục bộ deterministic theo chiến lược *first-improvement*: thử chuyển từng buổi sang khung giờ hợp lệ khác, nếu không cải thiện thì thử hoán đổi cặp buổi để giảm tổng điểm phạt có trọng số của tiết muộn, tiết trống của nhóm và giờ không ưa thích.

## Cách chạy

Từ thư mục gốc của project:

```bash
# Chạy mặc định (enhanced + tối ưu cục bộ trên data/)
python -m timetable_ai

# Xuất kết quả ra tệp CSV
python -m timetable_ai --data data --solver enhanced --output schedule.csv

# Chạy bộ giải baseline và tắt bước tối ưu cục bộ
python -m timetable_ai --solver baseline --no-optimize
```

Mã thoát CLI:
- `0`: Tìm được lịch hợp lệ (`FEASIBLE`)
- `2`: Dữ liệu hoặc tham số không hợp lệ
- `3`: Đã chứng minh vô nghiệm (`UNSAT`)
- `4`: Hết thời gian tìm kiếm (`TIMEOUT`)
