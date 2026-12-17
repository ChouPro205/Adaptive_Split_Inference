# Plan KA4: gói s10 INT8 cho CMSIS-NN (bản nháp, 17/12/2026)

Người lập: SV3. Bản máy đọc là `ml/configs/s10_int8_ptq_plan_v1.json`; file này chỉ tóm tắt. Nếu hai file khác nhau thì file JSON là chuẩn.

Trạng thái: **nháp, chưa khóa**. Viết trước khi đọc bất kỳ dữ liệu MITDB nào cho việc này. Bốn câu hỏi Q1–Q4 gửi SV1 trước khi khóa.

## 1. Việc gì

- Lượng tử sau huấn luyện checkpoint A (C5-seed20261101, epoch 4) sang INT8, toàn mạng, chỉ dùng cho hành động s10.
- Không huấn luyện lại, không đổi kiến trúc.
- Đây là việc KA4 trong lịch nhóm ngày 17/12 của SV1 (mục 5.1). Hạn 27/12, trần 4 ngày công.

## 2. Số học (để CMSIS-NN chạy thẳng)

| Phần | Cách lượng tử |
|---|---|
| Kích hoạt | INT8 theo tensor, có zero point. Scale và zero point theo TFLite (qmin −128, qmax 127). Sau ReLU, zero point = −128 |
| Trọng số conv | INT8 đối xứng theo kênh ra, trong [−127, 127] |
| Trọng số FC | Theo kênh hoặc theo tensor: câu hỏi Q1, mặc định theo tensor |
| Bias | INT32, `round(b / (s_in · s_w))` |
| Đổi thang | Bộ nhân Q31 và số dịch theo kênh (TFLite QuantizeMultiplier); làm tròn kép kiểu TFLite |
| MaxPool | Cùng scale và zero point ở vào và ra |
| Đầu vào | Trên thiết bị: `q = clamp(roundf(x · inv_scale) + zp, −128, 127)`, một phép nhân float32. Golden có sẵn `q_in` để kiểm từ bước sau |
| Bố cục | Kích hoạt NHWC (H = 1). Trọng số conv OHWI. Cột của FC1 hoán vị theo thứ tự NHWC (`l·64 + c`), vì PyTorch làm phẳng theo `c·22 + l` |

## 3. Dữ liệu

- **Hiệu chuẩn:** toàn bộ 41.472 nhịp DS1 train. Lấy min và max theo tensor của mô hình FP32, chạy trên CPU một luồng.
- **Đánh giá:** DS1 validation, 9.523 nhịp. DS2 không mở.
- **Dự phòng:** nếu phương án min/max trượt cổng, chạy một lần phương án percentile 0,01 % / 99,99 %, rồi báo cả hai. Không thử phương án nào khác.

## 4. Cổng (nửa DS1 của cổng 2 trong lịch nhóm)

- **Luật:** macro-F1 bốn lớp (N, S, V, F) của `int8_s10` ≥ 19/20 × macro-F1 của `fp32_A`, so bằng phân số chính xác, trên dòng `validation_all` (9.523 nhịp).
- **Vì sao dòng này:** đây là dòng mà khóa checkpoint, các dòng LUT DS1 và bài ICISN đã dùng.
- **Mẫu số:** `11488986689/20219195700`, tức số của lần chạy thử 03/12 (`summary.json` `869c12bf…`). Script tính lại FP32 và phải ra đúng phân số này.
- Dòng bỏ record 118 vẫn báo, nhưng không dùng để quyết.
- Phần còn lại của cổng 2 không thuộc plan này:
  - khớp từng byte trên dongle: SV1 kiểm;
  - lọc tiện ích trên DS2: phần (b) của lượt DS2 riêng tư.

## 5. Bàn giao (`ml/results/s10-int8-v1/`)

- `head_int8_parameters.h`
- `s10_int8_ref.py`: bản tham chiếu chỉ dùng số nguyên, là chuẩn cho thiết bị.
- `s10_int8_golden20.npz` và `.json`: đầu ra INT8 của mọi lớp, logits và nhãn.
  - Mặc định lấy 5 nhịp mỗi lớp N, S, V, F từ DS1 train (câu hỏi Q4).
  - 20 nhịp golden của gói A đều là lớp N, nên không kiểm được đủ bốn nhãn.
- `quality.json`, `manifest.json`, `SHA256SUMS.txt`.

Gói vẫn được bàn giao kể cả khi trượt cổng, vì bản đồ hòa vốn vẫn cần số thời gian và năng lượng của nó.

## 6. Kiểm trước khi bàn giao

- SHA của mọi đầu vào đều khớp; không file `test_*` nào được mở.
- FP32 tính lại ra đúng phân số của lần chạy thử 03/12.
- Mô hình FP32 sau khi hoán vị cột FC1 cho cùng logits (lệch ≤ 1e-5).
- Chạy bản tham chiếu hai lần cho kết quả trùng nhau.
- Đọc ngược header ra mảng thì trùng từng byte với mảng đã dùng.
- Không có tràn INT32.
- Test đạt ở chế độ thường và `-O`.
- Tùy chọn, trước 31/12: biên dịch chuỗi gọi CMSIS-NN trên máy host và đối chiếu golden.

## 7. Trình tự

1. Gửi plan cho SV1, kèm Q1–Q4.
2. Viết code và test; smoke trên dữ liệu ngẫu nhiên (không đọc MITDB).
3. Khóa plan khi có câu trả lời của SV1. Câu hỏi chưa được trả lời thì dùng mặc định.
4. Người dùng cung cấp file `S10_INT8_PTQ_AUTHORIZATION`, ghim SHA của plan, script, bản tham chiếu, test và khóa checkpoint, với `allow_DS2 = false`.
5. Chạy build một lần trên DS1, rồi bàn giao.

## 8. Câu hỏi cho SV1

1. **Q1:** FC dùng trọng số theo kênh hay theo tensor? Câu trả lời phụ thuộc CMSIS-NN trong NCS v3.4.0 có kernel fully connected theo kênh hay không.
2. **Q2:** NCS v3.4.0 dùng phiên bản (hoặc commit) CMSIS-NN nào? Có để `CMSIS_NN_USE_SINGLE_ROUNDING` không định nghĩa không? Bản tham chiếu dùng làm tròn kép kiểu TFLite.
3. **Q3:** Dongle có bắt đầu từ nhịp float32 đã chuẩn hóa (như 50 nhịp lưu sẵn) và lượng tử theo công thức ở mục 2 không?
4. **Q4:** Golden dùng 5 nhịp mỗi lớp (mặc định), hay 20 nhịp của gói A đã có sẵn trên dongle?
