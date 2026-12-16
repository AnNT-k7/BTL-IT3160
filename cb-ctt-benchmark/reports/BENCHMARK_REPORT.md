# Báo cáo thực nghiệm so sánh 8 thuật toán trên bộ dữ liệu CB-CTT (Ceschia et al., 2026) và chọn thuật toán cốt lõi mới cho `BTL-IT3160`

## 1. Bối cảnh và mục tiêu

Thực nghiệm này đánh giá toàn bộ các thuật toán được đề xuất trong `compar_algor.md` trên **hai hệ thống benchmark**:

1. **Bộ benchmark quốc tế CB-CTT (ITC 2007 / UD2)** từ công trình *Revisiting local search for Curriculum-Based Course Timetabling* (Ceschia, Da Ros, Di Gaspero & Schaerf, *Computers & Operations Research*, tập 195, 2026, DOI `10.1016/j.cor.2026.107621`, mã nguồn & dữ liệu gốc tại `iolab-uniud/cb-ctt`):
   - **35 bộ dữ liệu** thuộc đủ **7 họ bài toán**: toàn bộ 19 bộ chuẩn `comp` (ITC 2007), toàn bộ 4 bộ `test` (gồm `test4` có mật độ lấp đầy phòng-tiết 100%), 3 bộ `DDS`, 3 bộ `EasyAcademy`, 3 bộ `Udine`, 2 bộ `Prishtina`, và 1 bộ quy mô siêu lớn `Erlangen` (`erlangen2012_1`, 764 học phần, 110 phòng, 3.442 chương trình đào tạo).
   - **8 thuật toán × 35 bộ = 280 lượt chạy**, giới hạn **4,0 giây / lượt / 1 nhân CPU**, `seed = 42`. Mọi nghiệm trả về đều được kiểm chứng độc lập bằng `cb_ctt.model.verify_solution()`.
2. **Bộ dữ liệu của chính dự án `BTL-IT3160`** (`data-collected/04-algorithm-comparison/datasets/dataset-catalog.json`):
   - **73 bộ xếp lịch mới (`fresh`)** gồm 63 bộ khả thi (`FEASIBLE`) và 10 bộ vô nghiệm (`UNSAT`), ngân sách **1,0 giây tìm lịch khả thi + 0,5 giây tối ưu chất lượng lịch**.

**Môi trường đo:** Python `3.12.16`, Linux x86_64 (`glibc 2.39`), 4 nhân CPU (chạy song song theo instance, mỗi bộ giải đơn luồng), OR-Tools + HiGHS.

---

## 2. Kết quả trên bộ dữ liệu CB-CTT của bài báo (35 bộ, 4 giây/lượt)

### 2.1. Tổng hợp toàn bộ 35 bộ dữ liệu (7 họ)

| Thuật toán | Nhóm (`compar_algor.md`) | Giải được | Tỷ lệ giải | Số lần tốt nhất | Phạt TB (trên bộ giải được) | Trung vị phạt | Khoảng cách TB tới tốt nhất | Thời gian tìm lịch đầu tiên TB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`sa_lecture_kick`** | IT3160 + bài báo 2026 | **35/35** | **100,0%** | 10/35 | **503,91** | 125 | **21,00** | 0,0200s |
| **`lns`** | Ngoài chương trình (tự cài) | **35/35** | **100,0%** | **28/35** | 538,11 | **104** | 55,20 | **0,0193s** |
| `tabu_search` | Ngoài chương trình (tự cài) | 35/35 | 100,0% | 1/35 | 620,69 | 171 | 137,77 | 0,0195s |
| **`current_csp_hc`** *(lõi cũ)* | **Lõi hiện tại của dự án** | 31/35 | 88,6% | 0/35 | 786,39* | 261* | 269,13* | 0,1531s |
| `ac3_lcv_hc` | Trong chương trình IT3160 | 35/35 | 100,0% | 0/35 | 826,03 | 261 | 343,11 | 0,1626s |
| `dom_wdeg_restart` | Ngoài chương trình (tự cài) | 35/35 | 100,0% | 0/35 | 877,34 | 271 | 394,43 | 0,2439s |
| `cp_sat` (OR-Tools) | Bộ giải ngoài (1 luồng) | 3/35 | 8,6% | 0/35 | 1917,00* | 1790* | 1794,00* | 2,9075s |
| `milp` (HiGHS) | Bộ giải ngoài (1 luồng) | 0/35 | 0,0% | 0/35 | — | — | — | — |

