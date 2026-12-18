# Xếp thời khóa biểu bằng tìm kiếm lân cận lớn (LNS)

Ứng dụng của môn **Nhập môn trí tuệ nhân tạo (IT3160)**. Từ danh sách buổi học, phòng và giờ rảnh giảng viên, hệ thống
tìm **nhiều thời khóa biểu khả thi khác nhau**. Mọi lịch đều thỏa ràng buộc cứng; người dùng bật thêm ràng buộc tùy chọn
(nghỉ buổi, giới hạn tiết/ngày, số ngày học, …) rồi so sánh các phương án trên lưới tuần.
Bài toán được giải ở phía nhà trường: mỗi buổi được gán (ngày, tiết bắt đầu, phòng). Luồng thao tác tham khảo
tkb-hust (nhập dữ liệu → chọn ràng buộc → trang nhiều lịch), nhưng tkb-hust giải bài toán chọn lớp của sinh viên.
Khi `sessions.csv` có cột `section`, ứng dụng có thêm chế độ chọn lớp: mỗi (học phần, nhóm) được chọn đúng một lớp và mọi
buổi của lớp đó (kể cả lớp phụ cùng mã) được xếp cùng (tải lên bộ CSV/Excel có cột `section`).

Các mẫu tích hợp là các bộ CB-CTT (`.ectt`) của bài *Revisiting local search for Curriculum-Based Course Timetabling* (Computers & Operations Research, 2026; [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S030505482600239X)), ở
[`../data-collected/08-cbctt-2026/`](../data-collected/08-cbctt-2026/), cùng biến thể thu hẹp `tight` ở
`../data-collected/09-cbctt-ta-protocol/tight`. Mẫu CSV *TKB 20262 – TCNTT K71* lấy từ bộ chuyển đổi TKB kỳ 20262 trong
[`../data-collected/10-tkb-20262-chuyen-doi/`](../data-collected/10-tkb-20262-chuyen-doi/). Mẫu này có mã/tên
học phần thật, còn giảng viên là suy ra. Hai bộ lớn hơn chỉ chạy qua CLI. Xem README của bộ 10 về quy tắc chuyển đổi
và kết quả kiểm chứng. Gốc dữ liệu do `data_paths.py` xác định.

