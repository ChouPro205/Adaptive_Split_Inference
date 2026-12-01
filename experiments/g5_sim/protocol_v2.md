# Protocol mô phỏng G5 — v2 (NHÁP, chưa khóa)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2-draft2`. Người lập: SV1 (Lê Hải Châu), ngày 01/12/2026.
Thẩm quyền: SV1 quyết theo ủy quyền của GVHD (05/11 và 25/11/2026).
Trạng thái: **NHÁP**. SV2, SV3 góp ý bằng văn bản trước 11/12/2026. Khóa ngày 13/12/2026 (tạo bản
`v2`, ghi SHA-256 vào báo cáo tuần 13), trước khi có LUT (I3 v1) và trước mọi lượt mô phỏng G5.

Bản này **thay** protocol v1.1 (`protocol_v1.md`, giữ nguyên làm lịch sử). Lý do: hướng xử lý chốt ngày
19–20/11 và biên bản TC3 ngày 27/11 đổi tập hành động, ràng buộc riêng tư, chỉ số và tiêu chí. Mục nào
của v1.1 còn dùng thì được chép lại ở đây; v2 không dẫn chiếu ngược sang v1.1 để định nghĩa.
Các mục mở của bản nháp 1 đã được SV1 chốt ngày 01/12 (§19); review của SV2, SV3 vẫn có thể đổi trước khi khóa.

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

**Chưa thấy:** P_conn(k, L, PHY), E_tx,full theo trạng thái, chi phí RECONNECT và chi phí đổi tham số
(H5, chưa đo); mọi số trên DS2; trace tải và trace kênh của SV2 (tuần 14–15); chi phí mã hóa lớp liên kết
(tuần 14–15); chi phí controller trên dongle; mọi kết quả mô phỏng theo protocol này.

## 1. Thay đổi so với v1.1

| Mục | v1.1 | v2 | Căn cứ |
|---|---|---|---|
| Hành động | (s, ρ), s ∈ {0, 2, s_m, 10}, ρ ∈ {ρ0, ρ1, ρ2} | (s, payload, trạng thái radio), s ∈ {s0…s10}; không có ρ | hướng 19/11; R đóng 28/11 |
| Riêng tư | lọc Π(s, ρ) ≥ Π_min | ràng buộc trung bình Y: tỉ lệ nhịp xử lý hoàn toàn tại chỗ ≥ p | TC3 §2; góp ý (b) |
| Pin | chỉ xả, b(0) theo κ | chỉ xả (K1–K3, K5) và thu năng lượng (K4) | TC3 §3 |
| Hàng đợi edge | tối đa 8 job nền | không giới hạn; t_wait theo mô hình đo | R14 |
| Kịch bản chính | E7, P\* | K1 tải bùng; K4 thu năng lượng là kịch bản phụ (chốt 01/12, §19) | TC3 §3; §7.3 |
| Tiêu chí | N1 (fixed budget ≥ 10 %), N2 (depth-only ≥ 5 %) | N1 v2: ≥ 10 % so với static-best ở K1; fixed budget chỉ báo; R1: "không hành động radio" kém ≥ 5 % ở K1 hoặc K5 (chốt 01/12, §19) | TC3 §3; hướng bản 3 §3 |
| Baseline | Neurosurgeon, energy-greedy, battery-weighted… | thêm static-best vét cạn (cả tỉ lệ tại chỗ, gom nhịp), heuristic chỉnh cùng trace dev, 2 điểm cắt | TC3 §2; hướng bản 3 §3 |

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
| q(t), q̂ | số job chờ ở edge / giá trị thiết bị biết | job |
| b(t), b_max | năng lượng pin còn lại, dung lượng | µJ |
| h(t) | công suất thu năng lượng (K4) | µW |
| p | tỉ lệ nhịp xử lý tại chỗ tối thiểu | — |
| D, D_r | hạn mỗi nhịp; hạn nới của Holter | ms, s |
| Z, Q_Y | hàng đợi ảo năng lượng; hàng đợi ảo của ràng buộc Y | µJ; nhịp |
| V | trọng số độ trễ | µJ |

