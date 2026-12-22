# I3 v1 — bảng tra cứu chung `lut.json` (ĐÃ KHÓA 22/12/2026)

Mã: `ASI-I3-LUT v1`. Người lập: SV1 (Lê Hải Châu); nháp 1 ngày 01/12/2026, nháp 2 ngày 03/12/2026 (sửa theo
review của SV3 và review bước đầu của SV2), nháp 3 tối 03/12/2026 (câu hỏi của SV3 trong tin 03/12), nháp 4 ngày
17/12/2026 (theo protocol G5 v2 draft5; mục 11), nháp 5 ngày 20/12/2026 (góp ý của SV3 cho nháp 4).
Trạng thái: **ĐÃ KHÓA** cùng protocol G5 v2 ngày 22/12/2026. Nội dung như nháp 5; chỉ đổi mã, trạng thái và file ví dụ (mục 8). Sửa
sau khi khóa theo mục 9.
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
| SV1 | E_dev, t_dev, E_enc, t_enc, E_comm, E_echo, t_tx_echo, dP_wait, dE_sec, dP_sec, dP_status, P_conn, P_off, E_link, t_link, E_sw, t_sw, E_ctrl, t_ctrl, hệ số mô hình; payload_B của Rice; t_air_rt (ghép marker D3 với log KV260 của SV2) | phiên PPK2 (tuần 9, 10, H5, lab A 11/12, lab C 04–09/01) |
| SV2 | t_q, t_switch, t_decode, t_tail, t_edge, t_svc; tệp dự đoán DPU từng nhịp | log KV260 (H6; đo lại sau khi khóa cấu hình edge 03/01); lượt DS2 chất lượng theo file cho phép 10/12 |
| SV3 | macro_F1 theo hành động (FP32, INT8_ref, INT8_full; DPU chấm từ tệp của SV2), Π, Π_k10, payload_B của S0c | lượt DS2 chất lượng 10/12, lượt DS2 riêng tư (khóa plan 03/01, chạy 05/01) |

Người cấp số tự sinh dòng của mình bằng script có SHA và commit script đó; SV1 ghép các phần thành một `lut.json`.
Dòng macro-F1 đường DPU: SV2 cấp tệp dự đoán, SV3 chấm bằng lệnh `score` và sinh dòng, SV2 xác nhận.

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
| `action_id` | chuỗi | duy nhất, chữ thường, vd `s0-raw`, `s0-s0c`, `s2-int8`; s10 đúng hai tên `s10-fp32`, `s10-int8` |
| `s` | số nguyên 0–10 | điểm cắt |
| `payload` | `raw` / `rice` / `s0c` / `tensor_int8` / `none` | s0: raw, rice, s0c; s1–s9: tensor_int8; s10: none |
| `head` | `fp32` / `int8` | số học của phần chạy trên dongle; v1 chỉ s10 được `int8`. Mỗi lượt mô phỏng chỉ dùng một trong hai hành động s10 (protocol §3.1) |
| `rho` | chuỗi | v1 chỉ có `rho0` (nhánh R đóng 28/11); giữ trường để không đổi schema nếu sau này có cơ chế bảo vệ |
| `sends_data` | bool | false chỉ ở s10; dùng cho ràng buộc Y |
| `payload_B` | số nguyên hoặc null | byte payload danh nghĩa (thân + 2 B scale mỗi kênh); null khi và chỉ khi đổi theo từng nhịp (S0c, Rice): khi đó lấy từ dòng `payload_B` (mục 5) theo tập dữ liệu |
| `frame_B` | số nguyên hoặc null | byte **cả khung** I1 v2 = `payload_B` + 68 + 6·C = 68 + 8C + C·L (436 ở s0 `raw`, 356 ở s9); null cùng lúc với `payload_B`. Mọi phép tính năng lượng và thời gian gửi dùng `frame_B` |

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

| Trường | Luật |
|---|---|
| `source_id` | duy nhất, chữ thường |
| `owner` | SV1 / SV2 / SV3 |
| `kind` | `summary` (file tổng hợp) hoặc `per_beat` (dự đoán hay số byte từng nhịp, có cột `record_id`, `r_peak_sample`) |
| `path` | đường dẫn tương đối trong repo, dùng `/` |
| `sha256` | SHA-256 của nội dung file trong Git (bản LF), **không phải** blob ID của Git |
| `commit` | commit gần nhất của file |
| `description` | mô tả ngắn |

