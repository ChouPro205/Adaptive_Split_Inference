# Controller DPP bản C trên dongle (tuần 16)

Phát lại trên dongle toàn bộ quyết định của 12 lượt mô phỏng (LUT `g5-early-r0`, seed dev 1 và 2, kịch bản K1, K2, K3, hai bộ tham số V và κ), so với bản Python float32. Cấp điện từ USB laptop: chỉ chứng minh trùng quyết định và thời gian CPU, **không có số năng lượng đo**. Image `device/week16/ctrl_test`, công cụ `device/scripts/week16_ctrl_lab.py`.

| Đại lượng | Kết quả |
|---|---|
| Số nhịp phát lại | 275.276 (12 lượt) |
| Quyết định, năng lượng ước lượng (từng bit), trạng thái trong | trùng 100 % |
| CPU mỗi nhịp thường | 43,9 µs trung bình, 52,9 µs dài nhất |
| CPU ở nhịp chọn lại trạng thái radio (13 trạng thái) | 4,96 ms trung bình, 5,54 ms dài nhất |
| CPU trung bình trên mọi nhịp | 142 µs |
| Dung lượng | mã 3.546 B, bảng 2.400 B, trạng thái 104 B RAM |

- Yêu cầu của `experiments/g5_sim/controller_spec.md` là trùng từ 99,9 % quyết định, bảng dưới 4 KB, trạng thái dưới 512 B.
- Seed dev chỉ dùng để kiểm mã. Đây không phải kết quả so sánh các phương pháp.
- Chưa làm: chạy liên tục 30 phút và năng lượng đo bằng PPK2.

`check_ctrl.json` là kết quả từng lượt, `build_check.json` là kết quả kiểm tĩnh của image, `dfu.json` là biên nhận nạp.
