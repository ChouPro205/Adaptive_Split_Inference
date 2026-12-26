# Chạy thử firmware lab C trên dongle (26–27/12/2026)

Chạy trọn plan của lab C bằng image có console USB, trước khi đo bằng PPK2. Cấp điện từ USB laptop: chỉ chứng minh đúng từng byte, đúng thứ tự và thời gian CPU, **không có số năng lượng**. Ở phiên có radio, laptop (Windows) đóng vai edge và trả một kết quả giả tính từ SHA-256 của tensor nhận được; vì vậy đây không phải kết quả phân loại và cũng không phải độ trễ của KV260.

| Phiên | Thư mục | Thao tác | Kết quả |
|---|---|---|---|
| `bench`, không radio | `lab-20261226-bench` | 303/303 | đạt 9/9 kiểm |
| `c2`, bốn trạng thái radio | `lab-20261226-c2` | 881/881 | đạt 10/10 kiểm; 760 nhịp đúng, 40 nhịp bị bỏ do hai lần rớt kết nối |
| `c3`, mã hóa bật/tắt, firmware cũ | `lab-20261227-c3` | 461/461 | **trượt 3/10 kiểm** vì 3 lần nối lại không thành; 384/384 nhịp đúng, 192/192 nhịp cần mã hóa được mã hóa |
| `c3`, mã hóa bật/tắt, firmware đã sửa | `lab-20261227-c3-new` | 461/461 | **trượt 3/10 kiểm** vì 1 lần nối lại quá giờ do laptop; 384/384 nhịp đúng, 192/192 nhịp cần mã hóa được mã hóa |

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

Mã hóa là LE Secure Connections, Just Works, không lưu khóa; 6 trong 12 kết nối được mã hóa theo plan. Bộ kiểm đòi từng nhịp phải có mã hóa hoặc không, đúng như plan. Đã chạy ba lượt, **chưa lượt nào đạt đủ luật kiểm**; luật không được nới.

| Lượt | Firmware | Rớt mã `0x23` lúc nối | Nối lại quá 30 s | Nhịp đúng chế độ mã hóa |
|---|---|---|---|---|
| 26/12 (`lab-20261227-c3/check_labc_first_run.json`) | `b4d7ed6` | 2 | 0 | 224/384 |
| 27/12, `lab-20261227-c3` | `b4d7ed6` | 2 | 1 | 384/384 |
| 27/12, `lab-20261227-c3-new` | `45bd1a2` | 0 | 1 | 384/384 |

- **Lượt đầu:** Windows giữ mỗi lần ghép đôi 60 s, nên kết nối cần mã hóa ngay sau đó không ghép được và số thứ tự kết nối của laptop lệch khỏi plan. 128 trong 192 nhịp cần mã hóa đã chạy không mã hóa, 32 nhịp không cần thì lại có mã hóa. Sau lượt này, firmware bỏ nhịp khi plan đòi mã hóa mà kết nối không có.
- **Thử luật bỏ nhịp** (`lab-20261227-c3-nopair2`, firmware `45bd1a2`, 77 thao tác đầu, laptop cố ý không ghép đôi): xin mã hóa bị từ chối sau 30 s, kết nối và trạng thái radio vẫn được cấp, và cả 32 nhịp của kết nối đó bị bỏ, không gửi byte nào; 32 nhịp của kết nối thường trả lời đúng. Bộ kiểm báo trượt là đúng dự kiến, vì phiên cố ý thiếu mã hóa.
- **Rớt mã `0x23`** (LL Procedure Collision): dongle xin đổi PHY ngay khi laptop còn đang đổi interval của kết nối mới. Firmware `45bd1a2` chờ 0,5 s rồi mới xin, và không rớt lần nào trong 12 lần nối.
- **Nối lại quá 30 s:** có lúc Windows chỉ cho gỡ ghép đôi cũ sau 39 đến 42 s, trong khi dongle chờ tối đa 30 s. Đây là giới hạn của laptop đóng vai edge. Dongle báo từ chối đúng luật rồi nối lại được; các nhịp sau đó đều đúng.
- **Lý do ngắt `0x13`** (một lần ở lượt cuối): laptop tự ngắt rồi nối lại khi kết nối chưa sẵn sàng, không mất thao tác nào. Bộ kiểm vẫn tính vì ngoài danh sách chấp nhận.

Chưa thử ghép đôi với KV260; đó là điều kiện để đo phiên này bằng PPK2. Phiên `bench` không bị ảnh hưởng.

## Tệp

`cdc.txt` là log console đầy đủ, `stub_edge.jsonl` là log của laptop, `build_check.json` là kết quả kiểm tĩnh của image, `dfu.json` là biên nhận nạp.
