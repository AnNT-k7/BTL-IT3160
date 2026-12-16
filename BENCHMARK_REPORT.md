# Báo cáo benchmark: CP-SAT, LNS, Tabu Search, dom/wdeg và MILP trên CB-CTT (ITC-2007)

> Tệp này được sinh bởi `python -m cbctt.make_report` (thư mục `algorithm-comparison`) từ `algorithm-comparison/cbctt/benchmark_results/results.csv`. Phần nhận xét lấy từ `algorithm-comparison/cbctt/report_notes.md`.

## 1. Thiết lập thí nghiệm

- **Bộ dữ liệu:** 21 instance ITC-2007 Track 3 (comp01–comp21), định dạng `.ctt`, lấy từ [Docheinstein/itc2007-cct](https://github.com/Docheinstein/itc2007-cct/tree/master/datasets), lưu tại `data-collected/05-cbctt-itc2007/instances/`.
- **Hàm đánh giá chung:** `cbctt/evaluator.py`, chuyển nguyên logic validator chính thức của ITC-2007 (công thức UD2). Mọi thuật toán chỉ trả về danh sách `(môn, phòng, tiết)` và **chỉ** được chấm bằng hàm này. Hàm đã được đối chiếu với 7 lời giải tham chiếu (comp01–comp07): khớp chính xác cả 7 giá trị.
  - Cứng (đếm số vi phạm): Lectures, Conflicts (cùng curriculum hoặc cùng giảng viên), Availability, RoomOccupancy.
  - Mềm (điểm phạt): RoomCapacity ×1, MinWorkingDays ×5, CurriculumCompactness (tiết bị cô lập) ×2, RoomStability ×1.
- **Giới hạn thời gian:** 120 giây thực cho mỗi lượt (instance × thuật toán), tính cả thời gian dựng mô hình; **1 luồng** cho mỗi solver; mỗi lượt chạy trong một tiến trình riêng, bị kill nếu vượt giới hạn + 60 giây.
- **Seed:** 0 (một lượt cho mỗi cặp instance × thuật toán).
- **Máy:** Intel Core i5-3470 (4 nhân, 3,2 GHz), 7,9 GB RAM, Windows 10, Python 3.11.4, OR-Tools 9.15 (CP-SAT), HiGHS 1.16 (MILP); 3 lượt chạy song song.
- **So sánh:** trước hết theo số vi phạm cứng, sau đó theo điểm phạt mềm (thứ tự từ điển). Chỉ lịch có 0 vi phạm cứng mới là lời giải hợp lệ.

## 2. Tổng hợp theo thuật toán

| Thuật toán | Lịch hợp lệ (hard = 0) | Tốt nhất (kể cả hòa) | Hạng trung bình ↓ | Tổng vi phạm cứng | Phạt mềm trung vị (lịch hợp lệ) | Thời gian chạy TB (s) | Thời điểm tìm ra lời giải cuối, trung vị (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| CP-SAT | 3/21 | 0 | 4.95 | 5491 (18 lượt không có lịch) | 317 | 120.1 | 118.3 |
| LNS | 20/21 | 0 | 2.29 | 1 | 288 | 119.9 | 117.2 |
| Tabu Search | 20/21 | 17 | 1.38 | 2 | 219.5 | 120.0 | 88.2 |
| dom/wdeg | 21/21 | 0 | 3.52 | 0 | 377 | 120.0 | 21.2 |
| MILP | 21/21 | 4 | 2.86 | 0 | 407 | 120.2 | — |

*Hạng:* với mỗi instance, xếp các thuật toán theo (vi phạm cứng, phạt mềm), đồng hạng nhận cùng hạng; sau đó lấy trung bình trên các instance. *Tổng vi phạm cứng* với lượt không có lịch được tính bằng số tiết chưa xếp (= tổng số tiết của instance).

## 3. Số vi phạm ràng buộc cứng

| Instance | CP-SAT | LNS | Tabu Search | dom/wdeg | MILP |
|---|---:|---:|---:|---:|---:|
| comp01 | **0** | **0** | **0** | **0** | **0** |
| comp02 | 283* | **0** | **0** | **0** | **0** |
| comp03 | 251* | **0** | **0** | **0** | **0** |
| comp04 | 286* | **0** | **0** | **0** | **0** |
| comp05 | 152* | 1 | 2 | **0** | **0** |
| comp06 | 361* | **0** | **0** | **0** | **0** |
| comp07 | 434* | **0** | **0** | **0** | **0** |
| comp08 | 324* | **0** | **0** | **0** | **0** |
| comp09 | 279* | **0** | **0** | **0** | **0** |
| comp10 | 370* | **0** | **0** | **0** | **0** |
| comp11 | **0** | **0** | **0** | **0** | **0** |
| comp12 | 218* | **0** | **0** | **0** | **0** |
| comp13 | 308* | **0** | **0** | **0** | **0** |
| comp14 | 275* | **0** | **0** | **0** | **0** |
| comp15 | 251* | **0** | **0** | **0** | **0** |
| comp16 | 366* | **0** | **0** | **0** | **0** |
| comp17 | 339* | **0** | **0** | **0** | **0** |
| comp18 | **0** | **0** | **0** | **0** | **0** |
| comp19 | 277* | **0** | **0** | **0** | **0** |
| comp20 | 390* | **0** | **0** | **0** | **0** |
| comp21 | 327* | **0** | **0** | **0** | **0** |

`*` = không trả về lịch nào trong thời gian cho phép (mọi tiết bị tính là chưa xếp).

## 4. Điểm phạt ràng buộc mềm

Giá trị trong ngoặc là phạt mềm của lịch **chưa hợp lệ** (còn vi phạm cứng), chỉ để tham khảo. **Đậm** = tốt nhất trong 5 thuật toán. Cột *Tham chiếu* là lời giải tốt nhất công bố kèm repo Docheinstein/itc2007-cct (Simulated Annealing, khoảng 1 giờ mỗi instance), được chấm lại bằng cùng hàm đánh giá.

| Instance | CP-SAT | LNS | Tabu Search | dom/wdeg | MILP | Tham chiếu |
|---|---:|---:|---:|---:|---:|---:|
| comp01 | 168 | 9 | 24 | 257 | **7** | 5 |
| comp02 | không có lịch | 497 | **228** | 425 | 329 | 36 |
| comp03 | không có lịch | 377 | **232** | 371 | 346 | 66 |
| comp04 | không có lịch | 253 | **158** | 345 | 358 | 37 |
| comp05 | không có lịch | (1029) | (605) | 1246 | **434** | 305 |
| comp06 | không có lịch | 311 | **241** | 514 | 435 | 40 |
| comp07 | không có lịch | 398 | **220** | 633 | 602 | 14 |
| comp08 | không có lịch | 212 | **148** | 369 | 347 | — |
| comp09 | không có lịch | 257 | **232** | 360 | 411 | — |
| comp10 | không có lịch | 351 | **195** | 408 | 407 | — |
| comp11 | 317 | 6 | 10 | 232 | **0** | — |
| comp12 | không có lịch | 706 | 607 | 872 | **517** | — |
| comp13 | không có lịch | 253 | **187** | 458 | 360 | — |
| comp14 | không có lịch | 246 | **160** | 377 | 416 | — |
| comp15 | không có lịch | 318 | **232** | 371 | 346 | — |
| comp16 | không có lịch | 265 | **201** | 374 | 467 | — |
| comp17 | không có lịch | 325 | **226** | 397 | 435 | — |
| comp18 | 1213 | 159 | **133** | 283 | 312 | — |
| comp19 | không có lịch | 237 | **219** | 368 | 329 | — |
| comp20 | không có lịch | 415 | **250** | 905 | 520 | — |
| comp21 | không có lịch | 384 | **244** | 417 | 450 | — |

## 5. Thời gian chạy

Mỗi ô là `thời gian chạy / thời điểm tìm ra lời giải cuối cùng` (giây). Thời gian chạy nhỏ hơn giới hạn nghĩa là thuật toán đã dừng sớm (chứng minh tối ưu hoặc vét cạn cây tìm kiếm). `—` = không có thông tin (MILP/HiGHS không báo thời điểm có lời giải cuối, hoặc không có lời giải).

| Instance | CP-SAT | LNS | Tabu Search | dom/wdeg | MILP |
|---|---:|---:|---:|---:|---:|
| comp01 | 120.0 / 118.3 | 119.9 / 114.1 | 120.0 / 21.2 | 120.0 / 31.5 | 120.0 / — |
| comp02 | 120.1 / — | 120.0 / 116.8 | 120.0 / 107.3 | 120.1 / 50.1 | 120.1 / — |
| comp03 | 120.1 / — | 119.9 / 116.2 | 120.0 / 42.5 | 120.0 / 2.7 | 120.1 / — |
| comp04 | 120.1 / — | 119.9 / 116.4 | 120.0 / 118.3 | 120.0 / 51.0 | 120.1 / — |
| comp05 | 120.0 / — | 119.9 / 119.9 | 120.0 / 119.1 | 120.1 / 75.5 | 120.1 / — |
| comp06 | 120.1 / — | 119.9 / 114.6 | 120.0 / 118.1 | 120.1 / 3.9 | 120.1 / — |
| comp07 | 120.1 / — | 120.0 / 113.7 | 120.0 / 73.9 | 120.0 / 20.6 | 120.2 / — |
| comp08 | 120.4 / — | 120.0 / 118.8 | 120.0 / 105.5 | 120.0 / 50.9 | 120.2 / — |
| comp09 | 120.1 / — | 119.9 / 119.9 | 120.0 / 100.5 | 120.0 / 21.2 | 120.1 / — |
| comp10 | 120.2 / — | 120.0 / 119.7 | 120.0 / 101.4 | 120.0 / 14.8 | 120.1 / — |
| comp11 | 120.2 / 119.6 | 119.9 / 94.9 | 120.0 / 21.0 | 120.0 / 15.7 | 120.0 / — |
| comp12 | 120.1 / — | 120.0 / 119.4 | 120.0 / 27.9 | 120.0 / 20.4 | 121.9 / — |
| comp13 | 120.2 / — | 119.9 / 119.9 | 120.0 / 55.6 | 120.0 / 49.2 | 120.1 / — |
| comp14 | 120.1 / — | 119.9 / 119.9 | 120.0 / 42.1 | 120.0 / 20.3 | 120.2 / — |
| comp15 | 120.1 / — | 119.9 / 116.4 | 120.0 / 40.7 | 120.0 / 2.8 | 120.1 / — |
| comp16 | 120.1 / — | 120.0 / 118.4 | 120.0 / 46.4 | 120.0 / 24.5 | 120.2 / — |
| comp17 | 120.1 / — | 119.9 / 116.3 | 120.0 / 101.0 | 120.1 / 25.3 | 120.1 / — |
| comp18 | 120.1 / 118.2 | 119.9 / 109.8 | 120.0 / 119.8 | 120.0 / 4.8 | 120.0 / — |
| comp19 | 120.1 / — | 119.9 / 119.4 | 120.0 / 107.2 | 120.0 / 7.5 | 120.1 / — |
| comp20 | 120.1 / — | 120.0 / 119.5 | 120.0 / 99.3 | 120.0 / 66.2 | 120.1 / — |
| comp21 | 120.1 / — | 120.0 / 117.7 | 120.0 / 77.1 | 120.0 / 90.7 | 120.1 / — |

## 6. Trạng thái trả về và cận dưới

| Instance | CP-SAT | LNS | Tabu Search | dom/wdeg | MILP | Cận dưới tốt nhất (CP-SAT/MILP) |
|---|---|---|---|---|---|---|
| comp01 | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 2 |
| comp02 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp03 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp04 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp05 | NO_SOLUTION | INCOMPLETE | INFEASIBLE | FEASIBLE | FEASIBLE | 19 |
| comp06 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp07 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp08 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp09 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp10 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp11 | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp12 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp13 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp14 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp15 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp16 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp17 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp18 | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp19 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp20 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |
| comp21 | NO_SOLUTION | FEASIBLE | FEASIBLE | FEASIBLE | FEASIBLE | 0 |

Cận dưới chỉ có ý nghĩa khi dương; giá trị 0 nghĩa là solver chưa chứng minh được gì hơn cận tầm thường.

## 7. Nhận xét

**Khả năng tìm lịch hợp lệ.** MILP (HiGHS) và dom/wdeg tìm được lịch hợp lệ trên cả 21/21 instance. LNS và Tabu Search đạt 20/21. Riêng comp05, instance chặt nhất với 139 curriculum cho 54 môn, cả hai vẫn còn lần lượt 1 và 2 vi phạm cứng. CP-SAT chạy 1 luồng trên toàn mô hình chỉ tìm được lịch cho 3/21 instance (comp01, comp11, comp18). Ở các instance còn lại, sau 120 giây nó không trả về lời giải nào.

**Chất lượng (phạt mềm).** Tabu Search tốt nhất trên 17/21 instance và có hạng trung bình tốt nhất (1,38). MILP tốt nhất trên 4 instance: comp01 (7, gần giá trị tham chiếu 5), comp05, comp11 (0, chắc chắn tối ưu vì phạt mềm không âm) và comp12. LNS đứng thứ hai về hạng trung bình (2,29). LNS rất mạnh trên các instance nhỏ (comp01: 9, comp11: 6) nhưng yếu dần khi mô hình lớn: comp07 có khoảng 57 nghìn biến, chỉ chạy được 48 vòng phá–sửa, và kích thước lân cận tự co từ 15 xuống 3 môn vì nhiều bài toán con không giải xong trong 3 giây. dom/wdeg tìm ra lịch hợp lệ rất nhanh, trung vị thời điểm tìm ra lời giải cuối là 21 giây. Nhưng nhánh cận của nó có cận dưới yếu (chỉ RoomCapacity, RoomStability và MinWorkingDays chắc chắn phải trả), nên phạt mềm cao nhất trong các thuật toán có lời giải.

**Khoảng cách tới lời giải tốt nhất đã biết.** Với comp02–comp07, lời giải tốt nhất của 5 thuật toán vẫn cao hơn 3–15 lần so với lời giải tham chiếu (ví dụ comp07: 220 so với 14). Nguyên nhân là ngân sách chênh lệch nhiều: 120 giây, Python, 1 luồng, so với khoảng 1 giờ Simulated Annealing viết bằng C++. Điều này khớp với kết luận của bài báo *Revisiting local search for Curriculum-Based Course Timetabling* (Ceschia, Da Ros, Di Gaspero, Schaerf, 2026): với CB-CTT, tìm kiếm cục bộ được thiết kế kỹ (Simulated Annealing trên lân cận LectureMove mở rộng) là cách tiếp cận cạnh tranh nhất. Trong benchmark này, phương pháp tìm kiếm cục bộ (Tabu) cũng thắng rõ rệt các phương pháp chính xác khi thời gian bị giới hạn.

**Cận dưới.** CP-SAT và MILP chỉ chứng minh được cận dưới dương trên comp01 (2) và comp05 (19). Với ngân sách này, không có instance nào (trừ comp11, có phạt bằng 0) được chứng minh tối ưu.

**CP-SAT 1 luồng và nhiều luồng.** Khi chạy với `num_workers = 1`, CP-SAT chỉ dùng một chiến lược tìm kiếm, không có danh mục heuristic sơ cấp (feasibility jump, LNS nội bộ) như khi chạy nhiều luồng. Thí nghiệm phụ ở mục 8 chạy lại với 4 luồng để tách hai yếu tố mô hình và cấu hình.

## 8. Thí nghiệm phụ: CP-SAT với 4 luồng (không thuộc bảng so sánh chính)

Lệnh chạy: `python -m cbctt.run_benchmark --instances comp02 comp07 comp12 --algorithms cpsat --threads 4 --jobs 1 --time-limit 120 --out cbctt/benchmark_results_supplementary/cpsat_4threads`. Mô hình, thời gian và hàm đánh giá giữ nguyên; chỉ khác là có 4 luồng và chạy một mình trên máy, tức dùng khoảng **4 lần CPU** so với các lượt trong bảng chính.

| Instance | CP-SAT 1 luồng | CP-SAT 4 luồng | Tốt nhất trong bảng chính (1 luồng) |
|---|---:|---:|---:|
| comp02 | không có lịch | 99 | 228 (Tabu) |
| comp07 | không có lịch | 268 | 220 (Tabu) |
| comp12 | không có lịch | 557 | 517 (MILP) |

Như vậy, việc CP-SAT thất bại trong bảng chính là do **cấu hình 1 luồng**, không phải do mô hình. Khi có đủ luồng, danh mục heuristic của CP-SAT tìm được lịch hợp lệ, và ở comp02 cho kết quả tốt hơn mọi thuật toán 1 luồng. Nếu tiêu chí công bằng là "cùng thời gian thực, mỗi thuật toán dùng hết máy" thay vì "cùng số luồng", thứ hạng của CP-SAT (và có thể của LNS, MILP) sẽ thay đổi. Có thể chạy lại bảng chính theo tiêu chí đó bằng `--threads 4 --jobs 1`.


## 9. Hạn chế và cách đọc kết quả

- **Một seed, 120 giây.** Mỗi cặp (instance, thuật toán) chỉ chạy một lần với seed 0. Các thuật toán ngẫu nhiên (Tabu, LNS, dom/wdeg sau restart) có thể dao động; nên chạy thêm `--seeds 0 1 2 3 4` và báo cáo trung vị trước khi rút kết luận thống kê. Chuẩn ITC-2007 dùng khoảng 5–6 phút cho mỗi instance (`--time-limit 330`).
- **Ngôn ngữ cài đặt.** Tabu, dom/wdeg và phần điều khiển của LNS viết bằng Python thuần. CP-SAT và HiGHS là thư viện C++. Vì vậy so sánh này đo *thuật toán + cài đặt* trên cùng ngân sách thời gian thực, không phải hiệu năng lý thuyết của thuật toán.
- **3 lượt chạy song song trên 4 nhân.** Các lượt chạy có tranh chấp bộ nhớ đệm và băng thông, nhưng mọi thuật toán đều chịu như nhau.
- **Bài báo tham chiếu.** Trang ScienceDirect của bài báo trả về lỗi 403 nên không đọc được toàn văn. Báo cáo chỉ dựa vào tóm tắt công khai (kho air.uniud.it). Benchmark này **không** tái hiện thuật toán Simulated Annealing của bài báo. Nó so sánh 5 thuật toán được yêu cầu trên cùng bộ dữ liệu và cùng hàm đánh giá UD2.
- **Bộ dữ liệu mở rộng.** Chỉ comp01–comp21 được chạy. Các bộ mở rộng (DDS, Udine, EA, Erlangen…) cùng định dạng `.ctt` chạy được bằng `--instances-dir`, nhưng chưa có trong repo.
- **Cột tham chiếu** chỉ có cho comp01–comp07, là các lời giải công bố kèm repo nguồn dữ liệu, không phải giá trị tốt nhất đã biết của cộng đồng. Ví dụ, chính README của repo ghi nhận người thắng ITC-2007 đạt 35 ở comp04 và 298 ở comp05, tốt hơn các giá trị 37 và 305 trong cột này.

## 10. Chạy lại

```bash
python -m pip install -r algorithm-comparison/cbctt/requirements.txt
cd algorithm-comparison
python -m unittest discover -s cbctt/tests -t . -v
python -m cbctt.run_benchmark --time-limit 120 --jobs 3 --force
python -m cbctt.make_report
```

Số liệu thô: `algorithm-comparison/cbctt/benchmark_results/results.csv` (mỗi lượt một dòng: số vi phạm cứng theo từng loại, phạt mềm theo từng loại, thời gian chạy, thời điểm tìm ra lời giải cuối, cận dưới, trạng thái) và `runs/*.json`. Lời giải: `solutions/*.sol` (định dạng ITC, chấm lại được bằng validator chính thức).
