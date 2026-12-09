# SV3 Model/Privacy — báo cáo tuần 12 (30/11–06/12/2026)

Người lập: SV3. Nhánh `dev/ml-sv3`. Viết ngày 30/11/2026, cập nhật 04/12; tuần chưa kết thúc. Tài liệu ngày lẻ nằm ở [`sv3_archive/`](sv3_archive/README.md).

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
- Ngày 03/12:
  - SV1 trả lời góp ý protocol G5 v2 / contract I3 v1 và bảng chi phí bản 2: nhận gần hết góp ý; bảng chi phí cần sửa để `--check` tái lập được trên Python mới;
  - script lượt DS2 chất lượng bản 2: thêm số byte S0c từng nhịp và dòng bit S0c cho bộ giải phía edge; dry-run trên DS1 validation đạt;
  - bảng chi phí bản 2 sửa lần 1 (r1): cộng số thực bằng `math.fsum`, `--check` đạt trên Python 3.11 và 3.12; số trong bảng không đổi;
  - file tiêu chí v3 cho bảng chi phí bản 3, push (`8e51d08`) trước khi có số lab H5;
  - dòng LUT DS1 theo I3 v1 nháp 2: 32 dòng, bộ kiểm I3 của SV1 đạt; Π chưa có cho s1, s3, s6, s7 vì attack r5 không đo các điểm này;
  - threat model bản 6 (N_srv, kênh thời gian); soát protocol G5 v2 nháp 3 và I3 v1 nháp 2.
- Tối 03/12: SV1 giao số lab H5 (`af96844`, đã vào main) và chốt cách dùng E_tx,full của H5 (điểm D2). Tiêu chí v3 r1 cho bảng chi phí bản 3 viết sau khi thấy số H5, trước khi tính bản 3.
- Khuya 03/12: file byte S0c từng nhịp trên DS1 validation (nguồn `per_beat`, 9.523 nhịp) kèm SHA của `s0c_stream.csv` đầy đủ, theo điểm (e) tin SV1 tối 03/12. Cả 9.523 nhịp được giải lại bằng bộ giải tham chiếu và SHA của x_c đều khớp.
- Ngày 04/12: SV1 báo thầy bảo nhóm ưu tiên bài ICISN. Đến 23/12, SV3 chỉ làm việc vào bài hoặc là điều kiện để có số trong bài; cổng K, bảng chi phí bản 3, dòng LUT DS1 r1 và việc soát protocol dời sang sau 23/12. SV1 nhận tiêu chí v3 r1 và file per_beat; Gói B (M6) bỏ.

## Ngày 04/12: ưu tiên ICISN, SV1 trả lời tin tổng hợp

