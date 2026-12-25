# SV3 Model/Privacy — báo cáo tuần 14 (14/12–20/12/2026)

Người lập: SV3. Nhánh `dev/ml-sv3`. Viết ngày 25/12/2026, dựa trên commit và hồ sơ của tuần 14.

**Tóm tắt.**
- Plan lượng tử INT8 cho hành động s10 khóa ngày 19/12, sớm một ngày. Mã, test và phép kiểm với CMSIS-NN xong trước khi khóa. Đến lúc khóa chưa đọc dữ liệu MITDB nào cho việc này.
- Module thống kê G5 xong ngày 19/12 (hạn 03/01), mới thử trên dữ liệu giả.
- SV3 góp ý nháp 5 của protocol G5 v2 và nháp 4 của contract I3.
- Hồ sơ 10 file DPU đầu tiên của lượt DS2 được kiểm tính toàn vẹn ngày 19/12, chưa chấm điểm.
- **Tuần này không có số chất lượng hay riêng tư mới nào của SV3.** Số smoke chỉ để kiểm mã.

## 1. Việc theo lịch nhóm chốt ngày 17/12

| Mã | Việc | Hạn | Trạng thái cuối tuần 14 |
|---|---|---|---|
| KA1 | Gửi SV1 `summary.json` và `predictions.csv` của lượt DS2 đường CPU | 18/12 | Đã gửi, kèm SHA; dùng để chọn 100 nhịp G2 |
| KA2 | Góp ý nháp 5 protocol G5 v2 và nháp 4 I3 v1 | 21/12 | Đã gửi (protocol ghi tin 18/12); SV1 đưa vào nháp 6 |
| KA4 | Gói s10 INT8 | 27/12 | Plan khóa, mã xong; chờ file cho phép để build (mục 2) |
| KA6 | Plan lượt DS2 riêng tư | nháp 27/12 | Có nháp 1, chưa khóa |
| KA7 | Module thống kê G5 | 03/01 | Xong bản đầu (mục 3) |
| KA9 | Section II, Table I, III-C của bài tạp chí | 10/01 | Lập danh mục đọc 58 mục, 17 bài đã đọc toàn văn |

## 2. Gói s10 INT8: plan, mã và kiểm (KA4)

**Mục đích.** Lượng tử sau huấn luyện toàn mạng của checkpoint A sang INT8, chỉ cho s10 (chạy hết trên thiết bị). Không huấn luyện lại. Tóm tắt: [`sv3_s10_int8_ptq_plan_20261217.md`](sv3_archive/sv3_s10_int8_ptq_plan_20261217.md).

| Ngày | Commit | Nội dung |
|---|---|---|
| 17/12 | `69296d8` | Nháp plan, viết trước khi đọc dữ liệu |
| 18/12 | `db55035` | Bản tham chiếu số nguyên, script build, 21 test; sửa plan theo trả lời của SV1 |
| 19/12 | `7cd12e9`, `fe6792d` | Phép kiểm cả mạng với CMSIS-NN (C8); sửa kiểu xuống dòng của báo cáo |
| 19/12 | `b2946ec` | **Khóa plan**, SHA `fe4a33f9…` |

**Khai trước trong plan:**
- Hiệu chuẩn bằng min/max trên 41.472 nhịp DS1 train; percentile chỉ là phương án dự phòng, chạy tối đa một lần.
- Cổng: macro-F1 bốn lớp ≥ 19/20 × FP32 trên đủ 9.523 nhịp DS1 validation, tức khoảng 0,5398. Không mở DS2.
- Build một lần, sau khi khóa protocol G5 v2 và có file cho phép của SV1.
- C8 phải đạt trên gói thật; lệch một byte thì không giao.

