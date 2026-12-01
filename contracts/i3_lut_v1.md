# I3 v1 — bảng tra cứu chung `lut.json` (NHÁP)

Mã: `ASI-I3-LUT v1-draft1`. Người lập: SV1 (Lê Hải Châu), 01/12/2026.
Trạng thái: **NHÁP**. SV2, SV3 góp ý trước 11/12/2026. Ba người xác nhận ở tuần 13, cùng registry r3.
Bản này thay phần "OPEN" của [I3 input của SV3](I3_SV3_input.md) (giữ nguyên làm lịch sử).

Tài liệu đi kèm: [`i3_ref/i3_lut_v1.py`](i3_ref/i3_lut_v1.py) (bộ kiểm, chỉ dùng thư viện chuẩn),
[`i3_ref/lut_example_week10.json`](i3_ref/lut_example_week10.json) (file ví dụ, mục 8),
[`i3_ref/build_example_week10.py`](i3_ref/build_example_week10.py) (script sinh file ví dụ),
[`i3_ref/test_i3_lut_v1.py`](i3_ref/test_i3_lut_v1.py) (test host).

## 1. Mục đích và phạm vi

`lut.json` là đường **duy nhất** đưa số đo vào mô phỏng G5 và controller (protocol G5 v2 §17). Code mô phỏng không
được chép số tay. Thiếu một số đo thì không có dòng tương ứng, và lượt chạy cần số đó không được chạy.

Một file `lut.json` gồm số đo phần cứng của SV1 (dongle + KV260), số thời gian edge của SV2, và chất lượng, riêng
tư của SV3 (bảng bàn giao H14, hướng dẫn 25/11 mục 5.3d). Mọi năng lượng là **gross tại 5 V VBUS** (W9-D9).

Ánh xạ các trường của hướng dẫn 25/11 mục 5.3d:

| Hướng dẫn | Trường trong `rows` |
|---|---|
| hành động, s, ρ | `action_id` (tra `actions` để có `s`, `payload`, `rho`) |
| tập dữ liệu | `dataset` |
| đường (FP32 hoặc DPU) | `path` |
| chỉ số, giá trị, đơn vị | `metric`, `value`, `unit` |
| n, CI95 | `n` + `n_unit`, `ci95_low`, `ci95_high` + `ci_method` |
| tấn công | `attack` |
| SHA-256 checkpoint, SHA-256 protocol | `checkpoint_sha256`, `protocol_sha256` |

## 2. Ai cấp số nào

| Người | Chỉ số | Nguồn |
|---|---|---|
| SV1 | E_dev, t_dev, E_enc, t_enc, E_tx_full, E_wait, P_conn, P_off, E_link, t_link, E_sw, t_sw, E_ctrl, t_ctrl, hệ số mô hình | phiên PPK2 (tuần 10, H5, D4 tuần 13) |
| SV2 | t_edge, t_svc, t_rx, t_switch | log KV260 (H6, tuần 13–15) |
| SV3 | macro_F1 theo hành động (FP32, DPU), Π, Π_k10 | lượt DS2 chất lượng 10/12, lượt DS2 riêng tư tuần 14 |

Người cấp số tự sinh dòng của mình bằng script có SHA và commit script đó; SV1 ghép các phần thành một `lut.json`.

## 3. Cấu trúc file

JSON UTF-8, một object gốc với **đúng** các khóa sau:

| Khóa | Kiểu | Nghĩa |
|---|---|---|
| `schema` | chuỗi | luôn `asi-i3-lut/1` |
| `lut_id` | chuỗi | tên bản LUT, vd `g5-early-r0`; đổi nội dung thì đổi `lut_id` |
| `status` | `DRAFT` / `CONFIRMED` | `CONFIRMED` khi đủ xác nhận của SV1, SV2, SV3 |
| `created_utc` | chuỗi ISO 8601 | thời điểm dựng |
| `energy_reference` | chuỗi | luôn `gross_5V_VBUS` |
| `protocol` | object `{id, sha256}` | protocol G5 mà LUT phục vụ |
| `confirmations` | list `{role, name, date, commit}` | mỗi người một mục; `commit` là commit người đó đã kiểm |
| `actions` | list | tập hành động (mục 4.1) |
| `radio_states` | list | trạng thái radio (mục 4.2) |
| `sources` | list | file nguồn có SHA (mục 4.3) |
| `rows` | list | số đo dạng dài (mục 4.4) |

