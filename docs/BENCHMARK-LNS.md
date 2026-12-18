# Benchmark: thuật toán cũ vs LNS trên dữ liệu CB-CTT

Số liệu lấy nguyên từ thử nghiệm của nhóm trong [`python-comparison/`](../python-comparison/):
báo cáo đầy đủ ở `python-comparison/results/final_report/report.md`, số liệu thô ở `results/tier1`, `results/tier2`,
`results/tight`. Tài liệu này chỉ trích và tóm tắt; không có lượt chạy mới.

> Benchmark trước đây (đo trên các bộ mẫu tự sinh và `suite-v1`) đã bị bỏ cùng với dữ liệu đó ngày 18/12/2026.

## Thiết lập

- **Dữ liệu:** 21 bộ `comp` của ITC-2007, mô hình UD2. 19 bộ lấy từ repo của bài *Revisiting local search for
  Curriculum-Based Course Timetabling* (C&OR 2026, `iolab-uniud/cb-ctt`). `comp11`, `comp15` không có trong repo đó nên
  thử nghiệm lấy từ `banbara/teaspoon`.
- **Tier 1:** 60 s/lượt; bộ giải có ngẫu nhiên chạy 3 seed. **Tier 2:** 6 bộ đại diện, 180 s/lượt.
- **Chi phí:** điểm phạt mềm UD2 do `cb_ctt/evaluator.py` chấm lại; thấp hơn là tốt hơn.
- **Thuật toán cũ** = `current_with_local_improvement` ("Ours: core + local improvement"): quay lui MRV + degree +
  forward checking của lõi cũ, rồi cải thiện cục bộ. `current_feasibility` là riêng phần quay lui.
- **LNS** = `lns` (LNS cổ điển: gỡ ngẫu nhiên 15 %, sửa tham lam, chỉ nhận lời giải không tệ hơn) và `alns` (ALNS:
  4 phép phá, 3 phép sửa, trọng số thích nghi, chấp nhận kiểu luyện kim). Cả hai là cài đặt Python trong
  `python-comparison/ta_py/`, **không phải** lõi `timetable_ai/lns` của ứng dụng; chúng cùng họ thuật toán và được dùng làm
  bằng chứng cho việc chuyển lõi sang LNS.

## Tier 1 (21 bộ comp, 60 s)

| Cấu hình | Lượt | Có lịch | Chi phí tốt nhất TB | Hạng TB | Thời gian tới lịch đầu (trung vị) |
|---|---|---|---|---|---|
| Cũ: quay lui MRV+degree+FC | 21 | 81,0 % | 5870,35 | 10,83 | 7,16 s |
| Cũ: quay lui + cải thiện cục bộ | 21 | 81,0 % | 5803,76 | 9,48 | 9,02 s |
| LNS (cổ điển) | 63 | **100 %** | **123,76** | **1,43** | **0,02 s** |
| ALNS | 63 | **100 %** | 143,52 | 2,57 | 0,06 s |
| Tabu (tham chiếu) | 63 | 100 % | 131,29 | 2,00 | 0,05 s |

Kiểm định Wilcoxon theo cặp (n = 21): LNS thắng thuật toán cũ 21/21 bộ (p ≈ 1e-6); ALNS cũng thắng 21/21 (p ≈ 1e-6).
Giữa hai biến thể LNS, LNS cổ điển thắng ALNS 16 bộ, thua 4, hòa 1 (p ≈ 0,004).

### Chi phí tốt nhất theo bộ

`—` = không có lịch trong 60 s. Cột `ref_best` giữ nguyên như trong báo cáo gốc.

| Bộ | ref_best | Cũ: quay lui | Cũ: + cải thiện | LNS | ALNS | Tabu |
|---|---|---|---|---|---|---|
| comp01 | 5 | — | — | 6 | 6 | 6 |
| comp02 | 36 | 9863 | 9671 | 118 | 114 | 115 |
| comp03 | 66 | 7417 | 7350 | 129 | 128 | 114 |
| comp04 | 37 | 5423 | 5409 | 61 | 73 | 80 |
| comp05 | 305 | — | — | 434 | 404 | 392 |
| comp06 | 40 | 7346 | 7164 | 100 | 125 | 108 |
| comp07 | 14 | — | — | 90 | 112 | 93 |
| comp08 | 56 | 5055 | 5027 | 56 | 92 | 74 |
| comp09 | 124 | 5182 | 5175 | 124 | 177 | 158 |
| comp10 | 71 | 5762 | 5760 | 71 | 103 | 92 |
| comp11 | 0 | 1642 | 1468 | 0 | 0 | 0 |
| comp12 | 408 | 3475 | 3286 | 408 | 452 | 438 |
| comp13 | 97 | 6593 | 6590 | 97 | 127 | 104 |
| comp14 | 88 | 4803 | 4798 | 88 | 98 | 94 |
| comp15 | 123 | 7417 | 7355 | 125 | 150 | 123 |
| comp16 | 90 | — | — | 90 | 103 | 99 |
| comp17 | 140 | 5982 | 5894 | 140 | 152 | 144 |
| comp18 | 101 | 1495 | 1400 | 106 | 101 | 125 |
| comp19 | 101 | 6987 | 6976 | 101 | 145 | 108 |
| comp20 | 103 | 9168 | 9158 | 103 | 156 | 123 |
| comp21 | 152 | 6186 | 6183 | 152 | 196 | 167 |

## Tier 2 (6 bộ, 180 s)

Tốt nhất (trung vị) trên 3 seed; `TIMEOUT` = không có lịch.

| Bộ | ref_best | Cũ: + cải thiện | LNS | ALNS |
|---|---|---|---|---|
| comp01 | 5 | TIMEOUT | 5 (5) | 5 (7) |
| comp02 | 36 | 9510 | 117 (130) | 98 (109) |
| comp04 | 37 | 5407 | 55 (59) | 55 (61) |
| comp05 | 305 | TIMEOUT | 416 (455) | 359 (381) |
| comp07 | 14 | TIMEOUT | 68 (70) | 75 (87) |
| comp11 | 0 | 1468 | 0 (0) | 0 (0) |

Có thêm thời gian, thuật toán cũ vẫn không ra lịch ở 3/6 bộ; ở comp02 và comp04 chi phí của nó gấp khoảng 80–100 lần LNS.

## Bộ thu hẹp (`tight`)

Đợt `tight` (30 s, dừng ở lịch đầu) chỉ so `csp_period_mrv` với `dom_wdeg`, không chạy thuật toán cũ hay LNS. Kết quả
dùng để chọn mẫu vô nghiệm cho web: `comp05_tight_p5` được `csp_period_mrv` chứng minh vô nghiệm; `comp18_tight_r4` hết
giờ ở cả hai bộ giải (nguồn của biến thể ghi là vô nghiệm).

## Kết luận và giới hạn

- Trên dữ liệu của bài báo, họ LNS ra lịch ở mọi bộ và chi phí thấp hơn thuật toán cũ hàng chục lần; thuật toán cũ hết
  giờ ở 4/21 bộ. Đây là lý do lõi ứng dụng chuyển sang LNS và gỡ thuật toán cũ.
- Thử nghiệm đo các cài đặt LNS/ALNS của `python-comparison`, không đo trực tiếp `timetable_ai/lns`. Tính đúng đắn của lõi
  ứng dụng được kiểm bằng test (`tests/test_lns.py`: comp01, test1 của bài báo; so sánh với lời giải chính xác trên bộ nhỏ;
  kiểm tra lại mọi lịch bằng validator độc lập).
