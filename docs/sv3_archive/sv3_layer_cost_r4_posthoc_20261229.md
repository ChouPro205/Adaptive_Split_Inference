# Bảng chi phí từng lớp: luật r4 (post hoc)

Ngày 29/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Bảng bản 3 và luật r3 ([`sv3_layer_cost_table_v3_20261225.md`](sv3_layer_cost_table_v3_20261225.md)) giữ nguyên.

**Đọc trước.**
- **Post hoc:** r4 được viết sau khi đã thấy bảng bản 3 và đã biết điểm nào thắng. Kết quả theo r3 vẫn là kết quả chính. Số theo r4 chỉ in cạnh, luôn kèm nhãn "post hoc".
- Đây là phép chiếu có dải, không phải số đo. Không dùng MITDB, không mở DS2.
- Luật nằm trong `ml/configs/layer_cost_model_criteria_v3_r4.json`, gồm cả danh sách những gì đã thấy trước khi viết.

## 1. Vì sao cần r4

Luật r3 luôn so chia mạng với chạy hết trên thiết bị, kể cả khi mạng **không vừa** dongle. MobileNetV2 0,35 nặng 1,67 MB trọng số INT8, trong khi dongle có 1 MB flash, nên cách đó không làm được.

SV1 yêu cầu viết điều kiện này thành luật cho mọi mô hình (25/12), và chốt cách xét ngày 28/12 sau khi SV3 báo một trường hợp thắng giả: autoencoder FP32 vượt 1 MB có 1,4 %, mất đối chứng và "thắng" ở cả 14 trạng thái, dù bản INT8 của nó vừa và chạy tại chỗ rẻ hơn gửi đầu vào.

## 2. Luật

| Điểm | Luật r4 |
|---|---|
| Đối chứng "chạy hết tại chỗ" | bản rẻ nhất, FP32 hoặc INT8, trong các bản **vừa cả** 1 MB flash và 256 KB RAM; radio tắt như r3. Không bản nào vừa mới bỏ đối chứng |
| Phần đầu của điểm cắt | cũng phải vừa flash và RAM |
| RAM của INT8 khi chép tham số vào RAM | cộng một bộ đệm cho lớp conv lớn nhất: trọng số + 12 byte mỗi kênh ra. Với C5 ra 21.248 B, đúng số đo trên dongle |
| Thắng | rẻ hơn gửi đầu vào và rẻ hơn đối chứng, **với khoảng cách lớn hơn sai số nội suy** lớn nhất của trạng thái radio đó |
| Rẻ hơn nhưng trong sai số | ghi riêng, không tính là thắng |
| Chi phí INT8 | chính: 2,785 chu kỳ/MAC (tham số trong RAM). Độ nhạy: 3,521 và 3,587 (tham số trong Flash); chỉ nói "thắng" ở Flash khi đạt ở cả hai số. Dải 2 và 3 của r3 in cạnh |

Bản INT8 mà bộ đệm không vừa RAM thì được tính theo cách để tham số trong Flash, nếu cách đó vừa.

## 3. Kết quả

Số tổ hợp thắng đối chứng chính (r3 / r4), trên 14 trạng thái, phần đầu FP32 và INT8, mọi mức t_edge:

| Mô hình | Đối chứng "tại chỗ" theo r4 | INT8 2,785 (chính) | Flash 3,521 | Flash 3,587 |
|---|---|---|---|---|
| C5, KWS, VWW, ResNet-8, autoencoder | có (bản INT8) | 0 / 0 | 0 / 0 | 0 / 0 |
| Hannun 2019 | không bản nào vừa | 0 / 0 | 0 / 0 | 0 / 0 |
| **MobileNetV2 0,35** | không bản nào vừa | **0 / 16** | 0 / 2 | 0 / 0 |

**MobileNetV2 với phần đầu INT8 là trường hợp duy nhất thắng, và chỉ ở hai trạng thái Coded.** 16 tổ hợp là 2 trạng thái × 2 mức t_edge × 4 điểm cắt (sau khối 7, 8, 9 và 10). Điểm tốt nhất, sau khối 7:

| Trạng thái | Chia mạng | Gửi JPEG 75 (mã hóa tính bằng 0) | Rẻ hơn | Sai số nội suy |
|---|---|---|---|---|
| `coded-k30` | 9,93 mJ | 11,85 mJ | 16,1 % | 8,1 % |
| `coded-k30-len27` | 10,13 mJ | 12,08 mJ | 16,1 % | 7,1 % |