Số đo thô nằm ngoài Git thì nguồn là file tổng hợp đã commit, có manifest SHA trỏ về thô.

### 4.4 `rows`

| Trường | Bắt buộc | Kiểu | Nghĩa |
|---|---|---|---|
| `row_id` | có | chuỗi | duy nhất, chữ thường |
| `action_id` | có | chuỗi / null | null khi số không phụ thuộc hành động (P_conn, hệ số mô hình) |
| `radio_id` | có | chuỗi / null | bắt buộc với số đo bàn; null với số ML |
| `dataset` | có | `bench` / `DS1` / `DS1_val` / `DS2` | `bench` = đo trên bàn; `DS1` = phần test DS1 của protocol tấn công; `DS2` = 21 bản ghi, bỏ 202 (`test_main`) |
| `path` | có | `bench` / `FP32` / `INT8_ref` / `INT8_full` / `DPU` / `codec_ref` | số đo bàn dùng `bench`; `INT8_ref` = head FP32, biên INT8 + scale FP16, tail FP32 trên CPU; `INT8_full` = cả mạng bằng số nguyên theo bản tham chiếu của `s10-int8`; `codec_ref` = bộ mã tham chiếu (byte khớp dongle). Dòng Π: path = tensor kẻ tấn công quan sát (r5): `INT8_ref` cho s0 `raw` (payload INT8 + scale) và s1…s9; `FP32` cho S0c (x_c sau giải mã). s10 không có dòng Π (mục 7) |
| `metric`, `unit` | có | chuỗi | theo từ vựng mục 5 |
| `stat` | có | `mean` / `median` / `p95` / `max` / `point` / `estimate` / `fit_intercept` / `fit_slope` | |
| `value` | có | số hữu hạn | số chính: thô gộp các phiên (R4) |
| `ci95_low`, `ci95_high` | có | số / null | null chỉ khi `ci_method = none` |
| `ci_method` | có | `t` / `bootstrap_block` / `bootstrap` / `percentile_draws` / `fit_ols` / `wilson` / `none` | `none` thì `note` phải ghi lý do |
| `n`, `n_unit` | có | số nguyên ≥ 1; `cycle` / `beat` / `patient` / `session` / `fit_point` / `window` / `block` | **n là số đơn vị lấy mẫu lại của CI** (vd Π k = 1: số nhịp test; macro-F1 DS2: số bệnh nhân; Π_k10 `percentile_draws`: số khối trong một lần rút, vd 22 `block`); không CI thì là số đơn vị đã đo |
| `n_patients`, `n_beats` | không | số nguyên ≥ 1 | số bệnh nhân, số nhịp sau `n` (dùng cho Π và macro-F1) |
| `n_draws` | khi và chỉ khi `ci_method = percentile_draws` | số nguyên ≥ 1 | số lần rút (vd Π_k10: 200) |
| `attack` | có | chuỗi / null | bắt buộc với Π, null với chỉ số khác; ghi kẻ thắng kèm chế độ chọn nhịp và cách gộp |
| `checkpoint_sha256` | có | hex 64 / null | bắt buộc với số ML |
| `protocol_sha256` | có | hex 64 | văn bản khai trước của phép đo: plan phiên (SV1), protocol tấn công (SV3), cấu hình đo (SV2) |
| `source_id` | có | chuỗi | trỏ vào `sources` |
| `firmware_build` | với số bàn | chuỗi | `build_id` của image đo |
| `session_means` | không | object | trung bình từng phiên |
| `session_range_pct` | không | số | khoảng giữa các phiên, % |
| `value_core` | không | số | năng lượng lõi (R4) |
| `model_id`, `regressor` | với hệ số fit | chuỗi | intercept và slope cùng `model_id` |
| `frame_B` | với `E_echo_uJ`, `t_tx_echo_ms` | số nguyên ≥ 1 | độ dài khung của ô ECHO |
| `note` | không | chuỗi | |

## 5. Từ vựng chỉ số

Tên chỉ số mang đơn vị ở đuôi (quy ước đơn vị trong tên cột). Thêm chỉ số mới phải sửa bảng này và bộ kiểm.