Năng lượng luôn là **gross tại 5 V** (đường VBUS → REG0, W9-D9). Số chính của LUT là thô gộp các phiên,
kèm cột lõi và khoảng giữa phiên (R4, chốt 19/11).

## 3. Tập hành động

### 3.1 Điểm cắt và payload

- s0 với m ∈ M = {`raw`, `rice`, `s0c`}. `rice` chỉ vào M nếu bộ mã có trên dongle và đo được trước hết
  tuần 15. `s0c` chỉ vào M nếu qua cổng F1 trên DS2: macro-F1_DS2(s0c) ≥ 19/20 × macro-F1_DS2(A, FP32), tính
  bằng Fraction, mẫu số lấy từ lượt DS2 chất lượng ngày 10/12 (TC3, chốt 26/11).
- s1…s9 gửi tensor INT8 theo I1 v2 (payload nguyên, không nén). Nếu cổng K mở và P3 đạt (quyết ngày 13/12)
  thì thêm (s1, `p3`) theo cùng luật, không cần sửa protocol.
- s10 không gửi gì. Nhãn dùng tại chỗ.

Lọc tiện ích, trước mọi lượt chạy: G5-early dùng macro-F1 DS1 validation ≥ 0,5398 (0,95 × 0,5682, đường
DPU nếu có, không thì FP32 và ghi rõ); G5-final dùng cổng DS2 ở trên. Hành động trượt thì loại và ghi lý do.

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

## 4. Ràng buộc riêng tư Y

Dạng tổng quát (góp ý (b) 19/11): ngân sách rò rỉ trung bình (1/N)·Σ_n (1 − Π(a_n)) ≤ ε, với Π(a) từ bảng
đo, tài sản cần bảo vệ là nội dung từng nhịp. Với kết quả DS1 hiện có (không hành động gửi dữ liệu nào đạt
Π ≥ 0,5; nhánh R đóng 28/11), protocol dùng Π(a) = 0 nếu a gửi dữ liệu nhịp và Π(s10) = 1, nên ràng buộc trở
thành:

**Y: (1/N_srv)·Σ_n 1[a_n = s10] ≥ p**, với N_srv là số nhịp đã được xử lý (tại chỗ hoặc gửi) trong lượt chạy.

- Nhịp gửi có nén hay có nhiễu vẫn tính là gửi. Danh tính nằm ngoài ràng buộc: Y không che danh tính
  (R13); bài nêu rõ điều này.
- p chính 0,25; quét {0; 0,1; 0,25; 0,5; 0,75}. p = 0 chỉ báo.
- Mọi phương pháp phải thỏa Y ở cuối lượt. Phương pháp có tỉ lệ thực < p − 0,005 được đánh dấu "không đạt
  ràng buộc": vẫn báo số, nhưng không dùng làm mốc so cho tiêu chí N1 và R1 (§14).
- Ở K5, đơn vị đếm vẫn là nhịp.

## 5. Mô hình độ trễ và năng lượng

### 5.1 Độ trễ

Với a gửi dữ liệu ở trạng thái kết nối c:

T_n(a) = t_wait,dev,n + t_ctrl + t_dev(s) + t_enc(m) + t_tx(B(a), c) + t_q,n + t_edge(s, m) + t_rx(c)

- t_wait,dev,n: thời gian nhịp chờ trên thiết bị khi suy luận trước chưa xong (thiết bị xử lý một nhịp một lúc,
  FIFO). Độ trễ luôn tính từ τ_n.
- t_dev(s): head đo lúc radio bật (W10-D4). t_enc(m): thời gian mã S0c/Rice (H5, op S0C).
- t_tx(B, c): theo mô hình connection event (TC5): số event n_ev(B, c) × k cộng thời gian event; hệ số lấy
  theo trạng thái c từ H5. Kênh xấu (K2) nhân thời gian truyền theo trace goodput.
- t_q,n: thời gian chờ ở edge do mô phỏng sự kiện tính, hàng FIFO **không giới hạn** (R14). Kiểm mô hình bằng
  hồi quy tuần 10: t_wait = 103 + 51,7·q ms.
