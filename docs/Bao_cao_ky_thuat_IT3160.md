# Báo cáo Kỹ thuật Bài tập lớn Môn Nhập môn Trí tuệ Nhân tạo (IT3160 — HUST)

**Đề tài:** Nghiên cứu, triển khai và đánh giá thực nghiệm 5 thuật toán xếp thời khóa biểu học phần theo chương trình đào tạo (CP-SAT, LNS/ALNS, Tabu Search, `dom/wdeg`, MILP) trên bộ dữ liệu chuẩn quốc tế CB-CTT (ITC-2007 / UD2)

---

## 1. Giới thiệu & Đặt vấn đề

### 1.1. Bối cảnh và động lực
Xếp thời khóa biểu học phần đại học là bài toán tối ưu tổ hợp kinh điển thuộc lớp NP-khó. Phiên bản ban đầu của dự án ([timetable_ai](file:///d:/BTL-IT3160/timetable_ai/__init__.py)) sử dụng mô hình CSP đơn giản trên dữ liệu mô phỏng (24 buổi học, 6 phòng) với hai bộ giải quay lui (`baseline`, `enhanced` với MRV + Degree + Forward Checking) kết hợp tìm kiếm cục bộ first-improvement (`1-move` và `swap`).

Để đánh giá khách quan năng lực thuật toán và tránh điểm yếu của dữ liệu tự tạo, nhóm mở rộng hệ thống sang bài toán chuẩn quốc tế **Curriculum-Based Course Timetabling (CB-CTT)** theo đặc tả **ITC-2007 Track 3 (UD2)** được sử dụng trong nghiên cứu gần đây:
> *Ceschia, S., Da Ros, F., Di Gaspero, L., & Schaerf, A. (2026). "Revisiting local search for Curriculum-Based Course Timetabling". Computers & Operations Research.* (`github.com/iolab-uniud/cb-ctt`).

### 1.2. Phạm vi bộ dữ liệu chuẩn
Hệ thống được tiền xử lý thống nhất trên **22 bài toán `.ectt`** (chi tiết thống kê tại [instances_summary.csv](file:///d:/BTL-IT3160/data/cb_ctt/instances_summary.csv)):
- **19 bài toán `comp`** lấy trực tiếp từ `iolab-uniud/cb-ctt/instances/comp/` (`comp01`–`comp10`, `comp12`–`comp14`, `comp16`–`comp21`).
- **2 bài toán `comp11`, `comp15` và `toy`** không có trong thư mục `instances/comp/` của repo bài báo nên được tải bổ sung từ kho chuẩn `banbara/teaspoon` để hoàn thiện trọn vẹn **21 bài toán ITC-2007 (`comp01`–`comp21`)** cùng bài toán nhỏ `toy` (4 môn, 16 tiết, 3 phòng).
  - *Ghi chú dữ liệu*: Theo `instances_summary.csv`, `comp15` (`Ing0203-1`) và `comp03` (`Ing0304-1`) có số chiều cấu trúc giống hệt nhau (`72` môn, `251` tiết, `16` phòng, `68` chương trình, `382` ràng buộc bận).
- **8 biến thể `tight_csp`** ([tight_manifest.json](file:///d:/BTL-IT3160/data/cb_ctt/tight/tight_manifest.json)) sinh từ `comp05, comp07, comp10, comp11, comp12, comp18` bằng cách cắt giảm phòng/tiết tới mức lấp đầy `0.563–0.987` và được xác nhận trạng thái thật (`FEASIBLE` hoặc `UNSAT`) bằng `CP-SAT` (8 luồng).

---

## 2. Mô hình Toán học UD2 & Đóng góp Kỹ thuật

### 2.1. Định nghĩa bài toán CB-CTT (UD2)
Cho tập môn học $\mathcal{C}$, tập phòng $\mathcal{R}$, tập ngày $\mathcal{D}$ (mỗi ngày có $P_d$ tiết, tổng số khung giờ $\mathcal{P}$ với $|\mathcal{P}| = |\mathcal{D}|\cdot P_d$), tập chương trình đào tạo $\mathcal{Q}$, mỗi môn $c \in \mathcal{C}$ có $L_c$ tiết học/tuần, sĩ số $s_c$, số ngày học tối thiểu $m_c$, giảng viên $t_c$ và tập khung giờ bận $U_c \subseteq \mathcal{P}$.

**4 Ràng buộc cứng (phải bằng 0):**
1. **Lectures ($H_1$)**: Mỗi môn $c$ phải được xếp đủ $L_c$ tiết và các tiết cùng môn không được trùng khung giờ $p \in \mathcal{P}$.
2. **RoomOccupancy ($H_2$)**: Mỗi cặp $(p, r)$ chứa tối đa 1 tiết học.
3. **Conflicts ($H_3$)**: Hai môn có chung giảng viên hoặc cùng thuộc ít nhất một chương trình $q \in \mathcal{Q}$ không được xếp vào cùng khung giờ $p$.
4. **Availabilities ($H_4$)**: Không xếp môn $c$ vào khung giờ $p \in U_c$.

**4 Ràng buộc mềm — Hàm mục tiêu UD2 cần cực tiểu hóa:**
$$\text{Cost}(S) = 1 \cdot S_{\text{RoomCap}} + 5 \cdot S_{\text{MinDays}} + 2 \cdot S_{\text{CurrComp}} + 1 \cdot S_{\text{RoomStab}}$$
- **RoomCapacity ($w=1$)**: $\sum_{l} \max(0, s_{c_l} - \text{cap}(r_l))$ — phạt mỗi sinh viên vượt sức chứa phòng.
- **MinimumWorkingDays ($w=5$)**: $5 \sum_{c \in \mathcal{C}} \max(0, m_c - |D_c|)$ — thiếu mỗi ngày so với $m_c$ phạt 5 điểm.
- **CurriculumCompactness ($w=2$)**: $2 \sum_{q,d,s} \mathbb{I}[\text{occ}(q,d,s)=1 \land \text{occ}(q,d,s-1)=0 \land \text{occ}(q,d,s+1)=0]$ — mỗi tiết cô lập trong ngày của một chương trình phạt 2 điểm.
- **RoomStability ($w=1$)**: $\sum_{c \in \mathcal{C}} \max(0, |R_c| - 1)$ — mỗi phòng dùng thêm (từ phòng thứ 2) của cùng một môn phạt 1 điểm.

### 2.2. Phát hiện & Đóng góp kỹ thuật: Phân rã Period–Room & Bậc động
Khi chuyển thuật toán gốc ([solver.py](file:///d:/BTL-IT3160/timetable_ai/solver.py)) lên chuẩn UD2, một vấn đề cấu trúc nghiêm trọng xuất hiện: vì `RoomCapacity` là ràng buộc **mềm**, mọi phòng đều hợp lệ trong miền giá trị `domain()` của từng tiết. Điều này khiến điều kiện `possible_rooms[a] & possible_rooms[b]` luôn đúng $\Rightarrow$ đồ thị ràng buộc bị suy biến thành **đồ thị đầy đủ $K_n$**, miền giá trị phình tới 225–500 phần tử và **Degree Heuristic mất hoàn toàn tác dụng**.

Nhóm khắc phục bằng **nguyên lý phân rã Period–Room**:
> Trong UD2, một phép gán **khung giờ (`period`)** hợp lệ về ràng buộc cứng khi và chỉ khi không vi phạm $H_1, H_3, H_4$ và tại mỗi khung giờ $p$ có số tiết không vượt quá $|\mathcal{R}|$. Khi có tập tiết ở khung giờ $p$, bài toán xếp phòng tối ưu cho $p$ trở thành bài toán **ghép cặp hai phía cực tiểu chi phí** (`RoomCapacity + RoomStability`), luôn khả thi và giải chính xác trong $O(|\mathcal{R}|^3)$ bằng **thuật toán Hungarian** (C++20 / `scipy.optimize.linear_sum_assignment`).

Nhờ phân rã này:
- Kích thước miền CSP thu gọn từ ~500 xuống còn **25–45 khung giờ** (biểu diễn bằng bitmask `uint64_t`).
- Đồ thị xung đột giữ nguyên tính thưa tự nhiên để `live_degree` và `dom/wdeg` phát huy tối đa hiệu quả.

---

## 3. Thiết kế 5 Thuật toán & Kiến trúc Đa ngôn ngữ

Để tối ưu hiệu năng thực tế trên máy 14 CPU (Windows 11, GCC 14.2.0, Python 3.14.4), hệ thống sử dụng kiến trúc lai **C++20 (`-O3 -march=native`) + Python** giao tiếp qua định dạng tiền xử lý thống nhất (`.in` / `.json`) và kiểm chứng độc lập bằng cùng một bộ chấm [evaluator.py](file:///d:/BTL-IT3160/cb_ctt/evaluator.py):

| Cấu hình | Họ thuật toán | Cài đặt | Vai trò trong thực nghiệm |
| :--- | :--- | :--- | :--- |
| **`existing_as_is`** | Backtracking (MRV + bậc động + FC trên `(p,r)`) + LS `1-move`/`swap` | Python | Port trung thực [timetable_ai/solver.py](file:///d:/BTL-IT3160/timetable_ai/solver.py) sang UD2 (mốc đối chiếu gốc). |
| **`csp_mrv_degree`** | Backtracking (MRV + bậc động + FC) với phân rã Period–Room + Hungarian | C++20 | Tách biệt tác động của **phân rã mô hình + tốc độ C++**, làm đối chứng trực tiếp cho `dom/wdeg`. |
| **`dom_wdeg`** | CSP **dom/wdeg** (Boussemart et al., 2004) + Luby Restarts + Anytime | C++20 | **Thuật toán 1**: Học trọng số ràng buộc $w_{\text{edge}}$ (xung đột) & $w_{\text{cap}}$ (sức chứa khung giờ) khi wipe-out; lan truyền thứ tự tiết cùng môn $p_{c,0} < \dots < p_{c,L_c-1}$. |
| **`tabu`** | **Tabu Search** với đánh giá tăng dần $\Delta$ $O(1)$ (`UD2DeltaState`) | C++20 | **Thuật toán 2**: 4 láng giềng (`LectureMove`, `RoomMove`, `LectureSwap`, `KempeChainMove` kèm Hungarian), Tabu tenure động, Aspiration và Diversification. |
| **`lns`** | **Adaptive Large Neighborhood Search (ALNS)** | C++20 | **Thuật toán 3**: 4 toán tử phá hủy 10–28% (`worst_penalty`, `curriculum_block`, `day_block`, `random`) × 3 toán tử tái thiết (`greedy_min_delta`, `regret_2`, `kempe_repair`), hậu xử lý Hungarian và chấp nhận kiểu Simulated Annealing. |
| **`cpsat_1w`, `cpsat_8w`** | **CP-SAT** (Google OR-Tools 9.15) trên mô hình phân tầng $(t_{c,p}, x_{c,p,r})$ | Python $\to$ C++ | **Thuật toán 4**: Chạy cả 1 luồng (`1w`, công bằng CPU với heuristic) và 8 luồng (`8w`, hiệu năng tối đa); gộp clique xung đột giảm ràng buộc dư. |
| **`milp`** | **MILP (SCIP / HiGHS)** trên cùng mô hình tuyến tính phân tầng | Python $\to$ C++ | **Thuật toán 5**: Cung cấp nghiệm nguyên và **cận dưới đối ngẫu (Dual Lower Bound)** chuẩn toán học (`RoomStability` dạng gộp hàng $\sum_p x_{c,p,r} \le L_c u_{c,r}$). |

---

## 4. Quy trình Kiểm chứng (Verification)

1. **Gate 1 — Đối chiếu trình chấm chính thức của ĐH Udine (`validator.exe UD2`)**:
   - Biên dịch `validator.cc` (Schaerf & Di Gaspero) thành `validator.exe`.
   - `pytest tests/test_phase1.py -v`: **3/3 PASSED**. Bộ chấm Python [evaluator.py](file:///d:/BTL-IT3160/cb_ctt/evaluator.py) khớp **100%** với `validator.exe` trên cả 8 file `.sol` tham chiếu (`toy=0, comp01=5, comp02=36, comp03=66, comp04=37, comp05=305, comp06=40, comp07=14`).
2. **Gate 2 — Fuzz Test & Cross-Language Check**:
   - `tabu_solver.exe --selftest comp01.in`: **10.000 bước ngẫu nhiên** (`2.356` nước đi áp dụng gồm cả `KempeChain`), **0 sai lệch** giữa $\Delta$-evaluation và tính lại toàn bộ.
   - `pytest tests/test_cb_ctt.py -v`: **5/5 PASSED**; `CP-SAT` và `MILP` đều chứng minh `OPTIMAL = 0` trên `toy` và `comp11` (`HIGHS`); mọi cấu hình C++ khớp 100% với Oracle Python.
   - Hồi quy package gốc `python -m timetable_ai --data data --no-optimize`: **PASSED** (`FEASIBLE`, `score = 48.0`).
3. **Kiểm chứng toàn bộ 404 lượt chạy Benchmark**:
   - Toàn bộ **294 lượt Tier 1 + 78 lượt Tier 2 + 32 lượt Tight = 404 lượt** đều được chấm lại tự động từ file `.sol`: **0 `oracle_mismatch`**, **0 vi phạm ràng buộc cứng**.
   - Kiểm tra ngẫu nhiên 3 file `.sol` sinh ra trực tiếp bằng `validator.exe UD2`: `comp01__tabu__s0.sol` (**5**), `comp07__lns__s0.sol` (**43**), `comp04__cpsat_8w__s0.sol` (**35**) đều khớp tuyệt đối.

---

## 5. Kết quả Thực nghiệm & Phân tích

### 5.1. Tier 1 — Toàn bộ 21 instance `comp01`–`comp21` (Giới hạn `60s`)
Chạy công bằng CPU trên 14 luồng (tối đa 10 worker đơn luồng song song; `cpsat_8w` chạy tuần tự từng instance). Thuật toán ngẫu nhiên (`dom_wdeg`, `tabu`, `lns`) chạy **3 seed/instance** (63 lượt); thuật toán tất định/đa luồng chạy **1 lượt/instance** (21 lượt). Khoảng cách chuẩn hóa tính bằng $\text{NormGap} = \frac{\text{cost} - \text{ref\_best}}{\text{ref\_best} + 1}$ để tránh chia cho 0 tại `comp11` (`ref_best = 0`).

| Thuật toán | Số lượt | Khả thi (%) | Tối ưu (%) | Mean Best | Mean Median | Mean Norm. Gap (%) | Avg Rank | Median TTFF (s) |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :---: | ---: |
| **LNS (ALNS)** | 63 | **100.0%** | 0.0% | **81.57** | **88.00** | **19.28%** | **1.64** | 0.0008 |
| **Tabu Search** | 63 | **100.0%** | 0.0% | 89.57 | 93.33 | 32.34% | 2.02 | **0.0007** |
| **CP-SAT (8w)** | 21 | **100.0%** | **33.3% (7/21)** | 116.90 | 116.90 | 102.75% | 2.33 | 2.6386 |
| **dom/wdeg** | 63 | **100.0%** | 0.0% | 402.71 | 413.62 | 1423.39% | 4.14 | 0.0016 |
| **CSP MRV+Deg** | 21 | 95.2% | 0.0% | 789.50 | 789.50 | 3923.00% | 5.43 | 0.0007 |
| **CP-SAT (1w)** | 21 | **100.0%** | 0.0% | 4290.19 | 4290.19 | 11070.34% | 6.14 | 9.9272 |
| **MILP (SCIP)** | 21 | 38.1% | 0.0% | 2127.12 | 2127.12 | 5159.63% | 7.05 | - |
| **Existing (as-is)** | 21 | 81.0% | 0.0% | 5772.65 | 5772.65 | 19676.06% | 7.24 | 1.2578 |

![Tier 1 Normalized Gap](results/plots/01_tier1_normalized_gap.png)

![Soft Constraint Penalty Breakdown](results/plots/02_soft_breakdown.png)

**Kiểm định thống kê Wilcoxon theo cặp trên Tier 1 ($n=21$):**
- `lns` vượt trội có ý nghĩa thống kê trước `tabu` ($W = 26.0, p = 0.009478$, thắng 13 / thua 5 / hòa 3) và trước `cpsat_8w` ($W = 31.5, p = 0.010599$, thắng 13 / thua 6 / hòa 2).
- `tabu` vượt trội có ý nghĩa thống kê trước `cpsat_8w` ($W = 37.5, p = 0.020608$, thắng 13 / thua 6 / hòa 2).
- Khi đặt trên **cùng ngân sách 1 luồng CPU**, `lns`, `tabu` và `dom/wdeg` đều vượt trội hoàn toàn `cpsat_1w` và `milp` ($p \le 9.2 \times 10^{-5}$).

### 5.2. Tier 2 — Hội tụ dài hạn trên 6 instance đại diện (`180s`)

| Instance | `ref_best` | `existing_as_is` | `dom_wdeg` | `tabu` | `lns` | `cpsat_1w` | `cpsat_8w` | `milp` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `comp01` (S) | 5 | TIMEOUT | 174 (med 186.0) | **5** (med 5.0) | **5** (med 5.0) | 11 | **5 (OPT)** | 65 |
| `comp11` (S) | 0 | 1468 | 110 (med 119.0) | **0** (med 0.0) | **0** (med 0.0) | 42 | **0 (OPT)** | 28 |
| `comp04` (M) | 35 | 5403 | 286 (med 289.0) | 37 (med 39.0) | 38 (med 39.0) | 4181 | **35 (OPT)** | 4681 |
| `comp02` (M) | 36 | 9510 | 356 (med 371.0) | 47 (med 56.0) | **43** (med 44.0) | 5125 | 70 | TIMEOUT |
| `comp05` (S-chặt) | 300 | TIMEOUT | 720 (med 737.0) | 319 (med 327.0) | **300** (med 308.0) | 2568 | 406 | TIMEOUT |
| `comp07` (L, 434 tiết) | 14 | TIMEOUT | 499 (med 502.0) | **22** (med 22.0) | 26 (med 27.0) | 4889 | 67 | TIMEOUT |

![Tier 2 Convergence Trajectories](results/plots/03_tier2_convergence.png)

### 5.3. Thực nghiệm `tight_csp` (`MRV+Degree` vs `dom/wdeg` — `30s`)

![Tight CSP Backtracks Reduction](results/plots/04_tight_csp_backtracks.png)

- Trên biến thể khả thi siết phòng **`comp05_tight_r5`** (`utilization = 0.8444`):
  - `csp_mrv_degree`: **TIMEOUT 30s** sau `53.162.130` nút (`29.267.554` backtracks).
  - `dom/wdeg`: Giải thành công cả **3/3 seed trong `0.030–0.041s`** chỉ với `2.394–2.416` nút (`1.230–1.240` backtracks) — **giảm backtrack hơn 23.000 lần**.
- Trên `comp05` gốc trong Tier 1 (`60s`): `csp_mrv_degree` và `existing_as_is` đều TIMEOUT, trong khi `dom/wdeg` đạt **100%** khả thi trên toàn bộ 21 instance.
- Ở biến thể vô nghiệm phi tầm thường `comp05_tight_p5`, cả hai đều chứng minh `UNSAT` dưới 1 giây; ở `comp18_tight_r4` (`UNSAT` tại `util=0.9583`), cả hai hết giờ 30s do chưa có cơ chế học mệnh đề xung đột (CDCL).

---

## 6. Thảo luận, So sánh Dự đoán vs Thực tế & Hạn chế

1. **Tách biệt tác động cài đặt và tác động thuật toán**: So sánh `existing_as_is` (Python, mean `5772.65`) với `csp_mrv_degree` (C++20 Period–Room, mean `789.50`) cho thấy lợi ích lớn của việc phân rã Period–Room + gán phòng Hungarian + cài đặt C++. Khi cố định cùng engine C++20 đó để so `csp_mrv_degree` với `dom/wdeg`, lợi thế thuần túy của học trọng số ràng buộc hiện rõ trên `comp05` và `comp05_tight_r5`.
2. **Vì sao `CP-SAT 8w` chứng minh 7/21 `OPTIMAL` nhưng xếp hạng sau `LNS` và `Tabu`?**
   - Với mô hình phân tầng $(t_{c,p}, x_{c,p,r})$, `CP-SAT 8w` vượt kỳ vọng ban đầu (chứng minh tối ưu 7/21 ngay trong 60s: `comp01, comp04, comp08, comp11, comp13, comp14, comp16`). Tuy nhiên khi bị giới hạn xuống **1 luồng (`cpsat_1w`)**, điểm phạt vọt từ `116.90` lên `4290.19` — chứng minh hiệu năng của CP-SAT phụ thuộc rất mạnh vào danh mục worker song song.
   - Trên các bài toán lớn hoặc có nhiều ràng buộc *CurriculumCompactness* (`comp05, comp07, comp10, comp20`), `LNS` và `Tabu` C++20 thực hiện hàng chục nghìn đến hàng trăm nghìn bước $\Delta$-eval $O(1)$ mỗi phút nên hội tụ sâu hơn rõ rệt.
3. **Vai trò và giới hạn của MILP**: `SCIP` giải được `38.1%` khả thi trong 60s và cung cấp cận dưới toán học tin cậy (`comp01 = 4.0`, `comp04 = 35.0`), trong khi `HIGHS` qua `pywraplp` chứng minh nhanh `comp11 = 0` (`7.29s`) nhưng kém ổn định hơn ở `comp01`. Điều này phù hợp với thực tế nghiên cứu CB-CTT: MILP mạnh về chứng minh cận dưới trên bài nhỏ/vừa hơn là tìm nghiệm nhanh trên bài lớn.
4. **Hạn chế & Hướng phát triển**: Bài toán hiện đánh giá theo công thức UD2 (chưa xét ràng buộc cứng theo phòng chuyên dụng của UD3/UD4). Hướng mở rộng tiếp theo là biên dịch trình chạy C++ gốc của *Ceschia et al. (2026)* làm mốc đối chiếu trực tiếp, và tích hợp cơ chế hybrid (khởi tạo bằng `LNS`/`Tabu` để warm-start cho `CP-SAT` chứng minh tối ưu nhanh hơn).

---

## 7. Tài liệu tham khảo

1. Ceschia, S., Da Ros, F., Di Gaspero, L., & Schaerf, A. (2026). *Revisiting local search for Curriculum-Based Course Timetabling*. Computers & Operations Research. Repository: `github.com/iolab-uniud/cb-ctt`.
2. Bonutti, A., De Cesco, F., Di Gaspero, L., & Schaerf, A. (2012). *Benchmarking curriculum-based course timetabling: formulations, data formats, instances, validation, visualization, and results*. Annals of Operations Research, 194(1), 59–70.
3. Boussemart, F., Hemery, F., Lecoutre, C., & Sais, L. (2004). *Boosting systematic search by weighting constraints*. ECAI 2004.
4. Lach, G., & Lübbecke, M. E. (2012). *Curriculum based course timetabling: new solutions to Udine benchmark instances*. Annals of Operations Research, 194(1), 255–272.
5. Perron, L., & Furnon, V. *Google OR-Tools (CP-SAT & Linear Solver SCIP/HiGHS)*.
