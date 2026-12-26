# Chạy thử firmware lab C trên dongle (26–27/12/2026)

Chạy trọn plan của lab C bằng image có console USB, trước khi đo bằng PPK2. Cấp điện từ USB laptop: chỉ chứng minh đúng từng byte, đúng thứ tự và thời gian CPU, **không có số năng lượng**. Ở phiên có radio, laptop (Windows) đóng vai edge và trả một kết quả giả tính từ SHA-256 của tensor nhận được; vì vậy đây không phải kết quả phân loại và cũng không phải độ trễ của KV260.

| Phiên | Thư mục | Thao tác | Kết quả |
|---|---|---|---|
| `bench`, không radio | `lab-20261226-bench` | 303/303 | đạt 9/9 kiểm |
| `c2`, bốn trạng thái radio | `lab-20261226-c2` | 881/881 | đạt 10/10 kiểm; 760 nhịp đúng, 40 nhịp bị bỏ do hai lần rớt kết nối |
| `c3`, mã hóa bật/tắt | `lab-20261227-c3` | 461/461 | **trượt 3/10 kiểm** vì 3 lần nối lại không thành; 384/384 nhịp đúng, 192/192 nhịp cần mã hóa được mã hóa |

Trước mỗi phiên, lệnh `VERIFY` chạy cả 50 nhịp qua cả năm hành động: 250/250 khung hoặc logits trùng SHA-256 với bản tham chiếu.

## Thời gian CPU (ms)

| Phần | `bench`, không radio | `c2`, `base` | `c2`, k100 | `c2`, L9 | `c2`, Coded k30 |
|---|---|---|---|---|---|
| Head s10 INT8, tham số trong RAM | 225,2 | 233,0 | 229,9 | 229,7 | 231,4 |
| Head s10 FP32 | 378,0 | 384,1 | 379,0 | 378,7 | 381,5 |
| Mã Rice một nhịp | 0,710 | 0,737 | 0,726 | 0,730 | 0,732 |

Head FP32 ở `base` tuần 10 là 384,05 ms. Thời gian INT8 và Rice ở `c2`, `base` là đầu vào của bảng dự đoán S12 (`experiments/labc/s12_predictions.csv`).

## Rớt kết nối khi đổi trạng thái (`c2`)

Hai trong 38 lần đổi trạng thái làm rớt kết nối, đều là lần đổi PHY (k100 sang Coded k30, Coded k30 sang L9), mã `0x2A` (Different Transaction Collision): hai phía cùng khởi động một thủ tục lớp liên kết. Firmware làm đúng luật của plan: phát 5 xung báo, tự kết nối lại, bỏ các nhịp của lần ở lại đó, tiếp tục từ lần đổi sau.

`check_labc_first_rule.json` là kết quả của luật kiểm ban đầu: **trượt**, vì luật đó chỉ biết trường hợp bị từ chối. Luật được sửa sau khi thấy log này: lần rớt mã `0x2A` lúc đổi trạng thái được đếm riêng, lý do khác vẫn làm phiên trượt. `check_labc.json` là kết quả với luật sửa. Chưa biết KV260 có gặp không; H5 không gặp lần nào.

Phiên `c2` bắt đầu khi Bluetooth của laptop đang tắt; dongle chờ ở thao tác đầu, edge được mở lại sau đó trong cùng một lần khởi động (dòng `#HOST RESUME` trong log).

## Phiên có mã hóa (`c3`)

Mã hóa là LE Secure Connections, Just Works, không lưu khóa. Sáu trong 12 kết nối được mã hóa theo plan, cả sáu đều thành công ở lượt 27/12. Bộ kiểm đòi từng nhịp phải có mã hóa hoặc không, đúng như plan.

Ba thao tác không đạt đều là lúc nối ở kết nối không mã hóa, nên phiên bị tính là trượt:

- Hai lần rớt kết nối mã `0x23` (LL Procedure Collision): dongle xin đổi PHY ngay khi laptop còn đang đổi interval của kết nối mới. Firmware sau lượt này chờ 0,5 s rồi mới xin; bản đó **chưa chạy trên dongle**.
- Một lần Windows chỉ cho gỡ ghép đôi sau 39 s, trong khi dongle chờ kết nối lại tối đa 30 s. Đây là giới hạn của laptop đóng vai edge.

Lượt đầu ngày 26/12 (`check_labc_first_run.json`) cũng trượt. Windows giữ mỗi lần ghép đôi 60 s, nên kết nối cần mã hóa ngay sau đó không ghép được và số thứ tự kết nối của laptop lệch khỏi plan: 128 trong 192 nhịp cần mã hóa đã chạy không mã hóa, 32 nhịp không cần thì lại có mã hóa. Từ lượt đó, firmware được sửa để bỏ nhịp khi plan đòi mã hóa mà kết nối không có; bản này cũng chưa chạy trên dongle.

Cần chạy lại `c3` với firmware mới trước khi đo phiên này bằng PPK2; phiên `bench` không bị ảnh hưởng. Chưa thử ghép đôi với KV260.

## Tệp

`cdc.txt` là log console đầy đủ, `stub_edge.jsonl` là log của laptop, `build_check.json` là kết quả kiểm tĩnh của image, `dfu.json` là biên nhận nạp.
