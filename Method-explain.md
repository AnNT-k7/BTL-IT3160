# Phương pháp: tìm kiếm lân cận lớn thích nghi (ALNS) cho xếp thời khóa biểu

Cập nhật 18/12/2026. Từ phiên bản này, **LNS là thuật toán lõi duy nhất** của ứng dụng. Bộ giải cũ (quay lui
baseline/enhanced, tìm kiếm cục bộ move/swap) và tác vụ sửa lịch theo lịch cũ (branch-and-bound) đã bị gỡ. Số liệu so sánh nằm ở [docs/BENCHMARK-LNS.md](docs/BENCHMARK-LNS.md).

## 1. Bài toán

Luồng dữ liệu đi qua `pipeline.solve`: loader chuẩn hóa NFC/trim → `encoding.build_catalog` giữ bản ghi gốc và
chuyển mã thành số nguyên → `lns.solve` → `presenter.schedule_view`/`Catalog.decode_assignment`. Tên học phần,
mã/loại lớp chỉ phục vụ trình bày, không tham gia tìm kiếm. Catalog ánh xạ hai chiều, nên kết quả xuất dùng đúng mã
đầu vào. Thông báo của solver dùng token `refs` (`⟦loại:id⟧`); pipeline giải mã trước khi trả findings cho CLI/web.
Solver không phụ thuộc các module Encoder/Presenter/Pipeline.

- **Biến:** mỗi buổi học *s* nhận một giá trị (thứ, tiết bắt đầu, phòng). Buổi dài *d* tiết chiếm *d* tiết liên tiếp
  trong cùng ngày.
- **Chế độ chọn lớp:** nếu một (học phần, nhóm) có từ hai lớp (cột `section`), cả nhóm lớp đó là **một biến**. Giá trị là
  một *placement*: chọn lớp *c* và gán vị trí cho mọi buổi của *c* (không tự trùng nhau). Buổi của lớp khác không được
  xếp. Không giới hạn số placement: chúng được sinh bằng duyệt sâu, bỏ ngay nhánh có hai buổi cùng lớp trùng nhau. Lớp
  có giờ cố định chỉ có một placement; lớp có giờ tự do thì số placement tăng theo lũy thừa số buổi (2 buổi × 4 phòng ×
  30 tiết ≈ 28 nghìn, 3 buổi ≈ 3 triệu, mất khoảng 2 phút và 1 GB RAM), nên với lớp nhiều buổi nên khóa giờ. Mọi toán tử phá/sửa, quay lui
  chính xác và chứng minh vô nghiệm chạy nguyên trên biến này; `core.scheduled_problem` thu bài toán về các lớp đã chọn
  để kiểm tra và tính chi phí.
- **Miền:** gồm các vị trí giảng viên rảnh, phòng đủ sức chứa và đúng loại, không đụng phòng bận, khớp với buổi đã khóa.
  Miền được lọc thêm theo các ràng buộc cứng người dùng chọn: nghỉ buổi, tiết sớm nhất/muộn nhất, phòng bị loại, ngày
  nghỉ của giảng viên, buổi ghim.
- **Ràng buộc cứng giữa các buổi:** không trùng phòng, giảng viên hoặc nhóm (curriculum với CB-CTT) ở các tiết giao nhau.
  Nếu hai buổi cùng có danh sách tuần thì chỉ tính là trùng khi hai danh sách giao nhau (dùng bitmask tuần).
- **Ràng buộc cứng theo nhóm/lớp:** tối đa N tiết/ngày, tối đa số ngày học/tuần, tối đa tiết trống/ngày.
- **Mục tiêu (mềm):** `cost = mục tiêu của bộ dữ liệu + Σ trọng số × mục tùy chọn`. Mục tiêu của bộ dữ liệu gồm tiết muộn,
  tiết trống của nhóm và phạt ưu tiên giảng viên, hoặc bốn penalty UD2 với CB-CTT. Các mục tùy chọn gồm số ngày đến
  trường, số lần đổi phòng, số tiết sớm, số ngày dạy của giảng viên và số buổi ngoài phòng ưu tiên.