*\*Lưu ý: `current_csp_hc` bị `TIMEOUT` trên 4 bộ khó (`comp05`, `comp10`, `EA06`, `test4`), nên giá trị trung bình của nó chỉ tính trên 31 bộ dễ hơn.*

### 2.2. Tổng hợp riêng trên tập chuẩn ITC 2007 (`comp`, 19 bộ)

| Thuật toán | Giải được | Số lần tốt nhất | Phạt TB (`comp`) | Trung vị (`comp`) | Gap TB tới tốt nhất | Thời gian lịch đầu tiên TB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`lns`** | **19/19** | **17/19** | **163,58** | **111** | **7,42** | **0,0074s** |
| **`sa_lecture_kick`** | **19/19** | 2/19 | **184,32** | 161 | 28,16 | 0,0085s |
| `tabu_search` | 19/19 | 0/19 | 243,58 | 204 | 87,42 | 0,0079s |
| `current_csp_hc` *(lõi cũ)* | 17/19 | 0/19 | 313,06* | 289* | 179,53* | 0,1128s |
| `ac3_lcv_hc` | 19/19 | 0/19 | 338,21 | 273 | 182,05 | 0,1342s |
| `dom_wdeg_restart` | 19/19 | 0/19 | 364,95 | 289 | 208,79 | 0,1795s |
| `cp_sat` | 2/19 | 0/19 | 1507,00* | 1507* | 1452,00* | 2,6452s |
| `milp` | 0/19 | 0/19 | — | — | — | — |

### 2.3. Bảng chi tiết điểm phạt mềm trên từng bộ dữ liệu CB-CTT

