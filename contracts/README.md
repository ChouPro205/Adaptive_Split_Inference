# Contracts

Nơi quản lý hợp đồng giao diện I1-I4, packet format, schema, versioning và test vector dùng chung giữa device, edge và ML.

## Đặc tả hiện hành cho triển khai mới (tuần 6)

| Tài liệu | Trạng thái / phạm vi |
|---|---|
| [I1 v2](i1_device_edge_packet_v2.md) | **Nguồn hiện hành của I1.** `protocol_version=2`: `model_profile_id` trên wire, request thường hoặc I2/1, thứ tự xử lý lỗi, response `SCORE_VECTOR`. Thiết kế Châu duyệt 15/10/2026; chưa triển khai, chưa `FROZEN`. |
| [I1 v2 bổ sung r1](i1_device_edge_packet_v2_addendum_r1.md) | **NHÁP 17/12/2026**, khóa 29/12. s0 nén Rice, nhiều nhịp trong một frame, trạng thái hàng đợi kèm kết quả và gửi mỗi 500 ms. Không đổi frame I1 v2 đã có. Mã Python, C và vector: [`i1v2_r1_ref/`](i1v2_r1_ref/i1v2_r1.py); test `python -B contracts/i1v2_r1_ref/test_i1v2_r1.py`. |
| [I1 BLE binding v1](i1_ble_binding_v1.md) | Transport BLE dùng chung laptop/KV260: GATT, fragment, reassembly, timeout/retry, duplicate cache, chế độ echo. Thiết kế duyệt; chưa triển khai. |
| [I2/1 nonce và provisioning v1](i2_nonce_provisioning_v1.md) | Dải sequence lưu NVS trên `storage_partition`, provisioning key qua USB CDC. Thiết kế duyệt; persistence `ACCEPTED` từ revision r2 (27/10/2026), provisioning vẫn `NOT_ACCEPTED`. |
| [I2/1](i2_protection_v1.md) | Biến đổi đảo ngược activation INT8 (không phải mã hóa); không đổi. |
| [Approved registry](sv3_week5_approved_registry_v2.json) và [allocation](sv3_week5_allocation_v2.md) | Model profile, split ID 256..266, key/sender, trần buffer. |
| [Revision registry r2 (tuần 8)](sv1_sv2_week8_registry_revision_r2.json) | Delta trên registry v2 (không sửa file gốc): `runtime.nonce_persistence_reboot = ACCEPTED` cho bộ đếm nonce dongle; SV1 và SV2 cùng xác nhận mã `mitdb-week5-i2-registry-v1-r2`, có hiệu lực từ 27/10/2026. |
| [Revision registry r3 (tuần 13)](sv1_sv2_sv3_week13_registry_revision_r3.json) | **`CONFIRMED` 24/12/2026.** Delta trên r2 cho checkpoint A: gói A, header head, 10 xmodel trong [file khóa H7](xmodel_lock_package_a_h7.json) (đã xác nhận 10/12/2026). G2 r3 đạt 22/12/2026; ba thành viên xác nhận 24/12/2026. Giữ `model_profile_id` 1296651265. |
| [S0c v1](s0c_v1_ref/s0c_v1_ref.py) | S0 nén chuẩn (gom 360 → 46 + INT8 + Rice), SV1 lập 25/11/2026. Mã numpy là chuẩn (SHA `323ffaba…`), 20 nhịp golden của gói A. Bộ mã C trên dongle (`device/week11/s0c.c`) khớp từng byte (`device/scripts/test_week11_s0c_host.py`). Kiểu payload trong I1: split_id 272, [I1 v2 bổ sung r1](i1_device_edge_packet_v2_addendum_r1.md) §2.3. |
| [I3 v1](i3_lut_v1.md) | **ĐÃ KHÓA `v1`, 22/12/2026** (cùng [protocol G5 v2](../experiments/g5_sim/protocol_v2.md); bản sửa đổi [v2.1](../experiments/g5_sim/protocol_v2_1.md), [v2.2](../experiments/g5_sim/protocol_v2_2.md), [v2.3](../experiments/g5_sim/protocol_v2_3.md), [v2.4](../experiments/g5_sim/protocol_v2_4.md) và [v2.5](../experiments/g5_sim/protocol_v2_5.md) không đổi I3): schema `lut.json` dùng chung (số đo dạng dài, từ vựng chỉ số có đơn vị, 19 luật), [bộ kiểm](i3_ref/i3_lut_v1.py), [file ví dụ tuần 10](i3_ref/lut_example_week10.json) (không dùng cho G5). Test: `python -B contracts/i3_ref/test_i3_lut_v1.py`. |
| [S1F v1](s1f_v1_ref/s1f_v1_ref.py) | Bộ nén S1 cố định 46 B (gom 23 bin + chiếu 16 → 2 kênh bằng hằng số từ conv1 của checkpoint A + INT8), SV1 lập 27/11/2026, cho cổng K (H6). Mã numpy (SHA `292d0914…`) và [hằng số](s1f_v1_ref/s1f_v1_constants.json) (SHA `36b2a6da…`) là chuẩn; 20 nhịp golden trùng S0c v1. Device phải trùng từng byte; edge: đầu vào tail lệch ≤ 1e-6 và trùng nhãn. Đề xuất split_id 273 (46 B) / 274 (20 B, chẩn đoán). Không thuộc tập hành động trừ khi cổng K đạt. |

