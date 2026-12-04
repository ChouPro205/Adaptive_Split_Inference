# Bảng chi phí từng lớp, bản 1 (bản đồ hòa vốn)

Ngày 30/11/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Hạn bản 1 là 06/12; bản 2 (09/12) thêm số lab H5.

**Đọc trước.**
- Đây là phép chiếu có dải, không phải số đo (hướng dẫn tuần 11–24, mục 5.3b). Không dùng MITDB, không mở DS2.
- Mô hình được chọn theo file tiêu chí `ml/configs/layer_cost_model_criteria_v1.json` (SHA `026543dc…`). File này push ở commit `2824885`, trước khi khảo sát.
- Chạy lại bằng một lệnh, và kiểm mọi file đầu ra bằng `--check`:

```bash
python -I -B ml/scripts/layer_cost_table_v1.py --output ml/results/layer-cost-v1 --check
```

## 1. Mô hình

**Đưa vào (6):**

| Mô hình | Nguồn | Ghi chú |
|---|---|---|
| C5 | `ml/src/mitdb_baseline_model.py` | Điểm đối chứng; 11 điểm cắt trùng s0–s10 của dự án |
| MLPerf Tiny KWS, DS-CNN | Code chính thức mlcommons/tiny (đọc ngày 30/11, SHA ghi trong `summary.json`) | Đầu vào 49 × 10 MFCC |
| MLPerf Tiny VWW, MobileNetV1 0,25 | Như trên | Đầu vào 96 × 96 × 3 |
| MLPerf Tiny IC, ResNet-8 | Như trên | Giả định duy nhất: 26 bộ lọc như `train.py` chính thức gọi; bài v1.0 mô tả 16 |
| MLPerf Tiny AD, autoencoder FC | Như trên | 640-128×4-8-128×4-640 |
| MobileNetV2 0,35, 96 × 96 | Sandler et al. 2018, bảng 2 | Cấu hình đã khai trong file tiêu chí |

**Chưa đưa vào, gồm cả 5 CNN ECG:**

| Ứng viên | Lý do |
|---|---|
| Kiranyaz et al., IEEE TBME 2016 | Không truy cập được toàn văn ngày 30/11, chưa đọc |
| Acharya et al., Comput. Biol. Med. 2017 | Như trên |
| Kachuee et al., IEEE ICHI 2018 | Đã đọc (arXiv 1805.00794). Trượt I1 vì thiếu hai thông tin: độ dài đầu vào cố định không nêu; "13 weight layers" không khớp với năm khối residual, hai lớp FC 32 và lớp softmax |
| Yildirim et al., Comput. Biol. Med. 2018 | Không truy cập được toàn văn, chưa đọc |
| Hannun et al., Nat. Med. 2019 | Europe PMC báo lỗi 503 ngày 30/11. Code chính thức (awni/ecg) nhận đầu vào độ dài thay đổi, nên chưa kiểm được I2 khi chưa đọc bài |

Hướng dẫn yêu cầu 2–4 CNN ECG; bản 1 chưa có bài nào. Nếu có PDF của Kiranyaz, Acharya, Yildirim (qua thư viện trường), bản 2 sẽ đọc theo đúng thứ tự trong file tiêu chí và bổ sung. Danh sách ứng viên mô hình phụ cho ngày 13/12 lấy từ các CNN ECG được đưa vào, nên hiện còn trống.

## 2. Cách tính

**Ở mỗi ranh giới lớp, script tính:**
- byte gửi (INT8 cộng một scale FP16 mỗi kênh, như C5);
- khung I1 (+74 B) và số mảnh BLE (236 B mỗi mảnh ở MTU 247);
- MAC và trọng số cộng dồn của phần đầu;
- RAM đỉnh của phần đầu (FP32 và INT8, gồm bộ đệm gửi).

**Năng lượng mỗi lần suy luận** tính ở trạng thái radio 2M, interval 15 ms, latency 0, hàng đợi rỗng:
- **E_dev** = 1,21 nJ/MAC (FP32, radio bật) cộng 26,2 nJ cho mỗi phần tử lượng tử. Hệ số lượng tử lấy từ s0 của C5, là điểm cắt duy nhất không có MAC. Phần đầu INT8 được chiếu là rẻ hơn 2–4 lần.
- **E_tx** = năng lượng burst đo ở TC5, nội suy theo số byte giữa 10 điểm đo; ngoài khoảng 96–5824 B thì kéo dài theo độ dốc của TC5. Theo TC3, không dùng 0,24 µJ/B cho gói vừa một event.
  - Lần chạy đầu dùng công thức nhiều event của TC5 cho mọi gói, và s0 của C5 bị dự đoán cao hơn số đo 23,7 %. Đúng như TC5 đã báo: gói vừa một event tốn gần như nhau bất kể số byte. Bản này vì thế nội suy trực tiếp từ số đo burst.
- **E_wait** = 1,70 µJ/ms × t_wait cộng phần chặn còn lại 17,2 µJ. Phần chặn 115 µJ trừ đi trung bình event dữ liệu cuối (97,8 µJ), vì event đó đã tính trong E_tx.
- **t_wait** = t_edge + 16,9 ms (chênh trung bình đo ở tuần 10).
- **t_edge:**
  - C5 dùng số đo theo từng điểm cắt;
  - mô hình khác dùng dải đo của C5, 7,4–99,5 ms.
