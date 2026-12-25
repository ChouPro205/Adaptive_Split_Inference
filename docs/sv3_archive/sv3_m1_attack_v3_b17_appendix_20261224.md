# Phụ lục b17 của protocol tấn công v3 r5 — tóm tắt (24/12/2026)

Người lập: SV3. Trạng thái: **chờ SV1 ký, chưa chạy trên MITDB, chưa có số nào**.

## Phụ lục đo gì

Protocol r5 không đo Π ở bốn điểm cắt s1, s3, s6, s7. Phụ lục bổ sung phần này trên DS1, không sửa r5.

| Nguồn | Đích (nơi đã có kẻ tấn công) | Số cặp |
|---|---|---|
| s1 | s2, s4, s5, s8, s9, s10 | 6 |
| s3 | s4, s5, s8, s9, s10 | 5 |
| s6 | s8, s9, s10 | 3 |
| s7 | s8, s9, s10 | 3 |

- Với mỗi cặp, edge nhận tensor ở điểm nguồn, tự chạy tiếp mạng tới điểm đích, rồi dùng kẻ tấn công đã huấn luyện ở điểm đích. Đây là phép B_composite của r5.
- Không huấn luyện kẻ tấn công nào. 18 file kẻ tấn công được ghim SHA-256 trong phụ lục.
- **Π ở bốn điểm này là cận trên**, vì không có kẻ tấn công huấn luyện riêng tại đó. Cận trên dưới 0,5 đủ để kết luận không đạt Π_min; cận trên từ 0,5 trở lên thì chưa kết luận được gì.

## Hai mục, cho phép riêng

- **Mục b:** 17 cặp trên. SV1 đã đồng ý ngày 20/12.
- **Mục k:** bỏ phiếu k nhịp (Π_k10) cho cùng bốn nguồn, từ chính 17 cặp đó. LUT cũng thiếu Π_k10 ở bốn điểm này. SV1 chưa được hỏi về mục k, nên file cho phép liệt kê từng mục; bỏ `"k"` thì chỉ chạy mục b.

## Kiểm trước khi ra số mới

1. SHA-256 của file cho phép, phụ lục, plan, mã nguồn, kẻ tấn công đã lưu; số nhịp DS1 theo cách chia.
2. z_s1, z_s3, z_s6, z_s7 của 20 nhịp golden trùng từng bit với gói A.
3. Kẻ tấn công nạp lại phải ra đúng dự đoán đã lưu (cổng của r5).
4. Sáu cặp cũ của r5, mỗi đích một cặp, tính lại bằng runner mới phải trùng dự đoán đã lưu.

Sai một chỗ thì dừng, không ghi số nào, và báo SV1.

## Cách đọc khai trước

- Đã biết mọi số DS1 của r5 khi viết phụ lục. s0, s2, s4, s5, s8 đều có Π ≈ 0,068, nên dự kiến bốn điểm mới cũng gần 0,068.
- Kết quả chỉ để điền đủ bảng, không phải phép thử độc lập, và không dùng để chọn hành động hay tham số.
- s1 và s3 đã ra khỏi tập hành động G5-final vì trượt cổng chất lượng DS2 (đường DPU). Π ở hai điểm này chỉ để mô tả.

## File

| File | Vai trò |
|---|---|
| `ml/configs/mitdb_m1_attack_v3_r5_appendix_b17_v1.json` | Phụ lục |
| `ml/scripts/attack_m1_v3_b17.py` | Runner, gọi lại hàm của runner đã khóa `attack_m1_v3.py` |
| `ml/scripts/test_attack_m1_v3_b17.py` | 17 test |
| `ml/manifests/mitdb-attack-m1-v3-b17/plan-manifest.json` | SHA-256 của phụ lục, mã nguồn, 24 file đã lưu |
| `ml/provenance/m1-attack-v3-b17-code-20261224/` | Log test, preflight, smoke trên dữ liệu ngẫu nhiên |

Test đạt ở chế độ thường và `-O`, smoke đạt. Hai việc này chỉ cho biết mã chạy đúng thiết kế, không phải bằng chứng riêng tư.

## Sau khi SV1 ký

Chạy một lần trên DS1, trước 03/01. Sau đó thêm dòng Π và Π_k10 của bốn điểm vào LUT DS1. Trên DS2, 17 cặp này thuộc plan lượt riêng tư (KA6) và cần file cho phép riêng.
