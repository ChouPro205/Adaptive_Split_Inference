# Bảng chi phí từng lớp, bản 3 (bản đồ hòa vốn theo trạng thái radio)

Ngày 25/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Bản 2 ([`sv3_layer_cost_table_v2_20261201.md`](sv3_layer_cost_table_v2_20261201.md)) giữ nguyên.

**Đọc trước.**
- Đây là phép chiếu có dải, không phải số đo. Chỉ C5 với phần đầu FP32 ở trạng thái `base` dùng năng lượng gửi đã đo. Không dùng MITDB, không mở DS2.
- Mọi luật nằm trong file tiêu chí r3 `ml/configs/layer_cost_model_criteria_v3_r3.json` (SHA `0a59cddc…`), push ở commit `df02d40` trước khi tính số nào của bản 3.
- "Thắng" nghĩa là chia mạng rẻ hơn **cả hai** cách: gửi đầu vào (đã nén nếu nén được), và chạy hết trên thiết bị với **radio tắt**.
- Mục 5 là quan sát viết sau khi đã thấy số, không phải kết quả theo tiêu chí.

```bash
python -I -B ml/scripts/layer_cost_table_v3.py --output ml/results/layer-cost-v3 --check
```

## 1. Khác bản 2 ở đâu

| Mục | Bản 2 | Bản 3 |
|---|---|---|
| Trạng thái radio | 1 (2M, 15 ms) | 14 trạng thái đo ở lab H5 |
| Năng lượng gửi và chờ | Điểm TC5 cộng hồi quy E_wait | ECHO của H5, phần trên mức giữ kết nối, theo trạng thái và độ dài khung (protocol G5 v2 §5.2) |
| Độ dài khung | Payload + 74 B | Payload + 68 + 6 × số scale, như contract I3 v1 |
| Phần đầu INT8 | Chia năng lượng cho 2 và 4 | 2 và 3 chu kỳ mỗi MAC, tính cả thời gian (FP32 là 4,66) |
| Chạy hết trên thiết bị | Vẫn giữ kết nối | Tắt radio; bản giữ kết nối in bên cạnh |
| Mã hóa JPEG | 0 | Số chính là ngưỡng hòa vốn (chu kỳ/pixel); mức 200 chỉ để minh họa |
| Mã hóa S0c | 0 | 5,5 µJ (đo ở H5) |

## 2. Kết quả chính

**Không điểm cắt nào thắng đối chứng chính, ở cả 14 trạng thái, ba loại phần đầu và mọi mức t_edge.** Bảy dòng độ nhạy cũng đều cho 0 lần thắng.

| Mô hình | Đối chứng chính | Tổ hợp đã xét | Thắng | Chỉ thắng bản giữ kết nối | Chỉ thắng nếu JPEG tốn 200 chu kỳ/pixel |
|---|---|---|---|---|---|
| C5 | S0c | 1.134 | 0 | 0 | — |
| KWS DS-CNN | Đầu vào thô | 840 | 0 | 0 | — |
| VWW MobileNetV1 0,25 | JPEG 75 | 2.352 | 0 | 0 | 0 |
| IC ResNet-8 | Đầu vào thô | 420 | 0 | 0 | — |
| AD autoencoder FC | Đầu vào thô | 756 | 0 | 166 | — |
| MobileNetV2 0,35 | JPEG 75 | 1.680 | 0 | 6 | 0 |
| Hannun 2019 | Đầu vào thô | 1.428 | 0 | 0 | — |

- **Autoencoder** là chỗ luật "tắt radio" làm đổi kết quả. Bản 2 có 2 tổ hợp thắng sát nút (0,6 %). Mạng này chỉ có 0,26 triệu MAC, nên tắt radio rồi chạy hết tại chỗ tốn 0,36 mJ, rẻ hơn mọi cách có giữ kết nối.
- **MobileNetV2:** 6 tổ hợp chỉ thắng bản giữ kết nối, đều ở hai trạng thái Coded.
- **So với ảnh thô hoặc PNG** thì VWW và MobileNetV2 vẫn có 3.012 tổ hợp thắng. Tất cả đều dựa vào ngoại suy trên 4.096 B, và ảnh thô là đối chứng yếu, nên không dùng làm kết luận.

Tổ hợp gần thắng nhất (năng lượng của điểm cắt chia cho cách rẻ hơn trong hai cách kia):