- **Mỗi lần suy luận** cộng thêm công suất giữ kết nối 1,58 mW cho phần còn lại của chu kỳ 800 ms. Nếu một chu kỳ dài hơn 800 ms thì lấy đúng độ dài chu kỳ.
- **Điểm cắt "có miền thắng"** khi tốn ít năng lượng hơn cả gửi đầu vào lẫn chạy toàn bộ trên thiết bị (S10 giữ kết nối), ở ít nhất một tổ hợp t_edge và độ chính xác phần đầu (FP32, INT8/2, INT8/4).

## 3. Kiểm với C5 (11 điểm đo tuần 10)

| s | Byte | E chu kỳ đo (µJ) | Dự đoán (µJ) | Sai số |
|---|---|---|---|---|
| 0 | 362 | 299,5 | 286,9 | −4,2 % |
| 1 | 5792 | 1891,6 | 1840,2 | −2,7 % |
| 2 | 2912 | 1705,9 | 1642,8 | −3,7 % |
| 3 | 5824 | 3053,3 | 2987,9 | −2,1 % |
| 4 | 2944 | 3284,7 | 3295,2 | +0,3 % |
| 5 | 4416 | 4458,9 | 4525,7 | +1,5 % |
| 6 | 2256 | 5133,7 | 5201,3 | +1,3 % |
| 7 | 3008 | 6253,7 | 6255,3 | +0,0 % |
| 8 | 1536 | 7059,4 | 6937,9 | −1,7 % |
| 9 | 96 | 6738,1 | 6548,5 | −2,8 % |
| 10 | 15 | 6545,7 | 6362,2 | −2,8 % |

- Sai số tuyệt đối lớn nhất là 4,2 %.
- Phần E_tx của phép kiểm này không độc lập, vì E_tx nội suy từ chính số đo TC5 của C5. Phần E_dev và E_wait thì độc lập: E_dev chỉ dùng 1,21 nJ/MAC và hệ số lượng tử lấy từ s0.

## 4. Kết quả

| Mô hình | Tổng MAC | Đầu vào gửi (B) | Tensor giữa nhỏ nhất (B) | Chỉ thiết bị vừa 256 KB (FP32) | Điểm cắt có miền thắng | Trong đó phần đầu vừa 256 KB | Độ nhạy: một scale cho cả tensor |
|---|---|---|---|---|---|---|---|
| C5 | 5.258.016 | 362 | 96 | Có | Không có | — | Không có |
| KWS DS-CNN | 2.656.768 | 492 | 192 | Có | Không có | — | Không có |
| VWW MobileNetV1 0,25 | 7.489.664 | 27.654 | 768 | Có | 16 điểm (1–18, trừ 3, 7) | Cả 16 | 17 điểm |
| IC ResNet-8 | 32.562.192 | 3.078 | 312 | Không | Không có | — | Không có |
| AD autoencoder FC | 264.192 | 1.920 | 24 | Có | 1, 2, 3, 5 | Cả 4 | Chỉ 1 |
| MobileNetV2 0,35 | 11.934.128 | 27.654 | 616 | Không | 17 điểm (khối 1–17) | Không điểm nào | 18 điểm |

- **C5:** không điểm cắt nào có miền thắng ở trạng thái radio này, khớp với số đo của nhóm. Gần nhất là s2 với phần đầu INT8/4 và t_edge 7,4 ms: 2,20 mJ so với 1,42 mJ khi gửi đầu vào.
- **Ảnh 96 × 96 (VWW, MobileNetV2):** điểm cắt giữa thắng chủ yếu vì đầu vào 27,6 kB tốn nhiều connection event, còn đặc trưng sau vài lớp chỉ còn dưới 1 kB.
  - Số event của gói trên 5,8 kB là ngoại suy, cột `events_extrapolated` đánh dấu.
  - VWW thắng ở nhiều tổ hợp nhất khi phần đầu FP32 (16 điểm); với INT8/4 chỉ còn 1 điểm, vì chạy toàn bộ trên thiết bị khi đó rẻ đi nhiều.
  - MobileNetV2 có miền thắng nhưng phần đầu FP32 không vừa 256 KB RAM ở điểm cắt nào; bản INT8 có trong `layers.csv`.
- **Autoencoder FC:** kết quả phụ thuộc quy tắc scale. Một scale mỗi kênh với vector 640 làm đầu vào phình lên 1.920 B. Với một scale cho cả tensor, chỉ còn fc1 thắng.

## 5. Hạn chế

- Là phép chiếu từ hệ số đo trên C5 và nRF52840; chỉ có một trạng thái radio. Coded, 1M, P_conn theo interval và latency sẽ có ở bản 2 sau lab H5.
- t_edge của các mô hình khác chưa đo, chỉ dùng dải của C5. Gói trên 5,8 kB dùng ngoại suy.
- Phần đầu INT8 chỉ là dải ước lượng (rẻ hơn 2–4 lần), chưa đo.
- Chưa có CNN ECG nào ngoài C5 (mục 1).

## 6. Hồ sơ

| File | SHA-256 |
|---|---|
| `ml/scripts/layer_cost_table_v1.py` | `6b131148…` |
| `ml/results/layer-cost-v1/layers.csv` (93 ranh giới) | `1dc762d1…` |
| `ml/results/layer-cost-v1/regions.csv` | `ea15bbfc…` |
| `ml/results/layer-cost-v1/summary.json` | `e39db899…` |
| `ml/results/layer-cost-v1/table.md` | `e6b970e0…` |
| `ml/results/layer-cost-v1/SHA256SUMS.txt` | `83fa18a4…` |

Đầu vào được ghim SHA trong script: file tiêu chí, `results/week10/device/analysis/table_iii_week10.csv`, `results/week11/device/tc5_etx-20261127/summary.json`, và SHA của 4 file code MLPerf Tiny đã đọc.
