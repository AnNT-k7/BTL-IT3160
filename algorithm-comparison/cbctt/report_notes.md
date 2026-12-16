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