- t_edge(s, m): tail trên DPU (kể cả giải mã S0c/Rice), số đo của SV2 (H6, log KV260).
- t_rx(c): từ lúc edge xong đến lúc thiết bị có nhãn; phụ thuộc k và L (L > 0 làm chậm lúc nhận notify).
- s10: T_n = t_wait,dev,n + t_ctrl + t_dev(10).
- K5: hạn của từng nhịp là D_r tính từ τ của nhịp đó.

### 5.2 Năng lượng

E_n(a) = E_ctrl + E_dev,on(s) + E_enc(m) + E_tx,full(B(a), c) + E_wait(t_wait, c), cộng năng lượng nền:

- E_tx,full(B, c): mô hình connection event TC5 theo trạng thái c (H5); không dùng 0,24 µJ/B cho payload một event.
- E_wait(t_wait, c) = a_c + b_c·t_wait; nếu hồi quy theo trạng thái không tuyến tính (R² < 0,9) thì nội suy
  bảng theo khoảng t_wait (luật v1.1, giữ).
- Năng lượng nền giữa hai suy luận: P_conn(c)·thời gian nghỉ nếu đang kết nối; P_off nếu `off` (số đo tuần 9,
  25,4 µA × 5 V, đo lại ở H5 nếu có); cộng năng lượng nhận notify trạng thái hàng đợi (T17, khi có).