**Hai tin SV1 ngày 04/12** (lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261204/`): tin "ICISN trước" (`yeu_cau_Ky_Anh_ICISN_truoc_20261204.txt`, SHA `6773f9a3…`) và tin trả lời tin tổng hợp 04/12 của SV3 (`tra_loi_Ky_Anh_tong_hop_20261204.txt`, SHA `c0f7212d…`).
- Thầy bảo nhóm ưu tiên hoàn thành bài ICISN. Đến 23/12, SV3 chỉ làm việc vào bài hoặc là điều kiện để có số trong bài. Các việc khác của tuần 13 dời sang sau 23/12; SV1 xem lại từ 24/12 (bảng ở mục 3).
- Trước 09/12:
  - mở PR `dev/ml-sv3` → main, vì script DS2 bản 2 phải nằm trên main trước lượt khóa;
  - gửi SV1 số dry-run 03/12 (lệnh, máy, bản Python/PyTorch, thư mục output, SHA receipt) để SV1 dry-run lại trước 08/12;
  - xác nhận phần khóa xmodel của registry r3 theo nháp SV1 gửi ngày 06/12, trả lời từng dòng.
- Lượt DS2 chất lượng 10/12 chạy sau khi SV1 ký file cho phép `M1_DS2_QUALITY_AUTHORIZATION` (chậm nhất 09/12); Trung chạy đường DPU. SV3 gửi receipt kèm SHA ngay sau lượt; SV1 kiểm receipt (SHA, gate 19/20), không chạy lại.
- K1–K3 (12/12): thêm chú thích `% src: <đường dẫn file>` cho mỗi câu có số, ghi trang hoặc mục của bài gốc cho mỗi câu so sánh, để `\NUM` cho số chưa có; thay đúng file trong `sections/` của khung bài, không sửa `main.tex`.
- Tiêu chí v3 r1: SV1 nhận cách đếm theo độ dài khung làm số chính, dòng `sv1_payload_form` làm dòng độ nhạy, và việc lấy mức tuyệt đối từ các điểm đo TC5. Protocol G5 §5.2 sẽ sửa theo cách đếm khung trước khi khóa (sau 23/12). SV1 đồng ý merge main vào `dev/ml-sv3` bằng merge thường khi mở PR. Bản r2 cho E_wait theo ô ECHO dời cùng bảng chi phí bản 3.
- File per_beat: SV1 nhận; file đi cùng dòng LUT DS1 r1 sang sau 23/12. Trung không cần báo số nhịp khớp trước 10/12.
- Gói B (M6): SV1 bỏ, không giao. Lý do SV1 nêu: hướng 19/11 đưa P1 ra khỏi tập hành động; đường R đóng ngày 28/11; phần riêng tư của bài tạp chí nay gồm ràng buộc Y dạng đếm, cận trên Π và chi phí mã hóa BLE. Kết quả Π đã có giữ làm bằng chứng cho kết quả âm của đường R. SV1 ghi "M6 bỏ, 04/12" trong báo cáo tuần 13.

**Việc ngày 04/12.** Merge `origin/main` (`a56c4db`) vào nhánh bằng merge thường trước khi mở PR; thử bằng `git merge-tree` không có xung đột, và các commit của main không sửa file nào trong `ml/`. Tin gửi SV1 kèm số dry-run và nháp file cho phép gắn script bản 2. Script bản 2 chỉ chạy trên CPU (`configure('cpu')`, file cho phép buộc `device = cpu`), nên lượt chạy lại của SV1 trên máy có RTX 3050 cũng chạy bằng CPU.

## Ngày 03/12 (khuya): file byte S0c từng nhịp (per_beat)

Theo điểm (e) tin SV1 tối 03/12: commit file nhỏ (record_id, r_peak_sample, body_B) làm nguồn `per_beat` (I3 v1 §4.3; protocol G5 v2 §17, dòng "Byte S0c theo nhịp", DS1 val), ghi SHA của `s0c_stream.csv` đầy đủ trong cùng commit, và gửi Trung file đầy đủ kèm SHA trước 08/12.
- Script `ml/scripts/make_s0c_per_beat.py` (SHA `01dd964a…`) đọc `s0c_stream.csv` của dry-run DS2 bản 2. File này nằm trong `ml/data` và không commit; SHA `0b7a3013…` của nó đã ghi trong `summary.json` của dry-run. Script không đọc MITDB, không mở DS2, không chạy mô hình.
- Kết quả ở `ml/results/s0c-per-beat-ds1val/`:
  - `s0c_per_beat_ds1val.csv` (SHA `1c103431…`): 9.523 dòng, theo thứ tự `row_index` của dòng bit, cùng thứ tự với từng path của `predictions.csv`;
  - `manifest.json`: SHA, cỡ và cột của file đầy đủ (`committed: false`), nguồn, thống kê;
  - `s0c_stream.csv.sha256`: SHA của file đầy đủ ở dạng `sha256sum -c`.
- Kiểm trước khi ghi:
  - định dạng từng cột; `row_index` liên tục; khóa ghép (record_id, r_peak_sample) duy nhất; body_B bằng độ dài body_hex;
  - giải lại cả 9.523 nhịp bằng bộ giải tham chiếu S0c v1: SHA của x_c giải ra khớp cột `xc_sha256` ở 9.523/9.523 nhịp. Đây cũng là phép kiểm bộ giải H6 của Trung sẽ chạy;
  - thống kê body_B (trung bình 36,44 B, p95 41, max 44) trùng dry-run và file kiểm S0c v1 ngày 25/11;
  - cột `s0c_body_B` của `predictions.csv` (path s0c) trùng body_B ở cả 9.523 nhịp.
- `--check` và 10 test đạt ở chế độ thường và -O (Python 3.11.9). Hồ sơ ở `ml/provenance/s0c-per-beat-ds1val-20261203/`.
- Chưa làm: gửi Trung file đầy đủ kèm SHA (SV3 gửi); dòng LUT DS1 r1 chưa trỏ tới file này như một nguồn `per_beat`. File `per_beat` của DS2 cho G5-final sẽ đến từ lượt DS2 ngày 10/12.

## Ngày 03/12 (tối): tin SV1 kèm số H5, tiêu chí v3 r1

**Tin SV1 tối 03/12** (lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261203/tra_loi_Ky_Anh_tong_hop_va_so_H5_20261203.txt`, SHA `75cbb421…`): trả lời tin tổng hợp 03/12 và giao số H5.
- Số H5 ở commit `af96844`, thư mục `results/week12/device/summary/summary-h5-20261203/`, đã vào main (`a56c4db`). SV3 kiểm ngày 03/12: SHA của 5 file tóm tắt và của manifest khớp tin; các số trong tin khớp file. 14 trạng thái radio, số gross ở 5 V, gộp hai phiên.
- SV1 nhận script DS2 bản 2 (SV1 dry-run trước 08/12), bảng chi phí bản 2 r1 (`--check` đạt trên Python 3.13.12, 14 test đạt), threat model bản 6 và ba điểm soát protocol (đưa vào protocol G5 v2 nháp 4, `a8cf420`, §21).
- Điểm D2 (mới): ECHO của H5 đóng khung, kể cả SHA-256 của ack, trong cửa sổ CTRL, còn chu kỳ suy luận đóng khung I1 trong cửa sổ D2. Vì vậy E_tx,full của H5 thiếu phần CPU đóng khung. SV1 chốt: mức tuyệt đối lấy từ TC5, hiệu theo trạng thái lấy từ H5; SV3 viết tiêu chí v3 r1 trước khi tính bản 3.
- (a) "β hoặc theo κ" là tỉ giá byte–phép tính: số MAC có cùng năng lượng với 1 byte gửi, tên `mac_per_B` = β / e_MAC.
- Cổng K (Châu quyết 09/12): SV3 tính theo ngưỡng của mình, gửi trước tối 08/12.
- Dòng LUT DS1: (a), (b), (c), (e) theo đề xuất của SV3. (d) Π_k10 ghi n = 22 khối, thêm trường `n_draws` = 200 (luật L13 mới). SV3 chạy bộ kiểm I3 nháp 3 trên file `5406675`: trượt đúng 8 lỗi L13 ở các dòng Π_k10; `path` và `payload_B` đã đúng. Cần sinh lại (r1).
- Kindt: bài INFOCOM 2015 mới là bài đổi connection interval lúc chạy; SV1 lấy PDF. Bài ICISN chỉ dẫn bản TECS 2020 và không viết câu về đổi interval lúc chạy.