Tính hợp lệ và chất lượng được tách riêng. Lịch phải thỏa mọi ràng buộc cứng, còn chi phí chỉ dùng để so sánh các lịch
hợp lệ với nhau.

## 2. Vì sao chọn LNS?

Bài toán này nhiều ràng buộc và có không gian lớn: 40 buổi × 5 ngày × 6 tiết × 8 phòng đã cho 240 giá trị cho mỗi biến.
Quay lui hệ thống tìm được *một* lịch nhưng kẹt khi dữ liệu chặt; ở benchmark, nó hết giờ trên 11/51 bộ. Tìm kiếm cục bộ
từng bước (move/swap) lại dễ mắc ở cực tiểu địa phương, vì muốn sửa một chỗ thường phải dời nhiều buổi cùng lúc. LNS kết
hợp hai cách: mỗi vòng nó **gỡ một phần lịch rồi xếp lại phần đó bằng một thủ tục gần như có hệ thống**. Vì vậy mỗi bước
di chuyển được xa, nhưng lịch luôn đầy đủ và hợp lệ. Cùng một lần chạy cũng sinh ra nhiều lịch tốt khác nhau, đúng với
nhu cầu "trang nhiều lịch khả thi".

## 3. Các thành phần (`timetable_ai/lns/`)

### 3.1. Trạng thái tăng dần (`state.py`)

`State` lưu chiếm dụng phòng, giảng viên và nhóm theo (ngày, tiết, bitmask tuần), các tiết của nhóm theo ngày, ngày học,
ngày dạy và phòng đã dùng. `delta(i, k)` tính chênh lệch chi phí khi đặt buổi *i* vào giá trị *k* mà không phải đặt thử.
Chỉ các hạng mục bị ảnh hưởng được tính lại (tiết trống, đổi phòng, ngày học của đúng nhóm và ngày đó), nên mỗi bước
tốn O(độ dài buổi). Chi phí tách thành phần *mono*, cộng dồn theo từng buổi và là cận dưới khi xếp tiếp, và phần *phi mono*.
Phần mono dùng để cắt nhánh.

### 3.2. Khởi tạo: MRV + quay lui ngắn (`construct`)

Ở mỗi bước, bộ giải chọn buổi có ít giá trị khả thi nhất (MRV, dừng đếm sớm), thử các giá trị rẻ nhất trước và quay lui
theo thứ tự thời gian trong ngân sách 40n + 200 nút và tối đa 20% thời gian còn lại. Hết ngân sách mà chưa xong thì
dừng nhưng **giữ các buổi đã đặt**, rồi chuyển sang **min-conflicts** để xếp nốt: đặt buổi kẹt vào giá trị ít xung
đột nhất, đẩy các buổi chặn đường ra, kèm danh sách tabu. Nếu vẫn thất bại thì khôi phục trạng thái. Buổi ghim được đặt
trước tiên.

Trên bộ lớn, bước khởi tạo giới hạn chi phí của mỗi bước như sau:
- Khi còn hơn 200 buổi chưa xếp, MRV chỉ chấm 16 buổi có miền tĩnh nhỏ nhất cộng 32 buổi chọn ngẫu nhiên. Đếm cả
  khoảng 470 buổi × khoảng 2.000 giá trị cho mỗi bước làm bộ TCNTT (569 buổi, 6 × 12 tiết × 61 phòng) không ra nổi lịch
  đầu tiên trong 180 giây.
- Giá trị thử được lấy mẫu 160 trước rồi mới kiểm tra khả thi; quét đủ miền chỉ khi mẫu không có giá trị nào khả thi.

Bộ nhỏ (≤ 200 buổi) vẫn chấm MRV đầy đủ như trước.

### 3.3. Phá (destroy), cả bốn loại