## 4. Bảng con

### 4.1 `actions`

| Trường | Kiểu | Luật |
|---|---|---|
| `action_id` | chuỗi | duy nhất, chữ thường, vd `s0-raw`, `s0-s0c`, `s2-int8`, `s10` |
| `s` | số nguyên 0–10 | điểm cắt |
| `payload` | `raw` / `rice` / `s0c` / `tensor_int8` / `p3` / `none` | s0: raw, rice, s0c; s1–s9: tensor_int8 (s1 thêm p3 nếu cổng K đạt); s10: none |
| `rho` | chuỗi | v1 chỉ có `rho0` (nhánh R đóng 28/11); giữ trường để không đổi schema nếu sau này có cơ chế bảo vệ |
| `sends_data` | bool | false chỉ ở s10; dùng cho ràng buộc Y |
| `payload_B` | số nguyên hoặc null | byte payload danh nghĩa; null khi phụ thuộc từng nhịp (S0c, Rice) |

### 4.2 `radio_states`

| Trường | Kiểu | Luật |
|---|---|---|
| `radio_id` | chuỗi | duy nhất; `off` là trạng thái không kết nối duy nhất |
| `connected` | bool | |
| `phy` | `1M` / `2M` / `coded_s8` | bỏ qua khi `off` |
| `conn_interval_ms` | số | bội 1,25 trong [7,5; 4000] |
| `periph_latency` | số nguyên 0–499 | |
| `data_len_B` | số nguyên 27–251 | |
| `tx_power_dBm` | số | |

Giá trị là **tham số central thực cấp** (đọc từ log), không phải giá trị dongle xin.

### 4.3 `sources`

`source_id`, `owner` (SV1/SV2/SV3), `path` (đường dẫn tương đối trong repo, dùng `/`), `sha256` (SHA của bản LF, khớp
blob Git), `commit` (commit gần nhất của file), `description`. Số đo thô nằm ngoài Git thì nguồn là file tổng hợp đã
commit, có manifest SHA trỏ về thô.

### 4.4 `rows`

| Trường | Bắt buộc | Kiểu | Nghĩa |
|---|---|---|---|
| `row_id` | có | chuỗi | duy nhất, chữ thường |
| `action_id` | có | chuỗi / null | null khi số không phụ thuộc hành động (P_conn, hệ số mô hình) |
| `radio_id` | có | chuỗi / null | bắt buộc với số đo bàn; null với số ML |
| `dataset` | có | `bench` / `DS1` / `DS1_val` / `DS2` | `bench` = đo trên bàn; `DS1` = phần test DS1 của protocol tấn công |
| `path` | có | `bench` / `FP32` / `DPU` | số đo bàn dùng `bench` |
| `metric`, `unit` | có | chuỗi | theo từ vựng mục 5 |
| `stat` | có | `mean` / `median` / `p95` / `point` / `estimate` / `fit_intercept` / `fit_slope` | |
| `value` | có | số hữu hạn | số chính: thô gộp các phiên (R4) |
| `ci95_low`, `ci95_high` | có | số / null | null chỉ khi `ci_method = none` |
| `ci_method` | có | `t` / `bootstrap_block` / `bootstrap` / `fit_ols` / `wilson` / `none` | `none` thì `note` phải ghi lý do |
| `n`, `n_unit` | có | số nguyên ≥ 1; `cycle` / `beat` / `patient` / `session` / `fit_point` / `window` / `block` | |
| `attack` | có | chuỗi / null | bắt buộc với Π, null với chỉ số khác |
| `checkpoint_sha256` | có | hex 64 / null | bắt buộc với số ML |
| `protocol_sha256` | có | hex 64 | văn bản khai trước của phép đo: plan phiên (SV1), protocol tấn công (SV3), cấu hình đo (SV2) |
| `source_id` | có | chuỗi | trỏ vào `sources` |
| `firmware_build` | với số bàn | chuỗi | `build_id` của image đo |
| `session_means` | không | object | trung bình từng phiên |
| `session_range_pct` | không | số | khoảng giữa các phiên, % |
| `value_core` | không | số | năng lượng lõi (R4) |
| `model_id`, `regressor` | với hệ số fit | chuỗi | intercept và slope cùng `model_id` |
| `note` | không | chuỗi | |

