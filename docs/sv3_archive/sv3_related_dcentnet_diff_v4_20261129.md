# DCentNet: đoạn khác biệt (related work), bản 4

Ngày 29/11/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Đây là bản nháp, chờ SV1 đọc lại.

Bản này sửa [bản 3](sv3_related_dcentnet_diff_v3_20261127.md) (giữ nguyên) theo mục 5 tin 28/11 của SV1 (`ml/provenance/m1-sv1-evidence-20261128/`, SHA `1be930c1…`). Ba phần không đổi nên không chép lại:
- phần đọc toàn văn DCentNet (bản 20/11, mục 1–2);
- tóm tắt bài IEEE Sensors J 2024 (bản 3, mục 4);
- tóm tắt bài NEWCAS 2023 (bản 3, mục 5).

## 1. Những gì sửa so với bản 3

| Chỗ | Bản 3 | Bản này | Theo |
|---|---|---|---|
| Số byte S0c trong đoạn tiếng Anh | "36.4 B on average, Section III" | "36.4 B on average plus a 2 B scale (Section III)", khớp Section III (thân 36,4 B cộng 2 B scale) | Tin 28/11 mục 5(a) |
| Hành động radio BLE | Chỉ nói gián tiếp qua câu "chooses the split point and the radio state" | Thành khác biệt thứ nhất trong đoạn tiếng Anh ("five respects"). Thêm cột "BLE radio actions" vào Table I và một dòng vào bảng khác biệt | Tin 28/11 mục 5(c) |
| Câu "the controller maintains" | SV1 quyết giữ hay bỏ | Giữ trong bản tạp chí. Bản hội nghị (EMBC) bỏ câu này; cách sửa ghi ở mục 6, cuối file | Tin 28/11 mục 5(b) |
| Table I | 6 cột | Thêm ba cột theo hướng dẫn mục 5.2: hành động radio BLE, controller trên MCU, ràng buộc dữ liệu; thêm dòng "This work" | Tin 28/11 mục 5(c); hướng dẫn tuần 11–24 mục 5.2 |
| Gửi PDF Sensors J 2024 | SV1 sẽ gửi | Không cần nữa (SV1 bỏ việc gửi) | Tin 28/11 mục 5 |

SV1 đã kiểm các số về phía nhóm trong bảng khác biệt: lệch phần lõi ≤ 1,03 % ở mọi s ≥ 2 và R² 0,996 khớp báo cáo tuần 10.

## 2. Bảng khác biệt (bản sửa)

| Mặt | DCentNet | Nhóm mình |
|---|---|---|
| Trạng thái radio BLE | Đo riêng hai chế độ, kết nối và quảng bá (broadcast); không có lựa chọn PHY, interval, latency hay độ dài gói lúc chạy | Mỗi hành động chọn cả trạng thái radio: PHY 1M/2M/Coded, connection interval, peripheral latency, độ dài gói 27/251 B, tắt radio, gom nhịp. Năng lượng từng trạng thái đo trên phần cứng (lab tuần 12) |
| Đo năng lượng | Dòng trung bình theo chế độ, cho một cấu hình | Năng lượng theo từng pha (HEAD, PROT, TX, WAIT), tách bằng marker GPIO, PPK2, hai phiên xen kẽ, CI95 |
| Điểm chia đo trên phần cứng | Một mạng con đầu | Đủ 11 điểm cắt s0–s10 của cùng một mô hình |
| Phía edge | Board thứ hai chỉ để nhận | KV260 chạy tail INT8 trên DPU thật; t_edge và E_wait đo theo hàng đợi |
| Mô hình năng lượng | FLOPs làm đại diện | E_dev, E_tx(B), E_wait(t_wait), P_conn, kiểm bằng số đo: E_tx tuyến tính theo byte (R² 0,996); E_dev,on ≈ E_dev,off + 0,7 mW × t_dev khớp phần lõi trong 1,03 % ở mọi s ≥ 2. Số thô lệch giữa các ngày tới khoảng 15 % do REG0 (tuần 10, trên main) |
| Chia dữ liệu | 70/15/15, nhiều khả năng trong bệnh nhân | DS1/DS2 giữa các bệnh nhân (de Chazal) |
| Riêng tư | Lập luận định tính | Tấn công tái tạo và tái định danh có cận trên (tấn công ghép, gộp k nhịp); kết quả âm có kiểm chứng, kể cả bảo vệ bằng nhiễu (nhánh R, chỉ trên DS1) |
| Thích nghi | Chọn EEP offline bằng GA, ngưỡng tự tin cố định | Controller chọn điểm cắt và trạng thái radio lúc chạy (đang phát triển, G5; chỉ có trong bản tạp chí) |
| Nén | Encoder–decoder học được ở EEP | Nén cố định ở đầu vào: S0c là S0 chuẩn (46 giá trị, Rice; thân trung bình 36,4 B trên DS1 validation, cộng 2 B scale). Bộ nén cố định ở S1 (S1F v1, `contracts/s1f_v1_ref` trên main): khảo sát 20/11 trên DS1 validation cho 46 B với macro-F1 0,5619 và 20 B với 0,3517 (mốc 0,5398); chưa khóa, không trích làm kết quả. Không có encoder học được ở điểm cắt; P3 chờ cổng K |
| Early exit | Có | Không (ASI bản 2 và 3: không làm) |