- **Tham số trong Flash: không kết luận thắng.** Khoảng cách còn 6,9–7,8 %, sát sai số nội suy. Ở `coded-k30-len27`, số 3,521 vượt sai số nhưng số 3,587 thì không.
- **Biên theo chu kỳ/MAC:** điểm cắt tốt nhất còn rẻ hơn JPEG tới 4,2 chu kỳ/MAC, và còn thắng (vượt sai số) tới 3,5–3,6. Nếu depthwise của MobileNetV2 tốn hơn mức này thì kết luận mất.
- **12 trạng thái còn lại:** MobileNetV2 chỉ rẻ hơn JPEG nếu mã hóa tốn hơn khoảng 1.130–1.240 chu kỳ/pixel (JPEG 75, cỡ trung bình), hoặc hơn 495 với JPEG 90 cỡ p95.
- Phần đầu FP32 của MobileNetV2 không vừa RAM ở mọi điểm cắt, nên không có tổ hợp nào.

Bảng đủ: `ml/results/layer-cost-v3-r4-posthoc/table.md`.

## 4. Hạn chế

- Chu kỳ/MAC đo trên conv 1×5 của C5. MobileNetV2 chủ yếu là conv 1×1 và depthwise, có thể khác.
- Năng lượng mỗi chu kỳ của INT8 đang mượn của FP32, chờ số PPK2 của lab C.
- Chưa đo độ chính xác trên ảnh đã nén JPEG, và chưa đo độ chính xác phần đầu INT8 của MobileNetV2.
- Giới hạn lấy trọn 1 MB flash và 256 KB RAM, chưa trừ phần của BLE và ứng dụng.
- MobileNetV2 không vừa là do lớp phân loại 1.000 lớp (1,28 trong 1,67 MB). Bản ít lớp có thể vừa, khi đó đối chứng quay lại.
- Điều kiện sai số là chặt: sai số tính theo phần trăm năng lượng gửi ở độ dài khung tệ nhất (233 B), còn khoảng cách tính trên năng lượng cả chu kỳ. Tính theo năng lượng, sai số lớn nhất ở hai trạng thái Coded chỉ khoảng 1 % của đối chứng.
- ResNet-8 INT8 chạy tại chỗ cần 1,4 giây, dài hơn chu kỳ 0,8 giây. Như r3, nó vẫn là đối chứng và có cờ báo. Bỏ hẳn đối chứng này thì ResNet-8 INT8 vẫn không có điểm cắt nào rẻ hơn gửi đầu vào.

## 5. Lần chạy cuối, 20/01/2027

Chạy lại một lần với số gộp G5-final, chu kỳ và năng lượng INT8 của lab C. In r3 (chính) và r4 (post hoc) cạnh nhau. Luật không đổi, chỉ thay số đo đầu vào.

## 6. Kiểm

- 18 test đạt ở Python 3.11.9 (thường và `-O`) và 3.12.3. `--check` cho file trùng từng byte ở cả hai bản Python, thường và `-O`.
- Tính lại kết quả chính bằng mã riêng từ các file CSV đã commit của bản 3, ở cả năm mức chi phí INT8: cùng tập điểm cắt, cùng nhãn. Số lần thắng theo r3 trùng bảng bản 3.
- Sửa sai 19 chỗ trong mã, mỗi lần một chỗ: test bắt được cả 19.

```bash
python -I -B ml/scripts/layer_cost_r4.py --output ml/results/layer-cost-v3-r4-posthoc --check
```

| File | SHA-256 |
|---|---|
| `ml/configs/layer_cost_model_criteria_v3_r4.json` | `d36839e779e4e45ef71664cf9a58a706fc5fe75c48da49e618b89f68a8014b75` |
| `ml/scripts/layer_cost_r4.py` | `ec19e8a90cd6a1d85b3a7c15a6502c35713ea9550cb6ea097428447711f56262` |
| `ml/scripts/test_layer_cost_r4.py` | `a663f7e3c045071ddccc8fc45ccb3093f1b5eb4a95179b599dcdad5920a13964` |
| `ml/results/layer-cost-v3-r4-posthoc/summary.json` | `92973f772e3973f663009c7228cc1ea53fd0d4ec769228133985b863a7156a5c` |
| `ml/results/layer-cost-v3-r4-posthoc/table.md` | `c8dec55448911ebd957922a6d78ccfd65e22a113b9a36c483d5560bd31125d34` |
