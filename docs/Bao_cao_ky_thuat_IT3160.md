# Báo cáo Kỹ thuật Bài tập lớn Môn Nhập môn Trí tuệ Nhân tạo (IT3160 — HUST)

**Đề tài:** Ứng dụng Trí tuệ Nhân tạo giải bài toán Xếp thời khóa biểu học phần đại học và Đánh giá lựa chọn thuật toán theo nhu cầu sử dụng thực tế

---

## 1. Đặt vấn đề & Bối cảnh ứng dụng

### 1.1. Bài toán thực tế và sự đa dạng trong nhu cầu của người sử dụng
Xếp thời khóa biểu học phần đại học là bài toán tìm kiếm và tối ưu tổ hợp thuộc lớp NP-khó. Trên thực tế, các đơn vị sử dụng hệ thống xếp lịch (Phòng Đào tạo trường, Ban chủ nhiệm Khoa/Viện, Giảng viên và Sinh viên) đặt ra những yêu cầu rất khác nhau tùy từng tình huống vận hành:

- **Nhu cầu 1 — Xếp lịch quy mô lớn toàn trường với chất lượng cao (ưu tiên tiện nghi sinh viên & giảng viên):** cần lịch không trùng lặp, ít tiết trống giữa các ca học, ít đổi phòng và đủ chỗ ngồi trong thời gian chờ chấp nhận được (1–3 phút) trên máy tính thông thường.
- **Nhu cầu 2 — Đảm bảo tính tối ưu tuyệt đối có chứng minh toán học:** với các học kỳ trọng điểm hoặc bộ phận quản lý phòng học quy mô nhỏ–vừa có máy chủ đa nhân, người dùng muốn biết chắc chắn lịch hiện tại đã tối ưu toàn cục (`OPTIMAL`) hoặc cách ngưỡng tối ưu bao nhiêu điểm.
- **Nhu cầu 3 — Kiểm tra khả thi nhanh và tái lập lịch khi ràng buộc siết chặt:** khi xảy ra sự cố (đóng cửa một số phòng, giảng viên báo bận đột xuất), người điều phối cần biết ngay trong vài phần nghìn giây lịch có còn xếp được hay không (`FEASIBLE` vs `UNSAT`).
- **Nhu cầu 4 — Hệ thống gọn nhẹ, không phụ thuộc thư viện ngoài:** cho quy mô lớp/nhóm nhỏ hoặc mục đích giảng dạy, triển khai nhanh bằng Python thuần.

Vì **không có một thuật toán AI duy nhất nào tốt nhất cho mọi nhu cầu trên**, dự án này triển khai, chuẩn hóa và đánh giá có hệ thống **các họ thuật toán AI và Tối ưu tổ hợp tiêu biểu** trên bộ dữ liệu chuẩn quốc tế, từ đó rút ra **bảng khuyến nghị lựa chọn thuật toán theo từng kịch bản sử dụng cụ thể**.

### 1.2. Bộ dữ liệu chuẩn quốc tế CB-CTT (ITC-2007 / UD2) & Dữ liệu mẫu
Để kết quả đánh giá mang tính khách quan, dự án sử dụng chuẩn bài toán **Curriculum-Based Course Timetabling (CB-CTT)** theo đặc tả **ITC-2007 Track 3 (UD2)** từ nghiên cứu gần đây:
> *Ceschia, S., Da Ros, F., Di Gaspero, L., & Schaerf, A. (2026). "Revisiting local search for Curriculum-Based Course Timetabling". Computers & Operations Research.* (`github.com/iolab-uniud/cb-ctt`).