| Nhóm | Chỉ số (đơn vị) |
|---|---|
| Thiết bị, theo pha | `E_dev_uJ`, `t_dev_ms`, `E_enc_uJ`, `t_enc_ms`, `E_comm_uJ`, `E_cycle_uJ`, `t_cycle_ms` |
| Thiết bị, cửa sổ marker | `E_tx_D2_uJ`, `t_tx_D2_ms`, `E_wait_D3_uJ`, `t_wait_D3_ms` (chỉ để phát lại chu kỳ, kiểm S6; không cộng với `E_comm_uJ`) |
| Thiết bị, theo độ dài khung | `E_echo_uJ`, `t_tx_echo_ms` (H5, có `frame_B`) |
| Radio | `P_conn_mW`, `P_off_mW`, `dP_wait_mW`, `dP_status_mW`, `E_link_uJ`, `t_link_ms`, `E_sw_uJ`, `t_sw_ms` |
| Mã hóa lớp liên kết | `dE_sec_uJ` (theo hành động), `dP_sec_mW` |
| Controller | `E_ctrl_uJ`, `t_ctrl_ms` |
| Hệ số mô hình | `t_wait_ms` + `t_wait_ms_per_job` (theo `q_job`) |
| Edge (SV2) | `t_q_ms`, `t_switch_ms`, `t_decode_ms`, `t_tail_ms`, `t_edge_ms`, `t_svc_ms` |
| Ghép dongle–edge (SV1) | `t_air_rt_ms` |
| Dữ liệu | `payload_B` (đơn vị `B`; stat `mean`, `p95`, `max`; path `codec_ref`; theo tập dữ liệu) |
| ML, riêng tư | `macro_F1`, `Pi`, `Pi_k10` (đơn vị `1`, trong [0, 1]) |

Định nghĩa:
- `E_comm_uJ` = C(a, c) của protocol §5.2: năng lượng gửi và chờ của một nhịp **trên mức giữ kết nối**, hàng đợi trống, =
  E_tx,D2 + E_wait,D3 − P_conn·(t_tx,D2 + t_wait,D3). `stat = mean` là đo trực tiếp; `stat = estimate` là ước lượng theo cách
  2 của protocol và `note` ghi cách tính. Có cả hai thì mô phỏng dùng `mean`.
- `E_echo_uJ` = M(B, c): năng lượng một lần ECHO-ACK của H5 trên mức giữ kết nối (`E_op_marg_uJ`, biến thể giữ latency).
- `dP_wait_mW` = δ_w; `dE_sec_uJ`, `dP_sec_mW` = hiệu bật trừ tắt mã hóa lớp liên kết (ΔC_sec, ΔP_sec); `dP_status_mW` = hiệu bật trừ tắt gói trạng thái 500 ms khi kết nối rảnh (ΔP_st).
- `t_air_rt_ms`: `stat = mean` là chu kỳ suy luận thật; `stat = estimate` là cận trên từ ECHO (protocol §5.1).
- Bỏ ở draft4: `E_tx_full_uJ`, `E_tx_full_uJ_per_B`, `t_tx_full_ms`, `E_wait_uJ`, `E_wait_uJ_per_ms`. Cộng hai nhóm này tính event
  dữ liệu cuối hai lần (protocol §5.2), nên chúng không được có trong LUT; mô hình TC5 chỉ còn ở kết quả tuần 11.
- Biên đo phía edge (protocol §5.1), trên đồng hồ KV260: `t_q_ms` từ lúc nhận đủ request tới lúc bắt đầu phục vụ;
  `t_switch_ms` từ lúc bắt đầu phục vụ tới khi xmodel sẵn sàng (chỉ khi đổi xmodel); `t_edge_ms` từ khi xmodel sẵn
  sàng tới khi có kết quả, = `t_decode_ms` + `t_tail_ms` + khoảng hở (ghi ở `note` nếu > 0,005 ms); `t_svc_ms` thời
  gian phục vụ job nền.
- `t_air_rt_ms` = cửa sổ marker D3 trên dongle − (t_result − t_req_done) trên KV260, ghép theo `request_id`; thay cho
  `t_rx_ms` của draft1.
- `macro_F1` là macro-F1 bốn lớp N, S, V, F (số chính của M1 v4). Macro-F1 năm lớp và dòng đủ 22 bản ghi chỉ để ở
  bảng của bài, không vào LUT.
- `Pi` = Π_v3 ở k = 1 với kẻ tấn công mạnh nhất; `Pi_k10` = giá trị xấu nhất trên hai chế độ chọn nhịp, ba cách gộp
  và mọi biến thể (định nghĩa r5). Bảng theo từng chế độ để ở bảng của bài, trỏ qua `sources`.