**Tiêu chí v3 r1** (`ml/configs/layer_cost_model_criteria_v3_r1.json`, SHA `284e0088…`; v3 giữ nguyên). Viết sau khi thấy số H5 và trước khi tính bất kỳ số nào của bản 3. Hồ sơ (diff, script kiểm, kết quả kiểm) ở `ml/provenance/layer-cost-criteria-v3-r1-20261203/`.
- D2: E_tx(b, c) = E_v2(b) + ΔA_c + ΔB_c·(b + 74 B).
  - E_v2 là quy tắc bản 2: điểm TC5 nội suy theo payload. ΔA_c, ΔB_c là chênh α, β của H5 giữa trạng thái c và trạng thái base. Ở 2M / 15 ms / L 0, E_tx trùng bản 2.
  - t_tx tính cùng cách. P_conn và năng lượng mã S0c lấy từ H5.
  - E_wait và t_wait lấy từ bản 2, có gắn cờ, vì H5 không có hồi quy E_wait theo t_wait cho từng trạng thái.
  - Dòng độ nhạy: công thức của SV1 viết theo payload (`sv1_payload_form`), H5 thô (`h5_raw`), và dòng bản 2 ở c_ref.
- Cách đếm byte (SV3 đề xuất, gửi SV1 xem): cỡ gói của H5 là độ dài khung I1 v2 (112 B = S0c; 436 B = S0 thô 362 B + 74 B đầu khung), còn B của TC5 là payload. Vì vậy chênh H5 tính ở b + 74 B.
  - Tính theo payload thì lệch ΔB_c × 74 B: tối đa 16 µJ ở các trạng thái 2M và 1M, khoảng 290 µJ ở hai trạng thái Coded.
  - Kiểm ở coded-k30: tính theo payload, S0c tốn 315,5 µJ, thấp hơn cả số đo thô H5 của khung S0c (510,8 µJ, chưa gồm CPU đóng khung). Tính theo độ dài khung thì ra 605,0 µJ.
- Quan sát khi viết r1: trong một connection event, đường thẳng TC5 (113,2 + 0,236·b) cao hơn điểm đo TC5 (ở s0: 198,6 so với 133,9 µJ). Đây cũng là nguồn của sai số +17,4 % khi kiểm bỏ-một-điểm ở s0 trong bản 2.
  - Vì vậy quy tắc chính và trục β lấy mức từ điểm TC5 của bản 2.
  - D5 vẫn dùng phần bù dạng đường như SV1 chốt.
  - Báo cáo ghi cả chênh tính theo đường và tính theo điểm.
- D3: trục β tính theo byte khung, E_tx(b; β) = E_v2(b) + (β − β_ref)·(b + 74 B), với β_ref = 0,236 µJ/B (độ dốc TC5). Báo cả β (µJ/B) và `mac_per_B` = β / e_MAC (FP32 1,21 nJ; INT8 là dải từ 1,21/4 đến 1,21/2 nJ). `beta_ratio` là cột tùy chọn.
- D5: điểm H5 của trạng thái base có payload trong 96–1.536 B (159, 182, 362, 438, 950 B), cộng phần bù của SV1. Khi kiểm bỏ-một-điểm ở split s, bỏ mọi điểm có cùng payload với s.
- Đã kiểm: `python -I -B ml/provenance/layer-cost-criteria-v3-r1-20261203/verify_criteria_v3_r1.py --git-ref origin/main` thoát mã 0, 18/18 phép kiểm đạt ở chế độ thường và -O (Python 3.11.9). Chưa tính số nào của bản 3.
- Phụ thuộc: các file H5 mới có trên main, chưa có trên `dev/ml-sv3`. Script bản 3 đọc file trong nhánh, nên cần merge main vào nhánh trước khi tính.

## Ngày 03/12: tin SV1, script DS2 chất lượng bản 2, bảng chi phí bản 2 r1, tiêu chí v3, dòng LUT DS1, threat model bản 6