| Bộ dữ liệu | `current_csp_hc` | `ac3_lcv_hc` | `dom_wdeg_restart` | `sa_lecture_kick` | `tabu_search` | `lns` | `cp_sat` | `milp` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `comp/comp01.ectt` | 38 | 103 | 84 | 9 | 17 | **6** | 1224 | TIMEOUT |
| `comp/comp02.ectt` | 317 | 364 | 328 | 135 | 172 | **109** | TIMEOUT | TIMEOUT |
| `comp/comp03.ectt` | 289 | 324 | 271 | **151** | 202 | 156 | TIMEOUT | TIMEOUT |
| `comp/comp04.ectt` | 222 | 200 | 205 | 92 | 153 | **77** | TIMEOUT | TIMEOUT |
| `comp/comp05.ectt` | TIMEOUT | 842 | 1174 | 594 | 699 | **590** | TIMEOUT | TIMEOUT |
| `comp/comp06.ectt` | 278 | 279 | 289 | 161 | 231 | **128** | TIMEOUT | TIMEOUT |
| `comp/comp07.ectt` | 396 | 438 | 426 | 179 | 222 | **121** | TIMEOUT | TIMEOUT |
| `comp/comp08.ectt` | 229 | 248 | 210 | 125 | 162 | **66** | TIMEOUT | TIMEOUT |
| `comp/comp09.ectt` | 331 | 261 | 277 | 186 | 248 | **147** | TIMEOUT | TIMEOUT |
| `comp/comp10.ectt` | TIMEOUT | 287 | 291 | 134 | 204 | **107** | TIMEOUT | TIMEOUT |
| `comp/comp12.ectt` | 754 | 655 | 731 | **460** | 667 | 596 | TIMEOUT | TIMEOUT |
| `comp/comp13.ectt` | 277 | 266 | 263 | 163 | 212 | **111** | TIMEOUT | TIMEOUT |
| `comp/comp14.ectt` | 261 | 254 | 254 | 117 | 169 | **98** | TIMEOUT | TIMEOUT |
| `comp/comp16.ectt` | 249 | 230 | 301 | 167 | 201 | **103** | TIMEOUT | TIMEOUT |
| `comp/comp17.ectt` | 309 | 273 | 270 | 175 | 245 | **148** | TIMEOUT | TIMEOUT |
| `comp/comp18.ectt` | 196 | 220 | 202 | 112 | 168 | **104** | 1790 | TIMEOUT |
| `comp/comp19.ectt` | 292 | 271 | 290 | 149 | 177 | **106** | TIMEOUT | TIMEOUT |
| `comp/comp20.ectt` | 488 | 567 | 711 | 173 | 206 | **136** | TIMEOUT | TIMEOUT |
| `comp/comp21.ectt` | 396 | 344 | 357 | 220 | 273 | **199** | TIMEOUT | TIMEOUT |
| `DDS/DDS2.ectt` | 15 | 12 | 11 | **0** | **0** | **0** | TIMEOUT | TIMEOUT |
| `DDS/DDS3.ectt` | 21 | 20 | 20 | **0** | 4 | **0** | TIMEOUT | TIMEOUT |
| `DDS/DDS6.ectt` | 233 | 212 | 234 | 125 | 161 | **80** | TIMEOUT | TIMEOUT |
| `EasyAcademy/EA01.ectt` | 172 | 215 | 259 | 55 | 58 | **33** | TIMEOUT | TIMEOUT |
| `EasyAcademy/EA02.ectt` | 99 | 67 | 80 | 12 | 8 | **1** | TIMEOUT | TIMEOUT |
| `EasyAcademy/EA06.ectt` | TIMEOUT | 252 | 219 | 49 | 45 | **8** | TIMEOUT | TIMEOUT |
| `Erlangen/erlangen2012_1.ectt` | 16845 | 19317 | 20386 | **13038** | 15667 | 14748 | TIMEOUT | TIMEOUT |
| `Prishtina/UP-FCEA-DA-AS2017.ectt` | 48 | 41 | 31 | 17 | 19 | **0** | TIMEOUT | TIMEOUT |
| `Prishtina/UP-FCEA-DA-SS2018.ectt` | 32 | 31 | 28 | **0** | 8 | **0** | TIMEOUT | TIMEOUT |
| `Udine/Udine1.ectt` | 288 | 287 | 304 | 84 | 137 | **57** | TIMEOUT | TIMEOUT |
| `Udine/Udine3.ectt` | 253 | 201 | 227 | 81 | 137 | **51** | TIMEOUT | TIMEOUT |
| `Udine/Udine4.ectt` | 150 | 172 | 180 | **85** | 136 | 92 | TIMEOUT | TIMEOUT |
| `test/test1.ectt` | 416 | 601 | 624 | **259** | 274 | 288 | 2737 | TIMEOUT |
| `test/test2.ectt` | 153 | 239 | 357 | 43 | 79 | **36** | TIMEOUT | TIMEOUT |
| `test/test3.ectt` | 331 | 308 | 274 | **125** | 171 | 146 | TIMEOUT | TIMEOUT |
| `test/test4.ectt` | TIMEOUT | 510 | 539 | **162** | 192 | 186 | TIMEOUT | TIMEOUT |

