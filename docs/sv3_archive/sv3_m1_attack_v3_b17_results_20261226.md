# Phụ lục b17: kết quả 17 cặp B_composite từ s1, s3, s6, s7 trên DS1

Ngày 26/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Phụ lục: [`sv3_m1_attack_v3_b17_appendix_20261224.md`](sv3_m1_attack_v3_b17_appendix_20261224.md).

**Tóm tắt.**
- Bốn điểm cắt s1, s3, s6, s7 đều có Π ≤ 0,068 trên DS1, đúng mức đã đoán trước khi chạy. Mức yêu cầu Π_min là 0,5.
- Kẻ tấn công mạnh nhất ở cả bốn điểm là tấn công ghép sang s8, như s0, s2, s4, s5 ở r5.
- Cùng với r5, **mọi điểm cắt s0–s9 của checkpoint A trên DS1 đều không đạt Π_min**.

**Đọc trước.**
- Bốn giá trị mới là **cận trên**: không có kẻ tấn công huấn luyện riêng tại các điểm này, nên Π thật chỉ có thể bằng hoặc thấp hơn. Cận trên dưới 0,5 đủ để kết luận "không đạt".
- Đây là số phát triển trên DS1 (22 bệnh nhân, đều có trong tập train của A), không phải số chính của bài. Số chính lấy từ lượt DS2 riêng tư.
- Kết quả gần như suy ra được từ r5 nên không phải một phép thử độc lập cho lập luận tấn công ghép.
- Không chọn ngưỡng, hành động hay cấu hình nào từ các số này. DS2 chưa mở cho phần riêng tư.

## 1. Lượt chạy

| | |
|---|---|
| File cho phép | `ml/provenance/m1-attack-v3-b17-auth-20261226/`, SHA `a1fe2f30…`, commit `54172c2` trước khi chạy |
| Lệnh | `attack_m1_v3_b17.py run --items bk`, một lần, tại commit `54172c2` |
| Thời gian (UTC) | 25/12, 17:16:06–17:35:41, khoảng 20 phút |
| Mã thoát, stderr | 0, trống |
| Receipt | `ml/provenance/m1-attack-v3-b17-run-20261226/receipt.json`, SHA `a8853809…` |
| Huấn luyện | Không. Chỉ dùng 18 file kẻ tấn công đã lưu |

Kiểm tự động trước khi ra số mới, đều đạt:
- golden 20 nhịp ở s1, s3, s6, s7 trùng từng bit;
- kẻ tấn công ở sáu điểm đích cho lại đúng dự đoán đã lưu của r5;
- sáu cặp ghép cũ của r5 tính lại trùng từng nhịp, chênh log-xác suất bằng 0.

## 2. Π theo nhịp và Π_k10

| Điểm cắt | Π (k = 1) | CI95 | Đích của kẻ tấn công mạnh nhất | Π_k10 | Nguồn |
|---|---|---|---|---|---|
| s0 | 0,068 | 0,062–0,073 | s8 (ghép) | 0,006 | r5 |
| **s1** | **≤ 0,068** | 0,063–0,073 | s8 (ghép) | ≤ 0,006 | phụ lục b17, cận trên |
| s2 | 0,068 | 0,062–0,073 | s8 (ghép) | 0,003 | r5 |
| **s3** | **≤ 0,068** | 0,062–0,073 | s8 (ghép) | ≤ 0,005 | phụ lục b17, cận trên |
| s4 | 0,068 | 0,062–0,073 | s8 (ghép) | 0,005 | r5 |
| s5 | 0,068 | 0,062–0,073 | s8 (ghép) | 0,005 | r5 |
| **s6** | **≤ 0,068** | 0,062–0,073 | s8 (ghép) | ≤ 0,005 | phụ lục b17, cận trên |
| **s7** | **≤ 0,068** | 0,062–0,073 | s8 (ghép) | ≤ 0,006 | phụ lục b17, cận trên |
| s8 | 0,068 | 0,062–0,073 | tại chỗ | 0,004 | r5 |
| s9 | 0,102 | 0,095–0,110 | tại chỗ | 0,006 | r5 |

- N = 22, 24.475 nhịp test, trung bình 3 seed. CI95 bootstrap theo khối 10 nhịp trong từng bệnh nhân, 2.000 lần.
- Π_k10 là giá trị xấu nhất trên hai chế độ chọn nhịp và ba cách gộp. Nó chỉ dùng để thảo luận, không phải luật quyết định.

**Adv của từng cặp** (cao hơn là kẻ tấn công mạnh hơn):

