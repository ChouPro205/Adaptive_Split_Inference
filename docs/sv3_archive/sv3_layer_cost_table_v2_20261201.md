# Bảng chi phí từng lớp, bản 2 (bản đồ hòa vốn)

Ngày 01/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Hạn bản 2 là 09/12. Bản 1 ([`sv3_layer_cost_table_v1_20261130.md`](sv3_layer_cost_table_v1_20261130.md), `ml/results/layer-cost-v1/`) giữ nguyên.

**Đọc trước.**
- Đây là phép chiếu có dải, không phải số đo (hướng dẫn tuần 11–24, mục 5.3b). Không dùng MITDB, không mở DS2.
- Bản này sửa theo mục 7 tin ngày 01/12 của SV1. Mọi thay đổi được ghi trong file tiêu chí v2 `ml/configs/layer_cost_model_criteria_v2.json` (SHA `b55c07f1…`). File này push ở commit `e64898b`, trước khi tính bất kỳ số nào của bản 2 và của mô hình Hannun.
- Số lab H5 (Coded, P_conn theo interval và latency) chưa có vì lab dời, nên chuyển sang bản 3. Trạng thái radio vẫn là 2M, 15 ms, latency 0, hàng đợi rỗng.
- Chạy lại và kiểm:

```bash
python -I -B ml/scripts/layer_cost_table_v2.py --output ml/results/layer-cost-v2 --check
```

```bash
python -B ml/scripts/test_layer_cost_table_v2.py
```

Bước đo cỡ ảnh nén cần 100 ảnh COCO tải về máy (không có trong Git; danh sách id và SHA-256 từng file nằm trong `image_codecs.csv`):

```bash
python -I -B ml/scripts/layer_cost_image_codecs_v2.py --images <thư mục ảnh> --index <y_labels.csv> --output ml/results/layer-cost-v2/image-codecs --check
```

## 1. Thay đổi so với bản 1

| Mục tin SV1 | Bản 1 | Bản 2 |
|---|---|---|
| 7(a) đối chứng ảnh nén | Chỉ so với ảnh thô 27.654 B | So thêm với PNG, JPEG chất lượng 75 và 90, mỗi loại ở trung bình và p95, trên 100 ảnh công khai (mục 3). Năng lượng và thời gian mã hóa trên thiết bị lấy bằng 0. Giả định độ chính xác không đổi. C5 so thêm với S0c. KWS ghi rõ MFCC nằm trước s0 |
| 7(b) kiểm C5 độc lập hơn | Nội suy E_tx dùng cả điểm cần kiểm | Thêm cột bỏ-một-điểm (mục 4) |
| 7(c) luật scale | Một scale mỗi kênh cho mọi tensor; độ nhạy: một scale cho cả tensor | Luật chính: một scale mỗi kênh khi mỗi kênh có ít nhất 2 phần tử (feature map, đầu vào); một scale cho cả tensor khi không (vector FC, map đã gộp 1 × 1 × C). C5 giữ đúng số byte đã đo (registry v2). Cả hai luật của bản 1 thành độ nhạy |
| 7(d) gói trên 5,8 kB | Chỉ có cờ trong CSV | Giữ cờ, đếm thêm số tổ hợp và số điểm cắt chỉ thắng nhờ ngoại suy (mục 5.3) |
| 7(e) hàng s10 | Cột byte ghi 15 | Ranh giới cuối của mọi mô hình là chạy toàn bộ trên thiết bị: 0 B, không có bộ đệm gửi trong RAM |
| 7(f) hạn chế | — | Thêm câu về depthwise (mục 7) |
| 7(g) CNN ECG | Chưa có bài nào | Thêm Hannun et al. 2019 (mục 2). Ba bài còn lại chờ PDF |

## 2. Mô hình

Sáu mô hình của bản 1 giữ nguyên. Thêm:

| Mô hình | Nguồn | Ghi chú |
|---|---|---|
| Hannun et al., Nat. Med. 2019 (ResNet 1-D, 34 lớp) | Toàn văn PDF (SHA `3e53051d…`, giữ cục bộ) và code chính thức mà bài trích, `awni/ecg` ở commit `fc2d0e26` (`ecg/network.py`, `examples/irhythm/config.json`, SHA ghi trong `summary.json`) | Giả định duy nhất theo I1: đầu vào 5.888 mẫu (bản ghi 30 s ở 200 Hz cắt về bội của 256, đúng 23 bước ra như bài báo). Mỗi lần suy luận ứng với một cửa sổ 29,44 s |