**Điểm phải thừa nhận thẳng trong bài** (giữ từ bản 2):
- DCentNet có encoder học được ở điểm chia và có early exit. Mô hình của nhóm chỉ có nén cố định (S0c ở đầu vào; S1 cố định tùy quyết định K), không có encoder học được, không có early exit.
- Kết luận về điểm cắt giữa của nhóm chỉ đúng cho điểm cắt không có encoder học được. Không được viết như thể nó bác bỏ DCentNet.
- Phần lớn mức giảm dữ liệu gửi của DCentNet đến từ việc dừng sớm, không phải từ việc chia mô hình. Bài NEWCAS 2023 xác nhận điều này: "giảm 60 % dữ liệu gửi" là tỉ lệ nhịp dừng ở exit.

## 3. Đoạn khác biệt (tiếng Anh, cho Section II, bản tạp chí)

> The closest prior work in hardware and data is DCentNet [Li et al., BSPC 2025], which also runs the first part of an ECG CNN on an nRF52840-based board (Arduino Nano 33 BLE Sense), sends features over BLE, measures current with a PPK2 and evaluates on MIT-BIH. DCentNet partitions the network at early-exit points with a learned encoder that compresses the feature map, chooses the exit positions offline with a genetic algorithm over accuracy, sensitivity and FLOPs, and reports average current per operating mode for one deployed sub-network, with a second board acting only as a receiver. It builds on two earlier studies of the same group: a 1D-CNN with one early exit and an encoder–decoder at the exit, evaluated by FLOPs only [NEWCAS 2023], and a two-stage cascade in which a feature-based classifier on the device forwards the beats it flags as abnormal to a CNN in the cloud [IEEE Sensors J. 2024]. In both, the share of beats sent is set by a confidence or decision threshold swept offline, and energy is estimated from per-operation and per-bit constants rather than measured. Our work differs in five respects. First, the BLE link is part of every decision: besides the split point, each action selects a radio state (PHY, connection interval, peripheral latency, packet length, radio off, batching of beats), and the energy of each state is measured on the device. In the three works above the link is not a decision: DCentNet measures a connected and a broadcast mode, the cascade uses a constant energy per transmitted bit, and the early-exit study does not model the link. Second, we measure energy per phase (head, protection, transmission, waiting) with GPIO markers, in two interleaved sessions with confidence intervals, rather than mode-averaged current. Third, we measure all 11 split points of the same model on the device instead of a single deployed configuration. Fourth, the remaining layers run on a real edge accelerator (an INT8 DPU on a KV260), so the waiting time and its energy on the device are measured, including their dependence on the edge queue. Fifth, the per-phase energy model, with transmission energy linear in payload bytes, waiting energy linear in waiting time and connection power, and device energy predicted from the radio-off measurement plus a constant radio power, is checked against these measurements rather than approximated by FLOPs. We also split MIT-BIH between patients and evaluate privacy against reconstruction and re-identification attacks, which these works discuss only qualitatively or not at all. The fraction of beats kept on the device is, in our system, a long-term constraint ($\ge p$) that the controller maintains while it chooses the split point and the radio state at run time, not a by-product of a classification threshold. Compression in our system is fixed rather than learned: the standard full-offload action sends a reduced, Rice-coded beat (36.4 B on average plus a 2 B scale, Section III) `[K]`, but no split point has a learned encoder and there is no early exit. Our conclusions about intermediate splits therefore concern partitions without a learned encoder; a learned encoder at the split, as in DCentNet, is a different design point that our results do not rule out.

Ghi chú:
- `[K]` giữ như bản 3: sau 13/12 điền kết quả cổng K (S1 cố định) hoặc P3; nếu K đóng thì bỏ chỗ trống, câu vẫn đúng ngữ pháp.
- Câu "the energy of each state is measured on the device" dựa vào lab BLE tuần 12 (H5: E_tx theo độ dài gói, P_conn theo interval, latency và PHY, Coded, kết nối lại). Hiện mới đo 2M, interval 15 ms, latency 0 (tuần 10). Danh sách trạng thái cuối theo protocol G5 v2 (khóa 13/12); nếu adapter KV260 không có Coded thì bỏ Coded khỏi danh sách.
- Câu "DCentNet measures a connected and a broadcast mode" dựa trên số đo trong bài (BLE connected 3,66 mA, broadcast 3,20 mA; bản 20/11, mục 2). Cần đọc lại toàn văn để chắc bài không nêu tham số PHY hay interval trước khi chốt câu (mục 5).
- Các ghi chú còn lại của bản 3 (câu "rather than measured", "two interleaved sessions", số 1,03 % và R² 0,996) vẫn đúng.

