# Protocol mô phỏng G5 — v2 (NHÁP, chưa khóa)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2-draft4`. Người lập: SV1 (Lê Hải Châu); nháp 1–2 ngày 01/12/2026, nháp 3 ngày
03/12/2026 (sửa theo review của SV3 và review bước đầu của SV2, §20), nháp 4 tối 03/12/2026 (sau khi có số H5; R18 và
ba điểm soát của SV3, §21).
Thẩm quyền: SV1 quyết theo ủy quyền của GVHD (05/11 và 25/11/2026).
Trạng thái: **NHÁP**. SV2, SV3 góp ý bằng văn bản trước 11/12/2026. Khóa ngày 13/12/2026 (tạo bản
`v2`, ghi SHA-256 vào báo cáo tuần 13), trước khi có LUT (I3 v1) và trước mọi lượt mô phỏng G5.

Bản này **thay** protocol v1.1 (`protocol_v1.md`, giữ nguyên làm lịch sử). Lý do: hướng xử lý chốt ngày
19–20/11 và biên bản TC3 ngày 27/11 đổi tập hành động, ràng buộc riêng tư, chỉ số và tiêu chí. Mục nào
của v1.1 còn dùng thì được chép lại ở đây; v2 không dẫn chiếu ngược sang v1.1 để định nghĩa.
Các mục mở của bản nháp 1 đã được SV1 chốt ngày 01/12 (§19); các sửa theo review ngày 03/12 ở §20. Review của
SV2, SV3 vẫn có thể đổi trước khi khóa.

**Pin và thu năng lượng chỉ là mô phỏng.** Nhóm không dùng pin hay pin mặt trời thật. Dongle luôn được cấp 5 V
qua VBUS (W9-D9). Pin là bộ đếm năng lượng ảo, trừ theo năng lượng gross 5 V đo bằng PPK2; thu năng lượng là trace
irradiance công khai nhân với diện tích và hiệu suất giả định. Bài phải ghi rõ điều này.

## 0. Trạng thái dữ liệu lúc viết

Đã thấy khi viết bản này:

| Dữ liệu | Nguồn | Ghi chú |
|---|---|---|
| E_dev, t_dev radio tắt s0–s10 (Bảng III) | `results/week9/device` | tuần 9 |
| Chu kỳ s0–s10 radio bật, 2M / 15 ms / L 0, hàng đợi trống (B1/B2); khối tải A1/A2 | `results/week10/device` | tuần 10 |
| Mô hình E_tx,full theo connection event (TC5), định nghĩa S0c v1, S1F v1 | `results/week11/device`, `contracts/s0c_v1_ref` | tuần 11 |
| Π thử DS1 (lượt 13/11), DS1 phần a–d của SV3, bảng H9; nhánh R đóng 28/11 | `docs/sv3_ml_week11_report.md`, `main` `de6c382` | không có cấu hình gửi dữ liệu nào đạt Π ≥ 0,5 |
| Pilot DPP 19/11 (khám phá, giả định chưa đo) | ngoài repo | N_ok của DPP ≈ Oracle; hơn heuristic rõ nhất khi tải lệch |
| Lab H4 30/11: tham số central cấp cho 14 trạng thái W11-D3, RECONNECT 5,9–6,2 s | ngoài repo (log H4) | **không có số năng lượng** (dongle cắm USB laptop) |
| Thống kê thô trace EnHANTs (§7.3): irradiance trung bình theo setup | tính ngày 01/12 | chỉ thống kê mô tả, chưa chạy mô phỏng |
| H6 của SV2 (tin 03/12): giải mã / tail / tổng ở q = 0, 200 lượt: S0c 32,75 / 49,85 / 82,74 ms; S1F 160,80 / 55,60 / 216,54 ms | tin SV2, chưa commit | chỉ đọc khi viết §5.1; chưa vào LUT |
| Bảng chi phí từng lớp bản 2 của SV3 (6 mô hình, phép chiếu có dải) | `dev/ml-sv3` `747bae8` | không đổi định nghĩa nào trong protocol |
| **Draft4:** H5 03/12 (PPK2, 14 trạng thái W11-D3 × 2 phiên, ECHO, S0C, RECONNECT; log KV260 của SV2) | `results/week12/device` | P_conn, E_tx,full, t_air,rt theo trạng thái; 2/11 lần đổi 1M → 2M không được cấp (R18, §3.2); chỉ dùng để sửa §3.2, §5.2 |
| **Draft4:** báo cáo SV2 tuần 12 (H6, H7) | `dev/edge-sv2` `99f9f05` | như dòng H6 ở trên, đã commit |

**Chưa thấy:** (draft1–3) P_conn(k, L, PHY), E_tx,full theo trạng thái, chi phí RECONNECT và chi phí đổi tham số
(H5, có từ draft4); mọi số trên DS2; trace tải và trace kênh của SV2
(tuần 14–15); chi phí mã hóa lớp liên kết (tuần 14–15); chi phí controller trên dongle; mọi kết quả mô phỏng
theo protocol này.

## 1. Thay đổi so với v1.1

| Mục | v1.1 | v2 | Căn cứ |
|---|---|---|---|
| Hành động | (s, ρ), s ∈ {0, 2, s_m, 10}, ρ ∈ {ρ0, ρ1, ρ2} | (s, payload, trạng thái radio), s ∈ {s0…s10}; không có ρ | hướng 19/11; R đóng 28/11 |
| Riêng tư | lọc Π(s, ρ) ≥ Π_min | ràng buộc trung bình Y dạng đếm: tỉ lệ nhịp xử lý hoàn toàn tại chỗ ≥ p | TC3 §2; threat model SV3 bản 5 |
| Pin | chỉ xả, b(0) theo κ | chỉ xả (K1–K3, K5) và thu năng lượng (K4) | TC3 §3 |
| Hàng đợi edge | tối đa 8 job nền | không giới hạn; t_wait theo mô hình đo | R14 |
| Kịch bản chính | E7, P\* | K1 tải bùng; K4 thu năng lượng là kịch bản phụ (chốt 01/12, §19) | TC3 §3; §7.3 |
| Hàm mục tiêu DPP | Z (µJ) nhân Ê (µJ) | Z̃ và Ê chuẩn hóa theo ngân sách E_b, V không thứ nguyên (§8) | review SV3 A2 |
| Tiêu chí | N1 (fixed budget ≥ 10 %), N2 (depth-only ≥ 5 %) | N1 v2: ≥ 10 % so với static-best ở K1, CI95 và Wilcoxon–Holm; fixed budget chỉ báo; R1: "không hành động radio" kém ≥ 5 % ở K1 hoặc K5 (chốt 01/12, §19) | TC3 §3; hướng bản 3 §3; §20 |
| Baseline | Neurosurgeon, energy-greedy, battery-weighted… | static-best vét cạn (mọi điểm cắt, tỉ lệ tại chỗ, gom nhịp), Neurosurgeon-E, heuristic chỉnh cùng trace dev, 2 điểm cắt; bỏ battery-weighted | TC3 §2; hướng bản 3 §3; §20 |

## 2. Ký hiệu và đơn vị

| Ký hiệu | Nghĩa | Đơn vị |
|---|---|---|
| n | chỉ số nhịp (một lần suy luận) | — |
| τ_n, Δ_n | thời điểm nhịp n đến, Δ_n = τ_{n+1} − τ_n | s |
| s ∈ {0, …, 10} | điểm cắt; s10 = chạy hết tại chỗ, không gửi dữ liệu nhịp | — |
| m | payload của nhịp gửi ở s0: `raw` (362 B), `rice` (S0 Rice không mất), `s0c` (S0c v1) | — |
| c ∈ C | trạng thái radio: (PHY, k, L, độ dài gói) hoặc `off` | — |
| a = (s, m, c) | hành động | — |
| B(a) | số byte cả khung I1 v2 của nhịp | B |
| q(t), q̂ | số job **đang chờ** ở edge (không gồm job đang chạy) / giá trị thiết bị nhận gần nhất | job |
| b(t), b_max | năng lượng pin còn lại, dung lượng | µJ |
| h(t) | công suất thu năng lượng (K4) | µW |
| p | tỉ lệ nhịp xử lý tại chỗ tối thiểu | — |
| r | tỉ lệ tại chỗ của bộ sinh tất định G(r) (§10.1) | — |
| D, D_r | hạn mỗi nhịp; hạn nới của Holter | ms, s |
| E_b | ngân sách năng lượng mỗi nhịp (§8.1) | µJ |
| Z̃, Q_Y | hàng đợi ảo năng lượng (chuẩn hóa theo E_b); hàng đợi ảo của ràng buộc Y | —; nhịp |
| V | trọng số độ trễ | — |