**Về BN của Hannun.** Khối pre-activation có BN ngay sau phép cộng residual, nên không gộp được vào lớp trước. Chữ của I2 trong bản 1 không nói tới trường hợp này. File tiêu chí v2 làm rõ I2: BN không gộp được tính là phép affine theo kênh, 1 MAC mỗi phần tử, như phép từng phần tử. Quyết định này ghi sau khi đọc bài và code, trước khi tính số nào của mô hình (lựa chọn B). Nếu theo đúng chữ của I2 (lựa chọn A) thì mô hình bị loại; SV1 có thể đổi lại. Kết luận ở mục 6 không phụ thuộc lựa chọn này, vì mô hình không có điểm cắt nào thắng.

**Chưa đưa vào:**

| Ứng viên | Lý do |
|---|---|
| Kiranyaz et al., IEEE TBME 2016 | Chưa có toàn văn; SV1 đang thử lấy qua thư viện trường (trước 04/12) |
| Acharya et al., Comput. Biol. Med. 2017 | Như trên |
| Kachuee et al., IEEE ICHI 2018 | Đã đọc ngày 30/11, trượt I1 (thiếu hai thông tin) |
| Yildirim et al., Comput. Biol. Med. 2018 | Như Kiranyaz |

## 3. Đối chứng ảnh nén (mục 7(a))

**Bộ ảnh, khai trước trong file tiêu chí v2:**
- 50 dòng nhãn "có người" đầu tiên và 50 dòng "không người" đầu tiên trong danh sách bộ đo hiệu năng VWW của MLPerf Tiny (`mlcommons/tiny`, `benchmark/evaluation/datasets/vww01/y_labels.csv`, commit `6dff2523`, SHA `3697ca57…`).
- Ảnh lấy từ COCO val2017 (`images.cocodataset.org/val2017/<id>.jpg`), tải ngày 01/12. Cả 100 ảnh tải được, không phải thay ảnh nào.
- Ảnh không đưa vào Git vì mỗi ảnh COCO có giấy phép Flickr riêng; repo chỉ giữ id và SHA-256 từng file.
- Tiền xử lý như `convert_vww.py` của MLPerf Tiny: chuyển RGB, đổi cỡ về 96 × 96 bằng bộ lọc mặc định của Pillow (bicubic), không cắt.
- Mã hóa bằng Pillow 12.3.0: PNG không mất (`optimize`), JPEG baseline chất lượng 75 và 90 (`optimize`, lấy mẫu màu mặc định, không EXIF).

**Cỡ gói (byte, 100 ảnh):**

| Cách gửi đầu vào | Trung bình | p95 | Nhỏ nhất | Lớn nhất |
|---|---|---|---|---|
| Ảnh thô (INT8 + 3 scale FP16) | 27.654 | 27.654 | — | — |
| PNG | 18.602 | 23.439 | 10.363 | 27.482 |
| JPEG chất lượng 90 | 3.985 | 5.284 | 1.800 | 5.649 |
| JPEG chất lượng 75 | 2.547 | 3.443 | 1.054 | 3.615 |

JPEG 75 có cỡ trung bình nhỏ nhất nên là đối chứng chính ("thắng cả S0 nén" nghĩa là thắng JPEG 75 ở cỡ trung bình). Mọi ảnh JPEG, kể cả ảnh lớn nhất, đều nằm trong khoảng đã đo của TC5 (96–5.824 B). PNG vẫn trên 5,8 kB nên vẫn dùng ngoại suy.

**C5:** so thêm với S0c v1: thân Rice trung bình 36,4 B, p95 41 B trên DS1 validation (khảo sát codec tuần 11, SHA `65185afe…`), cộng 2 B scale. Năng lượng mã hóa S0c trên dongle chưa đo (lab H5), lấy bằng 0.

**KWS:** đầu vào đã là MFCC INT8 49 × 10 (490 B + 2 B scale). Phần tính MFCC nằm trước s0 nên chung cho mọi điểm cắt và không được tính cho điểm nào.

**IC ResNet-8:** không cần đối chứng nén. Mô hình không có miền thắng ngay cả khi so với đầu vào thô, mà đối chứng rẻ hơn chỉ có thể làm mất miền thắng.

## 4. Kiểm với C5 (mục 7(b))

