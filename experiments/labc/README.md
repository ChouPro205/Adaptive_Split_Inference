# Plan lab C (04, 06 và 09/01/2027)

Phục vụ [protocol G5 v2](../g5_sim/protocol_v2.md) §17.2. Trạng thái: **NHÁP 26/12/2026**, khóa bằng commit cuối trước buổi 04/01. Sinh và kiểm lại từng byte:

```
device\host\.venv\Scripts\python.exe -B device/scripts/week16_labc_plan.py write --output experiments/labc
device\host\.venv\Scripts\python.exe -B device/scripts/week16_labc_plan.py check --plans experiments/labc
```

- `beats.csv`: 50 nhịp DS1 (seed 20270104, rút không lặp từ train và val), kèm độ dài thân Rice. Thân trung bình 155,7 B, cả DS1 là 157 B (val) và 162 B (train).
- `plan_<phiên>.csv`: thứ tự từng thao tác. `manifest.json`: seed, SHA-256, kết quả tự kiểm.
- `s12_predictions.csv`: bảng dự đoán của S12, sinh bằng [`predict_labc.py`](../g5_sim/predict_labc.py) sau khi có thời gian head INT8 và bộ mã Rice trên dongle, commit trước 04/01.

## 1. Bốn phiên đo

Mỗi phiên là một image và một lượt ghi PPK2, tối đa 16 phút.

| Phiên | Khối của §17.2 | Nội dung | Cần KV260 | Thời gian ước |
|---|---|---|---|---|
| `bench` | E_enc Rice; năng lượng s10 INT8 | Radio không bật lần nào: head s0, s2, s10 FP32, s10 INT8 và bộ mã Rice, 50 nhịp mỗi loại, chia hai lượt | không | 5 phút |
| `c1` | C1, C2b | Head với radio tắt, bật, bật, tắt (20 lần mỗi head mỗi khối); giữa hai khối bật là kết nối rảnh 4 phút ở `base` và 4 phút ở k100 | có | 14 phút |
| `c2` | C2 | 10 vòng qua `base`, k100, L9, Coded k30; mỗi lần ở lại 5 nhịp mỗi loại s0 thô, s0 Rice, s10 FP32, s10 INT8 | có | 15 phút |
| `c3` | C3 | s0 thô và s2 ở `base` và k100, mã hóa tắt và bật xen kẽ theo từng kết nối, 48 chu kỳ mỗi ô | có | 13 phút |

- C4 (3,7 V) chạy lại image `bench` và `c2` với nguồn khác.
- `c2` vào mỗi trạng thái radio 10 lần, nên có luôn 10 số đo E_sw, t_sw mỗi phiên (H5 chỉ có hai, lệch nhau nhiều).
- **Pha ngẫu nhiên.** Mỗi nhịp có một ô 800 ms; chu kỳ bắt đầu trễ một khoảng so với đầu ô, trải đều trên cả connection interval hiệu dụng k·(1+L). Không có khoảng trễ này thì 800 ms gần như
  chia hết cho mọi k, chu kỳ nào cũng rơi vào cùng vài pha (đã thấy ở H5).
- **C2b.** KV260 tự bật và tắt `EDGE_STATUS` (500 ms) mỗi 30 s trong khối rảnh và ghi log. Firmware bật marker D1 ngắn mỗi lần nhận, nên PPK2 tự phân biệt được đoạn có và không có.
  Ở `c1` dongle không gửi request nào, nên KV260 theo đồng hồ: bắt đầu từ giây thứ 90 sau khi dongle bật notify, dừng hẳn khi connection interval từ 100 ms về lại 15 ms. Như vậy gói trạng
  thái chỉ rơi vào hai khối rảnh, không rơi vào khối đo head. Ở `c2` và `c3` KV260 **không** gửi `EDGE_STATUS`; trạng thái hàng đợi chỉ đi kèm kết quả.

## 2. Lịch

| Ngày | Phiên, theo thứ tự |
|---|---|
| 28/12 (lab thường) | `bench` ở 5 V, hai lượt; thử cấp 3,7 V |
| 04/01 | `c2`, `c1` |
| 06/01 | `c1`, `c2` |
| 09/01 | `c1`, `c2`, `c3`, rồi `bench` và `c2` ở 3,7 V |

Hết 10/01 thì khóa LUT của G5-final. Phiên hỏng thì đo lại ngay trong buổi nếu còn giờ.

## 3. Luật hợp lệ, khai trước khi đo