| Mô hình | Ở `base` | Trong 14 trạng thái |
|---|---|---|
| C5 | 1,74 lần (s2, INT8 k=2) | 1,44 lần (`k7.5`) |
| KWS | 2,16 | 1,87 (`k7.5`) |
| VWW | 1,80 | 1,56 (`k7.5`) |
| IC ResNet-8 | 3,70 | 1,41 (`coded-k30`) |
| Autoencoder | 4,05 | 1,30 (`L9`) |
| MobileNetV2 | 1,99 | **1,08** (`coded-k30`, FP32, sau khối 7) |
| Hannun | 1,91 | 1,50 (`k7.5`) |

Khoảng cách nhỏ nhất, 8 %, nằm trong cỡ sai số của phép chiếu ở trạng thái đó (nội suy lệch tới 8,1 %), và phần đầu FP32 ở điểm này không vừa 256 KB RAM. Mọi mô hình khác cách ít nhất 30 %.

## 3. Ngưỡng hòa vốn của mã hóa JPEG

Chia mạng chỉ thắng JPEG khi mã hóa một ảnh 96 × 96 tốn **hơn** số chu kỳ/pixel dưới đây (JPEG 75, cỡ trung bình; nhỏ nhất và lớn nhất trên các trạng thái có giá trị):

| Mô hình | FP32 | INT8, 2 chu kỳ/MAC | INT8, 3 chu kỳ/MAC |
|---|---|---|---|
| VWW | 1.207–1.673 | 734–743 | 965–1.089 |
| MobileNetV2 | 1.733–2.047 (phần đầu không vừa RAM) | 822–899 | 1.197–1.329 |

- Ngưỡng thấp nhất, 734, gấp khoảng 3,7 lần mức minh họa 200 chu kỳ/pixel.
- Ở hai trạng thái Coded không có ngưỡng: không điểm cắt nào rẻ hơn chạy hết tại chỗ, dù JPEG đắt tới đâu. Với INT8 ở 2 chu kỳ/MAC, VWW không có ngưỡng ở 8 trên 14 trạng thái.
- Với JPEG 90 ở cỡ p95, ngưỡng thấp hơn. Thấp nhất là 96 chu kỳ/pixel (MobileNetV2, INT8 k=2, `len27`), tức là ở đó kết luận **phụ thuộc** chi phí mã JPEG thật.
- Chưa tìm được số đo mã JPEG phần mềm trên Cortex-M4. Nguồn duy nhất có đủ dữ kiện để quy đổi là một bài kỹ thuật trên Cortex-M33 (khoảng 195 chu kỳ/pixel cho cả chuỗi xử lý).

## 4. Khi nào nên chạy hết trên thiết bị

Số chu kỳ mỗi MAC mà tại đó chạy hết tại chỗ (radio tắt) tốn bằng gửi đầu vào. Thấp hơn số này thì chạy tại chỗ rẻ hơn. INT8 dự kiến nằm trong khoảng 2–3.

| Trạng thái | C5, S0 thô | C5, S0c | KWS |
|---|---|---|---|
| `base` (2M, 15 ms) | 1,22 | 1,15 | 2,49 |
| `k7.5` | 2,29 | 2,22 | 4,59 |
| `k30` | 0,69 | 0,61 | 1,45 |
| `k100` | 0,35 | 0,28 | 0,76 |
| `L9` | 0,32 | 0,24 | 0,71 |
| `1M` | 1,49 | 1,38 | 3,06 |
| `coded-k30` | 3,09 | 1,98 | 7,21 |

- **C5 ở `base`:** gửi vẫn rẻ hơn, trừ khi s10 INT8 xuống dưới khoảng 1,2 chu kỳ/MAC. Con số này khớp ước lượng của SV1 trong protocol §22.
- **C5 ở `coded-k30`:** so với gửi S0 thô thì s10 INT8 rẻ hơn trong cả dải 2–3; so với S0c thì gần như hòa ở 2 (1,98).
- Chu kỳ/MAC thật của s10 INT8 chờ SV1 đo ở lab C. Khi có, số đo được ghi cạnh dải, dải không đổi.

Bảng đủ 14 trạng thái: `ml/results/layer-cost-v3/table.md`, `kappa_star.csv`.

## 5. Quan sát sau khi thấy số (ngoài tiêu chí)

Luật thắng so với chạy hết trên thiết bị kể cả khi mạng **không vừa** dongle. MobileNetV2 0,35 nặng 1,67 MB trọng số INT8, quá 1 MB flash, nên cách "chạy hết tại chỗ" không làm được. Nếu bỏ cách đó, chỉ so với JPEG 75 (mã hóa tính bằng 0):