| s | Byte | E chu kỳ đo (µJ) | Dự đoán như bản 1 (µJ) | Sai số | Dự đoán bỏ-một-điểm (µJ) | Sai số bỏ-một-điểm |
|---|---|---|---|---|---|---|
| 0 | 362 | 299,5 | 286,9 | −4,2 % | 351,5 | +17,4 % |
| 1 | 5792 | 1891,6 | 1840,2 | −2,7 % | 1879,6 | −0,6 % |
| 2 | 2912 | 1705,9 | 1642,8 | −3,7 % | 1636,2 | −4,1 % |
| 3 | 5824 | 3053,3 | 2987,9 | −2,1 % | 2948,5 | −3,4 % |
| 4 | 2944 | 3284,7 | 3295,2 | +0,3 % | 3317,2 | +1,0 % |
| 5 | 4416 | 4458,9 | 4525,7 | +1,5 % | 4532,4 | +1,6 % |
| 6 | 2256 | 5133,7 | 5201,3 | +1,3 % | 5195,3 | +1,2 % |
| 7 | 3008 | 6253,7 | 6255,3 | +0,0 % | 6205,0 | −0,8 % |
| 8 | 1536 | 7059,4 | 6937,9 | −1,7 % | 6891,9 | −2,4 % |
| 9 | 96 | 6738,1 | 6548,5 | −2,8 % | 6548,4 | −2,8 % |
| 10 | 0 | 6545,7 | 6362,2 | −2,8 % | 6362,2 | −2,8 % |

- Bỏ-một-điểm cho sai số tuyệt đối dưới 4,2 % ở 10/11 điểm cắt. Riêng s0 lệch +17,4 %.
- Lý do: khi bỏ điểm 362 B, nội suy phải nối thẳng từ 96 B (s9) tới 1.536 B (s8). Đoạn này đi qua vùng một connection event, nơi năng lượng gần như không đổi theo số byte (TC5), nên đường thẳng cho số quá cao.
- Ý nghĩa: với gói 96–1.536 B, sai số của E_tx có thể tới cỡ 65 µJ mỗi lần gửi (+17 % của chu kỳ s0) nếu không có điểm đo gần. Bản 2 vẫn dùng đủ 10 điểm, trong đó có điểm 362 B; mức sai số này chỉ cho biết độ tin của nội suy khi xa điểm đo.
- Phép bỏ-một-điểm chỉ bỏ điểm burst TC5 của chính s. Ba hệ số khác vẫn lấy từ số đo tuần 10 của mọi điểm cắt: phần chặn E_wait còn lại (trung bình event cuối của cả 10 điểm), hệ số lượng tử (từ s0) và t_MAC (từ s0 và s10).

## 5. Kết quả

### 5.1 Tổng hợp (luật scale chính)

| Mô hình | Tổng MAC | Đầu vào gửi (B) | Tensor giữa nhỏ nhất (B) | Chỉ thiết bị vừa 256 KB RAM / 1 MB flash (FP32) | Đối chứng chính | Điểm cắt thắng ảnh thô / đầu vào thô | Điểm cắt thắng đối chứng chính |
|---|---|---|---|---|---|---|---|
| C5 | 5.258.016 | 362 | 96 | Có / Có | S0c trung bình | Không có | Không có |
| KWS DS-CNN | 2.656.768 | 492 | 66 | Có / Có | Đầu vào thô | Không có | Không có |
| VWW MobileNetV1 0,25 | 7.489.664 | 27.654 | 258 | Có / Có | JPEG 75 trung bình | 16 điểm | **Không có** |
| IC ResNet-8 | 32.562.192 | 3.078 | 106 | Không / Có | Đầu vào thô | Không có | Không có |
| AD autoencoder FC | 264.192 | 642 | 10 | Có / Không | Đầu vào thô | 1 điểm (fc1) | 1 điểm (fc1) |
| MobileNetV2 0,35 | 11.934.128 | 27.654 | 616 | Không / Không | JPEG 75 trung bình | 18 điểm | **Không có** |
| Hannun 2019 | 1.595.618.560 | 5.890 | 6.400 | Không / Không | Đầu vào thô | Không có | Không có |

Bảng đầy đủ: `ml/results/layer-cost-v2/table.md`; mọi tổ hợp ở `regions.csv`.

### 5.2 Mô hình ảnh: so với ảnh nén

| Mô hình | Đối chứng | Cỡ gói (B) | Điểm cắt thắng | Tổ hợp thắng | Trong đó dựa vào ngoại suy trên 5,8 kB |
|---|---|---|---|---|---|
| VWW | Ảnh thô | 27.654 | 16 | 56 | 56 |
| VWW | PNG trung bình / p95 | 18.602 / 23.439 | 11 / 12 | 30 / 40 | 30 / 40 |
| VWW | JPEG 75 trung bình / p95 | 2.547 / 3.443 | 0 / 0 | 0 / 0 | — |
| VWW | JPEG 90 trung bình / p95 | 3.985 / 5.284 | 0 / 0 | 0 / 0 | — |
| MobileNetV2 | Ảnh thô | 27.654 | 18 | 84 | 84 |
| MobileNetV2 | PNG trung bình / p95 | 18.602 / 23.439 | 16 / 16 | 54 / 70 | 54 / 70 |
| MobileNetV2 | JPEG 75 trung bình / p95 | 2.547 / 3.443 | 0 / 0 | 0 / 0 | — |
| MobileNetV2 | JPEG 90 trung bình / p95 | 3.985 / 5.284 | 0 / 0 | 0 / 0 | — |

