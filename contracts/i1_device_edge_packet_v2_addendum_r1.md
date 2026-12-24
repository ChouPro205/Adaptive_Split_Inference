# I1 v2, bản bổ sung r1: payload Rice, gom nhịp, trạng thái hàng đợi

| Thuộc tính | Giá trị |
|---|---|
| Áp dụng cho | [I1 v2](i1_device_edge_packet_v2.md) (`protocol_version = 2`) và [BLE binding v1](i1_ble_binding_v1.md); hai tài liệu đó giữ nguyên |
| Trạng thái | **NHÁP 17/12/2026** (SV1). SV2 góp ý tới 24/12; khóa khi test host hai phía đạt, hạn 29/12 |
| Dùng cho | protocol G5 v2 §3.1 (`rice`, `s0c`), §3.2 (gom nhịp), §6 (q̂) |
| Mã tham chiếu | [`i1v2_r1_ref/`](i1v2_r1_ref/i1v2_r1.py): Python, C (`rice_v1.c`, `i1v2_r1.c`), vector, test |

Phía edge cần làm ba việc, theo thứ tự ưu tiên:

| # | Việc | Mục | Hạn |
|---:|---|---|---|
| 1 | Nhận s0 nén Rice | 2 | 29/12 |
| 2 | Gửi trạng thái hàng đợi: kèm kết quả, và định kỳ khi rảnh | 4, 5 | 29/12 |
| 3 | Nhận một frame chứa nhiều nhịp | 3 | 03/01, làm sau cùng; chưa kịp thì kịch bản K5 chỉ mô phỏng |

S0c (mục 2.3) chỉ nối vào khi có kết quả cổng tiện ích trên đường DPU. Bộ giải của H6 dùng lại được.

## 1. Những gì không đổi

Không thêm, bớt hay dời byte nào trong các frame I1 v2 đã có. Request s0…s9 thường (`flags = 0`, một nhịp) và response 64 B
giống hệt trước. Bản r1 chỉ cho nghĩa mới cho bốn giá trị mà I1 v2 đang từ chối:

| Vị trí trong request | I1 v2 | r1 |
|---|---|---|
| `flags`, bit `0x0004` | từ chối | `EDGE_STATE`: xin kèm trạng thái hàng đợi trong câu trả lời |
| offset 43 (`reserved_tensor`) | phải bằng 0 | `payload_encoding`: 0 = nguyên, 1 = RICE-V1 |
| `split_id = 272` | từ chối | S0c v1 |
| `dimensions[0]` | phải bằng 1 | số nhịp n trong frame, 1…16, chỉ ở s0 |

Thêm một loại message `0x04` `EDGE_STATUS` và một mã lỗi `0x0015` `INVALID_PAYLOAD_ENCODING`. Frame có bit I2 (`0x0002`) được kiểm
đúng như I1 v2, chỉ thêm quyền bật `EDGE_STATE`; không dùng Rice hay gom nhịp cùng I2.

## 2. Payload nén Rice

### 2.1 Thân RICE-V1 của một nhịp

Đầu vào là N giá trị INT8 q[0…N−1] trong [−127, 127]. Cách mã giống bước 4 của S0C-V1, chỉ khác N:

```text
byte 0      q[0], bù hai
byte 1      k, 0…7
sau đó      với i = 1…N−1: d = q[i] − q[i−1];  z = 2d nếu d ≥ 0, ngược lại z = −2d − 1
            ghi (z >> k) bit 0, một bit 1, rồi k bit thấp của z (bit cao trước)
cuối        thêm bit 0 cho đủ byte
```

Bit được xếp từ bit cao xuống bit thấp trong mỗi byte. Bên mã chọn k cho tổng số bit nhỏ nhất; bằng nhau thì lấy k nhỏ hơn.
Bên giải nhận mọi k trong 0…7.