- Π có cho mọi hành động trong tập A **có gửi dữ liệu** (gồm s1–s9 qua lọc), không chỉ s0 và S0c, trong LUT của G5-final (DS2).
  Dòng DS1 (G5-early) được thiếu Π của hành động mà r5 không đo (s1, s3, s6, s7), ghi ở `gaps.json` kèm file dòng;
  bốn hành động này vào plan lượt DS2 riêng tư (khóa 03/01, trước khi mở DS2). Controller không dùng Π
  (Y chỉ dùng `sends_data`).
- `payload_B` = số byte payload ứng dụng của hành động: thân + 2 B scale FP16 (s0 `raw`: 360 + 2 = 362 B; S0c: thân
  Rice + 2 B), **chưa gồm** đầu khung I1 và phần BLE (ATT, L2CAP, LL). Độ dài khung của
  nhịp = `payload_B` + 68 + 6·C (C = 1 ở s0: cộng 74); `E_echo_uJ` đo theo độ dài khung nên đã gồm phân mảnh và phần BLE.

## 6. Luật (bộ kiểm `i3_lut_v1.py`)

| Mã | Luật |
|---|---|
| L1 | Đúng khóa gốc; `schema`, `energy_reference` đúng giá trị; `protocol` có `id` và SHA |
| L2 | `status` hợp lệ; `CONFIRMED` cần đúng ba xác nhận SV1, SV2, SV3 |
| L3 | Hành động nhất quán: s10 ⇔ `none` ⇔ không gửi; s10 tên `s10-` + `head`; s0 dùng raw/rice/s0c; s1–s9 dùng tensor_int8; `head` INT8 chỉ ở s10; `frame_B` = `payload_B` + 68 + 6·C, cả hai null khi và chỉ khi payload là rice/s0c (khi đó khung của từng nhịp = `payload_B` của nhịp + 74, vì C = 1; mục 7); chỉ `rho0` |
| L4 | Trạng thái radio hợp lệ (interval bội 1,25, latency, độ dài gói); chỉ `off` không kết nối |
| L5 | Nguồn: `kind` hợp lệ, đường dẫn tương đối, SHA 64 hex, commit |
| L6 | `row_id` duy nhất; đủ trường bắt buộc, không trường lạ; khóa (action, radio, dataset, path, metric, stat, attack, model, frame_B) duy nhất |
| L7 | `metric` thuộc từ vựng, `unit` khớp |
| L8 | `action_id`, `radio_id`, `source_id` trỏ tới mục có thật |
| L9 | Số đo bàn: `bench`/`bench`, có `firmware_build`, có `radio_id`. Số ML: `DS*` và `FP32`/`INT8_ref`/`INT8_full`/`DPU`; macro_F1 dùng `INT8_full` khi và chỉ khi hành động là `s10-int8`. `payload_B`: `DS*`, `codec_ref`, có `action_id`, stat `mean`/`p95`/`max` |
| L10 | Số ML có `checkpoint_sha256`; mọi dòng có `protocol_sha256` |
| L11 | Π có `attack`; chỉ số khác không có; hành động không gửi dữ liệu (s10) không có dòng Π |
| L12 | `value` hữu hạn (không NaN/Inf); có CI thì `ci95_low ≤ value ≤ ci95_high`; không CI thì `note` ghi lý do; `point` không có CI |
| L13 | `n ≥ 1`, `n_unit` hợp lệ; `n_patients`, `n_beats`, `n_draws` (nếu có) là số nguyên ≥ 1; `n_draws` có khi và chỉ khi `ci_method = percentile_draws`; chỉ số ML trong [0, 1]; `payload_B` ≥ 0 |
| L14 | `session_means`, `session_range_pct`, `value_core` là số hữu hạn nếu có |
| L15 | Hệ số fit có `model_id` + `regressor`, mỗi `model_id` đúng một intercept và một slope |
| L16 | File ở dạng chuẩn: LF, `sort_keys`, `indent` 1, một LF cuối. SHA-256 của LUT là SHA của bản chuẩn này |
| L17 | Cùng (action, radio, dataset, path, stat = `mean`): nếu có cả `t_decode_ms`, `t_tail_ms`, `t_edge_ms` thì decode + tail ≤ t_edge + 0,005 ms |
| L18 | `frame_B` ở dòng có khi và chỉ khi chỉ số là `E_echo_uJ` hoặc `t_tx_echo_ms`; các dòng đó có `action_id` null |
| L19 | `E_comm_uJ`: hành động có gửi, trạng thái có kết nối, stat `mean` hoặc `estimate`; `estimate` phải có `note` |