Năng lượng luôn là **gross tại 5 V** (đường VBUS → REG0, W9-D9). Số chính của LUT là thô gộp các phiên,
kèm cột lõi và khoảng giữa phiên (R4, chốt 19/11).

## 3. Tập hành động

### 3.1 Điểm cắt và payload

- s0 với m ∈ M = {`raw`, `rice`, `s0c`}. `rice` chỉ vào M nếu bộ mã có trên dongle và đo được trước hết
  tuần 15; `rice` không mất nên macro-F1 và Π của nó lấy đúng dòng của `raw`. `s0c` chỉ vào M nếu qua cổng
  tiện ích ở dưới.
- **s0 `raw` luôn có trong tập hành động** (là hành động gửi đầu vào chung của mọi phương pháp). Nếu nó trượt cổng
  tiện ích thì vẫn giữ, báo, đánh dấu mọi kết quả và ghi ở Limitations; không đổi tập hành động.
- s1…s9 gửi tensor INT8 theo I1 v2 (payload nguyên, không nén).
- (s1, `p3`) chỉ có khi cổng K mở và P3 đạt (quyết ngày 13/12):
  - G5-early: dùng cổng DS1 validation như mọi hành động khác.
  - G5-final: chỉ khi macro-F1 DS2 của p3 được đo trong **lượt DS2 riêng tư tuần 14** theo một phụ lục khai và khóa
    trước khi mở DS2, và Π của p3 nằm trong phụ lục r5 cũng khóa trước khi mở DS2. Không mở DS2 lần thứ ba.
  - Cổng K không mở thì p3 không vào đâu.
- s10 không gửi gì. Nhãn dùng tại chỗ.

**Lọc tiện ích**, trước mọi lượt chạy. Ngưỡng F1_min = 19/20 × macro-F1(A, FP32) trên cùng tập, tính bằng
`Fraction` (không dùng số đã làm tròn 0,5398). Mỗi hành động được chấm trên **đường dự đoán của chính nó** (§14.1).

- G5-early: tập DS1 validation. Thiếu đường DPU thì s1–s9 dùng `INT8_ref` (head FP32, biên INT8 + scale FP16,
  tail FP32 trên CPU), s0 `raw` dùng FP32; ghi rõ đường đã dùng.
- G5-final: tập DS2 (21 bản ghi, bỏ 202), đường DPU từ lượt DS2 chất lượng ngày 10/12 (TC3, chốt 26/11).

Hành động trượt thì loại và ghi lý do (trừ s0 `raw`, xem trên). macro-F1 là macro-F1 bốn lớp N, S, V, F
(số chính của M1 v4).

### 3.2 Trạng thái radio

C = các trạng thái W11-D3 mà central cấp được và được đo hợp lệ ở H5 (luật W11-D8), trừ `tx-8` (công suất
phát −8 dBm chỉ báo, không vào tập hành động). Khối nào central từ chối hoặc phiên không hợp lệ thì loại,
không sửa plan. Thêm:

- `off`: ngắt kết nối, radio tắt; quay lại bất kỳ trạng thái kết nối nào phải trả chi phí RECONNECT đo ở H5
  (t_link, E_link). Ở `off` chỉ chọn được s10. H4 cho t_link ≈ 6 s > D, nên ngoài K5 thì `off` chỉ có ích khi
  có một chuỗi dài nhịp tại chỗ liên tiếp.
- **Gom nhịp** (chỉ K5): đệm n nhịp rồi gửi một lượt ở s0 với payload m; n do controller chọn sao cho mọi nhịp
  trong lượt xong trước hạn D_r của chính nó.

Đổi trạng thái radio chỉ được làm ở **biên epoch radio** (§8.3), chi phí đổi (connection parameter update,
PHY update) lấy số đo H5. Thiếu số đo thì dùng giá trị tạm khai ở §5 và có quét.

**Đổi PHY có thể thất bại (R18, draft4).** Ở H5, thiết bị xin đổi PHY (`bt_conn_le_phy_update` trả 0) nhưng trong
8 s không có LE PHY Update Complete ở 2/11 lần xin 1M → 2M trên 4 phiên PPK2 (0/24 lần đổi PHY khác: 2M → Coded,
Coded → 2M, 2M → 1M, 1M → Coded); central không gửi lệnh PHY nào (btsnoop KV260), nguyên nhân gốc chưa rõ. Mô phỏng:
- Mỗi lần đổi ở biên epoch có đổi PHY 1M → 2M thất bại với xác suất p_fail = 2/11 (Wilson CI95 0,05–0,48), rút từ
  luồng ngẫu nhiên riêng của seed; các kiểu đổi PHY khác p_fail = 0. Quét p_fail ∈ {0; 2/11; 0,5}.
- Thất bại: tham số kết nối mới vẫn được cấp, PHY giữ như cũ suốt epoch; thiết bị trả năng lượng và thời gian của
  cửa sổ chờ 8 s (P_conn của trạng thái mới × 8 s, khối STATE bị từ chối ở H5) và thử lại ở biên epoch kế tiếp.
- Controller không biết trước lần nào thất bại; Oracle biết (cùng luồng ngẫu nhiên). Báo số lần đổi PHY và số lần
  thất bại của mỗi phương pháp.

## 4. Ràng buộc riêng tư Y

Y giới hạn nội dung lâm sàng rời thiết bị (tối thiểu hóa dữ liệu y tế):

**Y: (1/N_srv)·Σ_n 1[a_n gửi dữ liệu nhịp] ≤ 1 − p**, tương đương tỉ lệ nhịp xử lý hoàn toàn tại chỗ ≥ p,

với N_srv là số nhịp đã được xử lý (tại chỗ hoặc gửi) trong lượt chạy. Ở mọi điểm cắt, một nhịp gửi đi lộ toàn bộ
nội dung lâm sàng của nó cho edge (edge chạy phần còn lại và ra chẩn đoán), nên mỗi nhịp gửi có trọng số 1, kể cả
khi có nén. Π (tái định danh) **không** dùng làm trọng số; Π của từng hành động được báo riêng (threat model của
SV3, Section VI của bài). Dạng ngân sách có trọng số theo Π ở ngoài phạm vi v2 (chế độ che danh tính của TC3 đã
bỏ khi nhánh R đóng 28/11).

- Danh tính nằm ngoài ràng buộc: Y không che danh tính (R13) và không che kênh thời gian (§18); bài nêu rõ.
- p chính 0,25; quét {0; 0,1; 0,25; 0,5; 0,75}. p = 0 chỉ báo.
- Mọi phương pháp phải thỏa Y ở cuối lượt. Phương pháp có tỉ lệ thực < p − 0,005 được đánh dấu "không đạt
  ràng buộc": vẫn báo số, nhưng không dùng làm mốc so cho tiêu chí N1 và R1 (§14).
- Ở K5, đơn vị đếm vẫn là nhịp.

## 5. Mô hình độ trễ và năng lượng

### 5.1 Độ trễ

Với a gửi dữ liệu ở trạng thái kết nối c:

T_n(a) = t_wait,dev,n + t_ctrl + t_dev(s) + t_enc(m) + t_tx(B(a), c) + t_q,n + t_switch,n + t_edge(s, m) + t_air,rt(c)

Các đoạn không chồng nhau. Mốc phía edge đo trên đồng hồ KV260; t_air,rt ghép hai đồng hồ bằng hiệu thời lượng,
không cần đồng bộ đồng hồ.

- t_wait,dev,n: thời gian nhịp chờ trên thiết bị khi suy luận trước chưa xong (thiết bị xử lý một nhịp một lúc,
  FIFO). Độ trễ luôn tính từ τ_n.
- t_dev(s): head đo lúc radio bật (W10-D4). t_enc(m): thời gian mã S0c/Rice (H5, op S0C).
- t_tx(B, c): cửa sổ marker D2, từ lúc bắt đầu gửi tới khi gói cuối vào bộ đệm của controller; theo mô hình
  connection event (TC5), số event n_ev(B, c) và k, hệ số theo trạng thái c từ H5. Kênh xấu (K2) nhân thời gian
  truyền theo trace goodput.
- t_q,n: từ lúc KV260 nhận đủ request (t_req_done) tới lúc job bắt đầu được phục vụ. Do mô phỏng sự kiện tính, hàng
  FIFO **không giới hạn** (R14). Kiểm mô hình bằng hồi quy tuần 10: t_wait = 103 + 51,7·q ms (q tuần 10 =
  `queue_length_jobs` − 1 của `queue_sim`; trước khi khóa SV2 xác nhận số này có gồm job đang chạy không, khác định
  nghĩa ở §2 thì SV1 fit lại từ dữ liệu tuần 10, không đo lại).