## 5. Từ vựng chỉ số

Tên chỉ số mang đơn vị ở đuôi (quy ước đơn vị trong tên cột). Thêm chỉ số mới phải sửa bảng này và bộ kiểm.

| Nhóm | Chỉ số (đơn vị) |
|---|---|
| Thiết bị, theo pha | `E_dev_uJ`, `t_dev_ms`, `E_enc_uJ`, `t_enc_ms`, `E_tx_full_uJ`, `t_tx_full_ms`, `E_cycle_uJ`, `t_cycle_ms` |
| Thiết bị, cửa sổ marker tuần 10 | `E_tx_D2_uJ`, `t_tx_D2_ms`, `E_wait_D3_uJ`, `t_wait_D3_ms` (event cuối rơi vào WAIT, TC5; không cộng với `E_tx_full_uJ`) |
| Radio | `P_conn_mW`, `P_off_mW`, `E_link_uJ`, `t_link_ms`, `E_sw_uJ`, `t_sw_ms` |
| Controller | `E_ctrl_uJ`, `t_ctrl_ms` |
| Hệ số mô hình | `E_tx_full_uJ` + `E_tx_full_uJ_per_B` (theo `payload_B`); `E_wait_uJ` + `E_wait_uJ_per_ms` (theo `t_wait_ms`); `t_wait_ms` + `t_wait_ms_per_job` (theo `q_job`) |
| Edge | `t_edge_ms`, `t_svc_ms`, `t_rx_ms`, `t_switch_ms` |
| ML, riêng tư | `macro_F1`, `Pi`, `Pi_k10` (đơn vị `1`, trong [0, 1]) |

## 6. Luật (bộ kiểm `i3_lut_v1.py`)

| Mã | Luật |
|---|---|
| L1 | Đúng khóa gốc; `schema`, `energy_reference` đúng giá trị; `protocol` có `id` và SHA |
| L2 | `status` hợp lệ; `CONFIRMED` cần đúng ba xác nhận SV1, SV2, SV3 |
| L3 | Hành động nhất quán: s10 ⇔ `none` ⇔ không gửi; s0 dùng raw/rice/s0c; s1–s9 dùng tensor_int8 (s1 có thể p3); chỉ `rho0` |
| L4 | Trạng thái radio hợp lệ (interval bội 1,25, latency, độ dài gói); chỉ `off` không kết nối |
| L5 | Nguồn: đường dẫn tương đối, SHA 64 hex, commit |
| L6 | `row_id` duy nhất; đủ trường bắt buộc, không trường lạ; khóa (action, radio, dataset, path, metric, stat, attack, model) duy nhất |
| L7 | `metric` thuộc từ vựng, `unit` khớp |
| L8 | `action_id`, `radio_id`, `source_id` trỏ tới mục có thật |
| L9 | Số đo bàn: `bench`/`bench`, có `firmware_build`, có `radio_id`. Số ML: `DS*` và `FP32`/`DPU` |
| L10 | Số ML có `checkpoint_sha256`; mọi dòng có `protocol_sha256` |
| L11 | Π có `attack`; chỉ số khác không có |
| L12 | `value` hữu hạn (không NaN/Inf); có CI thì `ci95_low ≤ value ≤ ci95_high`; không CI thì `note` ghi lý do; `point` không có CI |
| L13 | `n ≥ 1`, `n_unit` hợp lệ; chỉ số ML trong [0, 1] |
| L14 | `session_means`, `session_range_pct`, `value_core` là số hữu hạn nếu có |
| L15 | Hệ số fit có `model_id` + `regressor`, mỗi `model_id` đúng một intercept và một slope |
| L16 | File ở dạng chuẩn: LF, `sort_keys`, `indent` 1, một LF cuối. SHA-256 của LUT là SHA của bản chuẩn này |