## 7. Mô phỏng đọc LUT thế nào

- Tra theo khóa (action, radio, dataset, path, metric, stat). Năng lượng thật lấy mẫu lại từ chu kỳ đo (protocol §5.3)
  đọc qua `sources`, không qua `value`; `value` là số controller dùng.
- Mô hình tuyến tính dựng từ cặp `fit_intercept` / `fit_slope` cùng `model_id`.
- Độ nhạy E_dev ±15 % (R4) và "trung bình phiên nhỏ nhất/lớn nhất" dùng `session_means`.
- Đường dự đoán của từng hành động theo protocol §14.1. Chất lượng ở G5-final dùng đường `DPU` trên `DS2` (`s10-fp32`
  dùng `FP32`, `s10-int8` dùng `INT8_full`); G5-early dùng `DS1_val`, thiếu `DPU` thì `INT8_ref` (s1–s9) hoặc `FP32` (s0 `raw`).
- **macro-F1 thật của G5-final** tính bằng cách ghép từng nhịp theo (`record_id`, `r_peak_sample`) từ các nguồn
  `kind = per_beat`, không lấy từ `value`. Dòng `macro_F1` trong `rows` là số của từng hành động khi dùng một mình
  (lọc tiện ích, macro-F1 kỳ vọng của G5-early).
- `rice` không mất: mô phỏng tra dòng của `raw` cho `macro_F1`, `Pi`, `Pi_k10` (không chép dòng).
- Cỡ gói S0c: dòng `payload_B` (`mean`, `p95`, `max`) theo tập; mô phỏng G5-final lấy byte từng nhịp từ nguồn
  `per_beat`.
- Với S0c và Rice (C = 1), **khung của nhịp = `payload_B` + 74** = thân + 2 B scale + 74. Mô phỏng và bộ kiểm chỉ dùng công thức này;
  không cộng 74 vào độ dài thân.
- LUT **không có dòng Π của s10** (cả `s10-fp32` lẫn `s10-int8`): s10 không gửi gì nên không có phép đo nào. `gaps.json` ghi
  "Π = 1 theo cấu tạo, không gửi dữ liệu". Π của logits s10 là trường hợp giả định, chỉ ở bảng riêng tư của bài.
- Trước mỗi lượt G5, SHA-256 của `lut.json` (L16) được ghi vào manifest lượt chạy.

## 8. File ví dụ `lut_example_week10.json`

82 dòng sinh bằng `build_example_week10.py` từ các file đã commit. File chứa SHA-256 của protocol, nên mỗi lần sửa
protocol phải sinh lại (protocol `v2`: SHA-256 bản chuẩn `7ca0c71f942fbe732eb9656cf69e8a1c3dae194edd83bf71dd68bb5c0c17dad1`):

- Chu kỳ s0, s2, s10 ở `base` (2M, 15 ms, L 0, 251 B, 0 dBm), phiên B1 + B2 tuần 10, n = 100 chu kỳ mỗi s.
- P_conn ở `base` (tuần 10) và k100 (H5); t_wait theo q và δ_w (A1 + A2).
- E_comm của s0 `raw` và s2 ở `base` (đo) và ở k100 (ước lượng, để minh họa hai loại `stat`).
- E_echo và cửa sổ D2 của ECHO-ACK ở `base`, k100 theo độ dài khung (H5).
- macro-F1 của checkpoint A trên DS1 validation (FP32), Π DS1 của s0 và S0c (attack v3 r5; n = 24 475 nhịp
  test, CI bootstrap khối 10 nhịp).

**Không dùng file này cho G5.** Lý do: firmware tuần 10 chạy head của checkpoint cũ (D1 tuần 13 thay bằng gói A);
chỉ có hai trong 14 trạng thái của H5; số ML là DS1, không phải DS2.

Chạy lại: `python -B contracts/i3_ref/build_example_week10.py` rồi `python -B contracts/i3_ref/test_i3_lut_v1.py`.

## 9. Xác nhận và phiên bản