**Tin SV1 ngày 03/12** (lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261203/`, SHA `064deca9…`): trả lời góp ý protocol G5 v2 (nháp 2), contract I3 v1 (nháp 1) và bảng chi phí bản 2.
- SV1 nhận gần hết góp ý. Ở các chỗ có lựa chọn: hàm mục tiêu chuẩn hóa năng lượng theo ngân sách E_b; (s1, p3) chỉ vào G5-final qua phụ lục của lượt DS2 riêng tư tuần 14, khóa trước khi mở DS2.
- Protocol G5 v2 nháp 3 (`bb3dada`) và I3 v1 nháp 2 (`9e27d91`) đã có trên nhánh `dev/device-sv1`. SV3 soát phần đã sửa trước 11/12.
- Việc mới cho SV3:
  - script DS2 thêm cột `s0c_body_B`, p95 và dòng bit S0c từng nhịp kèm SHA-256 của x_c (làm ngày 03/12, mục dưới);
  - dòng LUT DS1 theo I3 trước 10/12 (làm ngày 03/12, mục dưới);
  - threat model: đổi T thành N_srv, thêm câu về kênh thời gian (bản 6, ngày 03/12);
  - bảng chi phí bản 3 sau số lab H5 (tiêu chí v3 push ngày 03/12, trước khi có số);
  - sửa `--check` của bảng chi phí. Nguyên nhân: từ Python 3.12, `sum()` cộng số thực theo thuật toán khác, nên chữ số cuối của 4 số trong `summary.json` lệch. Đã sửa ngày 03/12 ở bản 2 r1 (mục dưới).

**Script lượt DS2 chất lượng bản 2** (`ml/scripts/evaluate_ds2_quality_v2.py`):
- Bản 1 (`evaluate_ds2_quality.py`, SHA `9c06f1fb…`) giữ nguyên, vì SHA của nó nằm trong hồ sơ dry-run 30/11. Bản 1 không chạy trên DS2. File cho phép chạy lượt 10/12 sẽ gắn SHA của bản 2.
- Mọi đường, chỉ số, cổng và chốt chặn của bản 1 giữ nguyên. Phần thêm:
  - `predictions.csv` có cột cuối `s0c_body_B`: số byte thân Rice ở các dòng đường S0c, các đường khác để trống;
  - `summary.json` có `s0c_payload`: thân Rice và thân cộng 2 B scale FP16 (mean, p95, max) cho cả hai dòng kết quả;
  - `s0c_stream.csv`: mỗi nhịp một dòng, gồm thân Rice và scale FP16 (little-endian) do bộ mã tham chiếu S0c v1 sinh, kèm SHA-256 của x_c (360 mẫu float32 little-endian). Mỗi nhịp được giải lại bằng tham chiếu và phải trùng từng bit với x_c đưa vào đường S0c. SV2 dùng file này để chạy bộ giải H6 trên KV260 và so SHA trước khi chạy DPU;
  - script dừng nếu khóa ghép (record_id, r_peak_sample) của G5-final không duy nhất.
- **Test:** 20 test trên dữ liệu giả (12 test cũ, 8 test mới) đạt ở chế độ thường và `-O`. 12 test của bản 1 vẫn đạt.
- **Dry-run trên DS1 validation:** thoát mã 0, DS2 không mở.
  - Các đường, cổng và kiểm S0c trùng dry-run 30/11. Các cột cũ của `predictions.csv` trùng từng dòng.
  - Thân Rice trên 9.523 nhịp: trung bình 36,44 B, p95 41 B, tối đa 44 B; cộng scale là 38,44 / 43 / 46 B. Số này trùng file kiểm S0c v1 ngày 25/11.
  - Khóa ghép duy nhất ở 9.523/9.523 nhịp.
  - Hồ sơ ở `ml/provenance/ds2-quality-v2-dryrun-20261203/`, gồm diff của script và test so với bản 1. `predictions.csv` và `s0c_stream.csv` để trong `ml/data`, không commit; SHA ghi trong `run.txt`.
- **Chờ:** SV1 chạy thử bản 2 (chậm nhất 08/12); Trung xác nhận định dạng dòng bit; SV1 quyết có gửi dòng bit DS1 validation cho Trung kiểm bộ giải trước 10/12 không, và khai trước cách tính macro-F1 cho nhịp lệch SHA.

**Bảng chi phí bản 2 r1** (`ml/scripts/layer_cost_table_v2_r1.py`; kết quả `ml/results/layer-cost-v2-r1/`):
- Bản 2 (`layer_cost_table_v2.py`, SHA `159610e5…`) và kết quả `ml/results/layer-cost-v2/` giữ nguyên. Kết quả đó sinh bằng Python 3.11.9 và vẫn `--check` đạt trên 3.11.9.
- Bản r1 chỉ đổi phép cộng: 6 phép `sum()` số thực trong phần hiệu chuẩn thành `math.fsum` (làm tròn đúng, như nhau trên mọi phiên bản Python). `summary.json` thêm mục `revision`. Mô hình, hằng số, luật và file đầu vào không đổi.
- So với bản 2: `layers.csv`, `regions.csv`, `table.md` trùng từng byte. `summary.json` chỉ khác mục `revision` và chữ số cuối của 4 số: `E_wait_rest_intercept_uJ`, `last_event_mean_uJ`, và `projected_E_cycle_uJ`, `error_pct` của s9. Bốn số mới trùng số bản 2 cho ra trên Python 3.12, tức trùng số SV1 gặp trên 3.13. Không số làm tròn nào trong báo cáo đổi.
- **Kiểm:** `--check` thoát mã 0 ở chế độ thường và `-O` trên Python 3.11.9 (venv và bản python.org), 3.12.3 và 3.12.11 (MSYS2), Windows. Máy SV3 không có Python 3.13 nên chưa chạy 3.13. 14 test (10 test của bản 2 chạy trên r1, 4 test mới) đạt ở cả hai chế độ trên 3.11.9 và 3.12.3. Test mới kiểm rằng r1 chỉ đổi đúng 4 số trên.
- Bản 1 (`layer_cost_table_v1.py`) có cùng phép cộng: `--check` đạt trên 3.11.9, trượt trên 3.12.3. Giữ nguyên vì bản 2 đã thay bản 1.
- Lệnh kiểm. Lệnh test không dùng `-I`, vì `-I` bỏ thư mục chứa script khỏi `sys.path` nên test không import được các bản script (SV1 nêu ngày 03/12):

```bash
python -I -B ml/scripts/layer_cost_table_v2_r1.py --output ml/results/layer-cost-v2-r1 --check
```

```bash
python -B ml/scripts/test_layer_cost_table_v2_r1.py
```

- Hồ sơ ở `ml/provenance/layer-cost-v2-r1-20261203/`: `run.txt` (lệnh, phiên bản Python, SHA kết quả, 4 số cũ và mới), diff của script và test so với bản 2, `SHA256SUMS.txt`.

**File tiêu chí v3 cho bảng chi phí bản 3** (`ml/configs/layer_cost_model_criteria_v3.json`, SHA `6223bb52…`, push ở `8e51d08` lúc 14:47 ngày 03/12, trước khi SV3 thấy số H5). Tiêu chí v2 giữ nguyên. Nội dung theo mục III tin SV1 ngày 03/12:
- cộng số thực bằng `math.fsum`; kết quả bản 3 phải `--check` đạt trên Python 3.11 và từ 3.12 trở lên;
- mọi trạng thái radio H5 đo được vào bản 3 đúng như đo, không thêm bớt sau khi thấy số. Mục nào H5 không đo thì lấy số bản 2 và gắn cờ. Phép chiếu lặp lại cho từng trạng thái; ở 2M / 15 ms / L 0 dùng số H5, số TC5 của bản 2 giữ làm dòng độ nhạy;
- β hòa vốn (µJ/B) cho từng mô hình: khoảng β mà một điểm cắt thắng cả gửi đầu vào đã nén lẫn chạy hết tại chỗ, giải đúng, không qua lưới. Mỗi trạng thái H5 đặt lên trục bằng độ dốc của chính nó. Tỉ số gọi là `beta_ratio`, không gọi là κ, vì κ trong protocol G5 v2 là hệ số pin;
- biên X cho năng lượng mã JPEG của hai mô hình ảnh. Ví dụ của SV1 (VWW cắt sau dw6, phần đầu INT8/4, X ≈ 0,62 mJ) là dòng của bản 2 ở t_edge 99,5 ms; bản 3 báo lại đúng dòng đó để so. Số đo mã JPEG đã công bố trên Cortex-M sẽ được tìm và dẫn để so với X, không đưa vào phép chiếu;
- kiểm C5 và kiểm bỏ-một-điểm chạy hai lần: với điểm TC5, và với điểm TC5 cộng điểm H5 trong khoảng 96–1.536 B;
- ba CNN ECG ghi vào file tiêu chí mới trước khi tính số; kết luận của bản 2 được nêu lại cho mọi trạng thái, kể cả khi bất lợi;
- lịch sử tiêu chí ghi việc SV1 đồng ý cách làm rõ I2 ngày 03/12 và việc Hannun không vào danh sách mô hình phụ.

**Dòng LUT DS1 theo I3 v1 nháp 2** (script `ml/scripts/make_i3_ds1_rows.py`, SHA `4942694b…`; kết quả `ml/results/i3-ds1-rows/sv3_ds1_rows.json`, SHA bản chuẩn `35ccbd46…`):
- File là một LUT nháp (`status` DRAFT) chỉ chứa dòng của SV3, để bộ kiểm I3 của SV1 kiểm được và SV1 ghép vào `lut.json`. Script chỉ đọc file đã commit, ghim SHA nội dung trong Git; không đọc MITDB, không mở DS2, không chạy mô hình.
- 32 dòng:
  - 13 dòng macro-F1 trên DS1 validation (4 bản ghi, 9.523 nhịp; dòng `validation_all` của dry-run bản 2): s0 raw đường FP32 và INT8_ref, S0c đường FP32, s1…s9 đường INT8_ref, s10 đường FP32. CI95 bootstrap theo bệnh nhân; chỉ có 4 bệnh nhân nên khoảng rất thô. Mỗi dòng ghi giá trị phân số đúng để tính ngưỡng 19/20 bằng `Fraction`;
  - 3 dòng `payload_B` của S0c (thân Rice + 2 B scale: trung bình 38,44 B, p95 43 B, tối đa 46 B);
  - 8 dòng Π (k = 1) và 8 dòng Π_k10 trên DS1, từ phần b và d của attack r5: s0, S0c, s2, s4, s5, s8, s9 và logits s10 (chỉ để báo).
- **Thiếu:** attack r5 chỉ đo s0, S0c, s2, s4, s5, s8, s9 và s10, nên không có dòng Π cho s1, s3, s6, s7. Contract I3 lại yêu cầu Π cho mọi hành động trong tập A. Cần SV1 chọn cách xử lý.
- **Kiểm:** bộ kiểm `i3_lut_v1.py` của SV1 (bản chép đúng byte từ `9e27d91`, SHA `1f16c4bb…`) báo PASS. 8 test đạt ở chế độ thường và `-O` trên Python 3.11.9 và 3.12.3; `--check` đạt ở cả hai chế độ.
- Chỗ cần SV1 xác nhận: trường `path` của dòng Π lấy theo tensor bị quan sát (INT8_ref cho s0 raw, s1…s9 và logits s10; FP32 cho S0c), khác file ví dụ của SV1 (FP32); `payload_B` có gồm 2 B scale; CI của Π_k10 lấy trên 200 lần rút nhưng I3 chưa có `n_unit` cho lần rút, nên tạm ghi n = 4.400 khối.
- Hồ sơ ở `ml/provenance/i3-ds1-rows-20261203/`: `run.txt`, bản chép bộ kiểm của SV1, `SHA256SUMS.txt`.

**Threat model bản 6** ([`sv3_threat_model_draft_v6_20261203.md`](sv3_archive/sv3_threat_model_draft_v6_20261203.md)); bản 5 giữ nguyên:
- công thức ràng buộc dữ liệu dùng mẫu số N_srv như protocol G5 v2 nháp 3 §4;
- thêm điểm "Timing": edge biết thời điểm, tức khoảng RR, của các nhịp được gửi. Thêm một dòng tương ứng ở Limitations: kẻ tấn công của nhóm không dùng RR, nên Π vẫn là cận trên.

**Soát protocol G5 v2 nháp 3 (`bb3dada`) và I3 v1 nháp 2 (`9e27d91`).** Mọi điểm SV1 nhận ở tin 03/12 đều đã có trong hai bản nháp (bảng §20 của protocol và mục 11 của I3). Còn lại các điểm sau, gửi SV1 trong tin tổng hợp:
- nhịp S0c lệch SHA ở bộ giải H6 tính vào macro-F1 thế nào (§14.1 và §14.2 chưa ghi);
- ở N1 (§14.3), "DPP thỏa Y" và "trễ hạn ≤ 5 %" xét trên từng seed eval hay trên trung bình; §13 xét trên cả 10 seed dev;
- Π cho s1, s3, s6, s7 (trên) và `n_unit` cho lần rút;
- §17 cần byte S0c từng nhịp của DS1 validation làm nguồn `per_beat`, mà nguồn phải là file đã commit; file đó hiện nằm trong `ml/data`, chưa commit;
- nhẹ: bộ sinh G(r) có chu kỳ, nên với nhịp đôi (bigeminy) và r = 0,5, nhịp tại chỗ của một baseline có thể toàn là một loại nhịp trong một bản ghi. Hoán vị bản ghi theo seed đã đổi pha giữa các seed, và tỉ lệ gửi theo lớp (B5) sẽ cho thấy điều này. Chỉ đề nghị thêm một câu vào §10.1.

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

Từ 04/12 (tin SV1 "ICISN trước"), đến 23/12 SV3 chỉ làm việc vào bài ICISN hoặc là điều kiện để có số trong bài.

**Trước 23/12**

| Hạn | Việc | Trạng thái |
|---|---|---|
| Trước 09/12 | Mở PR `dev/ml-sv3` → main (script DS2 bản 2 phải nằm trên main trước lượt khóa); merge main vào nhánh bằng merge thường | Làm ngày 04/12 |
| Trước 08/12 | Gửi SV1 số dry-run 03/12 (lệnh, máy, Python/PyTorch, thư mục output, SHA receipt); SV1 dry-run lại `evaluate_ds2_quality_v2.py` trước 08/12 | Tin soạn 04/12, kèm lưu ý script chỉ chạy CPU |
| 09/12 | Xác nhận phần khóa xmodel của registry r3: trả lời "đúng" hoặc "sửa thành …" cho từng dòng | Nháp 08/12 (khóa `db4bc553…`, r3 `7ec668ba…`) đã kiểm ngày 08/12: 10/10 dòng xmodel, `built_from` 4/4 và câu checks khớp `results/week12/edge/h7_summary.json` trên main; 5 dòng r3 khớp r2, registry gốc, file khóa checkpoint, manifest week4-r3 và gói A. Tin trả lời SV1 soạn 08/12. Tin SV1 08/12 ở `ml/provenance/m1-sv1-evidence-20261208/` |
| 09/12, 12:00–15:00 | Chấm dry-run DPU của Trung trên DS1 validation (11 đường), so với `int8_sN` và `s0c` của dry-run 03/12; báo SV1 trước 15:00 | Script `ml/scripts/check_dpu_predictions.py` viết 08/12, trước khi có file DPU: 17 test đạt thường và `-O`, diễn tập trên dry-run 03/12 đạt (hồ sơ `ml/provenance/dpu-check-script-20261208/`). File của Trung nhận 09/12 khoảng 16:50, chấm xong khoảng 17:00 (trễ hạn 15:00): 11/11 đường đủ điều kiện của SV1 (C5); tầng 1 đạt mọi đường (chênh lớn nhất 22, cho phép 36), không cảnh báo tầng 2, khớp nhãn với đường CPU 99,2–99,8 %, 0 nhịp lệch x_c. Runner của Trung chưa có commit. Hồ sơ `ml/provenance/dpu-dryrun-ds1val-check-20261209/` |
| Chậm nhất 09/12 | File cho phép `M1_DS2_QUALITY_AUTHORIZATION`, SV1 ký | Nháp bản 2 (gắn script bản 2 `013b86eb…`) gửi SV1 cùng tin 04/12; trường xmodel và tin duyệt để SV1 điền. SV1 thêm khối `dpu_path` (tin 08/12, C8) |
| 10/12 | Lượt DS2 chất lượng (đường CPU của SV3; Trung chạy đường DPU); gửi SV1 receipt kèm SHA ngay; gửi Trung `s0c_stream.csv` của lượt cho `dpu_s0c`; đối chiếu T4 của Trung bằng `check_dpu_predictions.py --mode ds2` | Chưa đến |
| 12/12 | K1 (Related Work ICISN), K2 (Model and data, bảng tensor), K3 (refs.bib); đọc lại toàn văn DCentNet về tham số BLE | Bản mẫu 02/12 xong. Còn: SV3 viết lại bằng lời của mình; thêm `% src:` cho câu có số, trang hoặc mục cho câu so sánh, `\NUM` cho số chưa có; thay file trong `sections/` của khung (SV1 gửi 06/12), biên dịch thử với `main.tex` mà không sửa nó; SV1 chọn bản câu so sánh và phiên bản tài liệu nhà sản xuất |
| Trước 09/12 | Hai phiên bản câu so sánh P_conn (có và không có Hình 4), SV1 chốt 09/12 | Xong 02/12 (bản mẫu ở máy SV3), chờ SV1 chọn ngày 09/12 |
| 15/12 | K4: macro-F1 trên DS2 (FP32 và DPU, CI95, đường dẫn receipt), nếu lượt 10/12 xong đúng protocol; lượt trễ thì báo SV1, bài dùng DS1 validation | Chưa đến |
| 18/12, trước 21:00 | K5: đọc chéo bản v1 (SV1 gửi tối 16/12), dạng "trang – dòng – vấn đề – đề xuất sửa" | Chưa đến |
| Sớm | Thông tin tác giả cho CMT (tên đầy đủ, đơn vị, email) | SV3 gửi trực tiếp SV1 |

**Dời sang sau 23/12** (tin SV1 04/12; SV1 xem lại từ 24/12)

| Hạn cũ | Việc | Trạng thái |
|---|---|---|
| Tối 08/12 | Cổng K: tính theo ngưỡng của SV3 (Coded k30, H6 của Trung, mẫu số kể cả giữ kết nối 0,8 s) | Chưa làm |
| 09/12 | Bảng chi phí từng lớp bản 3: β hòa vốn, các trạng thái H5, biên X cho mã JPEG | Tiêu chí v3 (`8e51d08`) trước khi có số H5; tiêu chí v3 r1 (`b383607`) sau số H5, SV1 nhận ngày 04/12 (đếm theo độ dài khung là số chính). Chưa tính số. Bản r2 cho E_wait theo ô ECHO dời cùng |
| 09/12 | Dòng LUT DS1 theo I3 v1 (macro-F1 DS1 validation, Π DS1 phần a, b, d) kèm script có SHA | Bản r0 xong 03/12: 32 dòng, đạt bộ kiểm nháp 2. SV1 chốt tối 03/12: s1, s3, s6, s7 để trống trên DS1 (`gaps.json`), đo ở lượt DS2 riêng tư tuần 14. Bộ kiểm nháp 3 trượt L13 ở 8 dòng Π_k10, cần r1 (n = 22 khối, `n_draws` = 200) và thêm nguồn `per_beat` |
| Trước 08/12 | Gửi Trung `s0c_stream.csv` đầy đủ kèm SHA | File per_beat và SHA của file đầy đủ đã commit (`4a1f313`), SV1 nhận ngày 04/12. Trung không cần báo số nhịp khớp trước 10/12 |
| 11/12 | Soát protocol G5 nháp 4 (§21: R18, nguồn số H5 ở §5.2) và I3 nháp 3 | SV1 sẽ sửa §5.2 theo cách đếm khung trước khi khóa; SV3 vẫn ghi điểm này khi soát |
| 13/12 | Danh sách ứng viên mô hình phụ | Chưa làm |

**Đã xong hoặc không còn**

| Hạn | Việc | Trạng thái |
|---|---|---|
| 02/12 | K0: DCentNet bản 5 | Xong 30/11; SV1 nhận 01/12 |
| 02/12 | Threat model bản 5 | Xong 30/11; SV1 nhận 01/12 |
| Không hạn | Threat model: T → N_srv, câu kênh thời gian (tin 03/12 mục A1, C6) | Bản 6 xong 03/12; SV1 nhận tối 03/12 |
| Trước khi khảo sát | File tiêu chí chọn mô hình (dùng cho bảng chi phí và đề xuất mô hình phụ) | Xong 30/11, push `2824885` |
| 06/12 | Bảng chi phí từng lớp bản 1. E_tx dùng mô hình theo connection event (TC5, `results/week11/device/tc5_etx-20261127/`), không dùng 0,24 µJ/B cho tensor nhỏ (biên bản TC3) | Bản 1 xong 30/11; chưa có CNN ECG (thiếu toàn văn) |
| 09/12 | Bảng chi phí từng lớp bản 2: các sửa ở mục 7 tin SV1 ngày 01/12 | Xong 01/12 (tiêu chí v2 `e64898b`). `--check` trượt trên Python 3.13 (tin SV1 03/12), sửa ở bản 2 r1 ngày 03/12; SV1 chạy lại đạt trên Python 3.13.12 |
| Trước 07/12 | Script lượt DS2 chất lượng gửi SV1 | SV1 nhận 01/12. Bản 2 (byte và dòng bit S0c, theo tin 03/12) xong 03/12, dry-run đạt; SV1 nhận bản 2 tối 03/12 |
| Không hạn | Hình Π–macro-F1 của R2 và C0c (chuẩn IEEE, "DS1 only", cho bài tạp chí) | Xong 30/11: `ml/scripts/plot_route_r_pi_f1.py`, `ml/results/figures/route-r-pi-f1/` (PDF, PNG 600 dpi, chú thích) |
| Cuối tuần 12 (lộ trình bản 1.2, mục 4.6) | Gói B (M6) | SV1 bỏ ngày 04/12 |
| Tuần 14 | Plan lượt DS2 riêng tư: khai bảng ΔΠ(ρ0) DS2−DS1 trước khi mở DS2; chụp `git status` trước khi tạo thư mục | Chưa đến |

## 4. Tài liệu chi tiết

| Ngày | Tài liệu |
|---|---|
| 30/11 | [Threat model bản 5](sv3_archive/sv3_threat_model_draft_v5_20261130.md); [DCentNet bản 5](sv3_archive/sv3_related_dcentnet_diff_v5_20261130.md); [Bảng chi phí từng lớp bản 1](sv3_archive/sv3_layer_cost_table_v1_20261130.md) |
| 01/12 | [Bảng chi phí từng lớp bản 2](sv3_archive/sv3_layer_cost_table_v2_20261201.md) |
| 03/12 | [Threat model bản 6](sv3_archive/sv3_threat_model_draft_v6_20261203.md) |

Hồ sơ: `ml/provenance/m1-sv1-evidence-20261129/`, `ml/provenance/m1-sv1-evidence-20261201/`, `ml/provenance/m1-sv1-evidence-20261203/`, `ml/provenance/m1-sv1-evidence-20261204/`, `ml/provenance/m1-sv1-evidence-20261207/`, `ml/provenance/m1-sv1-evidence-20261208/`, `ml/provenance/ds2-quality-dryrun-20261130/`, `ml/provenance/ds2-quality-v2-dryrun-20261203/`, `ml/provenance/layer-cost-v2-r1-20261203/`, `ml/provenance/i3-ds1-rows-20261203/`, `ml/provenance/layer-cost-criteria-v3-r1-20261203/`, `ml/provenance/s0c-per-beat-ds1val-20261203/`, `ml/provenance/dpu-check-script-20261208/`, `ml/provenance/dpu-dryrun-ds1val-check-20261209/`; byte S0c từng nhịp ở `ml/results/s0c-per-beat-ds1val/`; kết quả bảng chi phí ở `ml/results/layer-cost-v1/`, `ml/results/layer-cost-v2/` và `ml/results/layer-cost-v2-r1/`; dòng LUT DS1 ở `ml/results/i3-ds1-rows/`; tiêu chí bảng chi phí v3 ở `ml/configs/layer_cost_model_criteria_v3.json` và bản sửa r1 ở `ml/configs/layer_cost_model_criteria_v3_r1.json`.