Bên giải từ chối bằng `INVALID_PAYLOAD_ENCODING` khi: k > 7; thân bị cụt; giá trị giải ra ngoài [−127, 127]; bit đệm khác 0; hoặc
còn thừa byte.

### 2.2 s0 nén (`split_id = 256`, `payload_encoding = 1`)

- q và scale là **đúng** q và scale của s0 gửi thô (INT8 theo nhịp, scale FP16). Nén không mất dữ liệu, nên sau khi giải ra q thì
  edge chạy tiếp đúng đường của s0 thô và logits phải trùng từng bit.
- Các trường metadata giống s0 thô: `dimensions = [1, 1, 360]`, `element_count = 360`, một scale. Chỉ khác offset 43 và
  `payload_length` = độ dài thân.
- Nếu tổng độ dài thân ≥ 360·n thì thiết bị gửi thô (`payload_encoding = 0`). Cả khung dài 76 + thân với một nhịp, tối đa 436 B.
- Độ dài trên DS1 ([`rice_sizes_ds1.json`](i1v2_r1_ref/rice_sizes_ds1.json)): validation (9.523 nhịp) thân trung bình 157 B, p5–p95 142–179 B, nên
  khung trung bình 233 B thay vì 436 B; train (41.472 nhịp) thân trung bình 162 B, dài nhất 300 B. Không nhịp nào phải gửi thô.

### 2.3 S0c v1 (`split_id = 272`, `payload_encoding = 1`)

`dimensions = [1, 1, 46]`, `element_count = 46`, một scale, payload là thân Rice của 46 giá trị (8…64 B). Sau khi giải, edge làm bước
6–8 của [S0C-V1](s0c_v1_ref/s0c_v1_ref.py): nhân scale, nội suy 46 → 360, chạy `tail_s0`. Nén ở đây có mất dữ liệu. `split_id` 273 và 274
(đề xuất cho S1F ở báo cáo tuần 11) không dùng.

### 2.4 Tốc độ giải

Dùng `rice1_decode()` trong [`rice_v1.c`](i1v2_r1_ref/rice_v1.c) (C thuần, không cấp phát) qua `ctypes`, hoặc gọi từ worker native. Bản Python chỉ để đối
chiếu. t_decode được tính trong t_edge và phải ghi riêng trong log.

## 3. Nhiều nhịp trong một frame (K5)

Chỉ áp dụng cho `split_id = 256`, với n = 2…16. Một frame là một request: một `request_id`, một job ở edge, một câu trả lời.

| Trường | Giá trị khi n ≥ 2 |
|---|---|
| `quantization_axis` (offset 42) | `0` (scale theo nhịp); n = 1 vẫn là `1` |
| `element_count` | 360·n |
| `dimensions` | `[n, 1, 360]` |
| `quant_count` | n |
| scale, zero point | n scale `float32_le`, rồi n số 0 `int32_le`, theo thứ tự nhịp |
| payload thô | n × 360 B nối nhau |
| payload Rice | n thân nối nhau; không có bảng độ dài, vì bên giải biết mỗi thân kết thúc ở đâu sau 360 giá trị |

- Độ dài khung = 68 + 8n + payload. Với n = 16 gửi thô: 5.956 B, vẫn dưới trần 6.380 B.
- Edge chạy tail lần lượt cho n nhịp trong **một** lượt phục vụ, không chen job khác vào giữa.
- Response có `result_count = 5n` và 20·n byte logits, theo thứ tự nhịp. Một nhịp lỗi thì cả request nhận mã lỗi.

## 4. Khối trạng thái hàng đợi (16 B)

