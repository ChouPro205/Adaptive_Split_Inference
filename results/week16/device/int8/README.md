# Head s10 INT8 và bộ mã Rice trên dongle (tuần 16)

Hai phiên trên cùng một dongle, cấp điện từ USB laptop: chỉ chứng minh đúng từng byte và thời gian CPU, **không có số năng lượng**. Image `device/week16/int8_test`, công cụ `device/scripts/week16_int8.py`. Thời gian đo bằng DWT, 100 lượt, khóa ngắt, CPU 64 MHz.

| Phiên | Image | Head INT8, tham số trong Flash | Head INT8, tham số trong RAM | Mã Rice một nhịp |
|---|---|---|---|---|
| `lab-20261225-1` | `2efaf7b` | 294,68 ms (3,587 chu kỳ/MAC) | chưa có | chưa có |
| `lab-20261226-1` | `d4235ea` | 289,28 ms (3,521) | **228,79 ms (2,785)** | 0,726 ms, thân trung bình 160 B |

- Cả hai chế độ của head: 25/25 nhịp trùng 375/375 lớp với bản tham chiếu số nguyên của SV3, 200/200 nhịp ngẫu nhiên trùng.
- Bản RAM chép tham số của từng lớp tích chập sang RAM ngay trước khi chạy lớp đó (thời gian chép đã tính), nhanh hơn 21 % và tốn thêm 21.248 B RAM.
- Cùng mã head, hai image cho thời gian ở chế độ Flash lệch nhau 1,8 %. Trong một image, 100 lượt lệch dưới 0,02 %. Nguyên nhân chưa kiểm; có thể do vị trí mã và tham số trong Flash đổi. Vì vậy thời gian dùng cho bài phải lấy từ đúng image đo năng lượng.
- Bộ mã Rice: 28/28 vector, 7/7 khung I1 v2 r1 và 400/400 nhịp ngẫu nhiên trùng bản tham chiếu.
- Head FP32 (tuần 9): 377,7 ms, 4,6 chu kỳ/MAC.

`cdc.txt` là log console đầy đủ (`cdc.log` lúc đo). `summary.csv` sinh từ `check_int8.json` của từng phiên. `build_check.json` là kết quả kiểm tĩnh của image, `dfu.json` là biên nhận nạp.