1. Sau khi khóa protocol: SV1 dựng `lut.json` đầu tiên cho G5-early (`lut_id` `g5-early-r0`, trước 03/01); SV2, SV3 gửi
   dòng của mình (file JSON cùng dạng `rows`, kèm script và SHA). SV3 đã gửi dòng DS1 ngày 03/12; bản r1 hạn 27/12, đổi
   `action_id` `s10` thành `s10-fp32`. LUT của G5-final (`g5-final-r0`) khóa ngày 10/01/2027.
2. Mỗi người kiểm dòng của mình bằng bộ kiểm và đối chiếu nguồn, rồi thêm mục `confirmations`. Đủ ba mục thì
   `status = CONFIRMED`.
3. LUT đã `CONFIRMED` không sửa. Có số mới thì dựng `lut_id` mới, giữ bản cũ.
4. Sửa contract: tạo `v1.x`, ghi lý do ở mục 11; bộ kiểm đổi cùng commit.

## 10. Câu hỏi của draft1 (đã trả lời 03/12)

- SV2: tách `t_edge` thành giải mã và tail, giữ tổng cho mô phỏng (→ `t_decode_ms`, `t_tail_ms`). `t_rx` thay bằng
  `t_air_rt_ms` đo bằng hiệu thời lượng, không cần đồng bộ đồng hồ.
- SV3: LUT chỉ giữ giá trị quyết định (`Pi` k = 1, `Pi_k10` xấu nhất); `n` là số đơn vị lấy mẫu lại của CI.
- Cả hai: thêm `payload_B`, nguồn `per_beat`, `INT8_ref`, `t_q_ms`, `t_switch_ms`.

## 11. Lịch sử

| Bản | Ngày | Nội dung |
|---|---|---|
| v1-draft1 | 01/12/2026 | Nháp đầu: schema, từ vựng, 16 luật, bộ kiểm, file ví dụ tuần 10 |
| v1-draft2 | 03/12/2026 | Theo review SV3 (mục E) và SV2 (mục 2–4): `sources.kind`; path `INT8_ref`, `codec_ref`; stat `max`; `ci_method` `percentile_draws`; luật n = đơn vị lấy mẫu lại, trường `n_patients`, `n_beats`; chỉ số `payload_B`, `t_q_ms`, `t_decode_ms`, `t_tail_ms`, `t_air_rt_ms` (bỏ `t_rx_ms`); định nghĩa macro_F1, DS2, Pi, Pi_k10; L17; ai sinh dòng DPU; câu SHA mục 4.3; file ví dụ: ba dòng Π n = 24 475 nhịp |
| v1-draft3 | 03/12/2026 (tối) | Theo tin SV3 03/12 mục 4: path của dòng Π = tensor kẻ tấn công quan sát (file ví dụ: s0 `raw` và logits s10 đổi sang `INT8_ref`); trường `n_draws` (bắt buộc khi và chỉ khi `percentile_draws`, luật L13; Π_k10: n = 22 `block`, `n_draws` = 200); định nghĩa `payload_B` (thân + scale, chưa gồm đầu khung I1); Π DS1 được thiếu s1, s3, s6, s7 (`gaps.json`), đủ ở DS2. Test: 31 trường hợp sai bị từ chối |
| v1-draft4 | 17/12/2026 | Theo protocol G5 v2 draft5: `E_comm_uJ`, `E_echo_uJ`, `t_tx_echo_ms`, `dP_wait_mW`, `dE_sec_uJ`, `dP_sec_mW`, `dP_status_mW`; bỏ `E_tx_full*`, `E_wait_uJ*` (cộng hai lần event cuối); hành động có `head`, `frame_B`; s10 thành `s10-fp32`, `s10-int8`; path `INT8_full`; bỏ payload `p3`; L18, L19; file ví dụ thêm H5 (base, k100). Test: 46 trường hợp sai bị từ chối |
| v1-draft5 | 20/12/2026 | Theo góp ý SV3 cho draft4 (tin 18/12): s10 không có dòng Π (L11, `gaps.json`), bỏ nguồn và dòng Π logits s10 khỏi file ví dụ; câu "khung = `payload_B` + 74 với C = 1" vào L3 và mục 7. Test: 47 trường hợp sai bị từ chối |
| **v1** | 22/12/2026 | **Bản khóa.** Nội dung như draft5; file ví dụ sinh lại theo protocol G5 `v2` |