## 4. Table I (nháp, ba bài của nhóm Li và bài của nhóm)

| Work | Platform / link | Data | Split / adaptation | BLE radio actions | Energy evaluation | Controller on MCU | Data constraint | Privacy |
|---|---|---|---|---|---|---|---|---|
| Li et al., NEWCAS 2023 | None (simulation) | MIT-BIH, 5 AAMI classes, 70/15/15 split (not stated as inter-patient) | One early exit (two candidate positions) with encoder–decoder; max-probability threshold swept offline | None (no link modeled) | FLOPs only | No | None; share of beats sent follows from the exit threshold | Not evaluated |
| Li et al., IEEE Sensors J. 2024 | nRF5340 assumed (cycle count); BLE energy from literature; cloud CNN | MIT-BIH, 5 AAMI classes; beat-level 70/30 and 70/15/15 split | Two-stage cascade of different models (EBM on device, CNN in cloud); flagged beats sent raw; threshold swept offline | None (constant 143 nJ/bit) | Estimated: 28 nm ASIC MAC energy, 143 nJ/bit BLE; latency model | No | None; share sent (DtC) follows from the EBM threshold | Motivation only |
| Li et al., DCentNet (BSPC 2025) | Arduino Nano 33 BLE Sense (nRF52840), BLE; second board as receiver | MIT-BIH MLII, 5 AAMI classes, 70/15/15 split | 1–2 early-exit points with learned feature encoder; exit positions by GA offline; fixed confidence threshold | None; connected and broadcast modes measured separately | PPK2, average current per mode; FLOPs as complexity | No | None; share sent follows from the exit threshold | Qualitative only |
| This work | nRF52840 dongle, BLE to KV260 (INT8 DPU, BlueZ central) | MIT-BIH, inter-patient DS1/DS2 (de Chazal) | 11 split points s0–s10 of one model; split point and radio state chosen per beat at run time | PHY 1M/2M/Coded, connection interval, peripheral latency, packet length 27/251 B, radio off, batching of beats `[G5 v2]` | Measured per phase with GPIO markers and PPK2; per-phase model checked against measurements | Yes (Lyapunov, drift-plus-penalty) | Long-term fraction of beats processed on the device $\ge p$ | Reconstruction and re-identification attacks with upper bounds; noise defense evaluated, negative |

- Dòng "This work" là bản tạp chí. Ô `[G5 v2]` điền danh sách trạng thái radio cuối sau khi protocol G5 v2 khóa (13/12).
- Các dòng còn lại của Table I (OPEN, ISCC, ENACHI và các bài khác) ở bản nháp `local_only/`. Khi gộp sẽ điền cùng ba cột mới.

## 5. Chưa làm

- Đọc lại toàn văn DCentNet về tham số BLE (PHY, interval, độ dài gói) để chốt ô "BLE radio actions" và câu so sánh.
- Chưa đối chiếu bản BSPC đã đăng với arXiv v1.
- Chưa xem repo GitHub của DCentNet (`microa/DCentNet`) để biết số byte gửi ở EEP.
- Số byte của encoder trong bài NEWCAS chỉ đọc được từ kích thước trong hình 1; chưa trích, vì phần chữ không nêu.

## 6. Ghi chú khi tách bài hội nghị (EMBC) và bản tạp chí

Theo tin 28/11 mục 5(b): bài EMBC chỉ có đo đạc và luật hòa vốn, không có controller. Khi tách bài, sửa như sau để không sót.

**Đoạn tiếng Anh, bản EMBC:**
- Bỏ câu "The fraction of beats kept on the device is, in our system, a long-term constraint ($\ge p$) that the controller maintains while it chooses the split point and the radio state at run time, not a by-product of a classification threshold."
- Khác biệt thứ nhất viết theo đo đạc, không theo quyết định lúc chạy. Đề xuất: "First, we treat the BLE link as a design variable: we measure the energy of each radio state (PHY, connection interval, peripheral latency, packet length, radio off, batching of beats) and include it in the break-even rule. In the three works above the link is not a design variable: …" (phần sau giữ như bản tạp chí).
- Các câu khác không nhắc controller nên giữ được. Nếu bài EMBC không có phần riêng tư thì bỏ luôn câu "We also split MIT-BIH between patients and evaluate privacy…" hoặc chỉ giữ ý chia giữa bệnh nhân.

**Table I, bản EMBC:**
- Bỏ cột "Controller on MCU" và cột "Data constraint".
- Ô "Split / adaptation" của dòng "This work" bỏ ý "chosen per beat at run time", chỉ giữ "11 split points s0–s10 of one model, measured; break-even rule".

**Bảng khác biệt (nội bộ):** dòng "Thích nghi" chỉ áp dụng cho bản tạp chí.

**Bản tạp chí:** giữ nguyên mục 3 và mục 4 của file này.