Reference/test host của I1 v2, BLE binding và mô hình nonce:
[`i1v2_ref/`](i1v2_ref/test_i1v2.py) (`python -B contracts/i1v2_ref/test_i1v2.py`).
Kế hoạch và tiêu chí nghiệm thu: [tuần 6](../docs/week6_device_edge_plan.md).

## Tài liệu lịch sử (giữ nguyên byte, không dùng cho triển khai mới)

| Tài liệu | Trạng thái / phạm vi |
|---|---|
| [I1 v1](i1_device_edge_packet_v1.md) | `REVIEW_CANDIDATE`, `protocol_version=1`; thay bằng I1 v2 cho triển khai mới. Giữ nguyên vì nằm trong receipt lịch sử. |
| [I1 v1 addendum r1](i1_device_edge_packet_v1_addendum_r1.md) | Deployment profile cho v1; các mục OPEN đã đóng trong I1 v2 §13. |
| [I1 v2 proposal](i1_device_edge_packet_v2_proposal.md) | Đề xuất ban đầu; được thay bằng [I1 v2](i1_device_edge_packet_v2.md). |
| [I3 input](I3_SV3_input.md) | SV3 góp ý LUT tuần 2; phần mở được thay bằng [I3 v1](i3_lut_v1.md). |
| [Bàn giao SV3 → SV1 Tuần 3](sv3_sv1_week3_model_handoff.md) | Gói FP32 `mitdb-week3-fp32-20260925-v2` verify PASS, boundary P2 đã được SV3/SV1 xác nhận; SV1 package review PASS, P2 trên MCU 20/20 PASS (28/09/2026), bảng 20 × 5 hoàn tất (30/09/2026). |

Mã tham chiếu Python/C và vector I2 nằm trong [`i2_ref/`](i2_ref/test_i2.py).

[SV3 to SV2 Week 3 FP32](sv3_sv2_week3_fp32.md): confirmed s=0..10 mapping and opset 13; ten FP32 ONNX tails, SV2 hardware validation pending.

## Quyết định SV3 tuần 5 hiện hành

[Allocation v2](sv3_week5_allocation_v2.md): Châu đã duyệt testbed ASI/MIT-BIH,
revision `mitdb-week5-i2-registry-v1-r1`; final verifier v3 kết hợp science,
approved registry và offline SV1 compatibility. Registry baseline và decision
notes v1/v2 là hồ sơ lịch sử. Runtime provisioning/nonce persistence/transport
chưa nghiệm thu; I1 tiếp tục REVIEW_CANDIDATE.