- t_switch,n: từ lúc bắt đầu phục vụ tới khi xmodel sẵn sàng, chỉ khi xmodel khác của job trước trên DPU; không đổi
  thì bằng 0 (SV2).
- t_edge(s, m) = t_decode(m) + t_tail(s) (+ khoảng hở nhỏ, ghi trong I3): từ khi xmodel sẵn sàng tới khi có kết
  quả (t_result). Số đo của SV2 (H6, log KV260), đúng bản triển khai lúc đo.
- t_air,rt(c) = t_D3 − (t_result − t_req_done)_KV260, ghép theo `request_id`; t_D3 là cửa sổ marker D3 trên dongle
  (từ cuối D2 tới khi parse xong phản hồi). Gồm đuôi uplink (event dữ liệu cuối, ≤ k), xử lý stack, đóng gói kết
  quả và chờ downlink (phụ thuộc k và L). Đo ở H5 bằng ECHO ack ở từng trạng thái c (gói phản hồi nhỏ, một event,
  như gói kết quả). Kiểm giả định một lần: chu kỳ suy luận thật ở `base` (tuần 10, B1/B2 + H6) so với ECHO ack ở
  `base`; lệch > max(1 ms; 5 %) thì đo thêm đường kết quả thật ở một mức L > 0 trong tuần 14–15. Tách uplink và
  downlink một chiều (nếu cần) dùng GPIO đồng bộ D7 tuần 13.
- Job nền: thời gian phục vụ t_svc = t_switch + t_edge của job nền (SV2).
- s10: T_n = t_wait,dev,n + t_ctrl + t_dev(10).
- K5: hạn của từng nhịp là D_r tính từ τ của nhịp đó.

### 5.2 Năng lượng

E_n(a) = E_ctrl + E_dev,on(s) + E_enc(m) + E_tx,full(B(a), c) + E_wait(t_wait, c), cộng năng lượng nền:

- E_tx,full(B, c): mô hình connection event TC5 theo trạng thái c (H5); không dùng 0,24 µJ/B cho payload một event.
- E_wait(t_wait, c) = a_c + b_c·t_wait, với t_wait = t_q + t_switch + t_edge + t_air,rt; nếu hồi quy theo trạng thái
  không tuyến tính (R² < 0,9) thì nội suy bảng theo khoảng t_wait (luật v1.1, giữ).
- Năng lượng nền giữa hai suy luận: P_conn(c)·thời gian nghỉ nếu đang kết nối; P_off nếu `off` (số đo tuần 9,
  25,4 µA × 5 V, đo lại ở H5 nếu có); cộng năng lượng nhận notify trạng thái hàng đợi (T17, khi có).