| Nguồn \ đích | s2 | s4 | s5 | s8 | s9 | s10 |
|---|---|---|---|---|---|---|
| s1 | 0,900 | 0,919 | 0,924 | 0,932 | 0,898 | 0,713 |
| s3 | – | 0,919 | 0,924 | 0,932 | 0,898 | 0,713 |
| s6 | – | – | – | 0,932 | 0,898 | 0,713 |
| s7 | – | – | – | 0,932 | 0,898 | 0,713 |

Ở mỗi đích, Adv của các nguồn khác nhau không quá 0,001, và khớp với s0, s2, s4, s5 của r5. Edge chạy tiếp phần còn lại của mạng nên nhận được gần như cùng một tensor ở điểm đích, bất kể thiết bị cắt ở đâu trước đó.

## 3. Bỏ phiếu k nhịp (cận trên)

**Khối liên tiếp**

| Nguồn | k = 2 | k = 5 | k = 10 | k = 20 | k = 50 | k = 100 |
|---|---|---|---|---|---|---|
| s1 | 0,048 (0,045–0,050) | 0,038 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,021 (0,011–0,032) | 0,017 (0,004–0,030) |
| s3 | 0,048 (0,045–0,050) | 0,038 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,022 (0,012–0,032) | 0,017 (0,004–0,030) |
| s6 | 0,048 (0,045–0,050) | 0,039 (0,034–0,043) | 0,035 (0,030–0,040) | 0,030 (0,023–0,037) | 0,025 (0,015–0,035) | 0,023 (0,010–0,037) |
| s7 | 0,048 (0,045–0,050) | 0,039 (0,034–0,043) | 0,035 (0,030–0,040) | 0,030 (0,024–0,037) | 0,025 (0,015–0,035) | 0,023 (0,010–0,037) |

**Rải rác**

| Nguồn | k = 2 | k = 5 | k = 10 | k = 20 | k = 50 | k = 100 |
|---|---|---|---|---|---|---|
| s1 | 0,040 (0,000–0,143) | 0,014 (0,000–0,048) | 0,006 (0,000–0,048) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s3 | 0,040 (0,000–0,127) | 0,013 (0,000–0,048) | 0,005 (0,000–0,048) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s6 | 0,037 (0,000–0,111) | 0,014 (0,000–0,048) | 0,005 (0,000–0,048) | 0,001 (0,000–0,000) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s7 | 0,040 (0,000–0,095) | 0,016 (0,000–0,048) | 0,006 (0,000–0,048) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |

Mỗi ô là cặp và cách gộp mạnh nhất trong chế độ đó. Khoảng của khối liên tiếp là bootstrap khối trong từng bệnh nhân. Khoảng của chế độ rải rác là phân vị trên 200 lần rút, mỗi lần chỉ 22 khối nên rộng.

## 4. Kiểm lại sau khi chạy

`recompute_from_predictions.py` tính lại từ dự đoán từng nhịp, không gọi mã của runner:

| Phần | Số giá trị | Chênh lớn nhất |
|---|---|---|
| Adv, Π của 17 cặp và 4 nguồn | 72 | 0 |
| CI95 bootstrap của Π | 8 | 7 × 10⁻¹⁸ |
| Bỏ phiếu cứng và mềm, hai chế độ, bảy giá trị k | 1.428 | 0 |

Kết quả ở chế độ thường và `-O` trùng nhau. **Chưa tính lại độc lập:** 238 dòng của cách gộp "trung bình tensor" (cần chạy mô hình) và khoảng tin cậy của mục k.

## 5. Dùng vào đâu

- **LUT DS1 r2:** `ml/scripts/make_i3_ds1_rows_r2.py` giữ nguyên 31 dòng của r1 và thêm 8 dòng (Π, Π_k10 ở s1, s3, s6, s7), mỗi dòng ghi "CẬN TRÊN". Sau r2, mọi hành động có gửi dữ liệu đều có Π trên DS1.
- **Lượt DS2 riêng tư:** đây là phía DS1 của bảng so ΔΠ. 17 cặp trên DS2 cần file cho phép riêng.
- s1 và s3 đã bị loại khỏi tập hành động G5-final vì chất lượng trên DS2 (đường DPU), nên số ở hai điểm này chỉ để mô tả.

## 6. Hồ sơ

| File | SHA-256 |
|---|---|
| `receipt.json` | `a88538093a9266420c4f53fc5ee5b74cd06db404c279f73af2f41865b0c3dc72` |
| `results/b17-result.json` | `5120f8b7171fd3b5ffd8a42adab30348675a8664b07fe73f474d691a95d52e3e` |
| `results/k17-result.json` | `3d68ca6f94e35aec15a90b50343a70e747f4b744667933677df048bc65447647` |

17 file dự đoán theo từng nhịp chỉ giữ ở máy SV3, SHA-256 nằm trong receipt.
