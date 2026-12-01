# SV3 Model/Privacy — báo cáo tuần 12 (30/11–06/12/2026)

Người lập: SV3. Nhánh `dev/ml-sv3`. Viết ngày 30/11/2026, cập nhật 02/12; tuần chưa kết thúc. Tài liệu ngày lẻ nằm ở [`sv3_archive/`](sv3_archive/README.md).

**Tóm tắt.**
- Ngày 29/11, SV1 chấp nhận toàn bộ phần gửi ngày 29/11: bảng H9, kết quả DS1 bản 2, threat model bản 4, DCentNet bản 4. PR #52 (tuần 10–11) đã vào main ở commit `de6c382`.
- Bài hội nghị đổi từ EMBC sang ICISN 2027 (nộp 23/12). SV3 nhận các việc K0–K5, trần 2 ngày công. Các mốc H của hướng dẫn 25/11 đứng trước việc ICISN.
- Ngày 30/11:
  - threat model bản 5 và DCentNet bản 5 (việc K0, hạn 02/12), commit `130af13`;
  - file tiêu chí chọn mô hình và script lượt DS2 chất lượng, commit `2824885`;
  - dry-run của script DS2 trên DS1 validation đạt;
  - bảng chi phí từng lớp bản 1 (hạn 06/12): 6 mô hình, dự đoán cho C5 khớp 11 điểm đo trong 4,2 %; chưa có CNN ECG nào ngoài C5.
- Ngày 01/12:
  - SV1 nhận K0, threat model bản 5, file tiêu chí, script DS2 chất lượng và bảng chi phí bản 1, kèm 7 chỗ cần sửa ở bản 2;
  - bảng chi phí bản 2 (phần không cần số lab H5), file tiêu chí v2 push trước khi tính (`e64898b`): so với ảnh đã nén JPEG thì hai mô hình ảnh không còn điểm cắt nào thắng; thêm Hannun 2019, mô hình này không có điểm cắt nào thắng.
- Ngày 02/12: bản mẫu K1–K3 cho ICISN cập nhật theo tin SV1 ngày 01/12, kèm hai phiên bản câu so sánh (có và không có Hình 4 P_conn) để SV1 chốt ngày 09/12. Bản mẫu không đưa vào repo.

## Ngày 02/12: bản mẫu K1–K3 và hai phiên bản câu so sánh

Theo phân công ICISN mục 8, bản nháp bài hội nghị không đưa lên repo trước khi có kết quả. Bản mẫu nằm ở máy SV3 và gửi Châu qua tin nhắn nhóm (hạn 12/12). Phần dưới chỉ ghi trạng thái.

- **Câu so sánh P_conn:** có hai phiên bản. Bản không có Hình 4 nói năng lượng từng pha ở một cấu hình BLE. Bản có Hình 4 thêm một vế về công suất giữ kết nối theo connection interval và peripheral latency, không nói năng lượng từng pha ở các cấu hình đó. SV1 chọn một bản ngày 09/12.
- **K1 Related Work:** 266 từ (bản không có Hình 4) và 277 từ (bản có Hình 4), 10 tài liệu.
  - Đã đọc toàn văn Neurosurgeon, BottleNet và Kumar & Lu, cùng bản arXiv của JointDNN, DistNN, Split CNN on Networked MCUs và DCentNet. Bản arXiv của DCentNet không nêu PHY, connection interval hay độ dài gói.
  - Ý năng lượng BLE trích bài mô hình năng lượng BLE của Kindt et al. (TECS 2020; đã đọc toàn văn bản arXiv) thay cho bài INFOCOM 2015 mà phân công nêu. Lý do: bài 2015 đóng quyền truy cập, không đọc được cả tóm tắt. Nếu SV1 lấy được PDF qua thư viện thì có thể đổi lại.
