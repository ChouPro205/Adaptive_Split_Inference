# Plan KA4: gói s10 INT8 cho CMSIS-NN (nháp 17/12, cập nhật 18–19/12/2026)

Người lập: SV3. Bản máy đọc là `ml/configs/s10_int8_ptq_plan_v1.json`; file này chỉ tóm tắt. Nếu hai file khác nhau thì file JSON là chuẩn.

**Trạng thái:** đã khóa ngày 19/12, sớm một ngày so với lịch 20/12.
- Bản nháp đầu ở commit `69296d8`. Viết trước khi đọc bất kỳ dữ liệu MITDB nào cho việc này.
- Ngày 18/12, SV1 trả lời Q1–Q4 và thêm hai điểm (mục 7, mục 8). Tin trả lời không đưa vào repo (luật 6.6); plan chỉ ghi SHA-256 của tin.
- Ngày 19/12 thêm C8 (mục 6, mục 9), rồi khóa.
- Đến lúc khóa chưa đọc dữ liệu MITDB nào cho việc này.
- Plan ghi SHA-256 của script build, bản tham chiếu, test và script C8 ở mục `authorization.files_at_lock`. Các file này nằm ở commit `fe6792d`.
- Sửa sau khi khóa thì phải ra phiên bản mới, ghi lý do và SHA cũ/mới, rồi gửi SV1.

## 1. Việc gì

- Lượng tử sau huấn luyện checkpoint A (C5-seed20261101, epoch 4) sang INT8, toàn mạng, chỉ dùng cho hành động s10.
- Không huấn luyện lại, không đổi kiến trúc.
- Đây là việc KA4 trong lịch nhóm ngày 17/12 của SV1 (mục 5.1). Hạn 27/12, trần 4 ngày công.

## 2. Số học (để CMSIS-NN chạy thẳng)

| Phần | Cách lượng tử |
|---|---|
| Kích hoạt | INT8 theo tensor, có zero point. Scale và zero point theo TFLite (qmin −128, qmax 127). Sau ReLU, zero point = −128 |
| Trọng số conv | INT8 đối xứng theo kênh ra, trong [−127, 127] |
| Trọng số FC | INT8 đối xứng **theo kênh** cho cả fc1 và fc2. SV1 trả lời Q1: NCS có `arm_fully_connected_per_channel_s8`, có đường DSP |
| Bias | INT32, `round(b / (s_in · s_w))` |
| Đổi thang | Bộ nhân Q31 và số dịch theo kênh (TFLite QuantizeMultiplier); làm tròn kép kiểu TFLite |
| MaxPool | Cùng scale và zero point ở vào và ra |
| Đầu vào | Trên thiết bị: `q = clamp(roundf(x · inv_scale) + zp, −128, 127)`, một phép nhân float32, không dùng `-ffast-math`. SV1 xác nhận (Q3); thời gian và năng lượng của bước này tính vào s10. Golden có sẵn `q_in` để kiểm từ bước sau |
| Bố cục | Kích hoạt NHWC (H = 1). Trọng số conv OHWI. Cột của FC1 hoán vị theo thứ tự NHWC (`l·64 + c`), vì PyTorch làm phẳng theo `c·22 + l` |

**Thư viện (SV1 trả lời Q2):**
- CMSIS-NN của NCS v3.4.0, commit `d20117c9e88cf9018d6fa06744dddac700c3e3a1`. `CMSIS_NN_USE_SINGLE_ROUNDING` không được định nghĩa.
- SV1 đã dịch thư viện này trên máy host và so với số học của plan trên dữ liệu ngẫu nhiên: 44/44 trường hợp trùng từng byte.
  - Script: `device/scripts/test_week14_cmsis_nn_host.py`, nhánh `dev/device-sv1`, commit `4b56fad`.
  - Phép thử này chạy đường C thường. Đường DSP được kiểm trên dongle bằng golden.

## 3. Dữ liệu

- **Hiệu chuẩn:** toàn bộ 41.472 nhịp DS1 train. Lấy min và max theo tensor của mô hình FP32, chạy trên CPU một luồng.
- **Đánh giá:** DS1 validation, 9.523 nhịp. DS2 không mở.
- **Dự phòng:** phương án percentile 0,01 % / 99,99 %, chạy tối đa một lần, chỉ khi phương án chính trượt cổng.

## 4. Cổng (nửa DS1 của cổng 2 trong lịch nhóm)

- **Luật:** macro-F1 bốn lớp (N, S, V, F) của `int8_s10` ≥ 19/20 × macro-F1 của `fp32_A`, so bằng phân số chính xác, trên dòng `validation_all` (9.523 nhịp).
- **Ngưỡng:** ≈ 0,539811. Mẫu số là `11488986689/20219195700`, tức số của lần chạy thử 03/12 (`summary.json` `869c12bf…`). Script tính lại FP32 và phải ra đúng phân số này.
- **SV1 đồng ý dòng này (18/12).** Bản khóa protocol G5 v2 (§3.1) sẽ ghi `validation_all` là dòng DS1 validation của lọc tiện ích, áp dụng cho mọi hành động.
- Dòng bỏ record 118 vẫn báo, nhưng không dùng để quyết.

## 5. Bàn giao (`ml/results/s10-int8-v1/`)