**Phiên** hợp lệ khi: không mất mẫu PPK2; năm xung tự kiểm D0…D4 đúng thứ tự; plan trong image đúng SHA-256; số thao tác và thứ tự đúng plan; khối tắt radio không có hoạt động radio; tổng các
pha lệch dưới 3 % so với cả chu kỳ; log KV260 đủ số request và đúng PHY, k, L ở từng trạng thái. Phiên hợp lệ nào cũng dùng, không chọn.

**Trạng thái radio** không được cấp trong 8 s thì firmware phát 5 xung D4, giữ trạng thái cũ và bỏ qua lần ở lại đó. Tỉ lệ bị từ chối được báo.

**Chu kỳ** bị loại chỉ khi: không nhận được kết quả, mất kết nối, hoặc trạng thái radio lúc đó không đúng plan. Không loại chu kỳ vì năng lượng hay thời gian lớn: gửi lại là một phần của kênh. Chu kỳ dài
quá ô 800 ms thì nhịp sau dời sang ô kế tiếp, và được đếm.

**Ô** (hành động, trạng thái) cần ít nhất 40 chu kỳ hợp lệ ở một phiên thì phiên đó mới tính cho ô. Ô có dưới hai phiên thì dùng cách 2 của §5.2.

**Kiểm chéo:** s0 thô và s0 Rice của cùng một nhịp phải cho logits trùng từng bit; s10 INT8 và s10 FP32 phải trùng nhãn tham chiếu.

## 4. Số lấy ra

- E_dev, C, t_tx, t_air,rt, E_sw, t_sw, P_conn, E_enc theo đúng định nghĩa của §5. Báo trung bình từng phiên, trung bình gộp và cột lõi.
- P_conn lấy ở đoạn yên giữa hai thao tác, cắt đúng một số nguyên lần k·(1+L): đoạn nào cũng chứa đúng số event của nó, dù bắt đầu ngay sau một lần trao đổi. C dùng P_conn của cùng phiên, cùng
  trạng thái, cùng chế độ mã hóa. E mỗi nhịp là cả ô, từ xung D4 này tới xung D4 sau, quy về đúng 800 ms bằng P_conn.
- So với `s12_predictions.csv` theo từng ô, tách sai số của E_dev và của C (S12). Hai mức 10 % của S12 quyết định dải quét của các ô không đo.

## 5. Firmware

Mã ở `device/week16/labc`, mỗi phiên một image. Plan và nhịp được sinh thẳng từ thư mục này lúc build; firmware tự tính lại SHA-256 của plan trong Flash, sai thì phát 10 xung D4 rồi dừng.

```
device\scripts\build_week16_labc.ps1 -Session bench -Mode usb -Int8Params RAM -ReportDir <thư mục mới>
device\scripts\flash_week16.ps1 -Port COM6 -ReportDir <thư mục build> -ReceiptDir <thư mục biên nhận>
device\host\.venv\Scripts\python.exe -B device/scripts/week16_labc.py lab --port COM7 --report-dir <thư mục build> --out <thư mục mới>
```

- `-Mode auto` là image đo PPK2: không USB, không console, tự chạy plan sau khi cấp điện (năm xung tự kiểm 200 ms, nghỉ 15 s, rồi đến plan). `-Mode usb` để chạy thử trên laptop, kiểm từng nhịp và cả plan, không cho số năng lượng.
- `-Int8Params`: tham số head INT8 đọc từ Flash hay từ bản chép trong RAM. **Chốt 26/12/2026: RAM** cho mọi phiên đo năng lượng (228,8 ms so với 289,3 ms, chọn theo thời gian CPU, trước khi có số năng lượng nào; `results/week16/device/int8`). Bài báo thời gian của cả hai.
- Thử đường radio không cần KV260: `week16_labc_stub.py` biến laptop thành edge (câu trả lời giả, chỉ để kiểm đúng sai), rồi chạy `week16_labc.py lab --stub`.
- Mọi request đều xin trạng thái hàng đợi (cờ `EDGE_STATE`), nên kết quả trả về dài 80 B như trong hệ thật, không phải 64 B như ở tuần 10.
- Thứ tự xin một trạng thái radio: PHY, độ dài gói, rồi tham số kết nối. PHY là bước từng bị từ chối (2/11 lần ở H5); xin trước thì khi lỗi chưa có gì khác thay đổi.
- Đo và phân tích PPK2: `week16_labc_ppk2.py session`; bảng của phiên có radio ở `week16_labc_radio.py`, có lệnh `s12` để so với dự đoán.
- Test trên máy tính: `device/scripts/test_week16_labc_host.py`, `test_week16_labc_ppk2_host.py`, `test_week16_labc_radio_host.py`.
