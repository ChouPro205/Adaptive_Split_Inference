# SV3 Model/Privacy — báo cáo tuần 13 (07/12–13/12/2026)

Người lập: SV3. Nhánh `dev/ml-sv3`. Hoàn tất ngày 25/12/2026. Các phần chạy lố sang tuần sau (đường DPU, T4, G2, registry r3) được ghi luôn ở đây. Việc 07–09/12 ghi chi tiết ở mục 3 [báo cáo tuần 12](sv3_ml_week12_report.md).

**Tóm tắt.**
- Lượt DS2 chất lượng, đường CPU, chạy một lần ngày 10/12 theo file cho phép SV1 ký. Cổng 19/20: `int8_s0` … `int8_s9` đạt, `s0c` không đạt.
- macro-F1 của checkpoint triển khai A trên DS2 là 0,3863 [0,3126; 0,4603], thấp hơn nhiều so với DS1 validation (0,5682). Mô hình và seed giữ nguyên sau khi xem DS2.
- Đường DPU (SV2) đủ 11 file ngày 19/12, SV3 chấm ngày 21/12: s4 … s9 đạt cổng; s0, s1, s2, s3 và s0c không đạt. SV1 chấm độc lập và ra cùng số.
- T4 đóng ngày 25/12: số của SV2 và số của SV3 bằng nhau ở 425 mục, khác 0 mục; 88 mục chỉ có trong báo cáo của SV2.
- G2 trên dongle thật (SV1, SV2) đạt ngày 22/12: nhãn trùng 1000/1000. Registry r3 `CONFIRMED` ngày 24/12.

## 1. Trước lượt DS2: khóa xmodel và file cho phép