**Đã kiểm, chỉ trên nhịp ngẫu nhiên:**
- 21/21 test đạt ở chế độ thường và `-O`.
- Smoke đúng cỡ thật chạy hết: hiệu chuẩn 12 giây, đánh giá 97 giây.
- C8: 525/525 nhịp trùng từng byte với CMSIS-NN của NCS v3.4.0 ở cả 15 lớp. Phép thử âm (đổi cách làm tròn đầu vào) trượt đúng như dự kiến.
- C8 chạy đường C thường trên máy host. Đường DSP phải kiểm trên dongle.

**Lỗi đã sửa trong ngày:** ở `7cd12e9`, hai script ghi file kiểu CRLF trên Windows nên SHA của báo cáo C8 không khớp bản trong Git. `fe6792d` ghi LF trên mọi hệ điều hành; nội dung báo cáo không đổi.

## 3. Module thống kê G5 (KA7)

`ml/scripts/g5_stats.py` (`71d55ca`, sửa xuống dòng ở `fe6792d`) đọc một CSV kết quả theo seed và tính theo protocol G5 v2 §14.3, §15:
- CI95 theo seed, chênh lệch ghép cặp bằng phân số chính xác;
- Wilcoxon chính xác, Holm theo họ, Wilson, Cliff's δ ghép cặp; Friedman và Nemenyi chỉ báo;
- quyết định N1, R1 và bảng quét p.

14 test đạt ở chế độ thường và `-O`, chỉ trên số giả, có đối chiếu với scipy và phép liệt kê mọi tổ hợp dấu. Chưa có kết quả G5 thật nào được chạy qua module. Các sửa đổi sau khi protocol khóa có hạn 03/01.

## 4. Góp ý protocol và kiểm hồ sơ DPU

- **Protocol và I3:** góp ý chính là khai đủ ai đã biết số DS2 nào và từ khi nào; dùng dòng đủ 9.523 nhịp cho lọc tiện ích của mọi hành động; tách sai số E_dev và C(a, c); quy ước Wilcoxon và Holm. SV1 ghi các điểm đã nhận ở §23 của protocol.
- **Hồ sơ DPU (19/12):** 10 file s0 … s9 khớp SHA, đủ 49.687 dòng, đúng thứ tự nhịp; 10 xmodel có trong file khóa. SV3 phát hiện runner đã dùng (`46001ae2…`) khác bản đã ký (`cb62055c…`) và báo SV1 quyết; SV1 nhận ngày 20/12.
- Kết quả chấm, T4 và các sai khác của lượt DPU nằm ở mục 3 [báo cáo tuần 13](sv3_ml_week13_report.md).

## 5. Quyết định của SV1 ảnh hưởng tới SV3

- **17/12:** đóng đường K, không làm mô hình phụ, bỏ P3. Thêm s10 INT8 vào protocol với bốn điều kiện.
- **17/12:** mọi phép tính năng lượng gửi dùng độ dài cả khung, không dùng riêng payload. SV3 áp dụng cho dòng LUT và bảng chi phí bản 3.
- **20/12:** lượt DS2 riêng tư chỉ đo checkpoint A; thêm 17 cặp tấn công ghép cho s1, s3, s6, s7, chạy trước trên DS1; Π ở bốn điểm này chỉ là cận trên.

## 6. Chưa xong ở cuối tuần 14

| Việc | Diễn biến sau đó (đến 25/12) |
|---|---|
| Build gói s10 INT8 | Xong 24/12 (`d1cd872`): 0,5641, đạt cổng. Golden trên dongle còn chờ, hạn 03/01 |
| Dòng LUT DS1 r1, bảng chi phí bản 3 | Xong 24/12 và 25/12 (`625eec9`, `18dc629`) |
| Phụ lục 17 cặp | Soạn 24/12 (`aa7caa9`), SV1 ký 25/12, chưa chạy |
| Báo cáo tuần 13 | Trễ, xong 25/12 (`cc4529e`) |
| Khóa plan và chạy lượt DS2 riêng tư | Hạn 03/01 và 05/01 |

Các việc ở cột phải thuộc tuần 15, ghi ở đây chỉ để theo dõi.