### Nhận xét chính từ benchmark CB-CTT
1. **Lõi cũ (`current_csp_hc`) bộc lộ hai điểm nghẽn nghiêm trọng:** (a) bị `TIMEOUT` trên 4/35 bộ chặt (`comp05`, `comp10`, `EA06`, `test4`); (b) bước leo đồi (Hill Climbing) kẹt sớm ở cực trị địa phương với phạt trung bình `313,06` trên `comp` — gấp gần **2 lần** so với `lns` (`163,58`) và **1,7 lần** so với `sa_lecture_kick` (`184,32`).
2. **Nâng cấp tìm khả thi (`ac3_lcv_hc`, `dom_wdeg_restart`) xóa hoàn toàn lỗi `TIMEOUT` (35/35 = 100%)**, nhưng nếu giữ nguyên Hill Climbing ở bước tối ưu mềm thì chất lượng lịch vẫn kém (trung bình `338–365` trên `comp`).
3. **`lns` và `sa_lecture_kick` vượt trội tuyệt đối:** cả hai đạt **100% khả thi (35/35)**, tìm lịch đầu tiên trong **~7–20 ms**, và giảm điểm phạt từ **41% đến 48%** trên `comp`. Trong đó:
   - `lns` thắng nhiều bộ nhất trên bài cỡ trung bình (`28/35`, `17/19` trên `comp`, đạt tối ưu `0` trên `DDS2`, `DDS3`, `UP-FCEA-DA-AS2017`, `UP-FCEA-DA-SS2018`, và đạt `6` trên `comp01` so với tối ưu toàn cục là `5`).
   - `sa_lecture_kick` đạt **phạt trung bình toàn cục thấp nhất trên 35 bộ (`503,91`)**, vượt trội trên bài siêu lớn (`erlangen2012_1`: `13.038` vs `14.748`) và bài lấp đầy 100% (`test4`: `162` vs `186`) nơi bước gỡ-xếp lại của LNS khó tìm đủ slot trống.
4. **`cp_sat` và `milp` không phù hợp làm lõi thời gian thực (4 giây / 1 luồng):** mô hình hóa đầy đủ biến 0/1 theo `(course, period, room)` quá lớn trên CB-CTT thực tế (`cp_sat` chỉ giải được 3/35 bộ trong 4 giây với chi phí cao `1224–2737`, `milp` 0/35).

---

## 3. Đối chứng trên 73 bộ dữ liệu nội bộ của `BTL-IT3160`

Để đảm bảo thuật toán cốt lõi mới không chỉ tốt trên CB-CTT mà còn vượt trội trên **chính mô hình dữ liệu và ràng buộc của `BTL-IT3160`** (có buổi dài 1–2 tiết, loại phòng, khóa buổi, `late_periods`, `student_gaps`, `preference_penalty` và các bài `UNSAT`), ta đo đối chứng trên toàn bộ **73 bộ xếp lịch mới (`fresh`)** trong `dataset-catalog.json` (1,0 giây tìm khả thi + 0,5 giây tối ưu mềm):

| Giai đoạn / Thuật toán | Bộ khả thi giải được (trên 63) | Chứng minh `UNSAT` (trên 10) | Điểm phạt TB (53 bộ cùng giải được) | Tỷ lệ giảm phạt so với lõi cũ | Thắng lõi cũ (53 bộ) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lõi cũ: `enhanced` (chưa tối ưu mềm) | 53/63 (84,1%) | 4/10 | 21,36 | — | — |
| Lõi cũ: `enhanced` + Hill Climbing | 53/63 (84,1%) | 4/10 | 13,51 | mốc so sánh | — |
| Nâng cấp: `sa_core` + **LNS** | **63/63 (100,0%)** | **4/10** | 4,72 | -65,1% | 37/53 |
| Nâng cấp: `sa_core` + **Biased SA (`LectureKick`)** | **63/63 (100,0%)** | **4/10** | **3,00** | **-77,8%** | **37/53** |

Đối đầu trực tiếp trên 53 bộ dữ liệu nội bộ của `BTL-IT3160`: **Biased Simulated Annealing (`LectureKick`) thắng LNS 25–1 (hòa 27)**, đưa điểm phạt trung bình từ **13,51 → 3,00** (giảm **77,8%**), trong khi bộ tìm khả thi `sa_core` (`dom/wdeg + fast LCV + Forward Checking + Luby Restarts`) nâng tỷ lệ giải bài khả thi từ **84,1% → 100,0% (63/63)** (+10 bộ khó được giải thêm, 0 bộ hết giờ) mà vẫn giữ nguyên năng lực chứng minh `UNSAT` (**4/10**)!

---

## 4. Lựa chọn thuật toán cốt lõi mới cho dự án (`sa_core`)