- Đổi trạng thái radio: E_sw(c → c'); vào lại kết nối từ `off`: E_link (H5 RECONNECT).
- **Draft4, nguồn số H5** (`results/week12/device/summary`): E_sw(c → c'), t_sw = năng lượng và thời gian của op STATE
  vào c' ở H5 (theo trạng thái đích; hai phiên); E_link, t_link = cửa sổ op RECONNECT (6,1 s, gồm cả thời gian chờ
  của firmware sau khi kết nối lại; quét ×{0,5; 1}). E_tx,full(B, c) cho đường suy luận = E_tx,full,TC5(B) +
  [E_burst,H5(B, c) − E_burst,H5(B, `base`)]: ECHO của H5 đóng khung trong CTRL nên E_burst,H5 không gồm phần CPU
  đóng khung I1 mà TC5 (chu kỳ suy luận thật, tuần 10) có; hiệu theo trạng thái lấy từ H5, mức tuyệt đối từ TC5.
- s10 giữ kết nối thì vẫn trả P_conn(c) suốt thời gian chạy head.

Giá trị tạm (chỉ khi chưa có số đo, ghi rõ, có quét ×{0,5; 1; 2}): E_sw = năng lượng một khối STATE ở H5 nếu
có, không thì 2 s × P_conn(c'); E_ctrl = 0, t_ctrl = 0 tới khi đo controller C trên dongle.

### 5.3 Năng lượng thật và năng lượng controller ước lượng

Giữ cách của v1.1: năng lượng thật lấy mẫu lại từ các chu kỳ đo của đúng cấu hình (mỗi seed gán ngẫu nhiên
một phiên đo cho mỗi cấu hình để giữ lệch phiên); controller chỉ dùng giá trị LUT gộp phiên. Pha chỉ có hồi
quy thì lấy giá trị hồi quy cộng phần dư lấy mẫu lại. Độ nhạy E_dev ±15 % (R4) nằm ở §11.

## 6. Mô phỏng hệ thống

Giữ khung v1.1 §5 (sự kiện rời rạc, đồng hồ ms float64), với các thay đổi:

- Hàng đợi edge FIFO một server, **không giới hạn** job nền (R14). Job nền đến theo trace tải (§9); thời gian
  phục vụ lấy mẫu lại từ log t_svc của SV2. Request của thiết bị luôn được nhận. Trace thật của SV2 ghi giới hạn
  hàng đợi và số job bị drop (nếu có); mô phỏng không drop.
- q và t_svc được gửi kèm gói kết quả; khi không có suy luận quá 500 ms, edge gửi notify định kỳ 500 ms. q̂ là giá
  trị gần nhất thiết bị **thực sự nhận được**, kèm tuổi (thời điểm nhận); mô phỏng tính cả độ trễ của notify. Ở
  `off` thiết bị không nhận gì; q̂ quá một epoch thì đánh dấu stale.
- Hết pin (b ≤ 0) thì dừng phục vụ; K4 cho phép thiết bị khởi động lại khi b ≥ b_boot (§7.2). Nhịp đến lúc
  thiết bị tắt tính là không phục vụ.
- Thời gian chờ phản hồi tối đa 5 s; quá hạn tính là lỗi, vẫn trừ năng lượng chờ.

## 7. Pin và thu năng lượng

### 7.1 Pin chỉ xả (K1, K2, K3, K5)

b(0) = κ·N_arr·Ē_ref. Ē_ref là năng lượng trung bình mỗi nhịp (gồm nghỉ) của chính sách tham chiếu cố định
"s0 `raw` ở trạng thái `base`, nhịp tại chỗ (s10) theo bộ sinh G(0,25) của §10.1", chạy không giới hạn pin trên
chính trace đó. Ē_ref tính **một lần ở p = 0,25** (p của P\*) và giữ nguyên khi quét p, để đường "giá năng lượng
của riêng tư theo p" không lẫn tác động của b(0). Chính sách này không có tham số chọn, nên b(0) không phụ thuộc
phương pháp nào được đánh giá.
κ chính 1,0: pin vừa đủ cho chính sách tham chiếu đi hết H, nên ràng buộc năng lượng có tác dụng. Với κ lớn
thì không phương pháp nào hết pin và bài toán chỉ còn là độ trễ. Quét κ ∈ {0,6; 0,8; 0,9; 1,0; 1,1; 1,2; 1,5; 2,0}
và báo đủ đường theo κ. Đọc b(t) như fuel gauge, lượng tử hóa 1 % của b(0). Tải ngoài mô hình u: chính u = 0,
quét u ∈ {0; 0,05; 0,1; 0,2} × E_b(0)/Δ̄, công suất ngẫu nhiên đổi mỗi 10 phút trong [0, 2u].
Bài kèm quy đổi b(0) sang mAh ở 3,7 V cho một trace điển hình, chỉ để minh họa.

Lượt trên phần cứng (tuần 18–19): b(t) là pin ảo trong firmware controller, trừ theo Ê (LUT) sau mỗi nhịp.
Năng lượng thật lấy từ PPK2 (5 V) của cùng lượt chạy và được so offline với Σ Ê (báo như sai lệch N3).

### 7.2 Thu năng lượng (K4)

- Nguồn: CRAWDAD `columbia/enhants` (Gorlatova và cs., IEEE DataPort, DOI 10.15783/C77P47, CC BY 4.0).
  Irradiance trong nhà (µW/cm²), mỗi 30 s, 5 setup văn phòng/phòng họp tại Columbia (B–F). Setup A không
  dùng (không tải được bản trên trang dự án; xem §7.3). Trace di động chỉ dài ≈ 1 h nên không dùng.
- Công suất thu: h(t) = η·A·I(t), η = 10 % (giả định gồm PV và bộ chuyển đổi), A = 4 cm²; quét A ∈ {2; 8} cm².
  NaN (dưới ngưỡng cảm biến hoặc thiếu dữ liệu) coi là 0. Hằng trong mỗi ô 30 s.
- Chỉ chạy trong mô phỏng, là kịch bản phụ (§19, quyết định 1).
- Lưu trữ: pin ảo dung lượng b_max = b(0) theo §7.1 (κ = 1,0); năng lượng thu vượt b_max bị bỏ.
  Thiết bị tắt khi b ≤ 0 và khởi động lại khi b ≥ b_boot = 1 % b_max (cộng chi phí kết nối lại E_link).
- Chọn ngày: ngày có ≥ 90 % mẫu hợp lệ trong 08:00–20:00. Trong mỗi setup, ngày xếp theo thứ tự thời gian;
  ngày thứ chẵn vào tập dev, thứ lẻ vào tập eval. Mỗi seed chọn ngẫu nhiên (theo seed) một setup đều nhau
  rồi một ngày trong tập tương ứng. Trace nhịp bắt đầu lúc 08:00 giờ địa phương của ngày đó.
- Controller chỉ biết h quá khứ: ước lượng ĥ = trung bình trượt 30 phút gần nhất. Oracle biết trước h(t).

### 7.3 Nguồn trace EnHANTs đã tải

Tải ngày 01/12/2026 từ trang dự án `enhants.ee.columbia.edu` (đường `images/traces/…`, không cần đăng
nhập); lưu ngoài repo. SHA-256 file tải về:

| File | SHA-256 |
|---|---|
| `setupb_merged_2010_11_3_2010_11_24.zip` | `7f9ba2b6eda745990cb0ffccce8693e3a1ad80cb652639651255a0159a3fba58` |
| `setupc_merged_2009_11_7_2010_9_13.zip` | `d12bc7e36e9b9b6ebc271c7f21cef2f479302e31027c6b3ca228dfb12d3c27a4` |
| `setupd_merged_2009_11_6_2010_9_28.zip` | `5bf1aacaf38d3a1b41703fe5922fcb744589bf9ee055fa659a070688e2c76299` |
| `setupe_2009_6_25.zip` | `19f475717f52850033e984c62255a9b83349b4ba3cbb086e6becf1e2a4361bd2` |
| `setupf_merged_2010_2_16_2010_4_15.zip` | `feff7a6c50e6a82383edd740b64032e4593bb521409c44d2e45b9e5477268f4c` |

Giấy phép CC BY 4.0 ghi trên bản IEEE DataPort (cần tài khoản IEEE miễn phí); trang dự án không ghi giấy phép,
chỉ đề nghị trích INFOCOM'11. Bản trên trang dự án là bản dùng chính thức (SHA ở trên). Nhóm không phân phối lại
dữ liệu (repo chỉ giữ SHA và script), nên CC BY 4.0 chỉ yêu cầu ghi nguồn. Bài trích DOI dataset và bài INFOCOM'11
(Gorlatova, Wallwater, Zussman). So nội dung với bản DataPort là việc nên làm trước G5-final, không chặn việc khóa.

Thống kê mô tả (tính ngày 01/12, trước mọi mô phỏng): trung bình theo ngày, trung vị qua các ngày, của công
suất thu ở A = 4 cm², η = 10 %: B 6 µW, C 181 µW, D 14 µW, E 54 µW, F 409 µW. Để so: s0 `raw` ở `base` giữ
kết nối ≈ 1,79 mW; riêng phần ép p = 0,25 (s10 giữ kết nối 7,20 mJ/nhịp) đã ≈ 2,25 mW ở Δ = 0,8 s, tổng
tối thiểu ≈ 3,6 mW (số tuần 10, 2M / 15 ms / L 0). Thu năng lượng vì vậy chỉ bù ≈ 0,2–11 % mức tiêu thụ tối
thiểu, nên K4 gần như là pin chỉ xả. Tỉ lệ này so với tiêu thụ gross 5 V; ở pin 3,7 V hiệu suất REG0 khác nên tỉ
lệ thật có thể cao hơn một chút. Đây là lý do K4 thành kịch bản phụ (§19, quyết định 1), xác định trước mọi
mô phỏng. **Giả thuyết khai trước** (chưa chạy K4): với ECG đeo trong nhà, pin mặt trời cỡ thiết bị đeo không làm
đổi chính sách; bài báo kết quả K4 theo đúng số chạy được, kể cả khi giả thuyết sai.

## 8. Controller đề xuất (DPP v2)

### 8.1 Hàng đợi ảo

- Ngân sách mỗi nhịp, pin chỉ xả (giữ v1.1): E_b = b̂(t)/N_rem(t), tính lại mỗi K nhịp.
- Ngân sách mỗi nhịp, K4: E_b = (b̂(t) + ĥ·(H − t))/N_rem(t), ĥ là trung bình trượt nhân quả (§7.2). K4 là kịch bản
  phụ nên không cần dạng pin có trễ kiểu LODCO; nếu thầy đưa dạng khác thì thêm thành biến thể chỉ báo, không thay
  §8.1 sau khi khóa.
- Năng lượng, **chuẩn hóa theo ngân sách** (không thứ nguyên): Z̃ ← max{Z̃ + Ê_n/E_b − 1, 0}.
- Ràng buộc Y: Q_Y ← max{Q_Y + 1[a_n gửi dữ liệu] − (1 − p), 0}.

Lý do chuẩn hóa (review SV3 A2): ở dạng v1.1, Z (µJ) nhân Ê (µJ) cho hạng µJ² trong khi Q_Y·1[gửi] tính bằng nhịp.
Với Ê(s10) − Ê(s0) ≈ 5,8 mJ, chỉ cần Z ≈ 100 µJ thì hạng năng lượng ≈ 5,8·10^5, Q_Y phải tăng qua ≈ 2·10^6 nhịp mới
đủ sức kéo về s10, dài hơn mọi trace; DPP sẽ trượt Y vì thang đo. Sau chuẩn hóa, Z̃ và Q_Y cùng tăng tối đa cỡ
một đơn vị mỗi nhịp.

### 8.2 Chọn hành động mỗi nhịp

```
cho mỗi nhịp n, trong trạng thái radio hiện tại c (cố định trong epoch):
    A_c ← {a = (s, m, c)} hợp lệ (§3), cộng s10
    với mỗi a ∈ A_c: tính T̂(a), Ê(a) từ LUT, q̂, ĥ, Δ̄
    F ← {a ∈ A_c : T̂(a) ≤ D}
    nếu F rỗng: a_n ← argmin_{a ∈ A_c} T̂(a), ghi "dự báo trễ hạn", đếm nhịp
    ngược lại:  a_n ← argmin_{a ∈ F} V·T̂(a)/D + Z̃·Ê(a)/E_b + Q_Y·1[a gửi dữ liệu]
    thực thi; cập nhật Z̃, Q_Y, q̂, r̂
```

- Mọi hạng của hàm mục tiêu không thứ nguyên; V không thứ nguyên.
- Ê(a) gồm năng lượng nền tới nhịp kế tiếp: P_conn(c)·max{Δ̄ − T̂(a), 0}.
- Nhánh F rỗng bỏ qua Q_Y; số nhịp rơi vào nhánh này được báo (§14).
- Hòa: chọn s nông hơn, rồi payload nhỏ hơn (tất định).
- Hai bản Python: float64 (phân tích) và float32 (cho port C, kiểm S8).

### 8.3 Epoch radio

- Độ dài epoch W = 50 nhịp (≈ 40 s ở Δ = 0,8 s); quét {10, 50, 200}. W phải dài hơn nhiều lần t_link ≈ 6 s (H4)
  để chi phí đổi trạng thái được chia đều. Ở biên epoch, chọn
  c' = argmin_{c ∈ C} [Ē_epoch(c) + E_sw(c_cur → c')/W] trong các c mà dự báo tỉ lệ trễ hạn của epoch tới ≤ 5 %,
  với Ē_epoch(c) là năng lượng trung bình mỗi nhịp dự báo khi chạy §8.2 trong c, dùng q̂, r̂, Δ̄ hiện tại.
- Vào `off` khi dự báo cả epoch tới chỉ gồm nhịp s10 (Q_Y lớn hoặc q̂ cao kéo dài) và
  W·Δ̄·(P_conn(c) − P_off) > E_link; ra khỏi `off` ở biên epoch kế tiếp, hoặc sớm hơn khi Q_Y = 0 và q̂ cũ
  (stale) quá một epoch. Luật này là định nghĩa; E_link, t_link, E_sw là đầu vào từ H5.