- Đổi trạng thái radio: E_sw(c → c'); vào lại kết nối từ `off`: E_link (H5 RECONNECT).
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
  phục vụ lấy mẫu lại từ log t_service của SV2. Request của thiết bị luôn được nhận.
- q và t_svc được gửi kèm gói kết quả; khi không có suy luận quá 500 ms, edge gửi notify định kỳ 500 ms. Ở `off`
  thiết bị không nhận gì; q̂ đánh dấu stale.
- Hết pin (b ≤ 0) thì dừng phục vụ; K4 cho phép thiết bị khởi động lại khi b ≥ b_boot (§7.2). Nhịp đến lúc
  thiết bị tắt tính là không phục vụ.
- Thời gian chờ phản hồi tối đa 5 s; quá hạn tính là lỗi, vẫn trừ năng lượng chờ.

## 7. Pin và thu năng lượng

### 7.1 Pin chỉ xả (K1, K2, K3, K5)

b(0) = κ·N_arr·Ē_ref. Ē_ref là năng lượng trung bình mỗi nhịp (gồm nghỉ) của chính sách tham chiếu cố định
"s0 `raw` ở trạng thái `base`, cứ ⌈1/p⌉ nhịp có 1 nhịp s10", chạy không giới hạn pin trên chính trace đó.
Chính sách này không có tham số chọn, nên b(0) không phụ thuộc phương pháp nào được đánh giá.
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
thiểu, nên K4 gần như là pin chỉ xả. Đây là lý do K4 thành kịch bản phụ (§19, quyết định 1), xác định trước mọi
mô phỏng. Bài báo kết quả K4 như một phát hiện: với ECG đeo trong nhà, pin mặt trời cỡ thiết bị đeo không làm đổi
chính sách.

## 8. Controller đề xuất (DPP v2)

### 8.1 Hàng đợi ảo

- Năng lượng (pin chỉ xả, giữ v1.1): Z ← max{Z + Ê_n − E_b, 0}; E_b = b̂(t)/N_rem(t), tính lại mỗi K nhịp.
- Năng lượng (K4): E_b = (b̂(t) + ĥ·(H − t))/N_rem(t), ĥ là trung bình trượt nhân quả (§7.2). K4 là kịch bản
  phụ nên không cần dạng pin có trễ kiểu LODCO; nếu thầy đưa dạng khác thì thêm thành biến thể chỉ báo, không thay
  §8.1 sau khi khóa.
- Ràng buộc Y: Q_Y ← max{Q_Y + 1[a_n gửi dữ liệu] − (1 − p), 0}.

### 8.2 Chọn hành động mỗi nhịp

```
cho mỗi nhịp n, trong trạng thái radio hiện tại c (cố định trong epoch):
    A_c ← {a = (s, m, c)} hợp lệ (§3), cộng s10
    với mỗi a ∈ A_c: tính T̂(a), Ê(a) từ LUT, q̂, ĥ, Δ̄
    F ← {a ∈ A_c : T̂(a) ≤ D}
    nếu F rỗng: a_n ← argmin_{a ∈ A_c} T̂(a), ghi "dự báo trễ hạn"
    ngược lại:  a_n ← argmin_{a ∈ F} V·T̂(a)/D + Z·Ê(a) + Q_Y·1[a gửi dữ liệu]
    thực thi; cập nhật Z, Q_Y, q̂, r̂
```

- Ê(a) gồm năng lượng nền tới nhịp kế tiếp: P_conn(c)·max{Δ̄ − T̂(a), 0}.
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

- **Nhịp đến (A-ecg):** thời điểm đỉnh R thật từ chú thích MIT-BIH, nối các bản ghi theo hoán vị theo seed.
  Chỉ dùng thời điểm. G5-early: dev = 11 bản ghi DS1, eval = 11 bản ghi DS1 còn lại (chia theo seed 20261113,
  như v1.1). G5-final: dev = 22 bản ghi DS1, eval = 21 bản ghi DS2 (bỏ 202), mở sau lượt DS2 riêng tư.
- **Tải edge:** trace của SV2 theo định dạng hướng dẫn 25/11 §4 (d) (≥ 30 seed từ cùng mô tả). Trước khi có
  trace SV2: bộ sinh on-off của v1.1 (L-burst), OFF λ = 5 job/s, ON λ = 30 job/s, ON trung bình 20 s, φ = 0,2.
- **Kênh:** trace thật của SV2 (đứng yên 1 m, đi bộ, xa dần/qua tường; RSSI + goodput mỗi 100 ms). Trước khi
  có: C-static (trạng thái gốc) và Gilbert–Elliott của v1.1 (γ 0,3) ghi rõ là tổng hợp.
- **Thu năng lượng:** §7.2.

## 10. Phương pháp so sánh

Mọi phương pháp chạy trên **cùng trace nhịp, tải, kênh, thu năng lượng, cùng phiên đo được gán, cùng pin ban
đầu, cùng lọc tiện ích và cùng p**. Mọi phương pháp gửi s0 dùng chung tập payload M.

| Tên | Luật | Ghi chú |
|---|---|---|
| **DPP (đề xuất)** | §8 | — |
| Device-only | luôn s10, `off` giữa các nhịp | thỏa Y với mọi p |
| Edge-only | s0 với payload rẻ nhất trong M, trạng thái radio tĩnh tốt nhất của nó (chọn trên dev), cộng mẫu tại chỗ đều ⌈1/p⌉ | không có mẫu tại chỗ khi p = 0 |
| **static-best** | vét cạn trên trace dev: một trạng thái c ∈ C (kể cả L), một payload m ∈ M, một chu kỳ tại chỗ j ∈ {1, …, ⌈1/p⌉} (cứ j nhịp thì 1 nhịp s10, nên tỉ lệ tại chỗ ≥ p), các nhịp còn lại s0; ở K5 thêm cỡ gom n cố định và giữ kết nối/`off` cố định; tiêu chí N_ok lớn nhất, hòa thì Ē nhỏ hơn | mạnh hơn TC3 (cho chọn cả tỉ lệ tại chỗ) để baseline không bị coi là yếu; không dùng thông tin lúc chạy |
| Fixed budget | DPP với E_b = b(0)/N_rem(0) giữ nguyên (K = ∞) | chỉ báo (§19, quyết định 1) |
| Neurosurgeon | argmin T̂ trên s0…s10 ở trạng thái radio của static-best, cộng mẫu tại chỗ đều để thỏa p | không xét pin |
| Heuristic chỉnh | deadline-greedy + p_fill: s10 khi s0 dự báo trễ hạn, ngoài ra s10 với xác suất p_fill, còn lại s0; trạng thái radio của static-best; p_fill chọn trên trace dev | chỉnh cùng trace dev với V |
| Oracle | biết trước tải, kênh, h(t), năng lượng thật; thư giãn Lagrange theo hai nhân tử (năng lượng, Y), mỗi nhịp argmin M·1{T > D} + T + μ·E + ν·1[gửi], μ, ν tìm bằng chia đôi | mốc trên tham khảo, không gọi là tối ưu chứng minh được |

Ablation và đối chứng (hướng bản 3 §3; TC3 §3):

| Biến thể | Định nghĩa | Vai trò |
|---|---|---|
| **Không hành động radio** | DPP giữ trạng thái radio của static-best suốt lượt (không epoch, không `off`) | **tiêu chí R1** |
| Hai điểm cắt | DPP chỉ với s ∈ {s0, s10}, cùng quyền chỉnh radio | báo chênh 11 điểm so với 2 điểm, CI95 ghép cặp, không ngưỡng |
| Z ≡ 0 | bỏ tín hiệu pin | chỉ báo (pin chỉ xả: chính sách tối ưu không phụ thuộc Z) |
| Bỏ q | q̂ ≡ 0 (vẫn tốn năng lượng nhận notify) | chỉ báo |
| Bỏ kênh | r̂ ≡ danh định | chỉ báo |
| p = 0 | bỏ Y | chỉ báo |

Không chạy Edgent, BottleNet++ (cần đổi kiến trúc); nêu ở Related Work.

## 11. Thông số chính và độ nhạy

Bộ thông số chính P\*: A-ecg; tải theo kịch bản; kênh C-static (early) hoặc trace thật (final); p = 0,25;
D = 500 ms; κ = 1,0; K = 100; W = 50; V theo §13; mã hóa lớp liên kết bật (final).

Độ nhạy (mỗi lần đổi một thông số, giữ P\*): p ∈ {0; 0,1; 0,25; 0,5; 0,75}; D ∈ {300, 400, 500, 700, 1000} ms;
κ; φ ∈ {0; 0,1; 0,2; 0,35; 0,5}; A ∈ {2; 4; 8} cm² (K4); D_r ∈ {5; 10; 30} s (K5); W ∈ {10, 50, 200};
K ∈ {10, 100, ∞}; E_dev ±15 % (R4); năng lượng theo trung bình phiên nhỏ nhất và lớn nhất; giá trị tạm ở §5.2
×{0,5; 1; 2}; V (lưới §13, chỉ báo trên eval).

## 12. Kịch bản (khai trước)

| Mã | Kịch bản | Định nghĩa | Vai trò |
|---|---|---|---|
| K1 | Tải bùng, tắc nghẽn | đợt ON làm q ≥ 8; trace phải có nhịp mà s0 trễ hạn; φ = 0,2 | **chính** |
| K2 | Kênh xấu dần | trace kênh xa dần/qua tường tới mất kết nối | phụ |
| K3 | Lệch tải | chỉnh V, p_fill và static-best ở φ = 0,2, đánh giá ở φ ∈ {0,1; 0,35} | phụ, kiểm độ bền |
| K4 | Thu năng lượng (mô phỏng) | §7.2, A = 4 cm² (quét 2; 8), tải như K1 | phụ (§19, quyết định 1) |
| K5 | Holter | D_r = 10 s, có gom nhịp và `off`; RR thật MIT-BIH; trace lặp theo seed, H = ∞ (chạy tới khi hết pin), b(0) như §7.1 | phụ; dùng cho R1 |

Kịch bản không tắc nghẽn (φ = 0, C-static) vẫn chạy và báo (kiểm S9).

## 13. Chọn V và tham số baseline

- Lưới V = 10^{0; 0,5; …; 6} µJ (13 điểm). Chỉ dùng trace dev (10 seed 1–10, thông số P\*, riêng từng kịch bản).
- Luật: V có N_ok trung bình lớn nhất; các V cách giá trị lớn nhất ≤ 0,5 % thì chọn V có Ē nhỏ nhất; còn hòa
  thì V nhỏ hơn. static-best, edge-only (trạng thái radio), heuristic (p_fill) chọn trên cùng 10 seed dev.
- Ghi V và tham số baseline vào manifest rồi mới chạy eval. Không chọn lại sau khi đã chạy eval.

## 14. Chỉ số và tiêu chí G5 v2

Chỉ số chính: **N_ok** = số nhịp xong với T ≤ D (K5: ≤ D_r) trước khi hết pin, trong cửa sổ H (độ dài trace eval).
Báo kèm σ = N_ok/N_arr, tỉ lệ trễ hạn, thời gian sống, T trung bình/p95/p99, Ē mỗi nhịp, tỉ lệ dùng từng hành
động và từng trạng thái radio, số lần đổi trạng thái, tỉ lệ tại chỗ thực, % Oracle, sai lệch (ΣÊ − ΣE)/ΣE.
Tiện ích: macro-F1 kỳ vọng theo tần suất dùng (early, ghi là xấp xỉ); macro-F1 thật từ dự đoán DPU từng nhịp
DS2 (final).

Seed eval: 30 seed (101–130). So sánh theo cặp cùng seed: d_X = (N_ok,DPP − N_ok,X)/N_ok,X.

- **N1 đạt** khi ở K1: mean d_static-best ≥ 10 % và cận dưới CI95 > 0, đồng thời DPP thỏa Y (§4) và tỉ lệ trễ
  hạn trên nhịp được phục vụ ≤ 5 %.
- **R1 đạt** khi mean d_không-hành-động-radio ≥ 5 % và cận dưới CI95 > 0 ở K1 hoặc ở K5; p của hai phép so này nằm
  trong họ Holm.
- Fixed budget, Z ≡ 0, bỏ q, bỏ kênh, p = 0, kịch bản phụ: báo đủ, không có ngưỡng.
- Câu cho abstract (khai trước): DPP so với static-best và so với baseline không hindsight mạnh nhất
  (N_ok lớn nhất trong edge-only, Neurosurgeon, heuristic chỉnh), kèm % Oracle.

Nhánh:
1. N1 và R1 cùng đạt, DPP cũng hơn baseline không hindsight mạnh nhất ở K3 → giữ cấu trúc bài, chọn tạp chí
   theo TC3 (TGCN nếu đạt rõ).
2. N1 đạt, R1 không đạt → bỏ luận điểm "hành động radio", giữ số đo radio ở phần mô hình E–T; tạp chí JSA → Access.
3. N1 < 10 % → Kế hoạch B (chỉ số suy luận mỗi lần sạc 8 giờ) hoặc T4 (bài đo đạc: LUT đo bằng phần cứng, sai
   số mô hình, vùng áp dụng). SV1 quyết trong tuần sau G5-final.
4. G5-early chỉ để phát hiện lỗi và chọn hướng; kết quả của bài là G5-final.

## 15. Thống kê

Giữ v1.1 §14: mean ± CI95 Student-t (n = 30); d_X theo cặp, Wilcoxon signed-rank chính xác, Holm–Bonferroni trên
họ so sánh DPP với mọi baseline và ablation theo N_ok, riêng từng kịch bản; tỉ lệ dùng Wilson; Cliff's δ ghép
cặp. Không bỏ seed. Seed lỗi do bug: sửa bug, chạy lại mọi seed của mọi phương pháp, giữ cả hai kết quả.

## 16. Kiểm tra đúng đắn (phải đạt trước khi đọc kết quả)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S1 | DPP với Z ≡ 0, Q_Y ≡ 0 so với argmin T̂ trên F (cùng c) | chuỗi a_n trùng |
| S2 | DPP với V = 10⁻⁹ khi Z > 0, Q_Y = 0 | chọn argmin Ê ở mọi nhịp đó |
| S3 | Bảo toàn năng lượng: Σ pha + nền + đổi trạng thái − Σ thu = b(0) − b(cuối) (tính cả phần thu bị bỏ khi đầy) | lệch tương đối ≤ 10⁻⁹ |
| S4 | Bất đẳng thức hàng đợi ảo cho Z và Q_Y theo từng epoch | đúng mọi epoch |
| S5 | Tất định: hai lần cùng seed | SHA-256 file kết quả trùng |
| S6 | Phát lại chu kỳ s0, s2, s10 đo ở `base` (q = 0) | Ê trung bình khớp E đo ≤ 5 % |
| S7 | Oracle so với mọi phương pháp không hindsight | N_ok,Oracle ≥ N_ok,X mọi seed; không đạt thì báo và tìm nguyên nhân |
| S8 | Controller float32 so với float64 | trùng ≥ 99,9 % số nhịp |
| S9 | φ = 0, C-static, Δ = 0,8 s | ghi lựa chọn của mọi phương pháp; kỳ vọng ít khác biệt |
| S10 | Tỉ lệ tại chỗ thực của DPP và mọi baseline ở mỗi p | ≥ p − 0,005 (không đạt thì đánh dấu theo §4) |

## 17. Đầu vào

| Đại lượng | Nguồn | G5-early | G5-final |
|---|---|---|---|
| t_dev, E_dev,on (s0–s10) | SV1 tuần 10 (đo lại khác ngày tuần 13, D0/D4) | có | có |
| E_tx,full, t_tx, P_conn, E_wait theo trạng thái c; E_link, t_link; E_sw; E_enc(S0c) | SV1 H5 | cần H5 | có (mã hóa bật, tuần 14–15) |
| E_enc(Rice) | SV1 tuần 14–15 | không | nếu có |
| t_edge(s, m), t_svc, t_rx | SV2 (H6, log KV260) | có cho s0 `raw`, s2; còn lại cần H6 | có |
| macro-F1 theo hành động | SV3 (DS1 val; DS2 10/12) | DS1 | DS2 |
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
  Y không che danh tính; Oracle là mốc Lagrange.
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
   mạnh nhất có hindsight (đã cho chọn cả tỉ lệ tại chỗ, §10). Nhóm không có pin hay pin mặt trời thật; cả hai
   là mô phỏng (đầu tài liệu, §7).
2. **κ chính = 1,0** (pin vừa đủ cho chính sách tham chiếu), dùng chung cho K1–K5; báo đủ đường theo κ.
3. **EnHANTs:** bản trang dự án là bản chính thức (SHA §7.3), trích DOI CC BY 4.0 + INFOCOM'11; so với bản
   DataPort không chặn khóa.
4. **Epoch radio W = 50 nhịp, luật `off` như §8.3**; E_link, t_link, E_sw là đầu vào từ H5, không phải định nghĩa.
   Thiếu H5 thì G5-early chạy với C = {`base`, `off`} (§17).
5. **Dạng định lý:** controller khóa như §8 (Z pin chỉ xả, Q_Y, epoch radio). Định lý cần xin thầy: cận O(1/V)
   cho hàm mục tiêu và cận O(V) cho Z, Q_Y với chi phí đổi radio theo epoch; không cần dạng pin có thu năng lượng
   (K4 là phụ). Dạng thầy đưa sau 13/12 chỉ dùng cho phần lý thuyết của bài, không đổi controller đã khóa.
6. **R1 xét ở K1 hoặc K5:** tác dụng của hành động radio dễ thấy nhất ở Holter (gom nhịp, tắt radio) nên K5 được
   tính, chạy tới khi hết pin (H = ∞); hai phép so nằm trong họ Holm.

### Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2-draft1 | 01/12/2026 | Nháp đầu theo hướng 19–20/11, biên bản TC3 27/11, R đóng 28/11 | thấy số tuần 9–11, Π DS1, pilot DPP, thống kê EnHANTs; chưa thấy H5, DS2, kết quả mô phỏng |
| v2-draft2 | 01/12/2026 | SV1 chốt 6 quyết định §19: K4 phụ, N1 so static-best ở K1, fixed budget chỉ báo, κ = 1,0, static-best mạnh hơn (chọn cả tỉ lệ tại chỗ, gom nhịp ở K5), W = 50, R1 ở K1 hoặc K5; pin và thu năng lượng chỉ là mô phỏng | như draft1 |