## Chạy nhanh (Windows PowerShell, từ thư mục này)

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
.\.venv\Scripts\python.exe run_app.py            # mở http://127.0.0.1:8000
```

Linux/WSL: thay `.\.venv\Scripts\python.exe` bằng `.venv/bin/python`. Chế độ phát triển: `run_app.py --dev` (Vite 5173 +
API 8000). Máy chủ chỉ nghe `127.0.0.1`; không có chế độ mở ra mạng ngoài.

### Chạy thử end-to-end

1. **Dữ liệu**: bấm một mẫu (*comp01*, *test1*, *DDS 2*, *EasyAcademy 5*, *Udine 1*: các bộ của bài báo). Cách khác là tải
   tệp Excel `.xlsx`, bộ CSV hoặc tệp CB-CTT `.ectt`. *Tải mẫu Excel (.xlsx)* / *Mẫu đầy đủ (.zip)* cho tệp chỉ có tiêu đề cột. Dữ liệu sai được báo theo **tệp, dòng, cột**.
2. **Ràng buộc**: chọn/loại **học phần, nhóm-lớp, giảng viên** cần xếp (tick hoặc gõ mã, ví dụ `HP01, HP03` → *Chỉ giữ các mã này*); tick *Nghỉ sáng T2*, *Tối đa 4 ngày học*, ưu tiên *Ít ngày đến trường*. Đặt số lịch và thời gian
   chạy, rồi bấm **Xếp lịch**.
3. **Kết quả**: bộ giải chạy trong tiến trình riêng và có nút **Hủy**. Danh sách lịch được phân trang, kèm chi phí, số ngày
   và số tiết trống. Lưới tuần (thứ × tiết) tô màu theo học phần và có thể xem theo nhóm, giảng viên, phòng hoặc tất cả.
   Có thể xuất CSV (nạp lại được hoặc mở bằng Excel), ảnh PNG, **PDF** (tệp A4 ngang do server vẽ bằng ReportLab), In, hoặc sao chép mã buổi/lịch; với dữ liệu chọn lớp có thêm *Lớp đã chọn* và *Sao chép mã lớp*. Khi vô nghiệm, màn hình
   nêu chứng minh hoặc ràng buộc gây mâu thuẫn. Thử bằng *comp18 thu hẹp (vô nghiệm)*: LNS báo hết giờ kèm gợi ý; hoặc tick nghỉ mọi buổi để thấy chứng minh vô nghiệm.

## Dòng lệnh

```powershell
.\.venv\Scripts\python.exe -m timetable_ai solve --data ..\..\data-collected\08-cbctt-2026\instances\comp\comp01.ectt --time-limit 20 --schedules 5 --seed 1 --output lich.csv --all-output cac_lich
.\.venv\Scripts\python.exe -m timetable_ai solve --data ..\..\data-collected\08-cbctt-2026\instances\test\test1.ectt --time-limit 30 --constraints "{\"w_days\": 2}"
.\.venv\Scripts\python.exe -m timetable_ai benchmark --data ..\..\data-collected\08-cbctt-2026\instances\comp\comp01.ectt --seeds 3 --iterations 200
python ..\..\python-comparison\benchmarks\lns_vs_old.py --time 10 --seeds 3   # thuật toán cũ vs LNS trên mọi bộ của bài báo
```

Mã thoát: `0` có lịch, `2` lỗi dữ liệu, `3` đã chứng minh vô nghiệm, `4` hết thời gian mà chưa có lịch.
`--iterations` giới hạn số vòng, nên cùng seed cho cùng kết quả trên mọi máy. Với `.ectt`, `--output x.sol` xuất định dạng
chuẩn CB-CTT.

`solve --table bang.csv` ghi bảng CSV tiếng Việt từ `ScheduleView` (mã/tên học phần, mã/loại lớp, buổi, nhóm, phòng, giảng viên).
CSV cho Excel `all.csv` và `sheet-<k>.csv` dùng tiêu đề tiếng Việt; `schedule-<k>.csv` giữ định dạng nạp lại
`session_id,day,start_period,room_id`. Xem [DATA_FORMAT.md](DATA_FORMAT.md).

## Kiến trúc 3 tầng (Encoder → Solver → Decoder)

`core.load_text` / `cbctt.load_cbctt` đọc dữ liệu, trim và chuẩn hóa Unicode NFC. `encoding.build_catalog` tạo
`Catalog` giữ bản ghi gốc và ánh xạ mã sang số nguyên theo thứ tự mã; ngày giữ thứ tự khai báo. Mã chỉ khác chữ
hoa/thường bị từ chối; tên nhập trong các ràng buộc được tra không phân biệt hoa/thường. Catalog được truyền
tường minh, các bảng ánh xạ bất biến, không dùng trạng thái toàn cục.

Catalog giữ `ProblemSnapshot` bất biến cho cả dữ liệu gốc và dữ liệu số của solver. Các danh sách được sao chép
thành tuple, tập hợp thành frozenset và mapping lồng nhau thành mapping chỉ đọc. Sửa dữ liệu nguồn sau khi dựng
Catalog không làm thay đổi lịch đã giải mã hoặc ánh xạ. Định dạng CSV, Excel và `.ectt` hiện có được giữ tương thích.

CLI và worker web gọi `pipeline.solve`: mã hóa ràng buộc → `lns.solve(catalog.encoded)` → giải mã bằng chính Catalog.
Solver không import Encoder/Presenter/Pipeline. Thông báo dùng token `refs` như `⟦r:0⟧`; `Catalog.render` thay chúng
bằng mã gốc trước khi gửi cho người dùng. `validate_schedule` / `violations` vẫn dùng mã lỗi kỹ thuật trong nội bộ;
API chỉ trả mã lỗi chung và mã tham chiếu khi có lỗi nội bộ.

`presenter.schedule_view` tạo `SessionView` và danh sách lớp đã chọn; API, bảng CSV, PDF, lưới web, PNG và sao chép
dùng các trường đã giải mã. `.ectt` hiển thị `Ngày 1..n`, mã học phần và `buổi i`; mã buổi tự sinh vẫn được giữ cho
CSV nạp lại. `view_dict` chỉ thêm `_debug_ids` khi người gọi chủ động truyền tham số debug.

### Thêm trường mới vào ScheduleView

1. Đọc cột tùy chọn trong loader và thêm trường hiển thị vào `Session`; giữ tương thích tệp cũ.
2. Thêm trường vào `SessionView` và điền từ bản ghi gốc trong `_session_view`.
3. Thêm cột vào `presenter.COLUMNS` nếu cần xuất bảng CSV; cập nhật PDF/PNG nếu cần hiển thị.
4. Cập nhật kiểu `Placement` trong `frontend/src/api.ts` và nơi hiển thị; thêm test round-trip/đầu ra tương ứng.

Không đưa trường hiển thị vào logic của solver. Nếu cần xuất hiện ở bước Dữ liệu/Ràng buộc, cập nhật thêm
`dataset_view`, bảng `sessions` và kiểu `SessionInfo`.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests          # lõi, LNS, oracle, CLI, đóng gói
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend/tests                 # API, upload, job, bảo mật
npm test --prefix frontend; npm run typecheck --prefix frontend
npm run build --prefix frontend
```

`tests/test_encoding.py` kiểm tra Catalog, round-trip, dữ liệu lỗi, ranh giới import và không rò ID;
`backend/tests/test_presentation.py` kiểm tra upload → job → JSON/CSV/PDF. Test chuyển đổi bộ 10
(`tests/test_conversion.py`) cần thêm `pandas`, `openpyxl`; nếu thiếu sẽ báo skip.