- **Khi so với ảnh đã nén JPEG, ảnh không còn thắng.** Không điểm cắt nào của VWW hay MobileNetV2 thắng JPEG ở bất kỳ mức chất lượng, thống kê, độ chính xác phần đầu hay t_edge nào trong bảng.
- Trường hợp gần nhất:
  - VWW cắt sau dw6, phần đầu INT8/4, t_edge 99,5 ms: 2,60 mJ, so với 1,98 mJ khi gửi JPEG 75 (cao hơn 31 %);
  - MobileNetV2 cắt sau khối 7, cùng điều kiện: 2,64 mJ so với 1,98 mJ (cao hơn 34 %).
- Mọi miền thắng của bản 1 ở hai mô hình ảnh đều đến từ việc so với ảnh thô hoặc PNG, tức là đối chứng trên 5,8 kB, nơi số connection event là ngoại suy.
- Kết luận này đứng được ngay cả khi đối chứng được ưu ái (mã JPEG trên MCU tính bằng 0). Nếu tính chi phí mã JPEG thật thì đối chứng đắt lên, nên phần này cần số đo trước khi viết thành câu chắc chắn trong bài.

### 5.3 Phụ thuộc vào ngoại suy (mục 7(d))

- **VWW, MobileNetV2:** tất cả 140 tổ hợp thắng (56 + 84, so với ảnh thô) và 194 tổ hợp thắng so với PNG đều dựa vào ngoại suy trên 5.824 B. Mọi điểm cắt thắng đều chỉ thắng nhờ ngoại suy.
- **Autoencoder FC:** 2 tổ hợp thắng, không tổ hợp nào dựa vào ngoại suy.
- Các mô hình khác không có tổ hợp thắng.

### 5.4 Từng mô hình

- **C5:** không thắng ở trạng thái radio này, khớp số đo của nhóm. Gần nhất vẫn là s2, phần đầu INT8/4, t_edge 99,5 ms: 2,21 mJ, so với 1,42 mJ khi gửi S0c (gửi S0 thô là 1,44 mJ).
- **KWS:** với luật chính, map sau avgpool chỉ còn 66 B (bản 1 là 192 B). Vẫn không thắng: gần nhất 1,92 mJ so với 1,48 mJ khi gửi MFCC.
- **Autoencoder FC:** với luật chính, đầu vào 640 phần tử chỉ còn 642 B (bản 1 là 1.920 B). fc1 (130 B) thắng ở phần đầu FP32: 1,503 mJ so với 1,513 mJ khi gửi đầu vào, chênh 0,6 %. Mức chênh này nhỏ hơn nhiều so với sai số của mô hình (±4,2 %, bỏ-một-điểm tới 17 % trong vùng 96–1.536 B), nên đây không phải miền thắng chắc chắn.
- **Hannun 2019:** không có điểm cắt nào thắng.
  - Tensor giữa nhỏ nhất (6.400 B, sau khối 16) đã lớn hơn đầu vào (5.890 B); sau lớp đầu tiên tensor là 188 kB. Mạng không thu hẹp đặc trưng sớm.
  - Chạy toàn bộ trên thiết bị tốn khoảng 1,93 J mỗi cửa sổ 29,44 s ở FP32 (0,48 J ở INT8/4), so với khoảng 48 mJ khi gửi đầu vào (phần lớn là giữ kết nối).
  - Trọng số 10,5 MB ở INT8, không vừa 1 MB flash. Phần đầu không vừa 256 KB RAM ở điểm cắt nào, trừ điểm gửi đầu vào.
  - E3 (DPU KV260 có biên dịch được Conv1D rộng 16 và shortcut đệm kênh không) chưa kiểm; không ảnh hưởng kết luận.

### 5.5 Độ nhạy theo luật scale

