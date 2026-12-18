# Kiến trúc (bản LNS, 18/12/2026)

Ứng dụng có ba lớp: giao diện React/TypeScript/Vite (`du_an_xep_thoi_khoa_bieu/frontend`), API FastAPI
(`du_an_xep_thoi_khoa_bieu/backend`) và lõi Python `timetable_ai`. Lõi được dùng chung cho web, CLI, test và benchmark.

```mermaid
flowchart LR
    UI[React: Dữ liệu → Ràng buộc → Kết quả] -->|HTTP JSON / multipart| API[FastAPI routes]
    API --> DS[services/dataset: kiểm tra theo dòng + core.load_text / cbctt]
    DS --> STORE[(Store: dataset + job trong bộ nhớ, TTL 2 giờ)]
    API --> JM[JobManager: hàng đợi có giới hạn]
    JM -->|spawn| CHILD[Tiến trình con: worker.run_lns]
    CHILD --> ENCODE[pipeline: Catalog + Problem số nguyên]
    ENCODE --> LNS[timetable_ai.lns.solve]
    LNS --> DECODE[presenter: ScheduleView + refs đã giải mã]
    DECODE -->|lịch + thống kê + findings mã gốc| JM
    JM -->|publish| STORE
    STORE -->|kiểm tra lại: validate_schedule + violations| API
    API -->|trang lịch, CSV| UI
```

## Ranh giới

`encoding.py` giữ bản ghi gốc trong Catalog, ánh xạ hai chiều bất biến và `catalog.encoded`. Ngày giữ thứ tự đầu vào;
các mã khác được đánh số theo thứ tự mã gốc. `pipeline.solve` là điểm vào của CLI và worker web: mã hóa → LNS →
giải mã assignment và `ScheduleView`. `lns/` không import `encoding`, `presenter`, `pipeline`; các thông báo của
solver dùng token tham chiếu `refs` (`⟦loại:id⟧`), chỉ `Catalog.render`/`decode_finding` thay token bằng mã gốc.
API, CSV cho Excel, PDF, UI và PNG dùng các trường của `ScheduleView`. CSV nạp lại dùng assignment đã giải mã.
Mã lỗi `validate_schedule`/`violations` là giao diện kiểm tra nội bộ; không đưa trực tiếp ra thông báo người dùng.

- **Lõi (`timetable_ai`)** không biết gì về web. `lns.solve(problem, constraints, options)` trả về danh sách lịch đã kiểm
  tra lại và `status` (FEASIBLE/UNSAT/TIMEOUT). Nếu vô nghiệm thì kèm `findings`: chứng minh, ràng buộc mâu thuẫn, gợi ý.
- **API** chỉ kiểm tra đầu vào và chiếu dữ liệu. Không route nào chạy bộ giải trong tiến trình web.

| Phương thức | Đường dẫn | Việc |
|---|---|---|
| GET | `/api/health`, `/api/samples`, `/api/samples/templates.zip`, `/api/samples/template.xlsx` | trạng thái, bộ mẫu, mẫu dữ liệu |
| POST | `/api/datasets/sample`, `/api/datasets` (multipart) | nạp mẫu / tải lên; 422 kèm `issues[]` (file, row, column) |
| GET | `/api/datasets/{id}`, `/api/datasets/{id}/tables/{kind}` | tóm tắt, kích thước, bảng dữ liệu có tìm kiếm/phân trang |
| POST | `/api/datasets/{id}/jobs` | `{courses?, groups?, teachers?, constraints, options:{time_limit,pool_size,seed,runs}, weights}` → 202; ba danh sách lọc phạm vi (giao nhau) |
| GET/POST | `/api/jobs/{id}`, `/api/jobs/{id}/cancel` | trạng thái (queued/running/succeeded/failed/cancelled), hủy |
| GET | `/api/jobs/{id}/schedules?offset&limit` | trang lịch: chi phí, các phần chi phí, thống kê, bản ghi `SessionView` (có `class_code`, `course_name`, `class_type`), `chosen_classes`; `sections` giữ tương thích theo `học phần/nhóm` |
| GET | `/api/jobs/{id}/export/{all.csv, schedule-k.csv, sheet-k.csv, schedule-k.pdf?view&key}` | xuất CSV, PDF (`services/pdf.py`) |

## Chạy ngoài luồng UI và hủy

`jobs/manager.py` khởi một tiến trình `spawn` cho mỗi lượt, mặc định một lượt chạy cùng lúc và tối đa 8 lượt chờ. Kết
quả đi qua một Pipe một chiều. Lượt chạy bị buộc dừng khi vượt hạn `time_limit + 15 s` (thời gian phân tích vô nghiệm)
cộng thêm 5 s ân hạn. Lệnh hủy kết thúc tiến trình con. Một luồng giám sát trong tiến trình con tự thoát khi tiến trình
cha chết. Giao diện hỏi trạng thái mỗi 0,5 s.

## Bảo đảm "không bao giờ trả lịch vi phạm ràng buộc cứng"

Có ba lớp: (1) LNS chỉ đưa trạng thái đầy đủ và không vi phạm vào pool; (2) `lns.solve` kiểm tra lại mọi lịch bằng
`violations()`, gồm `core.validate_schedule` và các ràng buộc cứng người dùng chọn, rồi ném lỗi nếu có vi phạm;
(3) `Store.publish` ở tiến trình web kiểm tra lại lần nữa trên bản dữ liệu đã chụp. Lịch nào hỏng bị bỏ, và lượt chạy
ghi mã tham chiếu.

## An toàn vận hành (giữ từ bản trước)

Chỉ nghe loopback. Có kiểm tra Host/Origin với yêu cầu ghi, giới hạn kích thước yêu cầu (9 MB) trước khi phân tích
multipart, header bảo mật và CSP. Thông báo lỗi không chứa nội dung ngoại lệ. Đọc `.xlsx` có chặn zip bomb (24 MB sau
giải nén, tối đa 200 phần tử). CSV cho Excel được chống chèn công thức.

## Kiểm thử

| Lớp | Lệnh | Nội dung |
|---|---|---|
| Lõi | `python -m unittest discover -s tests` | validator, ràng buộc cứng, tái lập seed, vô nghiệm, oracle vét cạn, CLI, đóng gói |
| API | `python -m pytest backend/tests` | luồng job, phân trang, xuất, UNSAT, hủy, upload CSV/xlsx/ectt, bảo mật |
| UI | `npm test --prefix frontend` | ánh xạ form → ràng buộc, xếp làn lưới tuần, màu, route, render lưới |