| Trạng thái | INT8, 2 chu kỳ/MAC | INT8, 3 chu kỳ/MAC |
|---|---|---|
| `coded-k30` | sau khối 7: 8,87 mJ so với 11,85 mJ, rẻ hơn 25 % | rẻ hơn 14 % |
| `coded-k30-len27` | rẻ hơn 25 % | rẻ hơn 14 % |
| 12 trạng thái còn lại | không có | không có |

- Đây là vùng duy nhất trong bảng mà chia mạng có lý với ảnh: mạng không vừa flash **và** radio rất chậm. Phần đầu ở các điểm này vừa RAM và flash.
- Chưa được coi là kết quả: viết sau khi thấy số, INT8 chưa đo, MobileNetV2 chủ yếu là depthwise (chi phí mỗi MAC có thể khác C5), và chưa đo độ chính xác trên ảnh JPEG.
- Muốn đưa vào bài thì phải thành luật trong một bản tiêu chí mới, ghi rõ là khai sau khi thấy số. Việc này cần SV1 quyết.
- Autoencoder FP32 cũng không vừa flash và có điểm cắt rẻ hơn gửi đầu vào, nhưng bản INT8 vừa flash và chạy hết tại chỗ rẻ hơn nhiều, nên không có ý nghĩa.

Chạy lại: `ml/provenance/layer-cost-v3-20261225/observe_device_only_not_feasible.py`.

## 6. Kiểm mô hình

- **Chu kỳ C5 ở `base`** (dùng ECHO, không dùng phần dư riêng của từng điểm cắt): lệch −3,4 … +2,2 % ở 11 điểm. Bản 2 là −4,2 … +1,5 %.
- **Bỏ từng điểm đo ECHO rồi nội suy:** lệch lớn nhất từng trạng thái từ 6 đến 26 %, phần lớn ở khung 233 B; tính theo năng lượng là 14–42 µJ ở các trạng thái 2M và 1M, 99–130 µJ ở Coded. So với chênh lệch hàng trăm µJ trở lên ở mục 2 thì nhỏ.
- **Trục năng lượng mỗi byte:** ở `base` trục và phép chiếu cho đúng cùng một tập điểm thắng. Ở các trạng thái khác có 102 trên 924 ô khác nhau, đều là so với ảnh thô, vì trục chỉ đổi năng lượng mỗi byte mà không đổi mức giữ kết nối. Với đối chứng chính, trục không có khoảng thắng nào khi radio tắt.

## 7. Hạn chế

- 1,21 nJ/MAC đo trên conv 1-D FP32 của C5. Depthwise có thể khác.
- Năng lượng phần đầu lấy từ số đo tuần 10. Protocol v2.4 (§3.5, commit 16:45 ngày 25/12, sau tiêu chí r3) gộp năm phiên cho mô phỏng; ở `base`, số gộp thấp hơn 1,8 % ở s10 và 4,6 % ở s2. Bảng này chưa dùng số gộp.
- INT8 2–3 chu kỳ/MAC là dải giả định, dùng chung cho mọi loại lớp.
- t_edge của mô hình khác C5 lấy dải của C5 (7,4–99,5 ms).
- Khung trên 4.096 B dùng ngoại suy. Khung lớn hơn 6.380 B hoặc trên 64 kênh vượt cấu hình I1 v2 hiện tại (cột `beyond_i1_profile`).
- Chưa đo độ chính xác trên ảnh đã nén JPEG. Chưa tính camera.
- Kiranyaz 2016, Acharya 2017, Yildirim 2018: chưa truy cập được toàn văn.

## 8. Hồ sơ

| File | SHA-256 |
|---|---|
| `ml/scripts/layer_cost_table_v3.py` | `c7b7a000…` |
| `ml/scripts/test_layer_cost_table_v3.py` (18 test) | `22337566…` |
| `ml/results/layer-cost-v3/summary.json` | `9695c42b…` |
| `ml/results/layer-cost-v3/table.md` | `a143da12…` |
| `ml/results/layer-cost-v3/splits.csv` (8.610 hàng) | `9b780534…` |
| `ml/results/layer-cost-v3/labelled.csv` (4.643 tổ hợp có nhãn, gồm cả nhãn không phải thắng) | `1a326295…` |

Test và `--check` đạt trên Python 3.11.9 và 3.12.3, chế độ thường và `-O`. Lệnh và SHA đầy đủ: `ml/provenance/layer-cost-v3-20261225/run.txt`.