- Khóa xmodel H7 gói A lên main ở merge `6386b8c` (PR #56), SHA `fe30d85c…`. Bản này chỉ khác bản nháp `db4bc553…` ở `status` và `confirmations`.
- File cho phép `m1_ds2_quality_authorization.json` (SHA `9ea4efb2…`) SV1 ký ngày 10/12, commit `d15f537` trước khi chạy.
- Kiểm trước khi chạy:
  - `verify_ds2_quality_authorization.py` chấp nhận file ở chế độ thường và `-O`; self-test từ chối 10/10 bản bị sửa;
  - `xmodel_lock_sha256` trong file ký bằng SHA của file khóa trên HEAD;
  - preflight 21 PASS, 0 WARN, 0 FAIL.
- **Sai thứ tự 1:** SV3 gửi SV2 hai file đầu vào DS2 (`test_aux22_X.npy`, `test_aux22_metadata.csv`) lúc 16:29 ngày 07/12, trước khi file cho phép được ký, do hiểu nhầm là đã ký. SV3 tự báo SV1 ngày 09/12. SV2 xác nhận ngày 10/12 là chỉ tính SHA, chưa chạy gì.

## 2. Lượt CPU ngày 10/12

- Lệnh (từ `ml/scripts`): `python -B evaluate_ds2_quality_v2.py ds2 --authorization <file ký>`; script SHA `013b86eb…`, commit `0074471`.
- Chạy 16:21:43–16:28:32, mã thoát 0, HEAD `d15f537`, cây sạch. Python 3.11.9, torch 2.14.0+cu130, CPU 1 luồng.
- Hồ sơ: `ml/provenance/ds2-quality-round-20261210/` (`4ef6013`). File theo từng nhịp không commit:
  - `summary.json` SHA `5b13a5d3…` (bản này có trong hồ sơ);
  - `predictions.csv` SHA `dc691039…`;
  - `s0c_stream.csv` SHA `0f81a125…`.
- SV1 kiểm receipt ngày 10/12 (tin SHA `806ee1939b72438fc179173295ac944ecaf6d7f9e9890099fd906525c572be3f`, không đưa vào repo): đạt, không chạy lại.

**macro-F1 (N, S, V, F) trên `test_main`** (47.552 nhịp, 21 bệnh nhân, bỏ bản ghi 202; CI95 bootstrap theo bệnh nhân, 2.000 lần, seed 20261210):

| Đường | macro-F1 [CI95] | Cổng 19/20 (0,366944) |
|---|---|---|
| `fp32_A` (checkpoint triển khai, tham chiếu) | 0,3863 [0,3126; 0,4603] | — |
| `fp32_seed20261030` | 0,4377 [0,3672; 0,5026] | — |
| `fp32_seed20261031` | 0,5121 [0,4475; 0,5508] | — |
| `int8_s0` … `int8_s9` | 0,3861–0,3865 | đạt cả 10 |
| `s0c` | 0,3637 [0,2912; 0,4448] | **không đạt** |

- Ở lượt CPU, `int8_sN` chỉ lượng tử tensor gửi đi (INT8, scale FP16); tail vẫn chạy FP32. Đường tail INT8 thật là đường DPU ở mục 3.
- `fp32_A`: accuracy 0,7314; Se_S 0,217, +P_S 0,074; Se_V 0,864, +P_V 0,426.
- Tải S0c kèm 2 B scale: trung bình 38,16 B, p95 43 B, lớn nhất 48 B. Bộ mã khớp từng bit ở cả 49.687 nhịp của `test_aux22`.

**Ba seed trên DS1 validation và DS2:**

| Seed | DS1 val, đủ 9.523 nhịp | DS1 val, bỏ bản ghi 118 (7.246 nhịp) | DS2 `test_main` |
|---|---|---|---|
| 20261101 (A, triển khai) | 0,5682 | 0,5444 | 0,3863 |
| 20261030 | 0,4107 | 0,6158 | 0,4377 |
| 20261031 | 0,5597 | 0,5615 | 0,5121 |

- Seed A được chọn trên dòng đủ 9.523 nhịp, nơi A cao nhất (khóa `6848b08d…`). Trên dòng bỏ bản ghi 118, A thấp nhất. Thứ hạng seed trên validation vì vậy phụ thuộc cách tính.
- **SV1 quyết (10/12):** không đổi seed hay chọn lại mô hình sau khi xem DS2; bài báo ghi đủ ba seed kèm CI95 và nêu độ chính xác thấp ở Limitations.

## 3. Đường DPU và T4

Dữ liệu vào, runner và giờ chạy của từng đường ghi ở protocol G5 v2 §0 (`experiments/g5_sim/protocol_v2.md` trên main). SV3 chấm bằng `check_dpu_predictions.py` (`b25b722`, commit trước khi có số). Hồ sơ: `ml/provenance/ds2-dpu-check-20261221/`.

| Đường | macro-F1 `test_main` [CI95] | Cổng | Tầng 1: số nhịp đúng ít hơn tham chiếu (cho phép ≤ 237) | Nhãn trùng đường CPU |
|---|---|---|---|---|
| dpu_s0 | 0,3600 [0,2845; 0,4514] | **không đạt** | 1.375, không đạt | 93,98 % |
| dpu_s1 | 0,3649 [0,2908; 0,4512] | **không đạt** | 1.140, không đạt | 94,60 % |
| dpu_s2 | 0,3658 [0,2913; 0,4524] | **không đạt** | 1.076, không đạt | 94,68 % |
| dpu_s3 | 0,3669 [0,2860; 0,4518] | **không đạt** (thiếu 0,00006) | 425, không đạt | 96,68 % |
| dpu_s4 | 0,3684 [0,2877; 0,4525] | đạt | 360, không đạt | 96,81 % |
| dpu_s5 | 0,3679 [0,2874; 0,4524] | đạt | 347, không đạt | 96,85 % |
| dpu_s6 | 0,3692 [0,2883; 0,4531] | đạt | 251, không đạt | 96,92 % |
| dpu_s7 | 0,3751 [0,2974; 0,4556] | đạt | 234, đạt | 97,61 % |
| dpu_s8 | 0,3862 [0,3121; 0,4574] | đạt | −285, đạt | 98,32 % |
| dpu_s9 | 0,3854 [0,3116; 0,4571] | đạt | −193, đạt | 98,56 % |
| dpu_s0c | 0,3549 [0,2807; 0,4450] | **không đạt** | 429 (so với s0c CPU), không đạt | 95,96 % |

- **Tầng 2** chỉ cảnh báo khi Se hoặc +P của S, V giảm quá 0,02. Cả 11 đường đều có cảnh báo, ở lớp V.
- **Cùng tensor cắt INT8 mà tail FP32 thì s0 … s9 đều đạt**, nên phần tụt đến từ tail lượng tử trên DPU. Trên DS1 validation (chạy thử 09/12) không thấy tụt: nhãn trùng 99,2–99,8 %.
- Hệ quả theo luật §3.1 của protocol: s1, s2, s3 và s0c ra khỏi tập hành động của G5-final. s0 gửi thô vẫn giữ nhưng bị đánh dấu ở mọi kết quả. Nhóm không sửa tail và không lượng tử lại sau khi thấy số.
- Nguyên nhân tail DPU tụt nhiều hơn trên DS2 chưa phân tích. Script mô tả viết sau, hạn 10/01; phần này sẽ ghi rõ là làm sau khi đã thấy DS2.

**T4** (`ml/provenance/ds2-t4-crosscheck-20261221/`):
- SV3 chạy lại script T4 của SV2 (`0fb4c5b`) trên bản dữ liệu của mình; kết quả trùng từng byte với `t4.json` của SV2, trừ kiểu xuống dòng.
- So từng mục với báo cáo chấm của SV3: 425 bằng nhau, 0 khác, 88 mục chỉ có trong báo cáo của SV2 (SV3 không tính các mục đó).
- Phép so này kiểm cách chấm các file nhãn đã nhận. Nó không kiểm DPU đã sinh ra các nhãn đó thế nào.

**Các sai khác so với file cho phép 10/12:**
1. s0 … s9 chạy bằng runner `46001ae2…`, không phải bản đã ký `cb62055c…`. Bản này thêm tùy chọn chạy từng điểm cắt và các trường của receipt.
2. SV1 yêu cầu chạy lại DS1 validation **trước** khi dùng runner mới (tin gửi SV2 ngày 10/12, SHA `98b955fe68e741f24c3d58135ede20e079c85efac3c013b63e603cc073088368`). Thực tế việc này làm **sau** lượt DS2, ngày 19/12: 11/11 file trùng từng byte với lượt thử 09/12.
3. Hai lượt bị ngắt rồi chạy lại từ đầu: s0 do SV2 chủ động dừng, s1 do SV2 tắt board. SV1 so ngày 22/12: hai file dở trùng từng byte với phần đầu của file cuối.
4. **Sai thứ tự 2:** SV3 gửi SV2 macro-F1 đường CPU trong một tin khoảng 15:58 ngày 11/12, trước khi SV2 nộp đủ 11 SHA. Lúc đó `dpu_s0` đã xong (13:42 cùng ngày); s1 … s9 và s0c chạy sau. SV2 khai biết số 0,386 từ 12/12. Vì vậy **không gọi lượt DPU là mù**.

## 4. G2 và registry r3

- Đầu vào G2 từ lượt CPU: SV3 kiểm ngày 12/12 (đủ cột, đủ 49.687 dòng mỗi đường, đúng thứ tự, SHA khớp). SV1 chạy luật chọn 100 nhịp ngày 20/12.
- **G2 đạt ngày 22/12** ([báo cáo SV1 tuần 13](https://github.com/ChouPro205/Adaptive_Split_Inference/blob/main/docs/sv1/sv1_device_week13_report.md), §5): nhãn dongle qua BLE và KV260 trùng nhãn DPU offline ở 1000/1000 cặp; s10 trùng PyTorch FP32 100/100. G2 kiểm đường truyền và phần cứng, không nói về độ chính xác.
- **Registry r3** `CONFIRMED` ngày 24/12, SHA `25a713bf…`. SV3 xác nhận từng dòng của bản nháp `ad08862e…` và góp ý sửa ngày khóa xmodel từ 09/12 thành 10/12.

## 5. Bài ICISN

- SV1 viết toàn bài. SV3 gửi danh mục tài liệu tham khảo 15 mục ngày 10/12 và review bản nháp ngày 11/12, 14/12.
- Bài báo DS2 của cả ba seed kèm CI95. Việc đọc chéo cuối (K5) SV1 bỏ ngày 17/12.
- Các file bài, tin nhắn và thông tin tác giả không đưa vào repo.

## 6. Đối chiếu với hướng dẫn tuần 11–24, mục tuần 13

| Việc | Kết quả |
|---|---|
| Lượt DS2 chất lượng (H12) | **Xong**: CPU 10/12, DPU 19/12 (trễ), chấm 21/12, T4 đóng 25/12 |
| Bàn giao nhánh R (H9) | Xong từ 29/11; nhánh R đóng 28/11 |
| Ứng viên mô hình phụ | **Không làm**, SV1 quyết 17/12 |
| P3 khi cổng K đạt | **Không mở**: SV1 đóng đường K ngày 17/12 |
| Khác biệt so với Related Work, Table I | Bản 5 so sánh DCentNet từ 30/11; Table I chuyển sang bài tạp chí |
| Registry r3 (H11) | **Xong** 24/12 |

## 7. Phần còn mở, chuyển sang các tuần sau

| Việc | Hạn |
|---|---|
| Script mô tả tail DPU trên DS2 (không thử biện pháp sửa nào) | 10/01 |
| Khóa plan rồi chạy lượt DS2 riêng tư | 03/01, 05/01 |
| Lọc tiện ích và bảng chất lượng, riêng tư cuối trong LUT | 10/01 |

Việc của tuần 14–15 (gói s10 INT8, phụ lục 17 cặp, dòng LUT DS1, bảng chi phí bản 3) không thuộc báo cáo này. Bảng chi phí bản 3: [`sv3_archive/sv3_layer_cost_table_v3_20261225.md`](sv3_archive/sv3_layer_cost_table_v3_20261225.md).
