# Bộ chạy nghiên cứu CB-CTT / UD2 (2026)

Dữ liệu dùng chung nằm trong `data-collected/` ở gốc workspace. `dataset_paths.py` cài lại dữ liệu từ commit nguồn đã khóa vào gốc chung; Git sparse-checkout loại thư mục `instances/` khỏi cây mã nguồn trong `vendor/`.

Môi trường riêng cho bài [Revisiting local search for Curriculum-Based Course Timetabling](https://doi.org/10.1016/j.cor.2026.107621). Dùng nguyên mã C++ của [tác giả](https://github.com/iolab-uniud/cb-ctt), giữ nguyên giấy phép và thông tin tác giả trong `vendor/`. Các script bên ngoài là phần tích hợp của dự án IT3160.

## Thành phần

| Thành phần | Vai trò |
| --- | --- |
| GNU C++, C++17, GNU Make | Biên dịch solver chính thức với `-O3 -DENHANCED` |
| EasyLocal++ 3, nhánh `no_output` | Hill Climbing, Simulated Annealing và bộ khung tìm kiếm cục bộ |
| Boost.Program_options | Phân tích tham số chạy của solver |
| R và irace **4.2.0** | Chỉnh tham số ngoại tuyến như phiên bản được bài báo sử dụng |
| R6, codetools, compiler, data.table, fs, matrixStats, spacefillr, stats, utils, withr | Các phụ thuộc của irace; Rcpp là phụ thuộc bắc cầu |
| libuv, pkg-config | Biên dịch gói `fs` hiện hành |

`compiler`, `stats` và `utils` đi cùng R. Gói R còn lại được cài riêng trong `r-library/`, không thay đổi thư viện Python của ứng dụng. EasyLocal++ được dùng trực tiếp qua header theo Makefile của tác giả; solver này không cần chạy CMake của EasyLocal++, spdlog hoặc TBB.

Commit nguồn và checksum irace được khóa trong [sources.lock.json](sources.lock.json). Phiên bản gói thực tế, hệ điều hành, compiler và SHA-256 binary được ghi tại `build/environment.json`; phiên bản các gói R ở `build/r-packages.tsv`. Nội dung `vendor/`, file tải về, thư viện cài và kết quả chạy đều được Git bỏ qua; script và khóa nguồn được giữ trong repo.

## Cài trên Windows qua WSL

Đã có distro `Ubuntu-26.04` trên máy làm việc. Từ thư mục này:

```powershell
.\setup.ps1 -InstallSystemDependencies
```

Lệnh này cài các gói hệ thống vào distro WSL đã chọn bằng `apt`, tải đúng commit nguồn, biên dịch solver, cài irace và toàn bộ phụ thuộc bắt buộc. Có thể chỉ định distro khác bằng `-Distro Ubuntu-24.04`. Không tự cài hoặc thay distro WSL. Sau khi đã có gói hệ thống, dùng `.\setup.ps1` để kiểm tra/cài lại; `-WithoutTuning` chỉ dựng solver.

Trên Ubuntu trực tiếp:

```bash
sudo bash system-deps.sh
bash setup.sh
```

Bài báo đo trên Ubuntu 24.04/GCC 13.3. Máy hiện tại dùng Ubuntu 26.04/GCC 15.2; kết quả kiểm tra cài đặt không phải tái lập hiệu năng của bài báo. Không sử dụng trực tiếp giới hạn 192 giây hoặc bảng `virtual_timeout` để tuyên bố so sánh công bằng trên máy này.

## Chạy xếp lịch

Từ Windows PowerShell trong thư mục này:

```powershell
python run.py --instance comp/comp01.ectt --seed 0 --evaluations 10000
python run.py --instance comp/comp01.ectt --seed 1 --method time --seconds 10 --wall-limit 60
```

Trên Linux dùng `python3` với cùng tham số. Mỗi lần chạy tạo thư mục mới trong `data-collected/05-results/cbctt-2026/` ở gốc workspace; có thể chỉ định đường dẫn `--output` khác khi cần. Thư mục đầu ra đã tồn tại sẽ bị từ chối để không ghi đè kết quả.

`run.py` áp dụng bộ tham số tuned của bài: `T0=5.394`, `Tf=0.069`, `alpha=0.988`, `rho=0.133`, các bias `mwd=0.202`, `critical=0.122`, threshold `3`, `stability=0.146`, `swap=0.803`. Bản `ENHANCED` tự cố định capacity bias và adequate-room bias theo thiết kế cuối của tác giả.

Hai phương thức gốc: `BHC-KSA` theo số đánh giá và `BHC-KSAtb` theo thời gian. Cả hai khởi tạo bằng Hill Climbing rồi tối ưu bằng SA với LectureKick và các sampling bias. Mã nguồn khởi tạo có ngân sách riêng và có thể vượt thời gian yêu cầu của chế độ time; `--wall-limit` dùng lệnh Linux `timeout` để giới hạn toàn bộ tiến trình, bao gồm khởi tạo. Tiến trình bị dừng cứng không được coi là đã trả về nghiệm.

Mỗi thư mục kết quả có:

- `schedule.sol`: lịch theo định dạng của tác giả, `course room day period`, chỉ số ngày/tiết bắt đầu từ 0.
- `stdout.txt`, `stderr.txt`: đầu ra nguyên bản.
- `result.json`: seed, lệnh chạy, thời gian toàn bộ, checksum dữ liệu/binary và kết quả kiểm tra độc lập.

Bộ kiểm tra độc lập xác minh số buổi mỗi môn, xung đột phòng/giảng viên/curriculum, lịch không khả dụng và tính lại đủ bốn penalty UD2. `FEASIBLE` yêu cầu 0 vi phạm cứng và cost khớp số solver báo; không có tuyên bố tối ưu.

```powershell
python -m unittest discover -s tests -v
python validate_ud2.py ../../data-collected/08-cbctt-2026/instances/comp/comp01.ectt ../../data-collected/05-results/cbctt-2026/ten-lan-chay/schedule.sol
```

## Dữ liệu và phạm vi

Dữ liệu chính thức nằm tại `data-collected/08-cbctt-2026/instances/` ở gốc workspace: comp, test, DDS, Udine, EasyAcademy, Erlangen, Prishtina. Số file hiện có trong nguồn khóa là 76; đây không đồng nghĩa cả 76 được dùng trong đánh giá của bài. Bộ 996 instance tổng hợp dùng tuning không nằm trong kho tác giả đã tải; chưa tải hoặc tự thay thế bộ này.

Chuẩn **UD2** khác mô hình CSV trước đây của dự án: sức chứa phòng là ràng buộc mềm; curricula có thể giao nhau; bốn penalty có trọng số capacity=1, stability=1, minimum working days=5, isolated lectures=2. Các trường mở rộng `.ectt` như `ROOM_CONSTRAINTS`, giới hạn số buổi/ngày và double lectures không được mô hình UD2 của tác giả dùng. Do đó không tự chuyển `.ectt` sang CSV hoặc so trực tiếp cost với module so sánh cũ. Bộ chạy này tập trung tạo thời khóa biểu tuần, không có bài toán sửa lịch khi xảy ra sự cố.

irace đã được cài để có thể chỉnh tham số, nhưng không tự chạy hàng chục nghìn thí nghiệm tuning. Các gói được cài là phụ thuộc của phương pháp chính trong bài và irace; các solver chỉ được trích dẫn trong phần tổng quan không phải phụ thuộc cài đặt của mã tác giả.

Trong WSL/Linux, `bash irace.sh --version` kiểm tra phiên bản, `bash irace.sh --help` xem tùy chọn. Khi tuning cần tự thiết kế tập huấn luyện và target-runner; không dùng dữ liệu đánh giá cuối để chọn tham số.

Nguồn: [bài báo](https://www.sciencedirect.com/science/article/pii/S030505482600239X), [README tác giả](https://github.com/iolab-uniud/cb-ctt), [EasyLocal++](https://bitbucket.org/satt/easylocal-3/src/no_output/), [irace 4.2.0 tại CRAN](https://cran.r-project.org/src/contrib/Archive/irace/irace_4.2.0.tar.gz).