- K5: mỗi lượt gửi, controller chọn n và (giữ kết nối ở c, hoặc `off` rồi kết nối lại) bằng cùng hàm mục tiêu
  §8.2, tính trên năng lượng trung bình mỗi nhịp của cả lượt, với ràng buộc nhịp đầu tiên của lượt xong trước
  τ + D_r.

### 8.4 Tham số

K = 100 nhịp, EMA 0,3 cho r̂ và Δ̄, D = 500 ms. V chọn theo §13.

## 9. Trace

Mọi trace sinh bằng splitmix64 + Fisher–Yates của `week9_common`, seed ghi trong manifest. Trace dev (chọn V
và tham số baseline) và trace eval không bao giờ trùng seed hay trùng bản ghi.

- **Nhịp đến (A-ecg):** danh sách nhịp **sau bộ lọc nhịp của M1 v4** (protocol M1 v4 `7f9eb564…`), thời điểm =
  `r_peak_sample`/360, các bản ghi nối theo hoán vị theo seed. Chỉ dùng thời điểm; N_arr định nghĩa giống nhau ở hai
  lượt.
  - G5-early: dev = 11 bản ghi DS1, eval = 11 bản ghi DS1 còn lại (chia theo seed 20261113, như v1.1).
  - G5-final: dev = 22 bản ghi DS1; eval = **đúng các dòng `test_main` trong `predictions.csv`** của lượt DS2 chất
    lượng (21 bản ghi, bỏ 202). Khóa ghép dự đoán với trace là (`record_id`, `r_peak_sample`), nên không có nhịp nào
    thiếu nhãn. Tệp dự đoán DPU của SV2 giữ cột `record_id`, `r_peak_sample` và cùng thứ tự dòng. Mở sau lượt DS2
    riêng tư.
- **Tải edge:** trace của SV2 theo định dạng hướng dẫn 25/11 §4 (d) (≥ 30 seed từ cùng mô tả). Trước khi có
  trace SV2: bộ sinh on-off của v1.1 (L-burst), OFF λ = 5 job/s, ON λ = 30 job/s, ON trung bình 20 s, φ = 0,2.
- **Kênh:** trace thật của SV2 (đứng yên 1 m, đi bộ, xa dần/qua tường; RSSI + goodput mỗi 100 ms). Trước khi
  có: C-static (trạng thái gốc) và Gilbert–Elliott của v1.1 (γ 0,3) ghi rõ là tổng hợp.
- **Thu năng lượng:** §7.2.

## 10. Phương pháp so sánh

Mọi phương pháp chạy trên **cùng trace nhịp, tải, kênh, thu năng lượng, cùng phiên đo được gán, cùng pin ban
đầu, cùng lọc tiện ích và cùng p**. Mọi phương pháp gửi s0 dùng chung tập payload M.

### 10.1 Bộ sinh nhịp tại chỗ G(r)

Mọi baseline cần "mẫu tại chỗ" dùng chung một bộ sinh tất định: nhịp được phục vụ thứ n (đếm từ 0 trong lượt) là
nhịp tại chỗ (s10) khi ⌊(n+1)·r⌋ > ⌊n·r⌋, với r là `Fraction`. Tỉ lệ tại chỗ sau N nhịp là ⌊N·r⌋/N ≥ r − 1/N,
đúng với mọi r ∈ [0, 1] (kể cả p = 0 và 1/p không nguyên). Lưới R_p = {p, p + 0,05, …} ∩ [p, 1] ∪ {1}.
G(r) có chu kỳ, nên với nhịp lặp đều (vd nhịp đôi) và r = 0,5, nhịp tại chỗ của một baseline có thể toàn là một loại
nhịp trong một bản ghi; hoán vị bản ghi theo seed đổi pha giữa các seed, và tỉ lệ gửi theo lớp thật (§14.2) cho thấy
hiện tượng này (draft4, SV3).

### 10.2 Bảng phương pháp

| Tên | Luật | Ghi chú |
|---|---|---|
| **DPP (đề xuất)** | §8 | — |
| Device-only | luôn s10, `off` giữa các nhịp | thỏa Y với mọi p |
| Edge-only | nhịp tại chỗ theo G(p); còn lại s0 với payload có Ē nhỏ nhất trên dev trong M, ở trạng thái radio tĩnh tốt nhất của nó (chọn trên dev) | — |
| **static-best** | vét cạn trên trace dev: một hành động gửi tĩnh (s, m) với s ∈ {s0 (mọi m ∈ M), s1…s9 qua lọc tiện ích}, một trạng thái c ∈ C (kể cả L), một r ∈ R_p; nhịp tại chỗ theo G(r), còn lại (s, m); ở K5 thêm cỡ gom n cố định và giữ kết nối/`off` cố định; tiêu chí N_ok lớn nhất, hòa thì Ē nhỏ hơn, rồi s nông hơn | baseline mạnh nhất có hindsight trên dev: tách tác dụng của thích nghi khỏi tác dụng của việc dùng điểm cắt giữa; không dùng thông tin lúc chạy |
| Fixed budget | DPP với E_b = b(0)/N_rem(0) giữ nguyên (K = ∞) | chỉ báo (§19, quyết định 1) |
| Neurosurgeon | nhịp tại chỗ theo G(p); còn lại argmin T̂ trên mọi hành động hợp lệ, ở trạng thái radio của static-best | tối thiểu độ trễ, không xét pin |
| **Neurosurgeon-E** | nhịp tại chỗ theo G(p); còn lại argmin Ê(a) trên mọi s, m (kể cả s10) thỏa T̂(a) ≤ D (không có thì argmin T̂), ở trạng thái radio của static-best | chế độ tối thiểu năng lượng của Neurosurgeon (Kang và cs., ASPLOS 2017); đối thủ tự nhiên khi pin chỉ xả (chính sách tối ưu không phụ thuộc Z) |
| Heuristic chỉnh | deadline-greedy: s10 khi s0 dự báo trễ hạn; ngoài ra nhịp tại chỗ theo G(r_fill), r_fill ∈ R_p; còn lại s0 với payload của edge-only; trạng thái radio của static-best; r_fill chọn trên trace dev | chỉnh cùng trace dev với V; bộ sinh tất định thay cho rút ngẫu nhiên (rút ngẫu nhiên có thể rơi dưới p − 0,005 do may rủi) |
| Oracle | cùng không gian hành động với DPP (trạng thái radio theo epoch, `off`, gom nhịp); biết trước tải, kênh, h(t), năng lượng thật; thư giãn Lagrange theo hai nhân tử (năng lượng, Y), mỗi nhịp argmin M·1{T > D} + T + μ·E + ν·1[gửi], μ, ν tìm bằng chia đôi | mốc trên tham khảo, không gọi là tối ưu chứng minh được |

Không chạy battery-weighted của v1.1: với pin chỉ xả, chính sách tối ưu không phụ thuộc Z, và biến thể Z̃ ≡ 0
đã đo đúng điều đó. Không chạy Edgent, BottleNet++ (cần đổi kiến trúc), cũng không có baseline học tăng cường
(controller chạy trên MCU, không có dữ liệu để huấn luyện trực tuyến); nêu ở Related Work.

### 10.3 Ablation và đối chứng (hướng bản 3 §3; TC3 §3)

| Biến thể | Định nghĩa | Vai trò |
|---|---|---|
| **Không hành động radio** | DPP với một trạng thái radio cố định suốt lượt (không epoch, không `off`); trạng thái đó và V chọn trên 10 seed dev bằng đúng luật §13 cho chính biến thể này. Ở K5: thêm cỡ gom n và giữ kết nối/`off` cố định, chọn trên dev như static-best | **tiêu chí R1** |
| Hai điểm cắt | DPP chỉ với s ∈ {s0, s10}, cùng quyền chỉnh radio | báo chênh 11 điểm so với 2 điểm, CI95 ghép cặp, không ngưỡng |
| Z̃ ≡ 0 | bỏ tín hiệu pin | chỉ báo (pin chỉ xả: chính sách tối ưu không phụ thuộc Z) |
| Bỏ q | q̂ ≡ 0 (vẫn tốn năng lượng nhận notify) | chỉ báo |
| Bỏ kênh | r̂ ≡ danh định | chỉ báo |
| p = 0 | bỏ Y | chỉ báo |

## 11. Thông số chính và độ nhạy

Bộ thông số chính P\*: A-ecg; tải theo kịch bản; kênh C-static (early) hoặc trace thật (final); p = 0,25;
D = 500 ms; κ = 1,0; K = 100; W = 50; V theo §13; mã hóa lớp liên kết bật (final).

