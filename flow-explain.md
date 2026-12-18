# Luồng hoạt động của sản phẩm xếp thời khóa biểu

Cập nhật 18/12/2026, bản lõi LNS. Tác vụ "điều chỉnh/sửa lịch" đã bị bỏ, nên sản phẩm chỉ còn một luồng ba bước, tham
khảo tkb-hust. Bài toán là phía nhà trường: mỗi buổi học được gán thứ, tiết và phòng. tkb-hust giải bài toán sinh viên
chọn lớp; chỗ nào hai bên khác nhau, dự án theo bài toán nhà trường. Khi dữ liệu có cột `section`, sản phẩm có thêm chế
độ chọn lớp: mỗi (học phần, nhóm) được chọn đúng một lớp.

```mermaid
flowchart LR
    A[1. Dữ liệu<br/>mẫu / .xlsx / CSV / .ectt] -->|hợp lệ| B[2. Ràng buộc tùy chọn<br/>+ số lịch, thời gian, seed]
    A -->|lỗi| A2[Bảng lỗi: tệp · dòng · cột · lý do]
    A2 --> A
    B -->|Xếp lịch| C{Job trong tiến trình con}
    C -->|đang chạy| R[Tiến độ + nút Hủy]
    R -->|Hủy| X[Đã hủy] --> B
    C -->|FEASIBLE| D[3. Danh sách lịch phân trang<br/>lưới tuần, thống kê, xuất]
    C -->|UNSAT / TIMEOUT| E[Chứng minh / ràng buộc mâu thuẫn / gợi ý] --> B
    D -->|Sửa ràng buộc| B
```

## 1. Dữ liệu

- Có thể chọn một bộ mẫu (các bộ CB-CTT của bài báo: comp01, test1, DDS 2, EasyAcademy 5, Udine 1, và biến thể comp18 thu hẹp vô nghiệm) hoặc tải lên. Tệp tải lên là một trong ba dạng: **một**
  `.xlsx` (mỗi sheet một bảng và sheet `config`), **bộ CSV/JSON**, hoặc **một** `.ectt`. Nút *Tải mẫu dữ liệu* cho tệp
  zip có cả CSV và Excel, chỉ gồm tiêu đề cột (không có dòng dữ liệu).
- Dữ liệu lỗi thì không đi tiếp được. Bảng lỗi liệt kê mọi lỗi tìm được, mỗi lỗi kèm tệp/sheet, số dòng, cột và lý do.
- Khi hợp lệ, trang hiện tóm tắt (buổi, học phần, nhóm, giảng viên, phòng, ngày × tiết) và bảng dữ liệu có tìm kiếm,
  phân trang.

## 2. Ràng buộc tùy chọn

Mọi tùy chọn đều tắt sẵn, nên nếu không chọn gì thì bộ giải xếp đúng bài toán của dữ liệu.

- **Phạm vi (chọn/loại học phần, nhóm-lớp, giảng viên):** mặc định chọn tất cả. Mỗi khung cho tick từng mã hoặc gõ danh
  sách mã (không phân biệt hoa thường; mã không có trong dữ liệu được báo lại), với "Thêm", "Chỉ giữ các mã này", "Chọn
  tất cả", "Bỏ tất cả". Một buổi được xếp khi thuộc học phần đã chọn **và** có ít nhất một nhóm đã chọn **và** do giảng
  viên đã chọn dạy. Bỏ tick một giảng viên là *loại giảng viên* (các buổi của họ không được xếp). Trang hiện số buổi
  sẽ xếp. Buổi ghim nằm ngoài phạm vi cũng bị bỏ.
- **Chọn lớp:** với dữ liệu có cột `section`, không cần thao tác thêm: bộ giải tự chọn đúng một lớp cho mỗi (học phần,
  nhóm) có nhiều lớp. Ghim hoặc khóa buổi của một lớp sẽ buộc chọn lớp đó. Trang kết quả hiện ô *Lớp đã chọn*, mã lớp
  trên từng ô lưới, cột *Lớp* trong danh sách buổi, và nút *Sao chép mã lớp* (ví dụ `HP-AI L2, HP-TRR L1`).

- **Cứng:** nghỉ sáng/chiều theo từng thứ; tối đa N tiết/ngày; tối đa số ngày học/tuần; không học trước tiết X, không
  học sau tiết Y; tối đa tiết trống mỗi ngày (áp cho từng nhóm/lớp); không dùng một số phòng; giảng viên nghỉ một ngày;
  ghim một buổi vào thứ-tiết-phòng.
- **Mềm (trọng số):** ít ngày đến trường, ít đổi phòng trong ngày, tránh tiết sớm, ít ngày dạy của giảng viên, ưu tiên
  phòng/tòa (theo mã hoặc tiền tố). Ba trọng số mục tiêu của bộ dữ liệu cũng chỉnh được: tiết muộn, tiết trống, ưu tiên
  giảng viên.
- **Chạy:** số lịch muốn nhận (tối đa 100), thời gian tối đa (tối đa 120 s), seed, số lần chạy độc lập.

## 3. Kết quả

- **Đang chạy:** thanh tiến độ theo thời gian và nút **Hủy**, dừng thật tiến trình giải. Có thể tải lại trang: route
  `#/d/<dataset>/j/<job>` vẫn mở lại được kết quả.
- **Có lịch:** cột trái liệt kê các lịch đã sắp theo chi phí (10 lịch mỗi trang), kèm số ngày học trung bình và số tiết
  trống. Bên phải là lịch đang chọn: các chỉ số, chi tiết chi phí, chọn cách xem (nhóm/lớp, giảng viên, phòng, tất cả) và
  lưới tuần thứ × tiết. Mỗi buổi hiện mã học phần, mã buổi, phòng, giảng viên, nhóm và tuần nếu có, tô màu theo học phần.
  Các buổi trùng giờ nhưng khác tuần được xếp làn cạnh nhau.
- **Xuất:** CSV nạp lại được, CSV cho Excel, tất cả lịch trong một CSV, ảnh PNG (vẽ canvas), tệp PDF A4 ngang (server vẽ bằng ReportLab,
  font Unicode có dấu, theo đúng cách xem đang chọn), In (bản in chỉ chứa lưới), sao chép mã buổi hoặc cả lịch dạng bảng.
- **Vô nghiệm:** phân biệt *đã chứng minh* (UNSAT) với *hết giờ* (TIMEOUT). Trang nêu chứng minh, ví dụ "nhóm NH01 cần
  8 tiết/tuần nhưng ràng buộc chỉ cho 1 ngày × 6 tiết". Trang cũng nêu ràng buộc tùy chọn mà khi bỏ đi thì có lịch (đã
  kiểm tra lại), và gợi ý buổi khó xếp.
- **Lỗi:** quá hạn, hàng đợi đầy hoặc lỗi bộ giải hiện thông báo chung kèm mã tham chiếu `E-…`, không lộ chi tiết nội bộ.

## Lưu trữ

Dữ liệu và kết quả chỉ nằm trong bộ nhớ máy chủ, giữ 2 giờ không dùng. Khởi động lại máy chủ thì mất hết. Mã dataset/job
là chuỗi ngẫu nhiên 128 bit. Ứng dụng chỉ chạy cục bộ.