| Toán tử | Gỡ những buổi nào | Ý tưởng |
|---|---|---|
| random | ngẫu nhiên | đa dạng hóa |
| related | các buổi "liên quan" tới một buổi hạt giống: cùng nhóm, giảng viên, ngày hoặc phòng (Shaw) | gỡ cả cụm ràng buộc chặt để xếp lại cùng nhau |
| day | các buổi của một ngày (chọn ngày theo xác suất tỉ lệ số buổi) | sửa tiết trống và ngày học thưa |
| worst | các buổi đóng góp chi phí lớn nhất, chọn ngẫu nhiên hóa bằng lũy thừa p = 3 | tập trung vào chỗ xấu |

Mỗi vòng gỡ khoảng 10-35 % số buổi không ghim, tối đa 60 buổi.

### 3.4. Sửa (repair), ba loại

- **greedy:** chèn lại theo MRV, mỗi buổi lấy giá trị có delta nhỏ nhất.
- **regret-3:** ưu tiên chèn buổi có hối tiếc lớn nhất, tức tổng chênh lệch giữa giá trị tốt nhất và các giá trị thứ 2, 3.
  Cách này giữ lại phương án cho những buổi sắp hết chỗ.
- **dfs:** dùng khi vùng lân cận nhỏ (gỡ ≤ 6 buổi). Đây là quay lui đầy đủ trên các buổi bị gỡ, độ rộng 6, tối đa 4.000
  nút, và cắt nhánh khi cận dưới mono đã ≥ lời giải tốt nhất. Kết quả là lời giải tối ưu cục bộ chính xác của vùng đó.

Nếu sửa thất bại (một buổi hết giá trị khả thi) thì lịch được hoàn nguyên.

### 3.5. Thích nghi, chấp nhận và khởi động lại

- **ALNS:** chọn toán tử bằng bánh xe roulette theo trọng số. Sau mỗi đoạn 50 vòng, trọng số được cập nhật với phản ứng 0,2.
  Điểm thưởng là 33 khi đạt kỷ lục mới, 9 khi tốt hơn lịch hiện tại và 13 khi lịch tệ hơn nhưng được chấp nhận, theo
  Ropke & Pisinger (2006).
- **Mô phỏng tôi luyện:** nhiệt độ ban đầu là T₀ = 0,05·cost/ln 2, giảm dần theo T₀·0,001^tiến-độ. Tiến độ tính theo thời
  gian hoặc số vòng.
- **Restart:** sau max(150, 15n) vòng không có kỷ lục mới, bộ giải nạp lại một lịch trong pool (xác suất 0,7) hoặc lịch
  tốt nhất, rồi gỡ ngẫu nhiên một nửa.
- **Dừng:** khi hết thời gian, đủ số vòng, bị hủy, hoặc khi pool đã đầy mà mọi lịch đều có chi phí 0 (cận dưới).

### 3.6. Pool top-K, khử trùng lặp, đa dạng, nhiều seed

Pool giữ K lịch rẻ nhất. Một lịch mới bị từ chối nếu nó cách một lịch không tệ hơn trong pool dưới *min_distance* buổi
(mặc định 10 % số buổi). Nếu lịch mới tốt hơn các lịch gần nó thì nó thay chúng. Tùy chọn `runs` chạy nhiều seed
(seed, seed+1, …) chia nhau ngân sách và dùng chung một pool, nên kết quả đa dạng hơn.

### 3.7. Instance nhỏ: baseline chính xác (`exact.py`)

Nhánh-cận dùng MRV, forward check (miền tương lai rỗng thì cắt) và cận dưới mono.
- Khi tích kích thước miền ≤ 2·10⁴, bộ giải **liệt kê mọi lịch**: pool nhận đúng top-K thật, vô nghiệm được chứng minh,
  và LNS không chạy nữa.
- Khi tích ≤ 2·10⁶ mà LNS không tìm được lịch nào, nó dùng 25 % ngân sách còn lại để chứng minh vô nghiệm.
- Test so LNS với vét cạn độc lập (`tests/test_oracle.py`, `tests/test_audit.py`) trên các bộ ngẫu nhiên nhỏ.

### 3.8. Tái lập

Mỗi lần chạy dùng `random.Random(seed)` riêng. Không có chỗ nào duyệt `set` chuỗi, nên kết quả không phụ thuộc
`PYTHONHASHSEED`. Khi dừng theo `max_iterations`, cùng seed cho cùng lịch trên mọi máy; test có kiểm tra ở tiến trình con
với hash seed khác. Khi dừng theo đồng hồ, số vòng chạy được phụ thuộc tốc độ máy.