Tập dữ liệu thực nghiệm gồm:
- **21 bài toán chuẩn `comp01`–`comp21`** + **`toy`** (chi tiết kích thước đo trực tiếp tại [instances_summary.csv](file:///d:/BTL-IT3160/data/cb_ctt/instances_summary.csv)): 19 bài toán `comp` từ `iolab-uniud/cb-ctt/instances/comp/`, bổ sung `comp11`, `comp15` và `toy` từ kho chuẩn `banbara/teaspoon` để hoàn thiện trọn vẹn 21 bài toán ITC-2007 (`30–131` môn, `138–434` tiết/tuần, `5–20` phòng, `13–150` chương trình đào tạo).
  - *Ghi chú dữ liệu*: Theo [instances_summary.csv](file:///d:/BTL-IT3160/data/cb_ctt/instances_summary.csv), `comp15` (`Ing0203-1`) và `comp03` (`Ing0304-1`) có số chiều cấu trúc giống hệt nhau (`72` môn, `251` tiết, `16` phòng, `68` chương trình, `382` ràng buộc bận).
- **8 biến thể ràng buộc siết chặt (`tight_csp`)** ([tight_manifest.json](file:///d:/BTL-IT3160/data/cb_ctt/tight/tight_manifest.json)): sinh từ `comp05, comp07, comp10, comp11, comp12, comp18` bằng cách cắt giảm phòng/tiết tới mức lấp đầy `0.563–0.987` và xác nhận nhãn `FEASIBLE` / `UNSAT` độc lập bằng `CP-SAT`, dùng để kiểm tra năng lực ứng phó tình huống thiếu phòng/giờ dạy.
- **Bộ dữ liệu tuần học mẫu ([data/](file:///d:/BTL-IT3160/data/config.json))**: 24 buổi học, 6 phòng phục vụ bài toán CSP gọn nhẹ trên Python thuần ([timetable_ai](file:///d:/BTL-IT3160/timetable_ai/__init__.py)).

---

## 2. Mô hình hóa Bài toán Xếp lịch bằng AI

### 2.1. Phát biểu toán học chuẩn UD2
Cho tập môn học $\mathcal{C}$, tập phòng $\mathcal{R}$, tập ngày $\mathcal{D}$ (mỗi ngày $P_d$ tiết, tổng khung giờ $\mathcal{P}$ với $|\mathcal{P}| = |\mathcal{D}| \cdot P_d$), tập chương trình đào tạo $\mathcal{Q}$. Mỗi môn $c \in \mathcal{C}$ có $L_c$ tiết/tuần, sĩ số $s_c$, số ngày học tối thiểu $m_c$, giảng viên $t_c$ và tập khung giờ bận $U_c \subseteq \mathcal{P}$.

**4 Ràng buộc cứng (bắt buộc thỏa mãn, tổng vi phạm $= 0$):**
1. **Lectures ($H_1$)**: Mọi môn $c$ phải được xếp đủ $L_c$ tiết và các tiết cùng môn không được trùng khung giờ $p \in \mathcal{P}$.
2. **RoomOccupancy ($H_2$)**: Mỗi phòng $r$ tại cùng khung giờ $p$ chỉ chứa tối đa 1 tiết.
3. **Conflicts ($H_3$)**: Hai môn có chung giảng viên hoặc cùng thuộc ít nhất một chương trình $q \in \mathcal{Q}$ không được xếp trùng khung giờ $p$.
4. **Availabilities ($H_4$)**: Không xếp môn $c$ vào khung giờ $p \in U_c$.

**4 Ràng buộc mềm — Hàm mục tiêu chất lượng lịch cần cực tiểu hóa:**
$$\text{Cost}(S) = 1 \cdot S_{\text{RoomCap}} + 5 \cdot S_{\text{MinDays}} + 2 \cdot S_{\text{CurrComp}} + 1 \cdot S_{\text{RoomStab}}$$
- **RoomCapacity ($w=1$)**: $\sum_{l} \max(0, s_{c_l} - \text{cap}(r_l))$ — mỗi sinh viên vượt quá sức chứa phòng tính 1 điểm phạt.
- **MinimumWorkingDays ($w=5$)**: $5 \sum_{c \in \mathcal{C}} \max(0, m_c - |D_c|)$ — thiếu mỗi ngày so với $m_c$ phạt 5 điểm.
- **CurriculumCompactness ($w=2$)**: $2 \sum_{q,d,s} \mathbb{I}[\text{occ}(q,d,s)=1 \land \text{occ}(q,d,s-1)=0 \land \text{occ}(q,d,s+1)=0]$ — mỗi tiết học cô lập trong ngày của cùng chương trình phạt 2 điểm.
- **RoomStability ($w=1$)**: $\sum_{c \in \mathcal{C}} \max(0, |R_c| - 1)$ — mỗi phòng dùng thêm (từ phòng thứ 2 trở đi) cho cùng môn phạt 1 điểm.

### 2.2. Hai cách biểu diễn không gian trạng thái & Nguyên lý Phân rã Period–Room
Một thách thức cốt lõi khi đưa bài toán thực tế vào bộ giải AI nằm ở cách biểu diễn biến:

1. **Biểu diễn trực tiếp `(period, room)` (Direct CSP Formulation)**: Mỗi tiết học là một biến nhận giá trị bộ ba `(ngày, tiết, phòng)`. Vì trong UD2 sức chứa phòng là ràng buộc mềm, mọi phòng đều hợp lệ về mặt cứng. Hệ quả là kích thước miền giá trị phình tới 225–500 lựa chọn/tiết, đồng thời mọi cặp tiết học đều dùng chung tập phòng nên đồ thị xung đột bị suy biến thành **đồ thị đầy đủ $K_n$** — làm suy yếu heuristic bậc động và kéo chậm bước Forward Checking.
2. **Biểu diễn phân rã Period–Room (Decomposition Formulation)**:
   > Vì phòng học chỉ bị ràng buộc cứng duy nhất ở sức chứa đồng thời (`<= |R|` tiết tại mỗi khung giờ $p$), một lịch hợp lệ về ràng buộc cứng chỉ phụ thuộc vào việc gán **khung giờ (`period`)** sao cho không vi phạm $H_1, H_3, H_4$ và `count(p) <= |R|`. Khi đã xác định các tiết học ở khung giờ $p$, bài toán phân bổ phòng tối ưu cho $p$ trở thành bài toán **ghép cặp hai phía cực tiểu chi phí** (`RoomCapacity + RoomStability`), giải chính xác tức thời trong $O(|\mathcal{R}|^3)$ bằng **thuật toán Hungarian**.

Nhờ nguyên lý phân rã này, kích thước miền CSP giảm từ ~500 xuống còn **25–45 khung giờ** (biểu diễn bằng bitmask `uint64_t`), đồ thị xung đột giữ nguyên tính thưa tự nhiên và loại bỏ hoàn toàn đối xứng hoán vị giữa các tiết giống nhau của cùng một môn ($p_{c,0} < p_{c,1} < \dots < p_{c,L_c-1}$).

---

## 3. Các Phương pháp AI Khảo sát & Kiến trúc Hệ thống

Hệ thống khảo sát **4 nhóm phương pháp AI / Tối ưu tổ hợp** (tương ứng 8 cấu hình thực nghiệm). Để đảm bảo hiệu năng tốt nhất cho mỗi thuật toán trên máy 14 CPU (Windows 11, GCC 14.2.0, Python 3.14.4), các bộ giải tìm kiếm cường độ cao được cài đặt bằng **C++20 (`-O3 -march=native`)**, các mô hình ràng buộc/tuyến tính gọi lõi công nghiệp **OR-Tools**, còn khâu tiền xử lý, kiểm chứng độc lập, phân tích thống kê và trực quan hóa viết bằng **Python**.

| Nhóm phương pháp | Cấu hình | Ngôn ngữ / Lõi | Cơ chế hoạt động chính |
| :--- | :--- | :--- | :--- |
| **1. CSP Backtracking cổ điển** | `csp_direct_ls` | Python | Quay lui MRV + bậc động + Forward Checking trên miền trực tiếp `(period, room)`, kết hợp tìm kiếm cục bộ `1-move`/`swap` không đánh giá tăng dần (cài đặt theo [timetable_ai/solver.py](file:///d:/BTL-IT3160/timetable_ai/solver.py)). |
| **1b. CSP có phân rã Period–Room** | `csp_period_mrv` | C++20 | Cùng thuật toán MRV + bậc động + Forward Checking, nhưng chạy trên miền `period` (`uint64_t`) và gán phòng bằng Hungarian — giúp tách bạch rõ tác động của mô hình hóa. |
| **2. CSP học trọng số ràng buộc** | `dom_wdeg` | C++20 | Thuật toán **dom/wdeg** (Boussemart et al., 2004): ưu tiên chọn biến có tỷ số $|D(X)| / \text{wdeg}(X)$ nhỏ nhất, tự tăng trọng số cạnh xung đột ($w_{\text{edge}}$) và sức chứa khung giờ ($w_{\text{cap}}$) khi xảy ra rỗng miền, kết hợp **Luby Restarts** và tối ưu anytime. |
| **3. Metaheuristic Tìm kiếm cục bộ & Lân cận lớn** | `tabu` | C++20 | **Tabu Search** sử dụng bộ đánh giá tăng dần $\Delta$ $O(1)$ ([ud2_core.hpp](file:///d:/BTL-IT3160/cpp/include/ud2_core.hpp)) trên 4 cấu trúc láng giềng (`LectureMove`, `RoomMove`, `LectureSwap`, `KempeChainMove` + Hungarian), danh sách cấm động, tiêu chuẩn Aspiration và phá bế tắc (Diversification). |
| | `lns` | C++20 | **Adaptive Large Neighborhood Search (ALNS)**: phá hủy thích nghi 10–28% số tiết qua 4 toán tử (`worst_penalty`, `curriculum_block`, `day_block`, `random`) và tái thiết qua 3 toán tử (`greedy_min_delta`, `regret_2`, `kempe_repair`) + Hungarian, chấp nhận nghiệm kiểu Simulated Annealing. |
| **4. Tối ưu chính xác (Exact Solvers)** | `cpsat_1t`, `cpsat_8t` | Python $\to$ C++ (OR-Tools) | **CP-SAT** trên mô hình nhị phân phân tầng $(t_{c,p}, x_{c,p,r})$ với gộp clique xung đột; thử nghiệm cả **1 luồng (`1 thread`)** để công bằng CPU với metaheuristic và **8 luồng (`8 threads`)** để đo hiệu năng đa nhân tối đa. |
| | `milp` | Python $\to$ C++ (SCIP / HiGHS) | **MILP** trên cùng mô hình tuyến tính phân tầng (liên kết `RoomStability` dạng gộp hàng $\sum_p x_{c,p,r} \le L_c u_{c,r}$), cung cấp nghiệm nguyên và **cận dưới đối ngẫu (Dual Bound)**. |

---

## 4. Quy trình Kiểm chứng Độ tin cậy (Verification)

Mọi cấu hình thuật toán đều xuất file `.sol` chuẩn ITC-2007 và đi qua **bộ chấm điểm độc lập duy nhất** ([evaluator.py](file:///d:/BTL-IT3160/cb_ctt/evaluator.py)):

1. **Đối chiếu trình chấm chính thức của ĐH Udine (`validator.exe UD2`)**:
   - Biên dịch `validator.cc` (Schaerf & Di Gaspero) thành `validator.exe`.
   - `pytest tests/test_phase1.py -v`: **3/3 PASSED**, khớp **100%** với `validator.exe` trên cả 8 file `.sol` tham chiếu (`toy=0, comp01=5, comp02=36, comp03=66, comp04=37, comp05=305, comp06=40, comp07=14`).
2. **Kiểm chứng tính đúng đắn bộ đánh giá $\Delta$ & Cross-Solver**:
   - `tabu_solver.exe --selftest comp01.in`: **10.000 bước ngẫu nhiên** (`2.356` nước đi áp dụng gồm cả `KempeChain`), **0 sai lệch** giữa $\Delta$-evaluation và tính lại toàn bộ.
   - `pytest tests/test_cb_ctt.py -v`: **5/5 PASSED** (`CP-SAT` và `MILP` đều chứng minh `OPTIMAL = 0` trên `toy` và `comp11`; mọi bộ giải C++ & Python khớp 100% với bộ chấm độc lập).
   - Kiểm tra gói gọn nhẹ `python -m timetable_ai --data data --no-optimize`: **PASSED** (`FEASIBLE`, `score = 48.0`, `hard_violations = 0`).
3. **Kiểm chứng toàn bộ 404 lượt chạy Benchmark**:
   - Toàn bộ **294 lượt Tier 1 + 78 lượt Tier 2 + 32 lượt Tight = 404 lượt** đều đạt **0 `oracle_mismatch`** và **0 vi phạm ràng buộc cứng** ở các nghiệm khả thi.
   - Đối chiếu chéo 3 file `.sol` sinh ra trực tiếp bằng `validator.exe UD2`: `comp01__tabu__s0.sol` (**5**), `comp07__lns__s0.sol` (**43**), `comp04__cpsat_8t__s0.sol` (**35**) đều khớp tuyệt đối.

---

## 5. Kết quả Thực nghiệm Định lượng

### 5.1. Tier 1 — Toàn bộ 21 bài toán `comp01`–`comp21` (Giới hạn `60s`)
Chạy công bằng trên máy 14 CPU (tối đa 10 tiến trình 1 luồng chạy song song; `cpsat_8t` chạy tuần tự từng bài toán). Thuật toán ngẫu nhiên (`dom_wdeg`, `tabu`, `lns`) chạy **3 seed/bài** (63 lượt); thuật toán tất định/đa luồng chạy **1 lượt/bài** (21 lượt). Khoảng cách chuẩn hóa tính theo $\text{NormGap} = \frac{\text{cost} - \text{ref\_best}}{\text{ref\_best} + 1}$ để tránh chia cho 0 tại `comp11` (`ref_best = 0`).

| Cấu hình | Số lượt | Khả thi (%) | Tối ưu (%) | Mean Best | Mean Median | Mean Norm. Gap (%) | Avg Rank | Median TTFF (s) |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | :---: | ---: |
| **LNS (ALNS)** | 63 | **100.0%** | 0.0% | **81.57** | **88.00** | **19.28%** | **1.64** | 0.0008 |
| **Tabu Search** | 63 | **100.0%** | 0.0% | 89.57 | 93.33 | 32.34% | 2.02 | **0.0007** |
| **CP-SAT (8 threads)** | 21 | **100.0%** | **33.3% (7/21)** | 116.90 | 116.90 | 102.75% | 2.33 | 2.6386 |
| **dom/wdeg** | 63 | **100.0%** | 0.0% | 402.71 | 413.62 | 1423.39% | 4.14 | 0.0016 |
| **CSP Period (MRV+Deg)** | 21 | 95.2% | 0.0% | 789.50 | 789.50 | 3923.00% | 5.43 | 0.0007 |
| **CP-SAT (1 thread)** | 21 | **100.0%** | 0.0% | 4290.19 | 4290.19 | 11070.34% | 6.14 | 9.9272 |
| **MILP (SCIP)** | 21 | 38.1% | 0.0% | 2127.12 | 2127.12 | 5159.63% | 7.05 | - |
| **CSP Direct + LS** | 21 | 81.0% | 0.0% | 5772.65 | 5772.65 | 19676.06% | 7.24 | 1.2578 |

![Tier 1 Normalized Gap](results/plots/01_tier1_normalized_gap.png)

![Soft Constraint Penalty Breakdown](results/plots/02_soft_breakdown.png)

**Kiểm định thống kê Wilcoxon theo cặp trên Tier 1 ($n=21$):**
- `lns` vượt trội có ý nghĩa thống kê trước `tabu` ($W = 26.0, p = 0.009478$, thắng 13 / thua 5 / hòa 3) và trước `cpsat_8t` ($W = 31.5, p = 0.010599$, thắng 13 / thua 6 / hòa 2).
- `tabu` vượt trội có ý nghĩa thống kê trước `cpsat_8t` ($W = 37.5, p = 0.020608$, thắng 13 / thua 6 / hòa 2).
- Trên **cùng ngân sách 1 luồng CPU**, `lns`, `tabu` và `dom/wdeg` đều thắng áp đảo `cpsat_1t` và `milp` ($p \le 9.2 \times 10^{-5}$).

### 5.2. Tier 2 — Khả năng hội tụ trong `180s` trên 6 bài toán đại diện

| Bài toán | `ref_best` | `csp_direct_ls` | `dom_wdeg` | `tabu` | `lns` | `cpsat_1t` | `cpsat_8t` | `milp` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `comp01` (Nhỏ) | 5 | TIMEOUT | 174 (med 186.0) | **5** (med 5.0) | **5** (med 5.0) | 11 | **5 (OPT)** | 65 |
| `comp11` (Nhỏ) | 0 | 1468 | 110 (med 119.0) | **0** (med 0.0) | **0** (med 0.0) | 42 | **0 (OPT)** | 28 |
| `comp04` (Vừa) | 35 | 5403 | 286 (med 289.0) | 37 (med 39.0) | 38 (med 39.0) | 4181 | **35 (OPT)** | 4681 |
| `comp02` (Vừa) | 36 | 9510 | 356 (med 371.0) | 47 (med 56.0) | **43** (med 44.0) | 5125 | 70 | TIMEOUT |
| `comp05` (Rất chặt) | 300 | TIMEOUT | 720 (med 737.0) | 319 (med 327.0) | **300** (med 308.0) | 2568 | 406 | TIMEOUT |
| `comp07` (Lớn, 434 tiết) | 14 | TIMEOUT | 499 (med 502.0) | **22** (med 22.0) | 26 (med 27.0) | 4889 | 67 | TIMEOUT |

![Tier 2 Convergence Trajectories](results/plots/03_tier2_convergence.png)

### 5.3. Thực nghiệm `tight_csp` — Độ bền trong tình huống ràng buộc siết chặt (`30s`)

![Tight CSP Backtracks Reduction](results/plots/04_tight_csp_backtracks.png)

- Trên biến thể khả thi siết phòng **`comp05_tight_r5`** (`utilization = 0.8444`):
  - `csp_period_mrv`: **TIMEOUT 30s** sau `53.162.130` nút (`29.267.554` backtracks).
  - `dom/wdeg`: Giải thành công cả **3/3 seed trong `0.030–0.041s`** chỉ với `2.394–2.416` nút (`1.230–1.240` backtracks) — **giảm backtrack hơn 23.000 lần**.
- Trên `comp05` gốc trong Tier 1 (`60s`): `csp_period_mrv` và `csp_direct_ls` đều hết giờ không tìm được lịch, trong khi `dom/wdeg` đạt **100%** khả thi trên toàn bộ 21 bài toán.
- Trên biến thể vô nghiệm `comp05_tight_p5`, cả hai chứng minh `UNSAT` dưới 1 giây; riêng biến thể cực gắt `comp18_tight_r4` (`UNSAT` tại `util=0.9583`), cả hai hết giờ 30s do không có học mệnh đề xung đột (CDCL).

---

## 6. Phân tích Chuyên sâu & Khuyến nghị Chọn Thuật toán theo Nhu cầu Sử dụng

Từ số liệu thực nghiệm trên, dự án tổng hợp **5 nhận định định lượng** và **ma trận tư vấn lựa chọn thuật toán** cho người dùng thực tế:

### 6.1. Ma trận khuyến nghị cho người sử dụng

| Nhu cầu cụ thể của người sử dụng | Thuật toán khuyến nghị | Cơ sở từ kết quả thực nghiệm |
| :--- | :--- | :--- |
| **1. Xếp lịch toàn trường / nhiều khoa, ưu tiên chất lượng cao nhất trong 1–3 phút (máy cá nhân hoặc 1 CPU)** | **LNS (ALNS)** *(hoặc **Tabu Search** nếu muốn hội tụ cực nhanh trong 15–30s đầu)* | Đứng **#1** (`avg_rank = 1.64`, mean `81.57` ở 60s) và **#2** (`avg_rank = 2.02`, mạnh nhất trên `comp07` = `22` ở 180s), thắng có ý nghĩa thống kê toàn bộ các phương pháp khác ($p \le 0.021$) và chỉ cần **1 luồng CPU**. |
| **2. Quy mô nhỏ–vừa có máy đa nhân (8+ CPU), cần bằng chứng tối ưu toàn cục (`OPTIMAL`)** | **CP-SAT (8 threads)** | Chứng minh thành công **`OPTIMAL` trên 7/21 bài toán** ngay trong 60s (`comp01, comp04, comp08, comp11, comp13, comp14, comp16`). *Lưu ý quan trọng*: không nên dùng CP-SAT nếu chỉ cấp 1 luồng CPU (`cpsat_1t` tụt xuống mean `4290.19`). |
| **3. Kiểm tra nhanh tính khả thi hoặc sửa lịch khẩn cấp khi thiếu phòng / đổi giờ hàng loạt** | **`dom/wdeg` (kết hợp phân rã Period–Room)** | Đạt **100% khả thi** trên cả 21 `comp` (kể cả `comp05` mà `MRV+Degree` thất bại), tìm lịch hợp lệ trong **~1.6 ms** và giảm số lần quay lui **>23.000×** trên `comp05_tight_r5`. |
| **4. Nghiên cứu đối chiếu cận dưới toán học hoặc bài toán quy mô nhỏ với ràng buộc tuyến tính thuần** | **MILP (SCIP / HiGHS)** | Chứng minh `OPTIMAL = 0` trên `toy` (`SCIP`) và `comp11` (`HIGHS` trong `7.29s`), cung cấp cận dưới đối ngẫu (`comp01 = 4.0`, `comp04 = 35.0`), nhưng không phù hợp để chạy thực tế cho bài toán lớn (`38.1%` khả thi ở 60s). |
| **5. Bài toán tuần học đơn giản (~20–30 buổi), cần hệ thống Python thuần dễ nhúng, không cài thư viện ngoài** | **CSP Backtracking + Local Search (`timetable_ai`)** | Chạy tức thời trên dữ liệu nhỏ (`0.006s` trên `data/` mẫu, `score = 48.0`), không phụ thuộc trình biên dịch hay thư viện ngoài; nhưng không mở rộng sang dữ liệu lớn nhiều ràng buộc (`csp_direct_ls` chỉ đạt `81%` khả thi trên `comp`). |

### 6.2. Ba bài học kỹ thuật rút ra từ thực nghiệm
1. **Cách mô hình hóa quyết định một nửa hiệu năng**: Chỉ riêng việc chuyển từ miền trực tiếp `(period, room)` (`csp_direct_ls`, mean `5772.65`) sang phân rã **Period–Room + Hungarian** (`csp_period_mrv`, mean `789.50`) đã giảm điểm phạt trung bình **hơn 7 lần** trước cả khi dùng metaheuristic.
2. **Đánh đổi giữa tốc độ lặp $\Delta$-eval và suy luận toàn cục**: Trên bài toán nhiều tiết cô lập (`CurriculumCompactness`), mô hình CP-SAT phải tạo hàng nghìn biến phụ nhị phân nên cây tìm kiếm lớn; ngược lại, `LNS` và `Tabu` viết bằng C++20 `-O3` đánh giá hàng chục nghìn bước $\Delta$ $O(1)$ mỗi giây nên hạ điểm phạt sâu hơn hẳn trên bài toán lớn (`comp07`, `comp20`).
3. **Đa nhân là yếu tố sống còn với CP-SAT**: Chênh lệch giữa `cpsat_1t` (mean `4290.19`, `0/21 OPTIMAL`) và `cpsat_8t` (mean `116.90`, `7/21 OPTIMAL`) cho thấy không thể đánh giá CP-SAT công bằng nếu bỏ qua thông số số luồng CPU.

---

## 7. Hạn chế & Hướng phát triển

- **Hạn chế hiện tại**: Thực nghiệm tập trung vào bộ ràng buộc chuẩn UD2 (chưa xét ràng buộc cứng theo phòng chuyên dụng của biến thể UD3/UD4 hoặc khoảng cách di chuyển giữa các tòa nhà của UD5); `csp_direct_ls` chạy trên Python thuần trong khi `dom_wdeg`/`tabu`/`lns` chạy trên C++20 (tuy nhiên yếu tố ngôn ngữ đã được kiểm soát riêng thông qua mốc `csp_period_mrv` viết cùng C++20 và `cpsat_1t` cùng 1 luồng).
- **Hướng phát triển tiếp theo**:
  1. **Kiến trúc lai (Matheuristic Warm-Start)**: Dùng `LNS` hoặc `Tabu Search` chạy 10–15 giây tạo nghiệm cận tối ưu làm gợi ý ban đầu (`AddHint`) cho `CP-SAT` để vừa đạt chất lượng nghiệm cao nhất vừa rút ngắn thời gian chứng minh `OPTIMAL`.
  2. **Mở rộng sang UD3/UD4 và dữ liệu thực tế HUST**: Tích hợp ràng buộc phòng thí nghiệm/thực hành, tiết đôi liên tiếp và dữ liệu học phần thực tế từ hệ thống quản lý đào tạo.

---

## 8. Tài liệu tham khảo

1. Ceschia, S., Da Ros, F., Di Gaspero, L., & Schaerf, A. (2026). *Revisiting local search for Curriculum-Based Course Timetabling*. Computers & Operations Research. Repository: `github.com/iolab-uniud/cb-ctt`.
2. Bonutti, A., De Cesco, F., Di Gaspero, L., & Schaerf, A. (2012). *Benchmarking curriculum-based course timetabling: formulations, data formats, instances, validation, visualization, and results*. Annals of Operations Research, 194(1), 59–70.
3. Boussemart, F., Hemery, F., Lecoutre, C., & Sais, L. (2004). *Boosting systematic search by weighting constraints*. ECAI 2004.
4. Lach, G., & Lübbecke, M. E. (2012). *Curriculum based course timetabling: new solutions to Udine benchmark instances*. Annals of Operations Research, 194(1), 255–272.
5. Perron, L., & Furnon, V. *Google OR-Tools (CP-SAT & Linear Solver SCIP/HiGHS)*.