## 7. Mô phỏng đọc LUT thế nào

- Tra theo khóa (action, radio, dataset, path, metric, stat). Năng lượng thật lấy mẫu lại từ chu kỳ đo (protocol §5.3)
  đọc qua `sources`, không qua `value`; `value` là số controller dùng.
- Mô hình tuyến tính dựng từ cặp `fit_intercept` / `fit_slope` cùng `model_id`.
- Độ nhạy E_dev ±15 % (R4) và "trung bình phiên nhỏ nhất/lớn nhất" dùng `session_means`.
- Chất lượng ở G5-final lấy đường `DPU` trên `DS2`; `FP32` chỉ là tham chiếu.
- Π(s10) = 1 theo cấu tạo trong protocol (không gửi gì); dòng Π trên logits s10 chỉ để báo.
- Trước mỗi lượt G5, SHA-256 của `lut.json` (L16) được ghi vào manifest lượt chạy.

## 8. File ví dụ `lut_example_week10.json`

33 dòng sinh bằng `build_example_week10.py` từ các file đã commit:

- Chu kỳ s0, s2, s10 ở `base` (2M, 15 ms, L 0, 251 B, 0 dBm), phiên B1 + B2 tuần 10, n = 100 chu kỳ mỗi s.
- P_conn ở `base` (2 phiên), hồi quy E_wait theo t_wait và t_wait theo q (A1 + A2), E_tx,full theo payload (TC5 tuần 11).
- macro-F1 của checkpoint A trên DS1 validation (FP32), Π DS1 của s0, S0c, logits s10 (attack v3 r5).

**Không dùng file này cho G5.** Lý do: firmware tuần 10 chạy head của checkpoint cũ (D1 tuần 13 thay bằng gói A);
chưa có H5 (P_conn theo trạng thái, Coded, RECONNECT); số ML là DS1, không phải DS2.

Chạy lại: `python -B contracts/i3_ref/build_example_week10.py` rồi `python -B contracts/i3_ref/test_i3_lut_v1.py`.

## 9. Xác nhận và phiên bản

1. Tuần 13: SV1 dựng `lut.json` đầu tiên cho G5-early (`lut_id` `g5-early-r0`) sau H5, D4; SV2, SV3 gửi dòng của mình
   (file JSON cùng dạng `rows`, kèm script và SHA).
2. Mỗi người kiểm dòng của mình bằng bộ kiểm và đối chiếu nguồn, rồi thêm mục `confirmations`. Đủ ba mục thì
   `status = CONFIRMED`. Cùng lúc ba người xác nhận registry r3.
3. LUT đã `CONFIRMED` không sửa. Có số mới thì dựng `lut_id` mới, giữ bản cũ.
4. Sửa contract: tạo `v1.x`, ghi lý do ở mục 11; bộ kiểm đổi cùng commit.

## 10. Câu hỏi cho SV2, SV3 (trả lời trước 11/12)

- SV2: `t_edge_ms` nên tách giải mã (S0c, Rice) với tail không? `t_rx_ms` đo từ lúc nào ở phía KV260?
- SV3: bảng H14 có cần thêm `Pi` theo từng chế độ gộp (liên tiếp, rải rác) hay chỉ giá trị xấu nhất? `n` của Π
  dùng số bệnh nhân hay số nhịp?
- Cả hai: còn chỉ số nào cần cho mô phỏng hoặc bài mà từ vựng mục 5 chưa có?

## 11. Lịch sử

| Bản | Ngày | Nội dung |
|---|---|---|
| v1-draft1 | 01/12/2026 | Nháp đầu: schema, từ vựng, 16 luật, bộ kiểm, file ví dụ tuần 10 |