### 3.9. Vô nghiệm (`infeasible.py`)

- **Chứng minh:** dùng `diagnostics.diagnose`, gồm miền rỗng, đếm tài nguyên (giảng viên/nhóm/phòng cần nhiều tiết hơn số
  tiết có) và đếm trên lưới tuần (tiết cần > số ngày × số tiết cho phép). Ngoài ra có chứng minh vét cạn từ `exact.py`.
  Tài nguyên có buổi chia theo tuần thì không dùng phép đếm, vì có thể không đúng.
- **Ràng buộc mâu thuẫn:** bộ giải tắt lần lượt từng ràng buộc cứng tùy chọn rồi giải lại. Ràng buộc nào khi bỏ đi mà có
  lịch thì được báo tên.
- **Gợi ý:** những buổi thường làm phép sửa thất bại, kèm lý do theo `explain_slot`. Đây là gợi ý, không phải chứng minh.

Trạng thái `UNSAT` chỉ được báo khi đã có chứng minh. Nếu không chứng minh được thì báo `TIMEOUT`.

## 4. Bảo đảm không trả lịch sai

Pool chỉ nhận lịch đầy đủ và không vi phạm. `solve` kiểm tra lại từng lịch bằng `violations` (hàm `validate_schedule`
độc lập cộng các ràng buộc cứng của người dùng, viết không dùng trạng thái tăng dần). API kiểm tra lần thứ ba trước khi
lưu. Test so sánh chi phí tăng dần với `evaluate` tính lại từ đầu sau nhiều bước ngẫu nhiên.

## 5. Kết quả thực nghiệm

Số liệu lấy từ thử nghiệm của nhóm trong `python-comparison` (21 bộ comp ITC-2007/UD2, 60 s/lượt, 3 seed; 19 bộ từ repo
của bài báo CB-CTT 2026). Thuật toán cũ là quay lui MRV + degree + forward checking rồi cải thiện cục bộ; LNS/ALNS là các
cài đặt Python cùng họ trong `python-comparison/ta_py/`, không phải chính `timetable_ai/lns`.

| Tiêu chí | Cũ | LNS | ALNS |
|---|---|---|---|
| Bộ có lịch | 17/21 | **21/21** | **21/21** |
| Chi phí tốt nhất trung bình | 5803,76 | **123,76** | 143,52 |
| Thắng thuật toán cũ (Wilcoxon, p ≈ 1e-6) | — | 21/21 | 21/21 |
| Thời gian tới lịch đầu (trung vị) | 9,02 s | **0,02 s** | 0,06 s |

Chi tiết theo bộ, Tier 2 (180 s) và các bộ thu hẹp: [docs/BENCHMARK-LNS.md](docs/BENCHMARK-LNS.md).

## 6. Giới hạn

- LNS là heuristic. Ngoài bộ nhỏ được giải chính xác, chi phí tốt nhất không được chứng minh là tối ưu.
- Ràng buộc theo ngày tính trên mẫu tuần, không tách theo từng tuần học.
- Python thuần chạy khoảng vài trăm vòng/giây với 40 buổi. Bộ lớn cỡ trường thật cần nhiều thời gian hơn hoặc dùng CLI.

## 7. Nguồn

- D. Pisinger, S. Ropke (2006/2007). *An adaptive large neighborhood search heuristic for the pickup and delivery
  problem with time windows*; *A general heuristic for vehicle routing problems*: ALNS, điểm thưởng 33/9/13.
- P. Shaw (1998). *Using constraint programming and local search methods to solve vehicle routing problems*:
  LNS, phép gỡ "related".
- Russell & Norvig, *AIMA*, chương CSP (MRV, forward checking, min-conflicts) và tìm kiếm cục bộ (simulated annealing).
- Di Gaspero, McCollum, Schaerf (2007). Định dạng CB-CTT/ITC-2007 và mô hình UD2.