| Offset | Kiểu | Trường | Nghĩa |
|---:|---|---|---|
| 0 | `uint8` | `state_version` | `1` |
| 1 | `uint8` | `state_flags` | bit 0 `ACTIVE_JOB`: đang có job chạy; bit 1 `SVC_VALID`: `t_svc_us` dùng được; bit khác = 0 |
| 2 | `uint16_le` | `queue_jobs` | số job **đang chờ**, không tính job đang chạy; quá 65535 thì ghi 65535 |
| 4 | `uint32_le` | `t_svc_us` | thời gian phục vụ trung bình (µs) của 32 job nền xong gần nhất, gồm cả đổi xmodel; chưa có job nào xong thì 0 và tắt bit 1 |
| 8 | `uint32_le` | `state_seq` | tăng 1 mỗi lần chụp, không đặt lại khi mất kết nối |
| 12 | `uint32_le` | `edge_time_ms` | đồng hồ monotonic của KV260 lúc chụp, mod 2³² |

- `queue_jobs` và bit `ACTIVE_JOB` đọc trong cùng một lần khóa, giống `snapshot()` của `edge/server/week9/queue_sim.py`. Khi q = 0
  vẫn có thể còn một job đang chạy; thiết bị cần phân biệt hai trường hợp này.
- Mỗi lần chụp ghi một dòng log với đủ sáu trường, để đối chiếu với giá trị thiết bị nhận được.

**Kèm kết quả.** Request có bit `0x0004` thì câu trả lời (response hoặc lỗi) có `flags = 0x0004`, `metadata_length = 24`: 8 byte metadata cũ
rồi khối 16 byte. Response một nhịp dài 80 B, lỗi dài 60 B. Chụp **sau** khi tail xong, ngay trước khi đóng gói, nên job của chính request
này không còn được tính. Request không có bit này, hoặc bị từ chối ở bước B1–B6, thì nhận câu trả lời kiểu cũ.

Trả lại từ duplicate cache thì gửi đúng byte cũ, tức khối trạng thái cũ. Thiết bị nhận ra nhờ `state_seq`.

## 5. `EDGE_STATUS`: gửi định kỳ khi không có request

Frame 52 B: `message_type = 0x04`, `flags = 0`, `request_id = 0`, `metadata_length = 16` (khối ở mục 4), không có payload.

KV260 là central nên không gửi notify được. Frame này đi bằng **Write Without Response vào `RX`**, `stream 0x01`, như mọi frame từ edge
xuống; với header fragment là 60 B, vừa một gói.

1. Cấu hình theo lượt chạy: `edge_status_interval_ms` = 500 cho G5. Đặt 0 là tắt (dùng khi đo đối chứng), 2000 để quét.
2. Gửi frame đầu tiên ngay khi kết nối sẵn sàng (đã bật CCCD và có MTU). Nhờ vậy thiết bị vừa kết nối lại là biết q.
3. Sau đó gửi khi đã đủ 500 ms kể từ frame gần nhất edge gửi xuống, gồm cả response.
4. Không gửi khi đang có request: từ fragment đầu tiên của request tới lúc ghi xong câu trả lời. Đến hạn trong khoảng đó thì bỏ, không
   gửi bù.
5. Không xen hai transfer trên cùng một hướng.
6. Không retry. Thiết bị không trả lời.

Khi latency L > 0, controller của KV260 giữ gói tới lần thiết bị nghe kế tiếp, muộn nhất (L+1)·k (150 ms ở 15 ms, L = 9). Thiết bị lấy
thời điểm **nhận được** làm tuổi của q̂.

**Phía thiết bị.** Nhận `EDGE_STATUS` ở mọi trạng thái. Chỉ thay q̂ khi `state_seq` mới hơn (so theo số học vòng 32 bit); quên giá trị cũ khi có
kết nối mới. `SVC_VALID = 0` thì dùng t_svc trong LUT. Khối sai (version, bit lạ, hoặc `SVC_VALID` không khớp `t_svc_us`) thì bỏ cả frame và đếm.

**Năng lượng.** Nhận 60 B mỗi 500 ms có thể đáng kể ở interval 100 ms, nơi giữ kết nối chỉ tốn 0,385 mW. Lab C đo kết nối rảnh
với `edge_status_interval_ms` = 500 và 0.