| Mô hình | Một scale mỗi kênh cho mọi tensor (luật chính bản 1) | Một scale cho cả tensor |
|---|---|---|
| VWW | 16 điểm thắng ảnh thô; 0 thắng JPEG 75 | 17 điểm thắng ảnh thô; 0 thắng JPEG 75 |
| MobileNetV2 | 17 điểm thắng ảnh thô; 0 thắng JPEG 75 | 18 điểm thắng ảnh thô; 0 thắng JPEG 75 |
| Autoencoder FC | 4 điểm (fc1, fc2, fc3, fc5) | 1 điểm (fc1) |
| KWS, IC, Hannun | Không có | Không có |

Kết luận "ảnh không thắng JPEG" không đổi theo luật scale. Chỉ autoencoder đổi theo luật, như bản 1 đã báo.

## 6. Ứng viên mô hình phụ cho ngày 13/12

Danh sách vẫn trống. Hannun là CNN ECG duy nhất đã đưa vào, nhưng trượt ba trong bốn điều kiện của file tiêu chí:
- (a) phần đầu không nhẹ và không thu hẹp sớm;
- (c) phần đầu không vừa RAM ở điểm cắt nào ngoài đầu vào;
- (d) không có miền thắng dự báo.

Nếu SV1 lấy được PDF của Kiranyaz, Acharya, Yildirim, mình đọc theo đúng thứ tự trong file tiêu chí và ghi từng bài vào file tiêu chí (hoặc bản 3) trước khi tính số của bài đó.

## 7. Hạn chế

- Là phép chiếu từ hệ số đo trên C5 và nRF52840, chỉ có một trạng thái radio. Coded, 1M, P_conn theo interval và latency sẽ có ở bản 3 sau lab H5.
- 1,21 nJ/MAC đo trên conv 1-D FP32 của C5. Depthwise conv, chiếm phần lớn MobileNet, có thể tốn năng lượng mỗi MAC khác.
- Đối chứng nén được ưu ái: mã JPEG, PNG, S0c trên thiết bị tính bằng 0 năng lượng và 0 thời gian; giải mã ở edge nằm trong dải t_edge. Cỡ JPEG gồm cả header JFIF; nếu bỏ header dùng chung bảng thì đối chứng còn rẻ hơn.
- Chưa đo độ chính xác của mô hình ảnh trên ảnh đã nén JPEG; giả định không đổi.
- t_edge của các mô hình khác C5 chưa đo, chỉ dùng dải của C5 (7,4–99,5 ms). Với Hannun, phần đuôi lớn hơn C5 nhiều nên dải này có thể thấp.
- Gói trên 5,8 kB dùng ngoại suy. Gói 96–1.536 B nội suy giữa hai điểm đo xa nhau (mục 4).
- Phần đầu INT8 chỉ là dải ước lượng (rẻ hơn 2–4 lần), chưa đo.
- Chỉ có một CNN ECG, và mô hình đó không phù hợp với thiết bị.

## 8. Hồ sơ

| File | SHA-256 |
|---|---|
| `ml/configs/layer_cost_model_criteria_v2.json` (commit `e64898b`) | `b55c07f1…` |
| `ml/scripts/layer_cost_image_codecs_v2.py` | `d6669a8b…` |
| `ml/scripts/layer_cost_table_v2.py` | `159610e5…` |
| `ml/scripts/test_layer_cost_table_v2.py` (10 test, đạt ở chế độ thường và `-O`) | `006e3b0d…` |
| `ml/results/layer-cost-v2/image-codecs/image_codecs.csv` (100 ảnh: id COCO, SHA ảnh gốc, cỡ từng cách mã) | `2bef66ef…` |
| `ml/results/layer-cost-v2/image-codecs/image_codecs.json` | `3181d62a…` |
| `ml/results/layer-cost-v2/layers.csv` (112 ranh giới) | `72ebc3a5…` |
| `ml/results/layer-cost-v2/regions.csv` (2.505 tổ hợp) | `1de6751c…` |
| `ml/results/layer-cost-v2/summary.json` | `0507af9b…` |
| `ml/results/layer-cost-v2/table.md` | `c853902e…` |

Đầu vào được ghim SHA trong script: file tiêu chí v2, `results/week10/device/analysis/table_iii_week10.csv`, `results/week11/device/tc5_etx-20261127/summary.json`, `results/week11/device/analysis/compression-20261120/codec_results.json`, `image_codecs.json`, cùng SHA của 4 file code MLPerf Tiny và 2 file code `awni/ecg` đã đọc.

Test kiểm: với luật một scale mỗi kênh, bản 2 cho đúng từng ranh giới của bản 1, trừ ranh giới cuối (0 B); số MAC và trọng số của Hannun khớp tính tay ở các khối 1, 2, 5 và phần cuối; dự đoán C5 khớp bản 1; luật thắng đòi thắng cả đối chứng lẫn chạy toàn bộ trên thiết bị.