- `head_int8_parameters.h`
- `s10_int8_ref.py`: bản tham chiếu chỉ dùng số nguyên, là chuẩn cho thiết bị.
- `s10_int8_golden20.npz` và `.json`:
  - 5 nhịp mỗi lớp N, S, V, F lấy từ DS1 train (SV1 chọn ở Q4);
  - đầu ra INT8 của mọi lớp, logits và nhãn;
  - **SHA-256 đầu ra của từng lớp cho từng nhịp** (byte INT8, thứ tự NHWC). Toàn bộ các lớp của 20 nhịp khoảng 0,9 MB, không vừa flash, nên dongle so bằng SHA.
- `quality.json`, `manifest.json`, `SHA256SUMS.txt`.

## 6. Kiểm trước khi bàn giao

- SHA của mọi đầu vào đều khớp; không file `test_*` nào được mở.
- FP32 tính lại ra đúng phân số của lần chạy thử 03/12.
- Mô hình FP32 sau khi hoán vị cột FC1 cho cùng logits (lệch ≤ 1e-5).
- Chạy bản tham chiếu hai lần cho kết quả trùng nhau.
- Đọc ngược header ra mảng thì trùng từng byte với mảng đã dùng.
- Không có tràn INT32.
- Test đạt ở chế độ thường và `-O`.
- C8: cho cả mạng chạy qua CMSIS-NN trên máy host và so từng byte với bản tham chiếu (xem mục 9). Chạy trên gói thật trước khi giao; lệch một byte thì không giao.

## 7. Gói nào được giao (SV1, 18/12, mục 4)

| Kết quả | Gói giao |
|---|---|
| min/max qua cổng | min/max; không chạy percentile |
| min/max trượt, percentile qua | percentile |
| Cả hai trượt | min/max (phương án chính). Khi đó s10-int8 không được làm cấu hình chính của G5, nhưng SV1 vẫn đo trên dongle cho bản đồ hòa vốn |

Nếu có chạy percentile thì `quality.json` giữ cả hai kết quả.

## 8. Trình tự (SV1, 18/12, mục 3)

Chạy sau khi khóa protocol G5 v2. Lý do: điều kiện (2) của s10-int8 trong §3.1 dùng chính kết quả lượt này, nên chạy sau thì §0 của protocol mới ghi được "chưa thấy".

1. 18–20/12: viết code, test, smoke trên dữ liệu ngẫu nhiên (không đọc MITDB), xen với KA2.
2. 19/12 (lịch ghi 20/12): khóa plan; gửi SV1 SHA của plan, script build, bản tham chiếu, test và script C8. SV1 ghi SHA plan vào §3.1.
3. 22/12 tối: SV1 khóa protocol, rồi gửi file `S10_INT8_PTQ_AUTHORIZATION`. File này ghim SHA protocol v2, plan, script, bản tham chiếu, test và khóa checkpoint, với `allow_DS2 = false`.
4. 23/12: chạy build một lần trên DS1.
5. 24/12: giao gói.

Nếu protocol phải dùng ngày dự phòng 24/12 thì chạy sau đó, và vẫn giao trước hạn 27/12.

## 9. Mã nguồn (18/12, chưa đọc MITDB)

| File | Vai trò |
|---|---|
| `ml/scripts/s10_int8_ref.py` | Bản tham chiếu, chỉ dùng numpy và số nguyên int64; đọc `s10_int8_params.npz` |
| `ml/scripts/build_s10_int8.py` | Ba chế độ: `smoke` (nhịp ngẫu nhiên), `build` (cần file cho phép), `check` (kiểm lại gói, không đọc MITDB) |
| `ml/scripts/test_s10_int8.py` | 21 test trên dữ liệu ngẫu nhiên, so với các hàm kiểm vô hướng viết độc lập |
| `ml/scripts/check_s10_int8_cmsis_nn.py` | C8 (thêm 19/12): dịch shim của SV1 (`4b56fad`) cùng CMSIS-NN của NCS v3.4.0 (`d20117c9`, đường C thường) bằng gcc; nối đủ 15 lớp rồi so từng lớp, từng nhịp với bản tham chiếu. Cần gcc và mã nguồn CMSIS-NN (không có trong repo) |

**Quy ước TFLite đã chốt khi cài đặt** (ghi đủ trong file JSON):
- scale và zero point kích hoạt theo `GetAsymmetricQuantizationParams` (số học float32);
- trọng số `q = round(w · float32(1/scale))`;
- bias `q = round(b · float32(1/(s_in·s_w)))`;
- percentile tính chính xác bằng cách giữ hai đuôi khi đọc dữ liệu, nội suy float64;
- tràn INT32 được kiểm bằng cận trên tĩnh cho mọi đầu vào int8.

**Kết quả kiểm:**
- Test: 21/21 đạt ở cả chế độ thường và `-O`.
- Smoke trên nhịp ngẫu nhiên, đúng cỡ thật (41.472 nhịp hiệu chuẩn, 9.523 nhịp đánh giá), dùng trọng số checkpoint A:
  - hiệu chuẩn min/max 12 giây; đánh giá 97 giây; `check` đạt;
  - hiệu chuẩn percentile 42 giây.
- C8 trên gói smoke (19/12): 525/525 nhịp trùng từng byte ở cả 15 lớp và nhãn, ở chế độ thường và `-O`.
  - Gồm 20 nhịp golden (so cả SHA từng lớp và `q_in_hex`), 500 nhịp ngẫu nhiên, 5 nhịp biên (toàn 0, bão hòa hai phía, 472 giá trị đầu vào rơi đúng điểm .5).
  - Phép thử âm: đổi bước đầu vào sang làm tròn về số chẵn (`nearbyintf`) thì trượt đúng ở nhịp có điểm .5.
- Số smoke không dùng để chọn gì.