## 6. Thứ tự kiểm tại edge

Giữ thứ tự [I1 v2 §7](i1_device_edge_packet_v2.md); chỉ các bước sau đổi:

| Bước | Điều kiện đạt ở r1 | Mã khi lỗi |
|---|---|---|
| B6 | `flags` chỉ gồm các bit `0x0002`, `0x0004`. Có `0x0002` thì từ đây kiểm đúng như I1 v2 | `UNSUPPORTED_FLAGS` |
| C3 | `split_id` thuộc registry, hoặc bằng 272 | `UNSUPPORTED_SPLIT` |
| C6 | `ndim = 3`; `payload_encoding` là 0 hoặc 1 ở 256, 1 ở 272, 0 ở split khác | `INVALID_TENSOR_METADATA` |
| C7 | scheme `AFFINE_PER_CHANNEL`, axis 0 hoặc 1 | `UNSUPPORTED_QUANTIZATION` |
| C9 | `dimensions = [n, C, L]`, n = 1…16 ở 256, n = 1 ở split khác; `element_count = n·C·L` | `INVALID_TENSOR_METADATA` |
| C9b | axis = 0 khi n ≥ 2, = 1 khi n = 1 | `UNSUPPORTED_QUANTIZATION` |
| C10 | thô: `payload_length = element_count`. Rice ở 256: 47·n ≤ `payload_length` < 360·n. Rice ở 272: 8…64 | `INVALID_LENGTH` |
| C11–C13 | như cũ, với số scale là n·C | như cũ |
| E0 | Giải Rice được, dùng hết đúng `payload_length` byte | `INVALID_PAYLOAD_ENCODING` (`0x0015`) |

## 7. Cấu hình cho các lượt chạy trên phần cứng của G5

| Tham số | Giá trị | Lý do |
|---|---|---|
| `RESPONSE_TIMEOUT_BASE_MS` | 4970 | cộng 30 ms cho một fragment trả lời thành 5 s, đúng hạn chờ của protocol §6 |
| `MAX_RETRIES` | 0 | quá hạn tính là lỗi; gửi lại sẽ làm sai năng lượng của nhịp |
| `max_pending_background_jobs` | 32 | mô phỏng không giới hạn hàng đợi |
| `edge_status_interval_ms` | 500 | protocol §6 |

Các số này nằm trong miền cho phép của binding §7.

## 8. Nghiệm thu

1. **Host, hai phía:** edge cho cùng kết quả với [`vectors_r1.json`](i1v2_r1_ref/vectors_r1.json) (28 thân Rice, 8 frame) và các trường hợp sai trong test. Chạy từ gốc repo:
   `python -B contracts/i1v2_r1_ref/test_i1v2_r1.py`.
2. **Rice trên kit:** 100 nhịp, mỗi nhịp gửi thô và gửi Rice; logits trùng từng bit 100/100.
3. **Trạng thái kèm kết quả:** với tải nền, `queue_jobs` và `ACTIVE_JOB` nhận được trùng log của edge ở cùng `state_seq`, 100 %.
4. **Định kỳ:** kết nối rảnh 60 s nhận 115–121 `EDGE_STATUS`; không có frame nào chen giữa request và câu trả lời.
5. **Gom nhịp:** n = 2, 8, 16, cả thô và Rice; logits trùng từng bit với gửi từng nhịp.

Bằng chứng của mục 2–5 là lượt chạy với firmware của SV1 (CH7, 03/01).

## 9. Câu hỏi cho SV2 (trả lời trước 24/12)

1. Chụp `queue_jobs` ngay trước khi đóng gói response có làm được với dispatcher hiện tại không?
2. BlueZ có giữ đúng thứ tự giữa các lần Write Without Response liên tiếp khi L = 9 không?
3. Tail có chạy được n nhịp liền nhau trong một lượt phục vụ mà không phải mở lại worker không?