Nguồn gốc p = 0,25: chọn sau pilot DPP 19/11 (khám phá, giả định chưa đo; TC3 §2 ghi "DPP bằng Oracle khi
p ≥ 0,25"). Vì vậy d_static-best (và d với baseline không hindsight mạnh nhất) được báo kèm CI95 ở **mọi** p của
dải quét, không ngưỡng, để người đọc thấy kết luận có phụ thuộc p hay không.

Độ nhạy (mỗi lần đổi một thông số, giữ P\*): p ∈ {0; 0,1; 0,25; 0,5; 0,75}; D ∈ {300, 400, 500, 700, 1000} ms;
κ; φ ∈ {0; 0,1; 0,2; 0,35; 0,5}; A ∈ {2; 4; 8} cm² (K4); D_r ∈ {5; 10; 30} s (K5); W ∈ {10, 50, 200};
K ∈ {10, 100, ∞}; E_dev ±15 % (R4); năng lượng theo trung bình phiên nhỏ nhất và lớn nhất; giá trị tạm ở §5.2
×{0,5; 1; 2}; V (lưới §13, chỉ báo trên eval).

## 12. Kịch bản (khai trước)

| Mã | Kịch bản | Định nghĩa | Vai trò |
|---|---|---|---|
| K1 | Tải bùng, tắc nghẽn | đợt ON làm q ≥ 8; φ = 0,2. Bộ sinh tải phải có tính chất "có ít nhất một nhịp s0 trễ hạn", **kiểm trên seed dev** (pilot của SV2 chỉ chạy seed dev); không dùng làm bộ lọc seed eval (§15: không bỏ seed). Bộ sinh chưa đạt thì chỉnh bộ sinh và khai lại tham số trước khi khóa trace | **chính** |
| K2 | Kênh xấu dần | trace kênh xa dần/qua tường tới mất kết nối | phụ |
| K3 | Lệch tải | chỉnh V, r_fill và static-best ở φ = 0,2, đánh giá ở φ ∈ {0,1; 0,35} | phụ, kiểm độ bền |
| K4 | Thu năng lượng (mô phỏng) | §7.2, A = 4 cm² (quét 2; 8), tải như K1 | phụ (§19, quyết định 1) |
| K5 | Holter | D_r = 10 s, có gom nhịp và `off`; RR thật MIT-BIH; trace lặp theo seed, H = ∞ (chạy tới khi hết pin), b(0) như §7.1 | phụ; dùng cho R1 |

Kịch bản không tắc nghẽn (φ = 0, C-static) vẫn chạy và báo (kiểm S9).

## 13. Chọn V và tham số baseline

- Lưới V = 10^{−2; −1,5; …; 4} (13 điểm, không thứ nguyên). Chỉ dùng trace dev (10 seed 1–10, thông số P\*, riêng
  từng kịch bản).
- Luật, theo thứ tự:
  1. Chỉ xét các V mà trên **cả 10 seed dev** DPP thỏa Y (tỉ lệ tại chỗ ≥ p − 0,005) và tỉ lệ trễ hạn trên nhịp
     được phục vụ ≤ 5 %.
  2. Trong các V đó: V có N_ok trung bình lớn nhất; các V cách giá trị lớn nhất ≤ 0,5 % thì chọn V có Ē nhỏ nhất;
     còn hòa thì V nhỏ hơn.
  3. Không V nào qua bước 1 thì ghi lại và báo DPP không đạt ở kịch bản đó.
  4. V chọn được nằm ở mép lưới thì mở thêm 2 điểm (bước 0,5 theo log10) phía đó và chọn lại, vẫn chỉ trên dev,
     một lần.
- static-best, edge-only (payload, trạng thái radio), heuristic (r_fill), biến thể "không hành động radio" chọn
  trên cùng 10 seed dev.
- Ghi V và tham số baseline vào manifest rồi mới chạy eval. Không chọn lại sau khi đã chạy eval.

## 14. Chỉ số và tiêu chí G5 v2

### 14.1 Đường dự đoán của từng hành động

| Hành động | Đường (G5-final, DS2) | Đường (G5-early, DS1 val) |
|---|---|---|
| s0 `raw` | DPU (SV2) | DPU nếu có, không thì FP32 |
| s0 `rice` | như s0 `raw` (không mất) | như s0 `raw` |
| s0 `s0c` | DPU trên tensor do bộ giải H6 trên KV260 dựng lại từ dòng bit S0c của bộ mã tham chiếu (`contracts/s0c_v1_ref`); kiểm từng nhịp khớp byte với x_c, nhịp lệch báo là lỗi bộ giải, không thay bằng x_c; macro-F1 chính bỏ nhịp lệch, dòng phụ tính nhịp lệch là sai (FN của lớp thật), báo số nhịp lệch (như B4) | `s0c` CPU (FP32) của SV3 |
| s1…s9 | DPU (SV2) | DPU nếu có, không thì `INT8_ref` |
| (s1, `p3`) | §3.1 | DS1 val, đường của SV3 |
| s10 | FP32 (`fp32_A`), kèm tỉ lệ khớp nhãn code C trên dongle với PyTorch từ golden test | FP32 |

### 14.2 Chỉ số

Chỉ số chính: **N_ok** = số nhịp xong với T ≤ D (K5: ≤ D_r) trước khi hết pin, trong cửa sổ H (độ dài trace eval).
Báo kèm σ = N_ok/N_arr, tỉ lệ trễ hạn, thời gian sống, T trung bình/p95/p99, Ē mỗi nhịp, tỉ lệ dùng từng hành
động và từng trạng thái radio, số lần đổi trạng thái, tỉ lệ tại chỗ thực, Q_Y cuối lượt, số nhịp rơi vào nhánh
F rỗng (§8.2), % Oracle, sai lệch (ΣÊ − ΣE)/ΣE.

Tiện ích:
- G5-early: macro-F1 kỳ vọng theo tần suất dùng (ghi là xấp xỉ; bỏ qua tương quan giữa hành động và lớp).
- G5-final: macro-F1 thật, ghép từng nhịp theo (`record_id`, `r_peak_sample`) từ các tệp dự đoán (§14.1). Ghép từng
  nhịp là bắt buộc vì hành động có thể tương quan với lớp (nhịp S, V có RR ngắn, đến khi thiết bị còn bận).
  - Số chính: tính trên các nhịp có nhãn trả về (kể cả trễ hạn); σ và N_ok báo riêng.
  - Dòng phụ: nhịp không có nhãn (hết pin, chờ quá 5 s) tính là sai (FN của lớp thật).
  - Đánh dấu (không ngưỡng) khi macro-F1 thật của một phương pháp < 19/20 × macro-F1_DS2(A, FP32).
- Tỉ lệ gửi theo lớp thật (N, S, V, F) của mọi phương pháp: nội dung lâm sàng nào rời thiết bị, và controller có gửi
  nhịp bất thường nhiều hơn không.

### 14.3 Tiêu chí

Seed eval: 30 seed (101–130). So sánh theo cặp cùng seed: d_X = (N_ok,DPP − N_ok,X)/N_ok,X. Khi N_ok,X = 0 thì d_X
không xác định: báo hiệu tuyệt đối ΔN_ok và không tính là đạt.

- **N1 đạt** khi ở K1: mean d_static-best ≥ 10 %, cận dưới CI95 > 0, p Wilcoxon (Holm, họ K1 ở §15) < 0,05; đồng
  thời DPP thỏa Y (§4) và tỉ lệ trễ hạn trên nhịp được phục vụ ≤ 5 %, **trên từng seed eval** (như §13 trên seed dev;
  draft4). Seed nào vi phạm thì báo, và N1 không đạt.
- **R1 đạt** khi ở K1 hoặc ở K5: mean d_không-hành-động-radio ≥ 5 %, cận dưới CI95 > 0 và p Wilcoxon (Holm, họ
  {K1, K5}) < 0,05.
- Fixed budget, Neurosurgeon-E, Z̃ ≡ 0, bỏ q, bỏ kênh, p = 0, kịch bản phụ: báo đủ, không có ngưỡng. Nếu DPP không
  hơn Neurosurgeon-E thì báo rõ trong bài.
- Câu cho abstract (khai trước): DPP so với static-best và so với baseline không hindsight mạnh nhất
  (N_ok lớn nhất trong edge-only, Neurosurgeon, Neurosurgeon-E, heuristic chỉnh), kèm % Oracle.

Nhánh:
1. N1 và R1 cùng đạt, DPP cũng hơn baseline không hindsight mạnh nhất ở K3 → giữ cấu trúc bài, chọn tạp chí
   theo TC3 (TGCN nếu đạt rõ).
2. N1 đạt, R1 không đạt → bỏ luận điểm "hành động radio", giữ số đo radio ở phần mô hình E–T; tạp chí JSA → Access.
3. N1 < 10 % → Kế hoạch B (chỉ số suy luận mỗi lần sạc 8 giờ) hoặc T4 (bài đo đạc: LUT đo bằng phần cứng, sai
   số mô hình, vùng áp dụng). SV1 quyết trong tuần sau G5-final.
4. G5-early chỉ để phát hiện lỗi và chọn hướng; kết quả của bài là G5-final.

## 15. Thống kê

Giữ v1.1 §14: mean ± CI95 Student-t (n = 30); d_X theo cặp, Wilcoxon signed-rank chính xác, Holm–Bonferroni; tỉ
lệ dùng Wilson; Cliff's δ ghép cặp. Không bỏ seed. Seed lỗi do bug: sửa bug, chạy lại mọi seed của mọi phương
pháp, giữ cả hai kết quả.

Họ so sánh của Holm:
- Họ K1: DPP với mọi baseline (§10.2) và mọi ablation (§10.3) theo N_ok ở K1. N1 dùng p đã hiệu chỉnh trong họ này.
- Họ R1: hai phép so DPP với "không hành động radio" ở K1 và ở K5.
- Mỗi kịch bản còn lại: một họ riêng (chỉ báo).

## 16. Kiểm tra đúng đắn (phải đạt trước khi đọc kết quả)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S1 | DPP với Z̃ ≡ 0, Q_Y ≡ 0 so với argmin T̂ trên F (cùng c) | chuỗi a_n trùng |
| S2 | DPP với V = 10⁻⁹ khi Z̃ > 0, Q_Y = 0 | chọn argmin Ê ở mọi nhịp đó |
| S3 | Bảo toàn năng lượng: Σ pha + nền + đổi trạng thái − Σ thu = b(0) − b(cuối) (tính cả phần thu bị bỏ khi đầy) | lệch tương đối ≤ 10⁻⁹ |
| S4 | Bất đẳng thức hàng đợi ảo cho Z̃ và Q_Y theo từng epoch; báo Q_Y cuối lượt | đúng mọi epoch |
| S5 | Tất định: hai lần cùng seed | SHA-256 file kết quả trùng |
| S6 | Phát lại chu kỳ s0, s2, s10 đo ở `base` (q = 0) | Ê trung bình khớp E đo ≤ 5 % |
| S7 | Oracle so với mọi phương pháp không hindsight | N_ok,Oracle ≥ N_ok,X mọi seed; không đạt thì báo và tìm nguyên nhân |
| S8 | Controller float32 so với float64 | trùng ≥ 99,9 % số nhịp |
| S9 | φ = 0, C-static, Δ = 0,8 s | ghi lựa chọn của mọi phương pháp; kỳ vọng ít khác biệt |
| S10 | Tỉ lệ tại chỗ thực của DPP và mọi baseline ở mỗi p; Q_Y cuối lượt của DPP | tỉ lệ ≥ p − 0,005 (không đạt thì đánh dấu theo §4) |
| S11 | Bộ sinh G(r) trên N nhịp | tỉ lệ tại chỗ = ⌊N·r⌋/N, đúng từng nhịp |

## 17. Đầu vào

| Đại lượng | Nguồn | G5-early | G5-final |
|---|---|---|---|
| t_dev, E_dev,on (s0–s10) | SV1 tuần 10 (đo lại khác ngày tuần 13, D0/D4) | có | có |
| E_tx,full, t_tx, P_conn, E_wait theo trạng thái c; E_link, t_link; E_sw; E_enc(S0c) | SV1 H5 | cần H5 | có (mã hóa bật, tuần 14–15) |
| t_air,rt(c) | SV1 H5 (ECHO ack, marker D3) ghép log KV260 của SV2 | cần H5 | có |
| E_enc(Rice) | SV1 tuần 14–15 | không | nếu có |
| t_q, t_switch, t_edge(s, m) = t_decode + t_tail, t_svc | SV2 (H6, log KV260) | có cho s0 `raw`, s2; còn lại cần H6 | có |
| macro-F1 theo hành động | SV3 chấm; SV2 cấp tệp dự đoán DPU (DS1 val; DS2 10/12) | DS1 | DS2 |
| Dự đoán từng nhịp theo hành động | SV3 (`fp32_A`, `int8_sN`, `s0c`), SV2 (DPU, gồm `dpu_s0c`) | DS1 val | DS2 |
| Byte S0c theo nhịp | SV3 | DS1 val | DS2 |
| Trace tải, kênh | SV2 tuần 14–15 | tổng hợp (§9) | thật |
| Trace thu năng lượng | EnHANTs (§7.3) | có | có |

Mọi đầu vào vào mô phỏng qua `lut.json` (contract I3 v1) và manifest trace; không chép số tay vào code. Thiếu
đầu vào ở cột "cần"/"có" thì lượt đó chưa chạy; không thay bằng số đoán, trừ giá trị tạm đã khai ở §5.2. Nếu
H5 chưa có khi chạy G5-early thì G5-early chỉ chạy với C = {`base`, `off`} và ghi rõ là lượt thiếu trạng thái radio.

## 18. Khóa, tái lập, thay đổi

- Khóa v2: commit file, ghi SHA-256 vào báo cáo SV1 tuần 13 trước khi tạo `lut.json` đầu tiên.
- Trước mỗi lượt (early, final) commit cùng lúc: SHA của `lut.json`, manifest trace (seed + SHA), commit code
  mô phỏng, V và tham số baseline đã chọn. Chạy eval một lần. Kết quả ở `results/g5_sim/<lượt>/` kèm manifest
  SHA-256 và dữ liệu theo seed (CSV).
- Báo mọi phương pháp ở mọi kịch bản đã khai, kể cả kết quả bất lợi. Hạn chế bắt buộc nêu trong bài: một thiết
  bị, một edge, một mô hình; pin là bộ đếm năng lượng ảo trên số đo gross 5 V (không có pin thật, hiệu suất REG0 ở
  3,7 V khác); thu năng lượng chỉ mô phỏng bằng trace trong nhà ở New York 2009–2010 với η, A giả định;
  Y không che danh tính; Y chỉ đếm nội dung, không che kênh thời gian (edge biết thời điểm, tức RR, của các nhịp
  được gửi); Oracle là mốc Lagrange.
- Sửa sau khi khóa: tạo bản v2.x, ghi lý do, ngày, và sửa trước hay sau khi thấy số đo/kết quả
  (**[sau đo]**, **[sau mô phỏng]**). Sửa sau khi thấy kết quả mô phỏng thì báo cả hai kết quả.

## 19. Quyết định SV1 chốt ngày 01/12 (thay các mục mở của bản nháp 1)

Mọi quyết định dưới đây đều làm trước khi có số H5, số DS2 hay bất kỳ kết quả mô phỏng nào. Căn cứ duy nhất
từ dữ liệu là thống kê mô tả EnHANTs (§7.3) và số đo tuần 10.

1. **K4 thành kịch bản phụ; N1 chỉ xét K1 và chỉ so với static-best; fixed budget chỉ báo.** Lý do: pin mặt trời
   cỡ thiết bị đeo trong nhà bù 0,2–11 % mức tiêu thụ tối thiểu (§7.3), nên K4 gần như là pin chỉ xả. Ở pin chỉ
   xả, chính sách tối ưu gần như không phụ thuộc Z (góp ý (c) 19/11), nên ngưỡng 10 % so với fixed budget kiểm
   một hiệu ứng mà bối cảnh này không tạo ra được. Phóng to diện tích hay đổi bối cảnh để thu năng lượng "có tác
   dụng" sẽ là chỉnh kịch bản cho phương pháp thắng, nên không làm. Phép so chính là với static-best, baseline
   mạnh nhất có hindsight (§10). Nhóm không có pin hay pin mặt trời thật; cả hai là mô phỏng (đầu tài liệu, §7).
2. **κ chính = 1,0** (pin vừa đủ cho chính sách tham chiếu), dùng chung cho K1–K5; báo đủ đường theo κ.
3. **EnHANTs:** bản trang dự án là bản chính thức (SHA §7.3), trích DOI CC BY 4.0 + INFOCOM'11; so với bản
   DataPort không chặn khóa.
4. **Epoch radio W = 50 nhịp, luật `off` như §8.3**; E_link, t_link, E_sw là đầu vào từ H5, không phải định nghĩa.
   Thiếu H5 thì G5-early chạy với C = {`base`, `off`} (§17).
5. **Dạng định lý:** controller khóa như §8 (Z̃ chuẩn hóa theo E_b, pin chỉ xả, Q_Y, epoch radio). Định lý cần xin
   thầy, viết theo dạng chuẩn hóa: cận O(1/V) cho hàm mục tiêu và cận O(V) cho Z̃, Q_Y với chi phí đổi radio theo
   epoch; không cần dạng pin có thu năng lượng (K4 là phụ). Dạng thầy đưa sau 13/12 chỉ dùng cho phần lý thuyết
   của bài, không đổi controller đã khóa.
6. **R1 xét ở K1 hoặc K5:** tác dụng của hành động radio dễ thấy nhất ở Holter (gom nhịp, tắt radio) nên K5 được
   tính, chạy tới khi hết pin (H = ∞); hai phép so nằm trong họ Holm {K1, K5}.

**Hướng đổi của từng tiêu chí so với TC3** (để người đọc lịch sử phiên bản thấy nhóm tự khai):

| Thay đổi | Hướng |
|---|---|
| N1 bỏ vế "≥ 10 % so với fixed budget" | lỏng hơn (bớt một vế) |
| R1 tính thêm K5 | lỏng hơn (thêm một cơ hội đạt), bù bằng Holm trên họ {K1, K5} |
| N1 thêm điều kiện p Wilcoxon–Holm < 0,05 (draft3) | chặt hơn |
| static-best vét cả tỉ lệ tại chỗ, mọi điểm cắt s0–s9, gom nhịp ở K5 (draft2, draft3) | chặt hơn (baseline mạnh hơn) |
| Thêm baseline Neurosurgeon-E (draft3) | chặt hơn cho câu abstract; không đổi N1 |
| Chọn V chỉ trong các V thỏa Y và trễ hạn ≤ 5 % (draft3) | trung tính: bỏ cách chọn V có thể trượt Y |

## 20. Sửa theo review ngày 03/12 (draft3)

Nguồn: góp ý của SV3 (tin ngày 01/12, nhận 03/12, mã A1…E) và góp ý bước đầu của SV2 (tin 03/12, mục 1–4).
Viết trước khi có số H5, số DS2 hay kết quả mô phỏng nào. Đã thấy thêm (§0): số H6 của SV2 và bảng chi phí bản 2
của SV3; không mục nào dưới đây chọn theo các số đó.

| Mã | Sửa | Mục |
|---|---|---|
| SV3 A1 | Y viết lại dạng đếm, trọng số 1; bỏ "Π(a) = 0" và dạng ngân sách theo Π | §4 |
| SV3 A2 | Chuẩn hóa Z̃ = Z/E_b, hàm mục tiêu không thứ nguyên, lưới V mới | §8.1, §8.2, §13 |
| SV3 A3 | Chọn V chỉ trong các V thỏa Y và trễ hạn ≤ 5 % trên cả 10 seed dev; Q_Y cuối lượt vào S4, S10 | §13, §16 |
| SV3 A4 | Bộ sinh tất định G(r) thay cho "cứ ⌈1/p⌉ nhịp" (sai khi 1/p không nguyên, không xác định khi p = 0) | §10.1 |
| SV3 A5 | Ē_ref (b(0)) tính một lần ở p = 0,25 | §7.1 |
| SV3 A6 | Ghi nguồn gốc p = 0,25; d báo kèm CI95 ở mọi p | §11 |
| SV3 A7 | Báo số nhịp rơi vào nhánh F rỗng | §8.2, §14.2 |
| SV3 B1 | Bảng hành động → đường dự đoán; `dpu_s0c` qua bộ giải H6 | §14.1 |
| SV3 B2 | Ngưỡng 19/20 × macro-F1(A, FP32) bằng `Fraction`; `INT8_ref` cho G5-early | §3.1 |
| SV3 B3 | Trace nhịp = danh sách nhịp sau lọc M1 v4; G5-final = dòng `test_main`, khóa ghép (record_id, r_peak_sample) | §9 |
| SV3 B4 | macro-F1 chính trên nhịp có nhãn; dòng phụ coi nhịp không nhãn là sai | §14.2 |
| SV3 B5 | Đánh dấu macro-F1 < 19/20 × F1(A); tỉ lệ gửi theo lớp thật | §14.2 |
| SV3 B6 | (s1, p3): G5-final chỉ qua phụ lục lượt DS2 riêng tư tuần 14, không mở DS2 lần ba | §3.1 |
| SV3 C1 | static-best vét cả s1…s9 | §10.2 |
| SV3 C2 | Thêm Neurosurgeon-E; bỏ battery-weighted, ghi lý do | §10.2, §14.3 |
| SV3 C3 | Trạng thái và V của "không hành động radio" chọn trên dev bằng luật §13 | §10.3 |
| SV3 C4 | K5: biến thể giữ cỡ gom và giữ/off cố định; Holm R1 = {K1, K5}; N1 cần p Wilcoxon–Holm | §10.3, §14.3, §15 |
| SV3 C5 | K1 là tính chất bộ sinh kiểm trên dev; d_X khi N_ok,X = 0; Oracle cùng không gian hành động; edge-only theo Ē; lý do không có DRL; s0 `raw` trượt cổng vẫn giữ; dòng byte S0c ở §17 | §3.1, §10, §12, §14.3, §17 |
| SV3 C6 | Giới hạn kênh thời gian | §4, §18 |
| SV3 D | Bảng hướng đổi tiêu chí; K4 viết thành giả thuyết; nửa câu REG0 3,7 V | §7.3, §19 |
| SV2 1 | Pilot K1 chỉ trên seed dev | §12 |
| SV2 2 | t_air,rt thay t_rx: hiệu thời lượng hai đồng hồ, không cần đồng bộ; kiểm giả định ECHO ack ≈ kết quả thật | §5.1, §17 |
| SV2 3 | t_edge = t_decode + t_tail, giữ tổng cho mô phỏng | §5.1 |
| SV2 4 | q = job đang chờ, không gồm job đang chạy; biên t_q, t_switch, t_edge, t_svc; q̂ = giá trị thực nhận kèm tuổi; thêm t_switch vào T | §2, §5.1, §6 |

## 21. Sửa tối 03/12 (draft4)

Viết **sau khi thấy số H5** (03/12, `results/week12/device`). Chỉ hai mục dùng số H5, và chỉ ở dạng đầu vào hoặc
mô hình lỗi, không đổi chỉ số, tiêu chí hay baseline: §3.2 (p_fail đổi PHY, R18) và §5.2 (nguồn E_sw, E_link,
E_tx,full). Ba điểm còn lại theo tin SV3 ngày 03/12 (mục 6), không phụ thuộc số đo.

| Mã | Sửa | Mục |
|---|---|---|
| R18 | Đổi PHY 1M → 2M thất bại 2/11 lần ở H5: p_fail trong mô phỏng, giữ PHY cũ cả epoch, thử lại epoch sau, quét {0; 2/11; 0,5} | §3.2 |
| H5 | E_sw, t_sw từ op STATE; E_link từ op RECONNECT; E_tx,full đường suy luận = TC5 + hiệu theo trạng thái của H5 | §5.2 |
| SV3 6(a) | Nhịp S0c lệch SHA: số chính bỏ, dòng phụ tính là sai, báo số nhịp lệch | §14.1 |
| SV3 6(b) | Y và trễ hạn ≤ 5 % xét trên từng seed eval | §14.3 |
| SV3 6(c) | Câu về chu kỳ của G(r) với nhịp lặp đều | §10.1 |

### Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2-draft1 | 01/12/2026 | Nháp đầu theo hướng 19–20/11, biên bản TC3 27/11, R đóng 28/11 | thấy số tuần 9–11, Π DS1, pilot DPP, thống kê EnHANTs; chưa thấy H5, DS2, kết quả mô phỏng |
| v2-draft2 | 01/12/2026 | SV1 chốt 6 quyết định §19: K4 phụ, N1 so static-best ở K1, fixed budget chỉ báo, κ = 1,0, static-best mạnh hơn (chọn cả tỉ lệ tại chỗ, gom nhịp ở K5), W = 50, R1 ở K1 hoặc K5; pin và thu năng lượng chỉ là mô phỏng | như draft1 |
| v2-draft3 | 03/12/2026 | Sửa theo review SV3 và review bước đầu SV2 (§20) | như draft2, thêm số H6 của SV2 (tin 03/12) và bảng chi phí bản 2 của SV3; chưa thấy H5, DS2, kết quả mô phỏng |
| v2-draft4 | 03/12/2026 (tối) | R18 (đổi PHY có thể thất bại), nguồn số H5 cho E_sw, E_link, E_tx,full (§3.2, §5.2); ba điểm soát của SV3 (§21) | như draft3, **thêm số H5** (`results/week12/device`); chưa thấy DS2, kết quả mô phỏng |