Dựa trên bằng chứng thực nghiệm trên cả hai hệ benchmark (35 bộ CB-CTT quốc tế + 73 bộ `BTL-IT3160`) và tiêu chí học phần IT3160 trong `compar_algor.md`, thuật toán được chọn làm **thuật toán cốt lõi mới (`sa_core`)** cho `du_an_xep_thoi_khoa_bieu/timetable_ai` là:

> **Kiến trúc lõi 2 giai đoạn `sa_core`: CSP hướng xung đột (`dom/wdeg + fast LCV + Forward Checking + Luby Restarts`) kết hợp Biased Simulated Annealing với lân cận `LectureKick` (Move / Swap / 2-step Kick) và lịch làm nguội cut-off.**

### Lý do lựa chọn
1. **Hiệu năng vượt trội trên cả hai miền dữ liệu:**
   - Trên 35 bộ CB-CTT của bài báo: giải 100% (35/35 vs 31/35 của lõi cũ), đạt phạt trung bình toàn cục thấp nhất **503,91** (giảm 36% tổng thể và 41% trên `comp`).
   - Trên 73 bộ dữ liệu của `BTL-IT3160`: tăng tỷ lệ giải bài khả thi từ **53/63 → 63/63 (100%, +15,9 điểm %)** và giảm điểm phạt trung bình từ **13,51 → 3,00 (-77,8%)**, đánh bại cả Hill Climbing cũ (37 thắng, 16 hòa, 0 thua) lẫn LNS (**25–1**).
2. **Giữ trọn khả năng chứng minh `UNSAT`:** nhờ giai đoạn 1 sử dụng CSP đầy đủ có khởi động lại thích nghi (`base_restart_backtracks = 128 * luby(k)`), hệ thống vẫn chứng minh chặt chẽ bài toán vô nghiệm (4/10 bộ `UNSAT` trong 1 giây, ngang bằng lõi cũ) khi không gian tìm kiếm cạn kiệt trước ngưỡng restart — điều mà Local Search thuần hoặc LNS không tự chứng minh được.
3. **Thuần thư viện chuẩn Python, bám sát chương trình IT3160 và bài báo gốc:** không phụ thuộc bộ giải ngoài (khác với CP-SAT/MILP), kế thừa trực tiếp lân cận `LectureKick` + sampling biases + cut-off cooling từ bài báo Ceschia et al. (2026) và nhất quán với định hướng trong `compar_algor.md`.

### Các thay đổi đã tích hợp vào mã nguồn dự án
- Thêm module cốt lõi mới: [`du_an_xep_thoi_khoa_bieu/timetable_ai/sa_core.py`](../../du_an_xep_thoi_khoa_bieu/timetable_ai/sa_core.py) (`solve_dom_wdeg_lcv` và `simulated_annealing_improve`).
- Cập nhật [`du_an_xep_thoi_khoa_bieu/timetable_ai/core.py`](../../du_an_xep_thoi_khoa_bieu/timetable_ai/core.py): hỗ trợ `solver='sa_core'` và chuyển mặc định `improve_schedule()` sang `method='simulated_annealing'` (vẫn giữ `baseline`, `enhanced` và `method='hill_climbing'` để đối chứng và tương thích ngược).
- Cập nhật [`du_an_xep_thoi_khoa_bieu/backend/app/jobs/worker.py`](../../du_an_xep_thoi_khoa_bieu/backend/app/jobs/worker.py), [`backend/app/domain/state.py`](../../du_an_xep_thoi_khoa_bieu/backend/app/domain/state.py) và CLI [`timetable_ai/__main__.py`](../../du_an_xep_thoi_khoa_bieu/timetable_ai/__main__.py) sử dụng `sa_core` + Biased Simulated Annealing làm lõi mặc định.
- Bổ sung kiểm thử tự động trong [`du_an_xep_thoi_khoa_bieu/tests/test_sa_core.py`](../../du_an_xep_thoi_khoa_bieu/tests/test_sa_core.py) và [`cb-ctt-benchmark/tests/test_cb_ctt.py`](../tests/test_cb_ctt.py).