## Thuật toán lõi: `timetable_ai/lns/`

| Tệp | Nội dung |
|---|---|
| `constraints.py` | `Constraints`: ràng buộc tùy chọn (cứng và mềm có trọng số); `violations`/`evaluate` là bộ kiểm tra và chấm điểm tham chiếu, không dùng trạng thái tăng dần |
| `state.py` | `Instance` (miền đã lọc, tài nguyên, tuần học dạng bitmask) và `State` (chiếm dụng tăng dần, chi phí delta O(1) cho mỗi thao tác) |
| `search.py` | Khởi tạo MRV + quay lui ngắn, min-conflicts; LNS: gỡ ngẫu nhiên, chèn lại tham lam, nhận lịch không tệ hơn, restart; pool top-K đa dạng |
| `exact.py` | Nhánh-cận chính xác (MRV, forward check, cận dưới), dùng cho bộ nhỏ, chứng minh vô nghiệm và làm baseline trong test |
| `infeasible.py` | Chứng minh vô nghiệm (đếm tài nguyên, miền rỗng) và gợi ý ràng buộc mâu thuẫn |
| `__init__.py` | `solve(problem, constraints, SolveOptions)`. Lịch nào cũng được kiểm tra lại trước khi trả về |

Chi tiết và lý do lựa chọn: [`../Method-explain.md`](../Method-explain.md). Benchmark so với thuật toán cũ:
[`../docs/BENCHMARK-LNS.md`](../docs/BENCHMARK-LNS.md).

**Ràng buộc cứng luôn bật:** đủ mọi buổi; không trùng phòng, giảng viên hay nhóm (curriculum) trong cùng thứ/tiết, trừ khi
hai buổi có danh sách tuần rời nhau; đủ sức chứa và đúng loại phòng; giảng viên rảnh; tránh phòng bận; giữ buổi đã khóa.
**Ràng buộc cứng tùy chọn:** nghỉ sáng/chiều theo thứ, tối đa N tiết/ngày, tối đa số ngày học, không học trước tiết X hoặc
sau tiết Y, tối đa tiết trống/ngày, loại phòng, ngày nghỉ của giảng viên, ghim buổi.
**Mềm:** mục tiêu của bộ dữ liệu (tiết muộn, tiết trống, ưu tiên giảng viên, có trọng số chỉnh được), cộng với các mục
tùy chọn: ít ngày đến trường, ít đổi phòng, tránh tiết sớm, ít ngày dạy của giảng viên, ưu tiên phòng/tòa.

## Cấu trúc

- `timetable_ai/core.py`: đọc và kiểm tra dữ liệu (thêm cột `weeks` tùy chọn), miền giá trị, `validate_schedule` độc lập,
  `score`, `explain_slot`, xuất/nhập CSV. `cbctt.py` đọc CB-CTT/UD2. `diagnostics.py` chứng minh vô nghiệm và đề xuất nới lỏng.
- `backend/app/`: FastAPI. Gồm `api/routes.py`, `services/` (dataset: kiểm tra theo dòng; store: dữ liệu và job trong bộ
  nhớ; views: chiếu JSON và xuất CSV), `domain/` (upload, đọc/ghi `.xlsx` không cần thư viện ngoài) và `jobs/`
  (mỗi lượt giải chạy trong một tiến trình con; hủy thì tiến trình bị dừng).
- `frontend/src/`: React/TypeScript. `App` điều hướng bằng hash, gồm các bước `DataStep`, `ConstraintsStep`,
  `ResultsStep`, cùng `WeekGrid`, `logic.ts` (hàm thuần, có test) và `exportImage.ts` (vẽ canvas thành PNG).
- `tests/support.py` nạp bộ của bài báo và dựng dữ liệu CSV trong bộ nhớ cho test. `build_submission.py` đóng gói nộp bài.

## Định dạng dữ liệu

Xem [DATA_FORMAT.md](DATA_FORMAT.md): CSV, Excel, `.ectt`, cột `weeks` và lịch xuất.

## Giới hạn

- Dữ liệu là mô phỏng. LNS là heuristic: chi phí tốt nhất **không được chứng minh tối ưu**, trừ bộ rất nhỏ được giải chính
  xác (`stats.exact.complete`). `TIMEOUT` không có nghĩa là vô nghiệm.
- Tuần học dùng một mẫu tuần chung, và hai buổi có tuần rời nhau được phép cùng thứ/tiết. Các ràng buộc theo ngày (tối đa
  tiết/ngày, số ngày, tiết trống) tính trên lưới tuần, không tách theo từng tuần.
- *Hủy* dừng ngay lượt chạy và không giữ lịch đã tìm dở.
- Web chỉ chạy cục bộ, không có đăng nhập. Dữ liệu và kết quả giữ trong bộ nhớ 2 giờ và mất khi khởi động lại máy chủ.
- Bộ lớn vượt giới hạn web (tích buổi × ngày × tiết × phòng > 1.000.000) thì dùng CLI.