- **K2 Model and data:** 178 từ. Hàng s10 ghi "0 (not sent)", bỏ chú thích logits, theo tin SV1 ngày 01/12 mục 4. Số MAC và tham số khớp bảng chi phí bản 2 (5.258.016 MAC, 109.653 tham số).
- **K3 refs.bib:** 20 mục.
  - Đã kiểm thêm trang MCUNet.
  - Vitis AI 2.5 lấy theo repo phía edge, nên không cần hỏi Trung nữa.
  - Phiên bản nRF52840 PS, PPK2 và Core Specification để Châu chọn.
  - Chưa biên dịch thử được (máy không có LaTeX). Đã kiểm bằng script: ngoặc cân, không trùng khóa, mọi trích dẫn đều có trong bib.

## Ngày 01/12: tin SV1 về tuần 12, bảng chi phí bản 2

**Tin SV1 ngày 01/12** (lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261201/`):
- `tra_loi_Ky_Anh_tong_hop_tuan12_20261201.txt`, SHA `5657092f…`: trả lời tin tổng hợp tuần 12;
- `tin_Ky_Anh_review_protocol_G5_v2_20261201.txt`, SHA `f52e565b…`: nhờ góp ý protocol G5 v2 và contract I3 v1 (nhánh `dev/device-sv1`, commit `06c1ffd`) trước 11/12.

SV1 nhận K0 (DCentNet bản 5), threat model bản 5, file tiêu chí và script DS2 chất lượng. SV1 sẽ chạy thử script trên CPU và RTX 3050 chậm nhất 08/12 rồi gửi tin duyệt cho lượt 10/12. Ở bài ICISN, bảng tensor ghi s10 là "0 B (không gửi)" và bỏ chú thích logits. Câu so sánh P_conn cần hai phiên bản, có và không có Hình 4, SV1 chốt ngày 09/12. Bảng chi phí bản 1 được nhận, kèm các chỗ sửa cho bản 2 (mục 7 của tin), xử lý như dưới.

**Bảng chi phí từng lớp bản 2** ([chi tiết](sv3_archive/sv3_layer_cost_table_v2_20261201.md); script `ml/scripts/layer_cost_table_v2.py`, `ml/scripts/layer_cost_image_codecs_v2.py`; kết quả `ml/results/layer-cost-v2/`):
- **File tiêu chí v2** (`ml/configs/layer_cost_model_criteria_v2.json`, SHA `b55c07f1…`), push ở `e64898b` trước khi tính. Nội dung: luật scale mới, bộ ảnh và cách nén, kiểm bỏ-một-điểm, cách đếm ngoại suy, mô hình Hannun với một giả định độ dài đầu vào. BN không gộp được của Hannun tính 1 MAC mỗi phần tử; đây là chỗ làm rõ I2, ghi rõ trong file.
- **Đối chứng ảnh nén:** 100 ảnh COCO val2017 theo danh sách bộ đo hiệu năng VWW của MLPerf Tiny, đổi cỡ 96 × 96. Trung bình: PNG 18.602 B, JPEG 90 3.985 B, JPEG 75 2.547 B, so với ảnh thô 27.654 B.
  - So với JPEG (cả hai mức chất lượng, trung bình và p95), VWW và MobileNetV2 không còn điểm cắt nào thắng, dù mã JPEG trên thiết bị được tính bằng 0. Gần nhất vẫn tốn hơn 31 % so với gửi JPEG 75.
  - Mọi miền thắng của bản 1 (so với ảnh thô) và so với PNG đều dựa vào ngoại suy trên 5,8 kB.
- **Kiểm C5 bỏ-một-điểm:** sai số dưới 4,2 % ở 10/11 điểm; riêng s0 +17,4 %. Lý do là đoạn nội suy 96–1.536 B đi qua vùng một connection event.
- **Mô hình khác:**
  - autoencoder FC: với luật scale mới, fc1 thắng sát nút (0,6 %), nhỏ hơn sai số mô hình;
  - Hannun 2019 không có điểm cắt nào thắng: tensor giữa nhỏ nhất 6.400 B đã lớn hơn đầu vào 5.890 B; trọng số 10,5 MB không vừa flash.
  - Danh sách ứng viên mô hình phụ cho 13/12 vẫn trống.
- **Test:** 10 test đạt ở chế độ thường và `-O`; hai script `--check` đạt ở cả hai chế độ.
- **Chưa có:** số lab H5 (sang bản 3), ba CNN ECG chờ PDF, đo chi phí mã JPEG và độ chính xác trên ảnh JPEG.

## Ngày 30/11 (chiều): tiêu chí chọn mô hình, script DS2 chất lượng, bảng chi phí bản 1

**File tiêu chí** (`ml/configs/layer_cost_model_criteria_v1.json`, SHA `026543dc…`, push ở `2824885` trước khi khảo sát):
- nguồn: C5, 4 mô hình MLPerf Tiny, MobileNetV2 0,35 với đầu vào 96 × 96, và 5 CNN ECG xếp thứ tự;
- tiêu chí vào và loại;
- đại lượng lấy ở mỗi ranh giới lớp;
- cách chiếu năng lượng, trong đó E_tx dùng mô hình connection event TC5.

**Script lượt DS2 chất lượng** (`ml/scripts/evaluate_ds2_quality.py`):
- **Các đường chạy:** FP32 cho 3 checkpoint đã khóa; INT8/FP16 ở s0–s9 và S0c cho checkpoint A. Tất cả chạy trên CPU trong một lượt.
- **Chỉ số:** macro-F1 4 lớp (số chính) và 5 lớp; Se và +P của S, V; CI95 bootstrap theo bệnh nhân; cổng 19/20 so bằng phân số đúng.
- **Chế độ `score`:** chấm dự đoán của đường DPU (SV2) theo cùng chỉ số và cùng cổng.
- **Test:** 12 test trên dữ liệu giả đạt ở chế độ thường và `-O`.
- **Dry-run trên DS1 validation:** thoát mã 0.
  - Confusion FP32 của 3 checkpoint trùng file khóa.
  - Confusion FP32 và S0c của checkpoint A trùng khảo sát tuần 11 trên main (`codec_results.json`).
  - S0c trùng từng bit với tham chiếu trên 9.523 nhịp.
  - Lần chạy đầu dừng ở bước tính cổng do lỗi tên hàng, sau khi mọi phép kiểm đã đạt; đã sửa.
  - Hồ sơ ở `ml/provenance/ds2-quality-dryrun-20261130/`.
- **macro-F1 trên DS1 validation:** FP32 0,568; INT8/FP16 từ 0,566 đến 0,570 tùy điểm cắt; S0c 0,568. Mọi đường qua cổng 19/20 trên validation. Đây chỉ là chạy thử, không phải số DS2.

**Bảng chi phí từng lớp bản 1** ([chi tiết](sv3_archive/sv3_layer_cost_table_v1_20261130.md); script `ml/scripts/layer_cost_table_v1.py`; kết quả `ml/results/layer-cost-v1/`):
- 6 mô hình: C5, 4 mô hình MLPerf Tiny, MobileNetV2; tổng cộng 93 ranh giới lớp.
- Chưa có CNN ECG nào:
  - Kiranyaz, Acharya, Yildirim chưa truy cập được toàn văn;
  - Kachuee trượt tiêu chí I1;
  - Hannun: Europe PMC báo lỗi 503.
- Dự đoán cho C5 khớp 11 điểm đo tuần 10 trong 4,2 %.
- C5 không có điểm cắt nào có miền thắng ở 2M, 15 ms, latency 0.
- Hai mô hình ảnh (VWW, MobileNetV2) có miền thắng ở nhiều điểm cắt, vì đầu vào 27,6 kB tốn nhiều connection event (phần trên 5,8 kB là ngoại suy).

## Ngày 30/11 (tối): hình Π–macro-F1, bản nháp file cho phép chạy DS2

- **Hình Π–macro-F1 của R2 và C0c, cho bài tạp chí:** `ml/scripts/plot_route_r_pi_f1.py` đọc bảng H9 (SHA ghim) và vẽ hai panel: Π theo nhịp kèm CI95, và Π_10. Có điểm không nhiễu, mốc Π_min và cổng macro-F1. Theo chuẩn hình ở mục 3.1 của hướng dẫn: rộng 3,5 in, Times 8 pt, PDF vector cùng PNG 600 dpi, đọc được khi in đen trắng. Chú thích ghi rõ "DS1 only". Vẽ hai lần cho ra file trùng byte.
- **Bản nháp file cho phép chạy lượt DS2 chất lượng:** để ở `local_only/` vì người dùng là người lập file cuối cùng.
  - Đã gắn SHA của script `9c06f1fb…`, khóa checkpoint và tham chiếu S0c.
  - Còn trống khóa xmodel của SV2 và tin cho phép của SV1.
  - Script kiểm đi kèm ghim đường dẫn và SHA của từng file, rồi gọi chính cổng của runner.
  - Tự kiểm: bản đã điền thử được chấp nhận; 9/9 bản sửa cố ý bị từ chối, ở cả chế độ thường và `-O`.

## 1. Tin SV1 ngày 29/11

Hai tin lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261129/`:
- tin trả lời `tra_loi_Ky_Anh_H9_ban4_va_ICISN_20261129.txt`, SHA `e5ea76a6…`;
- tin bổ sung `tin_Ky_Anh_bo_sung_ICISN_ban3_20261129.txt`, SHA `5cf7ccfa…`.

Kèm theo là file phân công ICISN bản 3 (`Phan_cong_ICISN2027_ASI_20261129_v3.pdf`, SHA `b007cf4d…`, giữ cục bộ, không đưa vào repo; phần SV3 ở mục 6.4).

**SV1 chấp nhận:**
- **Bảng H9.** SV1 chạy lại `make_h9_table.py --check` và `make_part_d_tables.py --check` ở cả chế độ thường và `-O`, và tự sửa thử 4 chỗ; script đều từ chối. Nhánh R đóng hẳn từ 28/11.
- **Kết quả DS1 bản 2.** Lượt DS2 sẽ trình bày Π_k theo đúng mẫu này. Ý "chế độ rải rác thấp hơn liên tiếp" chỉ ghi là quan sát. Giả thuyết "nhịp liền nhau bị nhận sai cùng lúc" chỉ được viết khi đã kiểm; chưa kiểm thì bỏ.
- **Threat model bản 4**, kèm ba chỗ sửa (mục 2).
- **DCentNet bản 4**, kèm hai chỗ sửa (mục 2).

**Hội nghị ICISN 2027** (Châu chốt 29/11, thay EMBC):
- Bài 6 trang, Springer LNNS, phản biện kín, nộp 23/12.
- Nội dung: số đo theo pha tuần 9–11 ở một cấu hình BLE. Có thể thêm macro-F1 trên DS2 từ lượt đã khóa ngày 10/12, hình P_conn theo interval và latency từ lab tuần 12 (SV1 quyết ngày 09/12), và thời lượng pin minh họa.
- Không có controller, G5 hay phần riêng tư; các phần đó dành cho bài tạp chí.
- Bản nháp ICISN không đưa lên main trước khi có kết quả. Phần của SV3 gửi qua tin nhắn nhóm.

## 2. Ngày 30/11: threat model bản 5, DCentNet bản 5

- [Threat model bản 5](sv3_archive/sv3_threat_model_draft_v5_20261130.md), sửa theo mục 3 tin 29/11:
  - đổi hai chỗ "Section V" thành "Section VI";
  - ghi chú `[chờ SMP tuần 14–15]` dưới câu LE Secure Connections, kèm câu dự phòng nếu không có SMP;
  - câu hạn chế "phần c chỉ có trên DS1" có thêm chỗ trống `[ΔΠ DS2−DS1 ở ρ0]`.
- [DCentNet bản 5](sv3_archive/sv3_related_dcentnet_diff_v5_20261130.md), việc K0:
  - danh sách pha đổi thành "(head computation, transmission, waiting, connection keeping)", cả trong bảng tiếng Việt;
  - mục 6 "tách bài EMBC" thay bằng ghi chú cho ICISN, theo câu SV1 đưa trong tin bổ sung.

## 3. Việc trong tuần và các mốc gần

| Hạn | Việc | Trạng thái |
|---|---|---|
| 02/12 | K0: DCentNet bản 5 | Xong 30/11; SV1 nhận 01/12 |
| 02/12 | Threat model bản 5 | Xong 30/11; SV1 nhận 01/12 |
| Trước khi khảo sát | File tiêu chí chọn mô hình (dùng cho bảng chi phí và đề xuất mô hình phụ ngày 13/12) | Xong 30/11, push `2824885` |
| 06/12 | Bảng chi phí từng lớp bản 1. E_tx dùng mô hình theo connection event (TC5, `results/week11/device/tc5_etx-20261127/`), không dùng 0,24 µJ/B cho tensor nhỏ (biên bản TC3) | Bản 1 xong 30/11; chưa có CNN ECG (thiếu toàn văn) |
| Trước 07/12 | Script lượt DS2 chất lượng gửi SV1; SV1 chạy thử trên validation trước 09/12 | SV1 nhận 01/12, chạy thử chậm nhất 08/12 rồi gửi tin duyệt |
| 09/12 | Bảng chi phí từng lớp bản 2: các sửa ở mục 7 tin SV1 ngày 01/12 | Xong 01/12 (tiêu chí v2 `e64898b`). Số lab H5 sang bản 3 vì lab dời; ba CNN ECG chờ PDF của SV1 (trước 04/12) |
| Trước 09/12 | Hai phiên bản câu so sánh P_conn (có và không có Hình 4), SV1 chốt 09/12 | Xong 02/12 (bản mẫu ở máy SV3), chờ SV1 chọn ngày 09/12 |
| 11/12 | Góp ý protocol G5 v2 và contract I3 v1 | Bản góp ý đã soạn 01/12, chờ gửi |
| 10/12 | Lượt DS2 chất lượng | Chưa đến |
| 12/12 | K1 (Related Work ICISN), K2 (Model and data, bảng tensor), K3 (refs.bib); đọc lại toàn văn DCentNet về tham số BLE | Bản mẫu 02/12 xong. Còn: SV3 viết lại bằng lời của mình, SV1 chọn bản câu so sánh và phiên bản tài liệu nhà sản xuất, biên dịch thử với `main.tex` |
| 15/12 | K4: macro-F1 trên DS2 (FP32 và DPU, CI95), nếu lượt 10/12 xong đúng protocol | Chưa đến |
| 18/12 | K5: đọc chéo bản v1 | Chưa đến |
| Không hạn | Hình Π–macro-F1 của R2 và C0c (chuẩn IEEE, "DS1 only", cho bài tạp chí) | Xong 30/11: `ml/scripts/plot_route_r_pi_f1.py`, `ml/results/figures/route-r-pi-f1/` (PDF, PNG 600 dpi, chú thích) |
| Tuần 14 | Plan lượt DS2 riêng tư: khai bảng ΔΠ(ρ0) DS2−DS1 trước khi mở DS2; chụp `git status` trước khi tạo thư mục | Chưa đến |

## 4. Tài liệu chi tiết

| Ngày | Tài liệu |
|---|---|
| 30/11 | [Threat model bản 5](sv3_archive/sv3_threat_model_draft_v5_20261130.md); [DCentNet bản 5](sv3_archive/sv3_related_dcentnet_diff_v5_20261130.md); [Bảng chi phí từng lớp bản 1](sv3_archive/sv3_layer_cost_table_v1_20261130.md) |
| 01/12 | [Bảng chi phí từng lớp bản 2](sv3_archive/sv3_layer_cost_table_v2_20261201.md) |

Hồ sơ: `ml/provenance/m1-sv1-evidence-20261129/`, `ml/provenance/m1-sv1-evidence-20261201/`, `ml/provenance/ds2-quality-dryrun-20261130/`; kết quả bảng chi phí ở `ml/results/layer-cost-v1/` và `ml/results/layer-cost-v2/`.
