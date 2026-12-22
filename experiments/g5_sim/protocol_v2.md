# Protocol mô phỏng G5 — v2 (ĐÃ KHÓA 22/12/2026)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2`. Người lập: SV1 (Lê Hải Châu); nháp 1–2 ngày 01/12/2026, nháp 3 ngày
03/12/2026 (sửa theo review của SV3 và review bước đầu của SV2, §20), nháp 4 tối 03/12/2026 (sau khi có số H5; R18 và
ba điểm soát của SV3, §21), nháp 5 ngày 17/12/2026 (§22: khai số DS2 đã biết, sửa mô hình năng lượng, bỏ P3 và K4, thêm
s10 INT8), nháp 6 ngày 20/12/2026 (§23: góp ý của SV3 cho nháp 5; in số DS2 của cả hai đường), nháp 7 ngày 21/12/2026 (§24: chốt các chỗ
chưa định nghĩa, góp ý của SV2). Bản `v2` = nháp 7 + sửa §0 (kết quả so hai
file dở, dòng G2, dẫn §24); không đổi định nghĩa, tiêu chí hay tham số nào.
Thẩm quyền: SV1 quyết theo ủy quyền của GVHD (05/11 và 25/11/2026).
Trạng thái: **ĐÃ KHÓA** ngày 22/12/2026, trước khi có LUT (I3 v1) và trước mọi lượt mô phỏng G5 trên số đo thật; SHA-256 ghi ở báo cáo
tuần 13. SV2, SV3 đã góp ý bằng văn bản đến 21/12. Sửa sau khi khóa theo §18. Hạn khóa cũ 13/12 đã
trễ; §0 ghi rõ trong thời gian đó nhóm đã thấy thêm số nào.

Bản này **thay** protocol v1.1 (`protocol_v1.md`, giữ nguyên làm lịch sử). Lý do: hướng xử lý chốt ngày
19–20/11 và biên bản TC3 ngày 27/11 đổi tập hành động, ràng buộc riêng tư, chỉ số và tiêu chí. Mục nào
của v1.1 còn dùng thì được chép lại ở đây; v2 không dẫn chiếu ngược sang v1.1 để định nghĩa.
Các mục mở của bản nháp 1 đã được SV1 chốt ngày 01/12 (§19).

**Pin chỉ là mô phỏng.** Nhóm không dùng pin thật. Dongle luôn được cấp 5 V qua VBUS (W9-D9). Pin là bộ đếm năng lượng
ảo, trừ theo năng lượng gross 5 V đo bằng PPK2. Bài phải ghi rõ điều này.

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
| Thống kê thô trace EnHANTs (draft4 §7.3): irradiance trung bình theo setup | tính ngày 01/12 | chỉ thống kê mô tả, chưa chạy mô phỏng |
| H6 của SV2 (tin 03/12): giải mã / tail / tổng ở q = 0, 200 lượt: S0c 32,75 / 49,85 / 82,74 ms; S1F 160,80 / 55,60 / 216,54 ms | tin SV2, chưa commit | chỉ đọc khi viết §5.1; chưa vào LUT |
| Bảng chi phí từng lớp bản 2 của SV3 (6 mô hình, phép chiếu có dải) | `dev/ml-sv3` `747bae8` | không đổi định nghĩa nào trong protocol |
| **Draft4:** H5 03/12 (PPK2, 14 trạng thái W11-D3 × 2 phiên, ECHO, S0C, RECONNECT; log KV260 của SV2) | `results/week12/device` | P_conn, E_tx,full, t_air,rt theo trạng thái; 2/11 lần đổi 1M → 2M không được cấp (R18, §3.2); chỉ dùng để sửa §3.2, §5.2 |
| **Draft4:** báo cáo SV2 tuần 12 (H6, H7) | `dev/edge-sv2` `99f9f05` | như dòng H6 ở trên, đã commit |
| **Draft5:** lượt DS2 chất lượng **đường CPU** (10/12): macro-F1 và CI95 của checkpoint A (FP32), của hai seed còn lại, của `int8_s0`…`int8_s9` và `s0c`, kết quả cổng của từng đường | `summary.json` của SV3, SHA-256 `5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78` | **SV1 và SV3 đã thấy**; xem đoạn dưới bảng |
| **Draft5:** chạy thử đường DPU trên DS1 validation (SV2, 09/12; SV1 và SV3 kiểm) | `dev/edge-sv2`, `dev/ml-sv3` | mức khớp nhãn DPU–CPU trên DS1; không có số DS2 |
| **Draft5:** lab A 11/12: E_dev của head gói A so với trọng số tuần 5, hai lượt đối chứng cùng ngày (D0a, D4, D0a2) | `results/week13/device/lab-a` | dùng cho R4 và §17 |
| **Draft5:** ước lượng năng lượng mỗi nhịp và điểm hòa vốn từ số tuần 9–12 (bài ICISN) | `results/week13/device/icisn-*` | phép tính trên số đã có, không có số đo mới |
| **Draft5:** phép chiếu s10 INT8 (2–3 chu kỳ/MAC, cùng công suất với head FP32) | tính ngày 17/12, chưa đo | lý do thêm s10 INT8 ở §3.1 |
| **Draft6:** toàn bộ `summary.json` của lượt DS2 đường CPU: ngoài macro-F1 còn accuracy, macro-F1 năm lớp, Se và +P của S và V, ma trận nhầm lẫn, cả hai dòng `test_main` và `test_aux22`, thống kê độ dài thân S0c trên DS2 | như dòng DS2 đường CPU | SV1 và SV3 từ 10/12 |
| **Draft6:** file DS2 theo từng nhịp: `predictions.csv` (nhãn và logits của 14 đường) | SHA-256 `dc691039…` | SV3 từ 10/12; SV1 từ 19/12, dùng để chọn 100 nhịp của bài kiểm nhãn trên dongle (G2) ngày 20/12 |
| **Draft6:** `s0c_stream.csv` (byte S0c từng nhịp, không có nhãn) | SHA-256 `0f81a125…` | SV3 từ 10/12; SV2 từ 16:36 ngày 10/12 (đầu vào của `dpu_s0c`) |
| **Draft6:** mảng đầu vào DS2 `test_aux22_X.npy`, `test_aux22_metadata.csv` | file cho phép 10/12 | SV2 từ 07/12 |
| **Draft6:** lượt DS2 chất lượng **đường DPU**: 11 file dự đoán, SHA-256 nộp đủ ngày 19/12 | hồ sơ của SV2 | SV2 có file từ lúc chạy; **SV1 đã thấy macro-F1 ngày 20/12, trước khi khóa** |
| **Bản khóa:** G2 ngày 22/12, 100 nhịp DS2 qua BLE thật: lượt chạy thử 10 vòng đầu, nhãn trùng DPU offline 100/100 | log của SV1, SV2, ngoài repo | chỉ kiểm khớp nhãn, không có macro-F1 hay năng lượng mới; lượt đủ 1100 chu kỳ đang chạy lúc khóa, chưa có kết quả |

**DS2 đã biết khi khóa.** Protocol này được khóa **sau khi** nhóm thấy số chất lượng DS2 của cả hai đường. Không chỉ số, ngưỡng,
cổng, seed, baseline, kịch bản hay dải quét nào được đổi vì các số đó; mọi thay đổi và căn cứ ở §22, §23 và §24. Riêng D7-1 (§24, giữ `rice` cùng với s0 `raw`) có dùng số DS2 và
được đánh dấu **[sau DS2]**. Luật lọc tiện
ích (§3.1) và các tiêu chí N1, R1 (§14.3) có trong draft1–draft4, commit `bb3dada` và `a8cf420`, đã ở `main` từ 21:36 ngày
03/12/2026 (merge `6d14e18`, PR #54), trước lượt DS2 đầu tiên bảy ngày.

Macro-F1 bốn lớp trên DS2 (`test_main`, 21 bản ghi, bỏ 202, 47.552 nhịp), CI95 bootstrap theo bệnh nhân (2000 lần). Ngưỡng
19/20 × macro-F1(A, FP32) = 0,36694:

| Hành động | Đường CPU | Cổng | Đường DPU | Cổng |
|---|---|---|---|---|
| s0 `raw` | 0,3864 [0,313; 0,460] | đạt | 0,3600 [0,284; 0,451] | **trượt** |
| s1 | 0,3865 [0,313; 0,460] | đạt | 0,3649 [0,291; 0,451] | **trượt** |
| s2 | 0,3861 [0,312; 0,460] | đạt | 0,3658 [0,291; 0,452] | **trượt** |
| s3 | 0,3862 [0,313; 0,460] | đạt | 0,3669 [0,286; 0,452] | **trượt** |
| s4 | 0,3863 [0,313; 0,460] | đạt | 0,3684 [0,288; 0,453] | đạt |
| s5 | 0,3861 [0,313; 0,460] | đạt | 0,3679 [0,287; 0,452] | đạt |
| s6 | 0,3862 [0,313; 0,460] | đạt | 0,3692 [0,288; 0,453] | đạt |
| s7 | 0,3864 [0,313; 0,460] | đạt | 0,3751 [0,297; 0,456] | đạt |
| s8 | 0,3862 [0,312; 0,460] | đạt | 0,3862 [0,312; 0,457] | đạt |
| s9 | 0,3864 [0,313; 0,460] | đạt | 0,3854 [0,312; 0,457] | đạt |
| s0 `s0c` | 0,3637 [0,291; 0,445] | **trượt** | 0,3549 [0,281; 0,445] | **trượt** |

Checkpoint A (FP32): 0,3863 [0,313; 0,460]; hai seed huấn luyện còn lại: 0,4377 [0,367; 0,503] và 0,5121 [0,448; 0,551]. Seed A được chọn trên DS1
validation và không chọn lại.

Hệ quả theo đúng luật đã viết ở §3.1 (G5-final xét đường DPU): s1, s2, s3 và `s0c` ra khỏi tập hành động; s4…s9 ở lại; s0
`raw` trượt nhưng vẫn giữ, bị đánh dấu ở mọi kết quả và nêu ở Limitations. Cùng tensor cắt INT8 mà tail FP32 trên CPU thì s0…s9 đều qua,
nên phần tụt đến từ tail lượng tử trên DPU. Không sửa tail, không lượng tử lại và không chạy lại sau khi thấy số này.

**Ai biết số DS2 đường CPU, từ khi nào.**
- SV1 và SV3: từ 10/12. GVHD: muộn nhất 15/12, qua bản nháp bài hội nghị.
- SV2: từ khoảng 15:58 ngày 11/12, qua một tin của SV3 có macro-F1 đường CPU. Tin này trái thứ tự đã ký ngày 10/12 (SV2 chỉ nhận số
  đường CPU sau khi nộp đủ 11 SHA). SV2 khai (21/12): biết con số 0,386 từ 12/12, và biết `s0c` trượt cổng ở đường CPU từ 15/12,
  qua tin của SV1.
- Vì vậy **không gọi lượt DPU là mù**. Script chấm, xmodel, dữ liệu vào và ngưỡng đã khóa SHA từ 10/12, trước khi SV2 biết số nào; riêng
  runner có thay đổi, xem dưới.

**Lượt DPU đã chạy thế nào** (giờ Việt Nam, theo receipt của SV2):

| Đường | Chạy | Runner | So với tin 15:58 ngày 11/12 |
|---|---|---|---|
| s0 | 11/12, 12:57–13:42 | `46001ae2…` | xong trước |
| s1, s2 | 17/12, 14:43–17:00 | `46001ae2…` | sau |
| s3…s9 | 19/12, 09:25–13:35 | `46001ae2…` | sau |
| `s0c` | 19/12, 14:13–15:22 | `cb62055c…` (bản đã ký) | sau |

Sai khác so với file cho phép ngày 10/12:
1. s0…s9 chạy bằng runner `46001ae2…` thay cho `cb62055c…`. Bản này chỉ thêm tùy chọn chạy từng điểm cắt (`--splits`) và các trường của
   receipt.
2. Điều kiện dùng runner mới là chạy lại DS1 validation **trước** lượt DS2. Thực tế việc này làm **sau**, 15:23–16:57 ngày 19/12; 11/11
   file trùng từng byte với lượt thử 09/12.
3. Hai lượt bị ngắt rồi chạy lại từ đầu mà không báo trước: s0 được dừng chủ động ở 5.098 nhịp (12:56 ngày 11/12), s1 ngừng ở
   43.977 nhịp (14:54 ngày 11/12) vì SV2 tắt board. Không coi là lỗi kỹ thuật. Kết quả chỉ được nhận nếu hai file dở trùng
   từng byte với phần đầu của file cuối. **Đã so ngày 22/12: trùng cả hai.** SV2 gửi số byte và SHA-256 của file dở; SV1 tính trên phần
   đầu cùng độ dài của file cuối: s0 269.345 byte `cb85646f56ac4332…`, s1 2.359.758 byte `e1c4ccec0fb8d3a3…`.

**Chưa thấy:** macro-F1 của `s10-int8` trên cả DS1 validation (chạy sau khi khóa) và DS2; mọi số riêng tư trên DS2; trace tải và
trace kênh của SV2; năng lượng và thời gian đo của s10 INT8 và của bộ mã Rice; chu kỳ suy luận thật ở trạng thái khác `base`; chi phí
mã hóa lớp liên kết; chi phí controller trên dongle; mọi kết quả mô phỏng theo protocol này trên số đo thật.

## 1. Thay đổi so với v1.1

| Mục | v1.1 | v2 | Căn cứ |
|---|---|---|---|
| Hành động | (s, ρ), s ∈ {0, 2, s_m, 10}, ρ ∈ {ρ0, ρ1, ρ2} | (s, payload, trạng thái radio), s ∈ {s0…s10}; không có ρ; s10 có bản FP32 và INT8 (draft5) | hướng 19/11; R đóng 28/11; §22 |
| Riêng tư | lọc Π(s, ρ) ≥ Π_min | ràng buộc trung bình Y dạng đếm: tỉ lệ nhịp xử lý hoàn toàn tại chỗ ≥ p | TC3 §2; threat model SV3 bản 5 |
| Pin | chỉ xả, b(0) theo κ | chỉ xả; thu năng lượng (K4) có trong draft1–4, bỏ ở draft5 | TC3 §3; §22 |
| Hàng đợi edge | tối đa 8 job nền | không giới hạn; t_wait theo mô hình đo | R14 |
| Kịch bản chính | E7, P\* | K1 tải bùng (chốt 01/12, §19) | TC3 §3 |
| Hàm mục tiêu DPP | Z (µJ) nhân Ê (µJ) | Z̃ và Ê chuẩn hóa theo ngân sách E_b, V không thứ nguyên (§8) | review SV3 A2 |
| Tiêu chí | N1 (fixed budget ≥ 10 %), N2 (depth-only ≥ 5 %) | N1 v2: ≥ 10 % so với static-best ở K1, CI95 và Wilcoxon–Holm; fixed budget chỉ báo; R1: "không hành động radio" kém ≥ 5 % ở K1 hoặc K5 (chốt 01/12, §19) | TC3 §3; hướng bản 3 §3; §20 |
| Baseline | Neurosurgeon, energy-greedy, battery-weighted… | static-best vét cạn (mọi điểm cắt, tỉ lệ tại chỗ, gom nhịp), Neurosurgeon-E, heuristic chỉnh cùng trace dev, 2 điểm cắt; bỏ battery-weighted | TC3 §2; hướng bản 3 §3; §20 |

## 2. Ký hiệu và đơn vị

| Ký hiệu | Nghĩa | Đơn vị |
|---|---|---|
| n | chỉ số nhịp (một lần suy luận) | — |
| τ_n, Δ_n | thời điểm nhịp n đến, Δ_n = τ_{n+1} − τ_n | s |
| s ∈ {0, …, 10} | điểm cắt; s10 = chạy hết tại chỗ, không gửi dữ liệu nhịp | — |
| m | payload của nhịp gửi ở s0: `raw`, `rice` (S0 Rice không mất), `s0c` (S0c v1) | — |
| c ∈ C | trạng thái radio: (PHY, k, L, độ dài gói) hoặc `off` | — |
| a = (s, m, c) | hành động | — |
| B(a) | số byte **cả khung** I1 v2 của nhịp: 68 + 8C + C·L (tensor C kênh, dài L); s0 `raw` 436, s9 356; `rice`, `s0c`: 76 + thân Rice của từng nhịp, `rice` không quá 436; gom n nhịp: 68 + 8n + tổng payload (I1 v2 r1) | B |
| C(a, c) | năng lượng gửi và chờ của một nhịp, phần trên mức giữ kết nối, khi hàng đợi trống (§5.2) | µJ |
| M(B, c) | như C, đo bằng ECHO-ACK của H5 với khung B byte ở trạng thái c | µJ |
| q(t), q̂ | số job **đang chờ** ở edge (không gồm job đang chạy) / giá trị thiết bị nhận gần nhất | job |
| b(t), b_max | năng lượng pin còn lại, dung lượng | µJ |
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

- s0 với m ∈ M = {`raw`, `rice`, `s0c`}. `rice` chỉ vào M nếu đến **hết 03/01/2027** bộ mã trên dongle khớp golden từng
  byte và có số đo E_enc, t_enc (hạn cũ của draft1–4: hết tuần 15, 27/12). `rice` không mất nên macro-F1 và Π của nó lấy
  đúng dòng của `raw`; vì cùng dự đoán nên ngoại lệ "vẫn giữ" và đánh dấu của `raw` ở gạch đầu dòng sau áp cho cả `rice`
  **[sau DS2]** (§24). Mọi kết quả chính báo thêm một bản không có `rice`. `s0c` chỉ vào M nếu qua cổng tiện ích ở dưới.
- **s0 `raw` luôn có trong tập hành động** (là hành động gửi đầu vào chung của mọi phương pháp). Nếu nó trượt cổng
  tiện ích thì vẫn giữ, báo, đánh dấu mọi kết quả và ghi ở Limitations; không đổi tập hành động.
- s1…s9 gửi tensor INT8 theo I1 v2 (payload nguyên, không nén).
- s10 không gửi gì. Nhãn dùng tại chỗ. s10 có hai bản cài đặt: `s10-fp32` (head FP32 hiện có) và `s10-int8` (cùng
  checkpoint A, lượng tử sau huấn luyện, hiệu chuẩn chỉ bằng DS1 train, chạy bằng CMSIS-NN). **Mỗi lượt mô phỏng chỉ dùng
  một bản**; hai bản không bao giờ cùng nằm trong một tập hành động.
  - **Cấu hình chính của G5-final** dùng `s10-int8` nếu đến hết 10/01/2027 đủ cả bốn điều kiện: (1) trên dongle khớp bản
    tham chiếu số nguyên từng byte; (2) qua lọc tiện ích trên DS1 validation và trên DS2; (3) có E_dev đo ở ít nhất hai
    phiên hợp lệ; (4) có t_dev cùng các phiên đó. Thiếu một điều kiện thì cấu hình chính dùng `s10-fp32`.
  - SV1 ghi quyết định này vào manifest **trước** lượt G5-final, chỉ căn cứ bốn điều kiện trên. N1 và R1 xét ở cấu hình
    chính. Cấu hình còn lại, nếu có số đo, chạy đủ và báo đủ, không ngưỡng.
  - Dự đoán DS2 của `s10-int8` lấy một lần trong lượt DS2 riêng tư (khóa plan 03/01, chạy 05/01/2027) bằng bản tham chiếu
    số nguyên. Sau lượt đó DS2 đóng hẳn.
  - Head của s1…s9 vẫn là FP32. Ở cấu hình INT8, điều này bất lợi cho điểm giữa, nên có một dòng độ nhạy riêng (§11).
- (s1, `p3`) của draft1–4 đã bỏ: cổng K đóng ngày 17/12 (§22).

**Lọc tiện ích**, trước mọi lượt chạy. Ngưỡng F1_min = 19/20 × macro-F1(A, FP32) trên cùng tập, tính bằng
`Fraction` (không dùng số đã làm tròn 0,5398). Mỗi hành động được chấm trên **đường dự đoán của chính nó** (§14.1).

- G5-early: tập DS1 validation, **dòng `validation_all`** (9.523 nhịp, 4 bệnh nhân) cho mọi hành động; ngưỡng =
  19/20 × 11488986689/20219195700 ≈ 0,539811. `s10-int8` chấm theo plan của SV3 `ml/configs/s10_int8_ptq_plan_v1.json`
  (SHA-256 `fe4a33f94357a160bd26b9e1ba715c0c9908e2ea75b0705c22270b4946d44480`), cùng dòng và cùng ngưỡng. Cấu hình `s10-fp32`; thêm `s10-int8` nếu đã có số đo. Thiếu đường DPU thì s1–s9 dùng
  `INT8_ref` (head FP32, biên INT8 + scale FP16, tail FP32 trên CPU), s0 `raw` dùng FP32; ghi rõ đường đã dùng.
- G5-final: tập DS2 (21 bản ghi, bỏ 202), đường DPU từ lượt DS2 chất lượng theo file cho phép ngày 10/12; `s10-int8` lấy
  từ lượt DS2 riêng tư. Luật lọc giữ nguyên từ draft3 cho mọi hành động.

Hành động trượt thì loại và ghi lý do (trừ s0 `raw` và `rice`, xem trên). macro-F1 là macro-F1 bốn lớp N, S, V, F
(số chính của M1 v4).

### 3.2 Trạng thái radio

C = các trạng thái W11-D3 mà central cấp được và được đo hợp lệ ở H5 (luật W11-D8), trừ `tx-8` (công suất
phát −8 dBm chỉ báo, không vào tập hành động). Khối nào central từ chối hoặc phiên không hợp lệ thì loại,
không sửa plan. Thêm:

- `off`: ngắt kết nối, radio tắt; quay lại bất kỳ trạng thái kết nối nào phải trả chi phí RECONNECT đo ở H5
  (t_link, E_link). Ở `off` chỉ chọn được s10. H4 cho t_link ≈ 6 s > D, nên ngoài K5 thì `off` chỉ có ích khi
  có một chuỗi dài nhịp tại chỗ liên tiếp.
- **Gom nhịp** (chỉ K5): đệm n nhịp rồi gửi một lượt ở s0 với payload m; n do controller chọn sao cho mọi nhịp
  trong lượt xong trước hạn D_r của chính nó. n ≤ 16 (trần payload 5.760 B của I1 v2 r1). Cả lượt là một request, một job ở
  edge và một câu trả lời; thời gian phục vụ của lượt = t_switch + n·t_edge. Đây là **cận trên**: phần cố định của mỗi request bị tính n
  lần. Hệ số chặn hồi quy của t_edge tuần 10 là 4,9 ms (theo độ dài khung) đến 7,7 ms (theo payload), nên phần dư là 73–115 ms
  ở n = 16, bất lợi cho gom nhịp. Lab C đo được một lượt gom thật thì chỉ báo kèm, không thay công thức.

Ở trạng thái có L > 0, latency **giữ nguyên trong lúc chờ kết quả** (biến thể ECHO-ACK thường của H5, không dùng biến thể
tắt latency trong WAIT), nên công suất nền lúc chờ vẫn là P_conn(c).

Đổi trạng thái radio chỉ được làm ở **biên epoch radio** (§8.3), chi phí đổi (connection parameter update,
PHY update) lấy số đo H5. Thiếu số đo thì dùng giá trị tạm khai ở §5 và có quét.

**Đổi PHY có thể thất bại (R18, draft4).** Ở H5, thiết bị xin đổi PHY (`bt_conn_le_phy_update` trả 0) nhưng trong
8 s không có LE PHY Update Complete ở 2/11 lần xin 1M → 2M trên 4 phiên PPK2 (0/24 lần đổi PHY khác: 2M → Coded,
Coded → 2M, 2M → 1M, 1M → Coded); central không gửi lệnh PHY nào (btsnoop KV260), nguyên nhân gốc chưa rõ. Mô phỏng:
- Mỗi lần đổi ở biên epoch có đổi PHY 1M → 2M thất bại với xác suất p_fail = 2/11 (Wilson CI95 0,05–0,48), rút từ
  luồng ngẫu nhiên riêng của seed; các kiểu đổi PHY khác p_fail = 0. Quét p_fail ∈ {0; 2/11; 0,5}.
- Controller xin đổi PHY **trước** và chỉ xin tham số kết nối sau khi PHY đã đổi. Quá 8 s không có PHY Update Complete thì
  không xin tham số: thiết bị ở nguyên trạng thái cũ cả epoch và thử lại ở biên epoch kế tiếp, nên trạng thái luôn thuộc C.
  Firmware H5 xin theo thứ tự ngược lại, nên p_fail = 2/11 là giả định cho thứ tự mới; đếm lại ở lab C.
- Lần thất bại trả E_sw(c'), t_sw(c') như một lần đổi thành công (cận trên), rồi P_conn của trạng thái cũ. Hai lần thất bại ở H5 tốn
  14,3 và 15,4 mJ trong 8 s; P_conn của trạng thái cũ (1M, 15 ms) × 8 s = 14,8 mJ.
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
- t_tx(B, c): cửa sổ marker D2, từ lúc bắt đầu gửi tới khi gói cuối vào bộ đệm của controller. Ở `base`: số đo tuần 10
  theo từng s. Ở trạng thái khác: số đo `base` cộng hiệu t_tx của ECHO H5 giữa hai trạng thái, cùng cách nội suy theo cỡ
  khung như M(B, c) ở §5.2. Kênh xấu: xem cuối §5.2.
- t_q,n: từ lúc KV260 nhận đủ request (t_req_done) tới lúc job bắt đầu được phục vụ. Do mô phỏng sự kiện tính, hàng
  FIFO **không giới hạn** (R14). Kiểm mô hình bằng hồi quy tuần 10: t_wait = 103 + 51,7·q ms. q tuần 10 =
  `queue_length_jobs` − 1; `edge/server/week9/queue_sim.py` chỉ đếm job đang chờ và giữ job đang chạy ở `active_job`, nên
  số này khớp định nghĩa ở §2 (t_q đo = 1,4 … 8,4 lần t_svc khi q = 1 … 8).
- t_switch,n: từ lúc bắt đầu phục vụ tới khi xmodel sẵn sàng, chỉ khi xmodel khác của job trước trên DPU; không đổi
  thì bằng 0 (SV2). G5-early dùng 0,355 ms (tuần 10, 1.801 lượt, chỉ gồm các cặp split kề nhau); G5-final dùng số đo lại sau khi khóa edge,
  có thêm cặp giữa xmodel của job nền và xmodel của thiết bị.
- t_edge(s, m) = t_decode(m) + t_tail(s) (+ khoảng hở nhỏ, ghi trong I3): từ khi xmodel sẵn sàng tới khi có kết
  quả (t_result). Số đo của SV2 (H6, log KV260), đúng bản triển khai lúc đo.
- t_air,rt(c) = t_D3 − (t_result − t_req_done)_KV260, ghép theo `request_id`; t_D3 là cửa sổ marker D3 trên dongle
  (từ cuối D2 tới khi parse xong phản hồi). Gồm đuôi uplink (event dữ liệu cuối, ≤ k), xử lý stack, đóng gói kết
  quả và chờ downlink (phụ thuộc k và L). Nguồn, theo thứ tự ưu tiên (draft5):
  1. Trạng thái có chu kỳ suy luận thật (`base` ở tuần 10; các ô của lab C, §17): t_wait − t_edge đo trong chính chu kỳ đó,
     theo từng hành động.
  2. Trạng thái còn lại: ECHO ack của H5, cộng thêm L·k khi L > 0 (ECHO được trả lời sau 0,5 ms nên chưa thấy phần thiết bị
     bỏ qua event trong lúc chờ lâu). Đây là **cận trên**: ECHO đã tính trọn một k cho downlink, còn kết quả thật về ở event
     đầu tiên sau t_result.
  Phép kiểm ECHO khai ở draft3 (lệch > max(1 ms; 5 %) thì đo thêm) đã chạy ở `base` và **không đạt**: ở s0, chu kỳ thật cho
  23,7 ms còn ECHO cho 21,2 ms; theo s từ 11 đến 24 ms (`draft5_energy_check.py`). Vì vậy lab C đo chu kỳ thật ở k100, L9 và
  Coded k30. Với T tổng ở `base`, cộng t_edge và t_air,rt của ECHO lệch −3 … +13 % so với t_wait đo.
- Job nền: thời gian phục vụ t_svc = t_switch + t_edge của job nền (SV2).
- s10: T_n = t_wait,dev,n + t_ctrl + t_dev(10).
- K5: hạn của từng nhịp là D_r tính từ τ của nhịp đó.

### 5.2 Năng lượng (viết lại ở draft5)

Tách phần năng lượng của nhịp **trên mức giữ kết nối** khỏi nền, để không phần nào được tính hai lần:

E_n(a) = E_ctrl + E_dev(s, c) + E_enc(m) + C(a, c) + δ_w·(t_q + t_switch)

E_nền = P_conn(c) × (thời gian còn kết nối nằm ngoài cửa sổ ctrl, head và enc: lúc gửi, lúc chờ, lúc nghỉ)

- **C(a, c)** = E_tx,D2 + E_wait,D3 − P_conn(c)·(t_tx,D2 + t_wait,D3), lấy từ chu kỳ có hàng đợi trống:
  1. **Đo trực tiếp** ở chu kỳ suy luận thật, ≥ 2 phiên hợp lệ: s0 `raw`, s1…s9 ở `base` (tuần 10, B1/B2); các ô của lab C.
     Payload có độ dài đổi theo nhịp (`rice`, `s0c`) thì cộng thêm M(B_n, c) − M(B̄, c), với B̄ là độ dài trung bình lúc đo.
  2. **Ước lượng** cho ô còn lại: C(a, c) = M(B(a), c) + ε_a + ε_c.
     ε_a = C(a, `base`) − M(B(a), `base`) là phần riêng của hành động (−51 … +31 µJ ở s0–s9); `rice`, `s0c` chưa đo trực tiếp
     và lượt gom nhịp của K5 (B = độ dài của khung gom, §2) dùng ε của s0 `raw`. ε_c = C(s0 `raw`, c) − M(436, c) − ε của s0
     `raw`, chỉ có ở trạng thái lab C đã đo s0 `raw`; trạng thái khác ε_c = 0.
- **M(B, c)** = năng lượng ECHO-ACK của H5 trên mức giữ kết nối (cột `E_op_marg` của `echo_cells.csv`), theo **độ dài cả
  khung**. Giữa hai cỡ đã đo kề nhau thì nội suy tuyến tính; ngoài dải 64–4096 B thì kéo dài đoạn cuối (s1, s3, s5 và lượt
  gom dài của K5; báo tỉ lệ lượt dùng ngoại suy). CI95 của các ô 112, 233 và 436 B là 1–14 % (n = 12), nên hiệu giữa
  `rice` và `raw` ở PHY 2M chỉ là ước lượng tới khi lab C đo trực tiếp. Khung một event cũng tính theo byte như vậy; bỏ câu của draft4 "không
  dùng 0,24 µJ/B cho payload một event" (§22).
- **δ_w** = 0,125 mW: độ dốc của E_wait theo t_wait (1,699 mW, tuần 10, A1/A2) trừ P_conn cùng phiên (1,574 mW). Chỉ đo ở
  `base` và s2, dùng chung cho mọi trạng thái và hành động; quét {0; δ_w; 2δ_w}.
- **E_dev(s, c)** là năng lượng cả cửa sổ head nên **đã gồm** phần giữ kết nối trong lúc chạy head; không cộng thêm
  P_conn·t_dev. Đo được ở `off` (tuần 9) và ở `base` (tuần 10). Trạng thái khác: nội suy tuyến tính giữa hai điểm đó theo
  P_conn(c) − P_off. Ô nào lab C đo trực tiếp thì dùng số đo. t_dev coi như không đổi theo c.
- **Ở `off`**: nền là P_off (tuần 9, 25,4 µA × 5 V). Vào lại kết nối trả E_link, t_link.
- **Đang kết nối lại:** thiết bị chỉ chọn được s10 và vẫn xử lý nhịp bình thường. Nền là E_link/t_link; mỗi nhịp s10 cộng E_ctrl +
  E_dev(s10, `off`) − P_off·(t_ctrl + t_dev), để không tính nền hai lần. Bỏ qua việc CPU phải chia cho BLE và head. E_link, t_link của H5 đã
  gồm phần đưa kết nối về `base`; đích c ≠ `base` thì trả thêm E_sw(c), t_sw(c), trong lúc đó vẫn chỉ chọn được s10. Không áp p_fail cho lần
  kết nối lại (16/16 lần ở H5 thành công).
- **Đổi trạng thái radio** (nguồn H5, `results/week12/device/summary`): E_sw(c → c'), t_sw = năng lượng và thời gian của op
  STATE vào c' (theo trạng thái đích; hai phiên). E_link, t_link = cửa sổ op RECONNECT (6,5 mJ; 6,1 s, gồm cả thời gian chờ
  của firmware sau khi kết nối lại; quét ×{0,5; 1}).
- **Mã hóa lớp liên kết** (G5-final): C(a, c) cộng ΔC_sec(a), P_conn(c) cộng ΔP_sec, là hiệu bật trừ tắt đo ở lab C với s0
  `raw` và s2, ở `base` và k100; hành động khác nội suy theo số gói lớp liên kết. Đến hết 05/01/2027 mà ghép đôi chưa chạy
  được thì G5-final dùng số không mã hóa, ghi rõ ở bài và ở Limitations.
- Năng lượng nhận gói trạng thái mỗi 500 ms (ΔP_st(c)): cộng vào P_conn(c) của mọi phương pháp. Lab C đo ở `base` và k100; trạng
  thái khác lấy năng lượng mỗi gói của ô đo gần hơn về P_conn. Chưa có số đo (G5-early) thì bằng 0.
- **Kênh xấu** (K2, trace thật; draft4 chưa định nghĩa phần năng lượng): gọi g ∈ [0; 1] là goodput của từng ô 100 ms chia cho trung
  bình cả trace đứng yên 1 m, lớn hơn 1 thì lấy 1. Trace đo ở `base`, thiết bị luôn có dữ liệu chờ gửi trong suốt trace. Khung B byte tính như B/g byte ở cả t_tx và M(·, c). g áp như nhau cho mọi trạng thái vì
  không có trace riêng theo PHY, nên mô phỏng **không** tính lợi thế tầm xa của Coded hay 1M; ghi ở Limitations. g = 0 là
  mất kết nối: khung gửi lại từ đầu sau khi kênh trở lại, quá 5 s thì tính là lỗi (§6).

**Vì sao đổi công thức.** Draft4 cộng E_tx,full của TC5 (năng lượng tới hết event dữ liệu cuối) với E_wait = 115 µJ +
1,70 µJ/ms·t_wait. Marker D2 tắt trước khi event cuối phát xong, nên event đó (74–113 µJ) nằm trong cả hai số hạng. So với
chu kỳ đo ở tuần 10, công thức draft4 cho s0 cao hơn **34 %** (dùng điểm TC5) đến **56 %** (dùng đường 113 + 0,236 µJ/B); các
s khác cao hơn 1–6 %. Sai số này làm s0 đắt giả so với s10. Phép kiểm S6 sẽ bắt được lỗi, nhưng sửa trước khi khóa.

**Kiểm công thức mới** (`experiments/g5_sim/draft5_energy_check.py`, chỉ đọc số đã commit):
- M(B, `base`) đo ở H5 ngày 03/12 và C(s, `base`) đo ở tuần 10 ngày 19/11 là hai phép đo độc lập về ngày và firmware. Thay C
  bằng M thì năng lượng cả chu kỳ lệch **không quá 1,5 %** ở cả mười điểm cắt (−1,5 … +0,7 %).
- Vì vậy chênh lệch mức giữa ECHO và chu kỳ suy luận (R19, draft4) không còn khi tính theo phần trên mức giữ kết nối và theo
  độ dài khung.
- Khi có hàng đợi (A1/A2, s2; ba mức tải, q trung bình 0; 1,0; 6,9), E_wait của s2 ở B1/B2 cộng P_conn × thời gian chờ thêm
  và δ_w·t_q cao hơn số đo 1,1 %; 1,7 %; 0,8 %. δ_w fit từ chính hai phiên này nên đây là phép kiểm nhất quán, không phải
  kiểm độc lập.

Không có số đo cho một số hạng thì không dùng hành động hay trạng thái cần nó (§17), trừ hai giá trị tạm: E_ctrl, t_ctrl của
controller = 0 tới khi đo bản C trên dongle (E_ctrl đóng khung của firmware tuần 10 vẫn tính).

**Nhãn của nhịp tại chỗ** dùng ngay trên thiết bị; cấu hình chính không tính năng lượng gửi nhãn. Dòng độ nhạy (§11): mỗi
T_lab thiết bị gửi gộp nhãn một lần; đang `off` thì trả E_link mỗi lần (6,5 mJ, tức ≈ 0,09 mJ mỗi nhịp khi T_lab = 60 s và
Δ = 0,8 s), đang kết nối thì trả M(64 B, c).

### 5.3 Năng lượng thật và năng lượng controller ước lượng

Giữ cách của v1.1: năng lượng thật lấy mẫu lại từ các chu kỳ đo của đúng cấu hình (mỗi seed gán ngẫu nhiên
một phiên đo cho mỗi cấu hình để giữ lệch phiên); controller chỉ dùng giá trị LUT gộp phiên. Pha chỉ có hồi
quy thì lấy giá trị hồi quy cộng phần dư lấy mẫu lại. Ô C(a, c) ước lượng (cách 2 của §5.2) thì lấy mẫu lại phần
dư của chu kỳ `base` cùng hành động (hành động chưa đo: của s0 `raw`) rồi cộng giá trị ước lượng. Độ nhạy E_dev ±15 %
(R4) nằm ở §11.

## 6. Mô phỏng hệ thống

Giữ khung v1.1 §5 (sự kiện rời rạc, đồng hồ ms float64), với các thay đổi:

- Hàng đợi edge FIFO một server, **không giới hạn** job nền (R14). Job nền đến theo trace tải (§9); thời gian
  phục vụ lấy mẫu lại từ log t_svc của SV2. Request của thiết bị luôn được nhận. Trace thật của SV2 ghi giới hạn
  hàng đợi và số job bị drop (nếu có); mô phỏng không drop.
- q, cờ có job đang chạy và t_svc (trung bình 32 job nền xong gần nhất) được gửi kèm gói kết quả, chụp ngay trước khi đóng
  gói. Khi không có suy luận, edge gửi gói trạng thái mỗi 500 ms; KV260 là central nên gói này là lệnh ghi xuống thiết bị, không
  phải notify (I1 v2 r1 §4–5). q̂ là giá
  trị gần nhất thiết bị **thực sự nhận được**; tuổi tính từ lúc nhận. Độ trễ từ lúc edge tạo gói tới lúc thiết bị nhận phân bố
  đều trong [0; (L+1)·k], rút độc lập cho từng gói từ luồng ngẫu nhiên riêng của seed; gói chưa tới mà mất kết nối thì bỏ. Ở
  `off` và trong lúc đang kết nối lại (t_link) thiết bị không nhận gì: q̂ giữ giá trị cũ, tuổi vẫn tăng. q̂ chỉ bị đánh dấu
  stale khi tuổi quá một epoch, nên riêng một lần kết nối lại (≈ 6,1 s, kể cả lần kết nối để gửi nhãn ở §11) chưa làm q̂
  stale.
- Hết pin (b ≤ 0) thì dừng phục vụ. Nhịp đến sau đó tính là không phục vụ.
- Thời gian chờ phản hồi tối đa 5 s; quá hạn tính là lỗi, vẫn trừ năng lượng chờ.

## 7. Pin

### 7.1 Pin chỉ xả

b(0) = κ·N_arr·Ē_ref. Ē_ref là năng lượng trung bình mỗi nhịp (gồm nghỉ) của chính sách tham chiếu cố định
"s0 `raw` ở trạng thái `base`, nhịp tại chỗ (s10) theo bộ sinh G(0,25) của §10.1", chạy không giới hạn pin trên
chính trace đó. Ē_ref tính **một lần ở p = 0,25** (p của P\*) và giữ nguyên khi quét p, để đường "giá năng lượng
của riêng tư theo p" không lẫn tác động của b(0). Chính sách này không có tham số chọn, nên b(0) không phụ thuộc
phương pháp nào được đánh giá. Mỗi cấu hình s10 (§3.1) tính Ē_ref riêng bằng s10 của chính nó, nên N_ok của hai cấu hình
không so trực tiếp với nhau.
κ chính 1,0: pin vừa đủ cho chính sách tham chiếu đi hết H, nên ràng buộc năng lượng có tác dụng. Với κ lớn
thì không phương pháp nào hết pin và bài toán chỉ còn là độ trễ. Quét κ ∈ {0,6; 0,8; 0,9; 1,0; 1,1; 1,2; 1,5; 2,0}
và báo đủ đường theo κ. Đọc b(t) như fuel gauge, lượng tử hóa 1 % của b(0). Tải ngoài mô hình u: chính u = 0,
quét u ∈ {0; 0,05; 0,1; 0,2} × E_b(0)/Δ̄, công suất ngẫu nhiên đổi mỗi 10 phút trong [0, 2u].
Bài kèm quy đổi b(0) sang mAh ở 3,7 V cho một trace điển hình, chỉ để minh họa.

Lượt trên phần cứng (tuần 18–19): b(t) là pin ảo trong firmware controller, trừ theo Ê (LUT) sau mỗi nhịp.
Năng lượng thật lấy từ PPK2 (5 V) của cùng lượt chạy và được so offline với Σ Ê (báo như sai lệch N3).

### 7.2 Kịch bản thu năng lượng K4: đã bỏ (draft5)

K4 (pin mặt trời trong nhà, trace EnHANTs) là kịch bản phụ của draft1–4. Draft5 bỏ, **chưa chạy mô phỏng nào**. Lý do:
thống kê mô tả ngày 01/12 cho thấy ở A = 4 cm², η = 10 %, công suất thu trung vị theo setup là 6–409 µW, chỉ bù ≈ 0,2–11 %
mức tiêu thụ tối thiểu ≈ 3,6 mW (s0 `raw` giữ kết nối và p = 0,25, số tuần 10), nên K4 gần như trùng pin chỉ xả; và nhóm
cần thời gian cho K1. K4 chưa bao giờ có ngưỡng. Bài không nêu kết quả về thu năng lượng. Định nghĩa đầy đủ, SHA-256 của
các file trace và giả thuyết khai trước nằm ở draft4 §7.2–7.3 (commit `a8cf420`).

## 8. Controller đề xuất (DPP v2)

### 8.1 Hàng đợi ảo

- Ngân sách mỗi nhịp, pin chỉ xả (giữ v1.1): E_b = b̂(t)/N_rem(t), tính lại mỗi K nhịp.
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
    với mỗi a ∈ A_c: tính T̂(a), Ê(a) từ LUT, q̂, Δ̄
    F ← {a ∈ A_c : T̂(a) ≤ D}
    nếu F rỗng: a_n ← argmin_{a ∈ A_c} T̂(a), ghi "dự báo trễ hạn", đếm nhịp
    ngược lại:  a_n ← argmin_{a ∈ F} V·T̂(a)/D + Z̃·Ê(a)/E_b + Q_Y·1[a gửi dữ liệu]
    thực thi; cập nhật Z̃, Q_Y, q̂, r̂
```

- Mọi hạng của hàm mục tiêu không thứ nguyên; V không thứ nguyên.
- **Dự báo**, dùng chung cho mọi phương pháp:
  - T̂(a) = t_wait,dev + t_ctrl + t_dev(s) + t_enc(m) + t_tx(B(a)/r̂, c) + t̂_q + t_switch + t_edge(s, m) + t_air,rt(c), với
    t̂_q = (q̂ + ½·1[edge đang chạy job])·t̂_svc. Số hạng ½ là phần còn lại trung bình của job đang chạy.
  - T̂(s10) = t_wait,dev + t_ctrl + t_dev(10).
  - Ê(a) = E_ctrl + E_dev(s, c) + E_enc(m) + C(a, c) tính với khung B(a)/r̂ + δ_w·(t̂_q + t_switch) + nền tới nhịp kế tiếp
    P_conn(c)·max{Δ̄ − t_ctrl − t_dev(s) − t_enc(m), 0}. Ở `off`: thay P_conn bằng P_off.
  - t_switch luôn được cộng ở dự báo. q̂ dùng nguyên giá trị nhận gần nhất, kể cả khi stale; chưa nhận gói nào thì q̂ = 0, edge rảnh,
    t̂_svc lấy từ LUT. Payload có độ dài đổi theo nhịp dùng độ dài trung bình.
- Nhánh F rỗng bỏ qua Q_Y; số nhịp rơi vào nhánh này được báo (§14).
- Hòa: chọn s nông hơn, rồi payload nhỏ hơn (tất định).
- Hai bản Python: float64 (phân tích) và float32 (cho port C, kiểm S8).

### 8.3 Epoch radio

- Độ dài epoch W = 50 nhịp (≈ 40 s ở Δ = 0,8 s); quét {10, 50, 200}. W phải dài hơn nhiều lần t_link ≈ 6 s (H4)
  để chi phí đổi trạng thái được chia đều. Ở biên epoch, chọn
  c' = argmin_{c ∈ C} [Ē_epoch(c) + E_sw(c_cur → c')/W] trong các c mà dự báo tỉ lệ trễ hạn của epoch tới ≤ 5 %,
  với Ē_epoch(c) là năng lượng trung bình mỗi nhịp dự báo khi chạy §8.2 trong c, dùng q̂, r̂, Δ̄ hiện tại.
- Vào `off` khi dự báo cả epoch tới chỉ gồm nhịp s10 (Q_Y lớn hoặc q̂ cao kéo dài) và
  W·Δ̄·(P_conn(c) − P_off) > E_link. Đang ở `off`, tại biên epoch: nếu dự báo cả epoch tới vẫn chỉ gồm nhịp s10 thì ở lại
  `off`, không xét lại ngưỡng E_link (ở lại không tốn chi phí chuyển); ngược lại thì kết nối lại về c'. Giữa hai biên epoch, ra
  khỏi `off` sớm khi Q_Y = 0 và q̂ cũ (stale) quá một epoch.
- Khi c_cur = `off`, chi phí chuyển trong công thức chọn c' là E_link, cộng E_sw(c') nếu c' ≠ `base`, đúng như hạch toán ở §5.2.
- Các luật này là định nghĩa; E_link, t_link, E_sw là đầu vào từ H5.
- K5: mỗi lượt gửi, controller chọn n và (giữ kết nối ở c, hoặc `off` rồi kết nối lại) bằng cùng hàm mục tiêu
  §8.2, tính trên năng lượng trung bình mỗi nhịp của cả lượt, với ràng buộc nhịp đầu tiên của lượt xong trước
  τ + D_r.

### 8.4 Tham số

K = 100 nhịp, EMA 0,3 cho r̂ và Δ̄, D = 500 ms. V chọn theo §13. Giá trị đầu: r̂₀ = 1, Δ̄₀ = 800 ms (75 nhịp/phút), không lấy từ trace;
Δ̄ cập nhật từ nhịp thứ hai. Mọi phương pháp dùng chung.

## 9. Trace

Mọi trace sinh bằng splitmix64 + Fisher–Yates của `week9_common`, seed ghi trong manifest. Trace dev (chọn V
và tham số baseline) và trace eval không bao giờ trùng seed hay trùng bản ghi.

- **Nhịp đến (A-ecg):** danh sách nhịp **sau bộ lọc nhịp của M1 v4** (protocol M1 v4 `7f9eb564…`), thời điểm =
  `r_peak_sample`/360, các bản ghi nối theo hoán vị theo seed. Bản ghi thứ j trong hoán vị được dời đi tổng độ dài của các bản ghi
  đứng trước (mỗi bản ghi 650 000 mẫu / 360 Hz ≈ 30 phút 6 giây). Chỉ dùng thời điểm; N_arr định nghĩa giống nhau ở hai lượt.
  - G5-early: dev = 11 bản ghi DS1, eval = 11 bản ghi DS1 còn lại (chia theo seed 20261113, như v1.1).
  - G5-final: dev = 22 bản ghi DS1; eval = **đúng các dòng `test_main` trong `predictions.csv`** của lượt DS2 chất
    lượng (21 bản ghi, bỏ 202). Khóa ghép dự đoán với trace là (`record_id`, `r_peak_sample`), nên không có nhịp nào
    thiếu nhãn. Tệp dự đoán DPU của SV2 giữ cột `record_id`, `r_peak_sample` và cùng thứ tự dòng. Mở sau lượt DS2
    riêng tư.
- **Tải edge:** trace của SV2, mỗi dòng một job nền (`t_arrival_ms`, `job_id`, `service_ms_nominal`), kèm JSON ghi seed,
  dạng λ(t), giới hạn hàng đợi và độ dài; ≥ 30 seed từ cùng một mô tả. Trước khi có trace SV2: bộ sinh on-off của v1.1
  (L-burst), OFF λ = 5 job/s, ON λ = 30 job/s, ON trung bình 20 s, φ = 0,2.
- **Kênh:** trace thật của SV2 (đứng yên 1 m, đi bộ, xa dần/qua tường; RSSI + goodput mỗi 100 ms). Trước khi
  có: C-static (trạng thái gốc) và Gilbert–Elliott của v1.1 (γ 0,3) ghi rõ là tổng hợp.

## 10. Phương pháp so sánh

Mọi phương pháp chạy trên **cùng trace nhịp, tải, kênh, cùng phiên đo được gán, cùng pin ban đầu, cùng bản s10, cùng
lọc tiện ích và cùng p**. Mọi phương pháp gửi s0 dùng chung tập payload M.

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
| Edge-only | nhịp tại chỗ theo G(p); còn lại s0. Payload m ∈ M và trạng thái radio c ∈ C chọn **cùng lúc** trên dev bằng tiêu chí của static-best | trường hợp riêng của static-best: s = s0, r = p |
| **static-best** | vét cạn trên trace dev: một hành động gửi tĩnh (s, m) với s ∈ {s0 (mọi m ∈ M), s1…s9 qua lọc tiện ích}, một trạng thái c ∈ C (kể cả L), một r ∈ R_p; nhịp tại chỗ theo G(r), còn lại (s, m); ở K5 thêm cỡ gom n cố định và giữ kết nối/`off` cố định; tiêu chí N_ok lớn nhất, hòa thì Ē nhỏ hơn, rồi s nông hơn | baseline mạnh nhất có hindsight trên dev: tách tác dụng của thích nghi khỏi tác dụng của việc dùng điểm cắt giữa; không dùng thông tin lúc chạy |
| Fixed budget | DPP với E_b = b(0)/N_rem(0) giữ nguyên (K = ∞) | chỉ báo (§19, quyết định 1) |
| Neurosurgeon | nhịp tại chỗ theo G(p); còn lại argmin T̂ trên mọi hành động hợp lệ, ở trạng thái radio của static-best | tối thiểu độ trễ, không xét pin |
| **Neurosurgeon-E** | nhịp tại chỗ theo G(p); còn lại argmin Ê(a) trên mọi s, m (kể cả s10) thỏa T̂(a) ≤ D (không có thì argmin T̂), ở trạng thái radio của static-best | chế độ tối thiểu năng lượng của Neurosurgeon (Kang và cs., ASPLOS 2017); đối thủ tự nhiên khi pin chỉ xả (chính sách tối ưu không phụ thuộc Z) |
| Heuristic chỉnh | deadline-greedy: s10 khi s0 dự báo trễ hạn; ngoài ra nhịp tại chỗ theo G(r_fill), r_fill ∈ R_p; còn lại s0 với payload của edge-only; trạng thái radio của static-best; r_fill chọn trên trace dev | chỉnh cùng trace dev với V; bộ sinh tất định thay cho rút ngẫu nhiên (rút ngẫu nhiên có thể rơi dưới p − 0,005 do may rủi) |
| Oracle | cùng không gian hành động với DPP (trạng thái radio theo epoch, `off`, gom nhịp); biết trước tải, kênh, năng lượng thật; thư giãn Lagrange theo hai nhân tử (năng lượng, Y), mỗi nhịp argmin M·1{T > D} + T + μ·E + ν·1[gửi], μ, ν tìm bằng chia đôi | mốc trên tham khảo, không gọi là tối ưu chứng minh được |

Không chạy battery-weighted của v1.1: với pin chỉ xả, chính sách tối ưu không phụ thuộc Z, và biến thể Z̃ ≡ 0
đã đo đúng điều đó. Không chạy Edgent, BottleNet++ (cần đổi kiến trúc), cũng không có baseline học tăng cường
(controller chạy trên MCU, không có dữ liệu để huấn luyện trực tuyến); nêu ở Related Work.

### 10.3 Ablation và đối chứng (hướng bản 3 §3; TC3 §3)

| Biến thể | Định nghĩa | Vai trò |
|---|---|---|
| **Không hành động radio** | DPP với một trạng thái radio cố định suốt lượt (không epoch, không `off`); trạng thái đó và V chọn trên 10 seed dev bằng đúng luật §13 cho chính biến thể này. Ở K5: thêm cỡ gom n và giữ kết nối/`off` cố định, chọn trên dev như static-best | **tiêu chí R1** |
| Hai điểm cắt | DPP chỉ với s ∈ {s0, s10}, cùng quyền chỉnh radio | báo chênh 11 điểm so với 2 điểm, CI95 ghép cặp, không ngưỡng |
| Z̃ ≡ 0 | bỏ tín hiệu pin | chỉ báo (pin chỉ xả: chính sách tối ưu không phụ thuộc Z) |
| Bỏ q | q̂ ≡ 0 (vẫn tốn năng lượng nhận gói trạng thái) | chỉ báo |
| Bỏ kênh | r̂ ≡ danh định | chỉ báo |
| p = 0 | bỏ Y | chỉ báo |

V của hai điểm cắt, Z̃ ≡ 0, bỏ q, bỏ kênh và fixed budget (§10.2): mỗi biến thể **tự chọn V** trên 10 seed dev bằng đúng luật §13. Không V
nào qua bước 1 thì dùng V của DPP và đánh dấu "không đạt ràng buộc trên dev".

## 11. Thông số chính và độ nhạy

Bộ thông số chính P\*: A-ecg; tải theo kịch bản; kênh C-static (early) hoặc trace thật (final); p = 0,25;
D = 500 ms; κ = 1,0; K = 100; W = 50; V theo §13; mã hóa lớp liên kết bật (final, điều kiện ở §5.2); s10 theo cấu hình
chính ở §3.1.

Nguồn gốc p = 0,25: chọn sau pilot DPP 19/11 (khám phá, giả định chưa đo; TC3 §2 ghi "DPP bằng Oracle khi
p ≥ 0,25"). Vì vậy d_static-best (và d với baseline không hindsight mạnh nhất) được báo kèm CI95 ở **mọi** p của
dải quét, không ngưỡng, để người đọc thấy kết luận có phụ thuộc p hay không.

Độ nhạy (mỗi lần đổi một thông số, giữ P\*): p ∈ {0; 0,1; 0,25; 0,5; 0,75}; D ∈ {300, 400, 500, 700, 1000} ms;
κ; φ ∈ {0; 0,1; 0,2; 0,35; 0,5}; D_r ∈ {5; 10; 30} s (K5); W ∈ {10, 50, 200}; K ∈ {10, 100, ∞}; E_dev ±15 % (R4);
năng lượng theo trung bình phiên nhỏ nhất và lớn nhất; p_fail (§3.2); E_link ×{0,5; 1}; E_sw ×{0,5; 1; 2} (E_sw đo ở H5 phụ thuộc trạng thái
xuất phát: k100 0,30 và 1,92 mJ, L9 2,84 và 0,37 mJ); δ_w ×{0; 1; 2}; V (lưới §13, chỉ
báo trên eval). **Quét p thì chọn lại tham số:** ở mỗi p, V của DPP, static-best, edge-only, r_fill và V của các biến thể §10.3 được chọn lại trên dev, vì
R_p và ràng buộc Y đổi theo p. Mọi độ nhạy khác và K3 giữ nguyên tham số đã chọn ở P\*, vì mục đích là kiểm độ bền.

Thêm ở draft5, đều chỉ báo:
- T_lab ∈ {∞ (chính); 3600; 600; 60} s: gửi nhãn của nhịp tại chỗ (§5.2).
- C(a, c) của các ô **không** đo trực tiếp ×{0,9; 1; 1,1}.
- Ở cấu hình `s10-int8`: E_dev và t_dev của s1…s9 nhân tỉ số INT8/FP32 đo ở s10, giả định head của điểm giữa cũng được lượng
  tử. Tỉ số lấy ở s10 là **phép chiếu** cho s1…s9, không đo theo từng điểm cắt; nó có thể lợi cho điểm cắt sớm, vì conv1 chỉ có
  một kênh vào nên ít tận dụng SIMD. Báo có điểm giữa nào được static-best, DPP hay Oracle chọn không.
- Nguồn 3,7 V: nếu khối C4 của lab C hợp lệ thì chạy lại P\* với tỉ số E(3,7 V)/E(5 V) đo theo từng pha.

## 12. Kịch bản (khai trước)

| Mã | Kịch bản | Định nghĩa | Vai trò |
|---|---|---|---|
| K1 | Tải bùng, tắc nghẽn | đợt ON làm q ≥ 8; φ = 0,2. Bộ sinh tải phải có tính chất "có ít nhất một nhịp s0 trễ hạn", **kiểm trên seed dev** (pilot của SV2 chỉ chạy seed dev); không dùng làm bộ lọc seed eval (§15: không bỏ seed). Bộ sinh chưa đạt thì chỉnh bộ sinh và khai lại tham số trước khi khóa trace | **chính** |
| K2 | Kênh xấu dần | trace kênh xa dần/qua tường tới mất kết nối | phụ |
| K3 | Lệch tải | chỉnh V, r_fill và static-best ở φ = 0,2, đánh giá ở φ ∈ {0,1; 0,35}, tính là hai kịch bản `K3-phi0.10` và `K3-phi0.35` | phụ, kiểm độ bền |
| K5 | Holter | D_r = 10 s, có gom nhịp và `off`; RR thật MIT-BIH; trace lặp theo seed, H = ∞ (chạy tới khi hết pin), b(0) như §7.1 | phụ; dùng cho R1 |

Mã K4 (thu năng lượng) đã bỏ (§7.2); không đánh số lại. Kịch bản không tắc nghẽn (φ = 0, C-static) vẫn chạy và báo
(kiểm S9).

## 13. Chọn V và tham số baseline

- Lưới V = 10^{−2; −1,5; …; 4} (13 điểm, không thứ nguyên). Chỉ dùng trace dev (10 seed 1–10, thông số P\*, riêng
  từng kịch bản và từng cấu hình s10).
- Luật, theo thứ tự:
  1. Chỉ xét các V mà trên **cả 10 seed dev** DPP thỏa Y (tỉ lệ tại chỗ ≥ p − 0,005) và tỉ lệ trễ hạn trên nhịp
     được phục vụ ≤ 5 %.
  2. Trong các V đó: V có N_ok trung bình lớn nhất; các V cách giá trị lớn nhất ≤ 0,5 % thì chọn V có Ē nhỏ nhất;
     còn hòa thì V nhỏ hơn.
  3. Không V nào qua bước 1 thì ghi lại và báo DPP không đạt ở kịch bản đó.
  4. V chọn được nằm ở mép lưới thì mở thêm 2 điểm (bước 0,5 theo log10) phía đó và chọn lại, vẫn chỉ trên dev,
     một lần.
- static-best, edge-only (payload, trạng thái radio), heuristic (r_fill), biến thể "không hành động radio" và V của các biến thể khác ở
  §10.3 chọn trên cùng 10 seed dev.
- Ghi V và tham số baseline vào manifest rồi mới chạy eval. Không chọn lại sau khi đã chạy eval.

## 14. Chỉ số và tiêu chí G5 v2

### 14.1 Đường dự đoán của từng hành động

| Hành động | Đường (G5-final, DS2) | Đường (G5-early, DS1 val) |
|---|---|---|
| s0 `raw` | DPU (SV2) | DPU nếu có, không thì FP32 |
| s0 `rice` | như s0 `raw` (không mất) | như s0 `raw` |
| s0 `s0c` | DPU trên tensor do bộ giải H6 trên KV260 dựng lại từ dòng bit S0c của bộ mã tham chiếu (`contracts/s0c_v1_ref`); kiểm từng nhịp khớp byte với x_c, nhịp lệch báo là lỗi bộ giải, không thay bằng x_c; macro-F1 chính bỏ nhịp lệch, dòng phụ tính nhịp lệch là sai (FN của lớp thật), báo số nhịp lệch (như B4) | `s0c` CPU (FP32) của SV3 |
| s1…s9 | DPU (SV2) | DPU nếu có, không thì `INT8_ref` |
| `s10-fp32` | FP32 (`fp32_A`), kèm tỉ lệ khớp nhãn code C trên dongle với PyTorch từ golden test | FP32 |
| `s10-int8` | bản tham chiếu số nguyên của SV3 (lượt DS2 riêng tư 05/01), kèm kết quả golden từng byte trên dongle | bản tham chiếu số nguyên |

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

N1 và R1 xét ở cấu hình chính của s10 (§3.1). Seed eval: 30 seed (101–130). So sánh theo cặp cùng seed:
d_X = (N_ok,DPP − N_ok,X)/N_ok,X. Khi N_ok,X = 0 thì d_X không xác định: báo hiệu tuyệt đối ΔN_ok và không tính là đạt.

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
3. N1 không đạt → Kế hoạch B (chỉ số suy luận mỗi lần sạc 8 giờ) hoặc T4 (bài đo đạc: LUT đo bằng phần cứng, sai
   số mô hình, vùng áp dụng). SV1 quyết trong tuần sau G5-final.
4. G5-early chỉ để phát hiện lỗi và chọn hướng; kết quả của bài là G5-final.

## 15. Thống kê

Giữ v1.1 §14: mean ± CI95 Student-t (n = 30); d_X theo cặp, Wilcoxon signed-rank chính xác, Holm–Bonferroni; tỉ
lệ dùng Wilson; Cliff's δ **ghép cặp** (bản không ghép cặp chỉ để tham khảo). Không bỏ seed. Seed lỗi do bug: sửa bug, chạy lại
mọi seed của mọi phương pháp, giữ cả hai kết quả.

- Wilcoxon **hai phía** là số quyết định; một phía chỉ báo kèm.
- Cặp có d = 0 bị bỏ khỏi Wilcoxon (cách gốc), báo số cặp bị bỏ; mean và CI95 vẫn tính trên đủ 30 seed. Mọi d = 0 thì p = 1.

Họ so sánh của Holm:
- **Họ K1:** DPP với mọi baseline của §10.2 **trừ Oracle** và với các ablation của §10.3 theo N_ok, ở K1, cấu hình s10 chính, p = 0,25. N1
  dùng p đã hiệu chỉnh trong họ này. Oracle là mốc tham khảo nên không vào họ nào; phép so với Oracle chỉ báo mean và CI95.
  p = 0 là một giá trị của dải quét, không phải một phép so trong họ này.
- **Họ R1:** hai phép so DPP với "không hành động radio" ở K1 và ở K5 (cấu hình chính, p = 0,25).
- **Mỗi ô (kịch bản, p) còn lại của cấu hình chính** là một họ riêng, chỉ báo.
- **Họ cấu hình phụ:** mọi phép so của cấu hình s10 không phải chính, ở mọi kịch bản và mọi p, kể cả hai phép so với "không hành động
  radio", gộp thành **một** họ, chỉ báo.

CSV theo seed ghi nhãn vai trò của phương pháp, không ghi tham số (V, r_fill, trạng thái radio nằm trong manifest): `DPP`,
`static-best`, `no-radio`, `oracle`, `edge-only`, `device-only`, `neurosurgeon`, `neurosurgeon-e`, `heuristic`, `fixed-budget`,
`two-cuts`, `no-Z`, `no-q`, `no-channel`.

## 16. Kiểm tra đúng đắn (phải đạt trước khi đọc kết quả)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S1 | DPP với Z̃ ≡ 0, Q_Y ≡ 0 so với argmin T̂ trên F (cùng c) | chuỗi a_n trùng |
| S2 | DPP với V = 10⁻⁹ khi Z̃ > 0, Q_Y = 0 | chọn argmin Ê ở mọi nhịp đó |
| S3 | Bảo toàn năng lượng: Σ pha + nền + đổi trạng thái = b(0) − b(cuối); tổng thời gian các cửa sổ + nền = thời gian chạy | lệch tương đối ≤ 10⁻⁹ |
| S4 | Bất đẳng thức hàng đợi ảo cho Z̃ và Q_Y theo từng epoch; báo Q_Y cuối lượt | đúng mọi epoch |
| S5 | Tất định: hai lần cùng seed | SHA-256 file kết quả trùng |
| S6 | Phát lại chu kỳ s0…s10 đo ở `base` (q = 0, cả chu kỳ) và cửa sổ chờ của A1/A2 (s2, có hàng đợi) | Ê trung bình khớp E đo ≤ 5 % ở từng s và từng mức tải, với thời gian lấy từ log của chính chu kỳ đó |
| S7 | Oracle so với mọi phương pháp không hindsight | N_ok,Oracle ≥ N_ok,X mọi seed; không đạt thì báo và tìm nguyên nhân |
| S8 | Controller float32 so với float64 | trùng ≥ 99,9 % số nhịp |
| S9 | φ = 0, C-static, Δ = 0,8 s | ghi lựa chọn của mọi phương pháp; kỳ vọng ít khác biệt |
| S10 | Tỉ lệ tại chỗ thực của DPP và mọi baseline ở mỗi p; Q_Y cuối lượt của DPP | tỉ lệ ≥ p − 0,005 (không đạt thì đánh dấu theo §4) |
| S11 | Bộ sinh G(r) trên N nhịp | tỉ lệ tại chỗ = ⌊N·r⌋/N, đúng từng nhịp |
| S12 | **Dự đoán trước, đo sau** (draft5): trước lab C, commit bảng E chu kỳ và T của mọi ô C2 tính bằng cách 2 của §5.2 (ε_c = 0) và cận trên §5.1; sau lab C so với số đo | báo sai số từng ô trong bài, **tách riêng** sai số của E_dev(s, c) nội suy và của C(a, c). E_dev lệch quá 10 % ở một ô thì E_dev của các ô không đo quét ×{0,8; 1; 1,2}. Sai số E cả chu kỳ quá 10 % ở một ô thì các ô không đo cùng PHY quét C ×{0,8; 1; 1,2} thay cho ×{0,9; 1; 1,1} |

## 17. Đầu vào

### 17.1 Nguồn của từng đại lượng

| Đại lượng | Nguồn | G5-early (03/01) | G5-final (18–24/01) |
|---|---|---|---|
| E_dev, t_dev ở `base`, s0–s9 và `s10-fp32` | SV1 tuần 10 (B1, B2); lab C khối C1, C2 cho s0, s2, s10 | tuần 10 | gộp phiên |
| E_dev, t_dev ở `off` | SV1 tuần 9; lab A 11/12 (head gói A); lab C khối C1 | tuần 9, lab A | gộp phiên |
| E_dev, t_dev của `s10-int8` | lab C khối C1, C2 | nếu đã có | theo bốn điều kiện ở §3.1 |
| C(a, c) | đo trực tiếp: tuần 10 (`base`), lab C khối C2; ô còn lại: H5 (cách 2, §5.2) | tuần 10 + H5 | thêm lab C |
| t_tx, P_conn, E_sw, t_sw, E_link, t_link theo trạng thái | SV1 H5 (03/12); P_conn của bốn trạng thái đo lại ở lab C | H5 | có |
| δ_w | SV1 tuần 10 (A1, A2) | có | có |
| ΔC_sec, ΔP_sec (mã hóa lớp liên kết) | lab C khối C3 | không | có; không kịp thì theo §5.2 |
| E_enc, t_enc | S0c: H5; Rice: SV1, PPK2, hạn 03/01 | S0c; Rice nếu đã có | theo hạn ở §3.1 |
| E_ctrl, t_ctrl của controller | SV1, bản C trên dongle, 10/01 | tạm 0 | có |
| t_air,rt(c) | `base`: tuần 10; H5 ECHO ghép log KV260; lab C khối C2 | tuần 10 + H5 | thêm lab C |
| t_q, t_switch, t_edge(s, m) = t_decode + t_tail, t_svc | SV2 (H6, log KV260); đo lại sau khi khóa cấu hình edge 03/01, n ≥ 200 mỗi đường | H6, tuần 10 | bản cấu hình đã khóa |
| macro-F1 theo hành động; dự đoán từng nhịp | SV3 (`fp32_A`, `int8_sN`, `s0c`, `s10-int8`), SV2 (DPU, gồm `dpu_s0c`); SV3 chấm | DS1 val | DS2 |
| Độ dài khung S0c, Rice theo nhịp | bộ mã tham chiếu chạy trên cùng danh sách nhịp (S0c: SV3; Rice: SV1) | DS1 val | DS2 |
| Trace tải; trace kênh | SV2: 27/12; 03/01 | trace SV2 nếu đã có, không thì tổng hợp (§9) | thật |

Mọi đầu vào vào mô phỏng qua `lut.json` (contract I3 v1) và manifest trace; không chép số tay vào code. Thiếu đầu vào bắt
buộc thì lượt đó chưa chạy; không thay bằng số đoán, trừ giá trị tạm đã khai ở §5.2.

**Luật gộp phiên** (draft5, viết trước lab C). Giá trị của một ô là trung bình của các trung bình phiên, trên mọi phiên hợp
lệ, không chọn phiên. Nhóm chỉ có một dongle (thiết bị của tuần 9–13). Cột lõi và khoảng giữa phiên đi kèm mỗi ô (R4). LUT của G5-final khóa ngày 10/01; số đo lại sau đó
chỉ để báo, trừ khi phát hiện lỗi đo, khi ấy làm theo luật sửa sau khóa (§18).

### 17.2 Lab C (04, 06 và 09/01/2027)

| Khối | Nội dung | Vào protocol ở |
|---|---|---|
| C1 | Radio tắt và bật xen kẽ trong cùng buổi (tắt, bật, bật, tắt): s0, s2, `s10-fp32`, `s10-int8` | E_dev(s, c), §5.2 |
| C2 | Chu kỳ suy luận thật và năng lượng cả nhịp 0,8 s ở `base`, k100, L9, Coded k30; s0 `raw`, s0 `rice`, s10 | C(a, c), t_air,rt, S12 |
| C2b | Kết nối rảnh ở `base` và k100, gói trạng thái 500 ms bật và tắt | ΔP_st, §5.2 |
| C3 | Mã hóa bật và tắt: s0 `raw`, s2; ở `base` và k100 | ΔC_sec, ΔP_sec |
| C4 | Nguồn 3,7 V thay 5 V: giữ kết nối, s0 `raw`, `s10-fp32`, `s10-int8`. Không cấp nguồn được thì bỏ khối | độ nhạy, §11 |

04/01: C1, C2. 06/01: chạy lại C1, C2 trên cùng dongle. 09/01: C1–C4. Plan của lab C (thứ tự khối, số chu kỳ, luật hợp lệ) và bảng dự đoán của S12 được commit trước buổi
04/01. Một ô thiếu phiên hợp lệ thứ hai thì dùng cách 2 của §5.2 và được ghi là ô ước lượng.

## 18. Khóa, tái lập, thay đổi

- Khóa v2: commit file, ghi SHA-256 vào báo cáo SV1 tuần 13 trước khi tạo `lut.json` đầu tiên. Contract I3 v1 khóa cùng
  ngày.
- Trước mỗi lượt (early, final) commit cùng lúc: SHA của `lut.json`, manifest trace (seed + SHA), commit code
  mô phỏng, V và tham số baseline đã chọn. Chạy eval một lần. Kết quả ở `results/g5_sim/<lượt>/` kèm manifest
  SHA-256 và dữ liệu theo seed (CSV).
- Báo mọi phương pháp ở mọi kịch bản đã khai, kể cả kết quả bất lợi. Hạn chế bắt buộc nêu trong bài: một mô hình, một loại
  MCU (một dongle, chưa đo độ lệch giữa các thiết bị), một edge; pin là bộ đếm năng lượng ảo trên số đo gross 5 V (không có pin thật, hiệu suất REG0 ở
  3,7 V khác); head của s1…s9 chỉ có bản FP32 khi cấu hình chính dùng `s10-int8`; ô năng lượng nào là ước lượng; chi phí
  gửi nhãn của nhịp tại chỗ chỉ ở độ nhạy; kênh xấu không có trace riêng theo PHY (§5.2); mã hóa lớp liên kết nếu không đo
  được; Y không che danh tính; Y chỉ đếm nội dung, không che kênh thời gian (edge biết thời điểm, tức RR, của các nhịp được
  gửi); với `rice`, độ dài khung đổi theo hình dạng nhịp nên người nghe lén vẫn đoán được phần nào dù lớp liên kết đã mã hóa;
  Oracle là mốc Lagrange; thời gian phục vụ một lượt gom là cận trên (§3.2); E_dev ở trạng thái khác `base` và `off` là nội suy khi
  chưa đo; s0 `raw` trên đường DPU thấp hơn ngưỡng tiện ích trên DS2, tức cách gửi rẻ nhất cũng có macro-F1 thấp nhất trong s0…s9; nhóm đã
  biết số DS2 của cả đường CPU và đường DPU khi khóa, và lượt DPU không mù (§0).
- Sửa sau khi khóa: tạo bản v2.x, ghi lý do, ngày, và sửa trước hay sau khi thấy số đo/kết quả
  (**[sau đo]**, **[sau mô phỏng]**). Sửa sau khi thấy kết quả mô phỏng thì báo cả hai kết quả.

## 19. Quyết định SV1 chốt ngày 01/12 (thay các mục mở của bản nháp 1)

Mọi quyết định dưới đây đều làm trước khi có số H5, số DS2 hay bất kỳ kết quả mô phỏng nào. Căn cứ duy nhất
từ dữ liệu là thống kê mô tả EnHANTs (§7.3 của draft4) và số đo tuần 10. Draft5 giữ cả sáu quyết định, trừ ba điểm: K4 bỏ
hẳn thay vì để làm kịch bản phụ (mục 1), trace EnHANTs không còn dùng (mục 3), hạn 13/12 ở mục 5 đọc là ngày khóa.

1. **K4 thành kịch bản phụ; N1 chỉ xét K1 và chỉ so với static-best; fixed budget chỉ báo.** Lý do: pin mặt trời
   cỡ thiết bị đeo trong nhà bù 0,2–11 % mức tiêu thụ tối thiểu (draft4 §7.3), nên K4 gần như là pin chỉ xả. Ở pin chỉ
   xả, chính sách tối ưu gần như không phụ thuộc Z (góp ý (c) 19/11), nên ngưỡng 10 % so với fixed budget kiểm
   một hiệu ứng mà bối cảnh này không tạo ra được. Phóng to diện tích hay đổi bối cảnh để thu năng lượng "có tác
   dụng" sẽ là chỉnh kịch bản cho phương pháp thắng, nên không làm. Phép so chính là với static-best, baseline
   mạnh nhất có hindsight (§10). Nhóm không có pin hay pin mặt trời thật; cả hai là mô phỏng (đầu tài liệu, §7).
2. **κ chính = 1,0** (pin vừa đủ cho chính sách tham chiếu), dùng chung cho K1–K5; báo đủ đường theo κ.
3. **EnHANTs:** bản trang dự án là bản chính thức (SHA ở draft4 §7.3), trích DOI CC BY 4.0 + INFOCOM'11; so với bản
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
| N1 xét Y và trễ hạn trên từng seed eval (draft4) | chặt hơn |
| Bỏ K4 (draft5) | trung tính: K4 chưa bao giờ có ngưỡng |
| `s10-int8` vào cấu hình chính khi đủ bốn điều kiện (draft5) | chưa biết hướng: mọi phương pháp dùng cùng một s10; s10 rẻ hơn cũng làm static-best và Neurosurgeon-E mạnh hơn |
| Sửa công thức năng lượng §5.2 (draft5) | chưa biết hướng với N1, R1: số hạng sửa áp cho mọi phương pháp. draft4 tính chu kỳ s0 cao hơn số đo 34–56 %, nên sau khi sửa khoảng cách s0–s10 rộng ra và giá năng lượng của riêng tư theo p tăng |
| Hạn Rice 27/12 → 03/01 (draft5) | lỏng hơn về hạn; nếu kịp thì mọi baseline gửi s0 cũng được dùng Rice |

## 20. Sửa theo review ngày 03/12 (draft3)

Số mục trong bảng của §20 và §21 là số mục của bản lúc đó.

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

## 22. Sửa ngày 17/12 (draft5)

Viết sau khi SV1 và SV3 đã thấy số DS2 của đường CPU (§0). Cột "Căn cứ" ghi mọi số đã dùng để ra quyết định; không dòng nào
dùng số DS2. Chỉ số chính, N1, R1, cổng tiện ích, seed, kịch bản K1/K2/K3/K5, dải quét cũ và danh sách baseline giữ như draft4.

### 22.1 Thay đổi

| Mã | Sửa | Căn cứ | Mục |
|---|---|---|---|
| D5-1 | Khai số DS2 đã biết và thứ tự mù với SV2 | hồ sơ lượt DS2 10/12 | §0 |
| D5-2 | **Sửa lỗi cộng hai lần event dữ liệu cuối**; năng lượng gửi và chờ tách khỏi mức giữ kết nối | chu kỳ đo tuần 10, TC5, H5 (`draft5_energy_check.py`) | §5.2, S3, S6 |
| D5-3 | Mọi phép tính theo độ dài **cả khung** (68 + 8C + C·L); byte của khung một event có giá | H5: khung 112 B rẻ hơn khung 436 B 77 µJ ở `base`, 73 µJ ở k100 | §2, §5.2 |
| D5-4 | t_air,rt: ưu tiên chu kỳ thật, ECHO chỉ là cận trên; latency giữ nguyên trong lúc chờ | phép kiểm khai ở draft3 không đạt ở `base` (23,7 so với 21,2 ms) | §3.2, §5.1 |
| D5-5 | Bỏ (s1, `p3`), đóng cổng K | mã S0c tốn 5,5 µJ (cổng cần chênh ≥ 212 µJ); S1F giải mã + tail 216,5 ms (cổng cần ≤ 40–49 ms) | §3.1 |
| D5-6 | Thêm `s10-int8`, bốn điều kiện, hạn 10/01; báo cả hai cấu hình | phép chiếu 2–3 chu kỳ/MAC: ở Coded k30 thứ tự s0–s10 có thể đảo | §3.1, §11, §14.1 |
| D5-7 | Bỏ K4 (thu năng lượng) | thống kê EnHANTs 01/12: bù 0,2–11 % | §7.2, §12 |
| D5-8 | Hạn Rice 27/12 → 03/01 | lịch; ước lượng từ H5: rẻ hơn s0 `raw` 39–95 µJ mỗi nhịp ở PHY 1M, 2M (gói 251 B), 780 µJ ở Coded k30, chưa trừ E_enc | §3.1 |
| D5-9 | Mã hóa lớp liên kết: hiệu bật trừ tắt đo ở lab C; hạn ghép đôi 05/01, quá hạn dùng số không mã hóa | lịch | §5.2 |
| D5-10 | Độ nhạy thêm: gửi nhãn, δ_w, ô ước lượng, head INT8 ở điểm giữa, nguồn 3,7 V | — | §11 |
| D5-11 | S12: dự đoán trước, đo sau ở lab C | — | §16 |
| D5-12 | Luật gộp phiên, vai trò dongle B, lịch và nội dung lab C | lab A: hai lượt cùng image cùng ngày lệch tới 9,7 % thô; lõi 1,2 % ở s2, ≤ 0,4 % ở s ≥ 3 | §17 |
| D5-13 | Định nghĩa năng lượng khi kênh xấu | draft4 chỉ có thời gian | §5.2 |
| D5-14 | Ngày khóa 13/12 → 22/12 | trễ lịch (bài hội nghị) | đầu tài liệu |
| D5-15 | Định nghĩa gói trạng thái hàng đợi, khung gom n ≤ 16 nhịp, trần 436 B của `rice`; thêm khối C2b | đặc tả I1 v2 r1; KV260 là central nên không gửi notify được | §2, §3.2, §5.2, §6, §17.2 |

D5-3 cũng sửa một kết luận sai trong báo cáo SV1 tuần 11 (§3.3–3.4): câu "96 B và 362 B chỉ chênh 6,8 µJ" so s9 với s0 theo
payload, còn khung thật là 356 B và 436 B. Đính chính ghi ở báo cáo tuần 13; báo cáo tuần 11 giữ nguyên.

### 22.2 Câu hỏi cho người review (trả lời trước 21:00 ngày 21/12)

SV3 đã trả lời cả bốn câu (tin 18/12, kết quả ở §23). SV2 đã trả lời cả năm câu (tin 21/12, kết quả ở §24).

SV2:
1. Trace kênh đo ở trạng thái radio nào, và "goodput danh định" của trạng thái đó là bao nhiêu (§5.2, kênh xấu)?
2. t_switch: cấu hình edge khóa 03/01 có giữ sẵn mọi xmodel trong bộ nhớ không? Nếu có thì t_switch là bao nhiêu?
3. Gói trạng thái mỗi 500 ms (§6, `contracts/i1_device_edge_packet_v2_addendum_r1.md` §5): làm được như đặc tả khi L > 0 không?
4. Khối trạng thái kèm gói kết quả (cùng tài liệu, §4) có cờ job đang chạy, vì q = 0 vẫn có thể còn một job. Dispatcher chụp được
   đúng lúc đó không?
5. Từ 10/12 đến lúc nộp SHA, SV2 đã nhận thông tin nào về kết quả DS2 của đường CPU chưa? Chỉ trả lời có hay không và thời
   điểm (§0).

SV3:
1. §0 đã khai đủ những số DS2 mà SV3 biết chưa? Thiếu gì thì ghi thêm, không gửi con số cho SV2.
2. Bốn điều kiện của `s10-int8` (§3.1) và việc giữ head FP32 ở s1…s9 có công bằng không?
3. Holm: mỗi cấu hình s10 không phải chính là một họ riêng (§15) có ổn không?
4. Dòng LUT của s10 đổi tên thành `s10-fp32`, `s10-int8` (I3 v1 draft4).

## 23. Sửa ngày 20/12 (draft6)

Nguồn: góp ý của SV3 cho draft5 (tin 18/12), kết quả kiểm lượt DPU của SV3 (tin 19/12), năm câu hỏi về module thống kê. Viết **sau khi SV1
thấy số DS2 của đường DPU** (20/12). Không mục nào dưới đây dùng số DS2 để chọn; D6-1 chỉ in và khai chúng.

### 23.1 Thay đổi

| Mã | Sửa | Nguồn | Mục |
|---|---|---|---|
| D6-1 | Khai đủ số và file DS2 đã biết, ai giữ, từ khi nào; in macro-F1 hai đường; không gọi lượt DPU là mù; ba sai khác của lượt DPU; "chưa thấy" thêm `s10-int8` trên DS1 validation | SV3 Q1, P4, tin 19/12 | §0, §18 |
| D6-2 | `validation_all` là dòng DS1 validation của lọc tiện ích cho mọi hành động; SHA plan INT8 | SV3 P1 | §3.1 |
| D6-3 | Thời gian phục vụ lượt gom là cận trên; khai phần dư | SV3 P5; SV3 tính 115 ms theo payload, hồi quy theo khung cho 73 ms, nên ghi cả dải | §3.2, §18 |
| D6-4 | Lúc kết nối lại không nhận gói trạng thái; q̂ giữ giá trị cũ, chỉ stale khi quá một epoch | SV3 P3 | §6 |
| D6-5 | Tỉ số INT8/FP32 của s10 là phép chiếu cho s1…s9 | SV3 Q2 | §11 |
| D6-6 | S12 tách sai số E_dev và C(a, c); luật quét E_dev | SV3 P2 | §16, §18 |
| D6-7 | Holm: viết rõ thành viên từng họ; Oracle ngoài mọi họ; cấu hình s10 phụ là một họ | SV3 Q3, câu (c) về thống kê | §15 |
| D6-8 | Wilcoxon hai phía, bỏ d = 0, Cliff's δ ghép cặp, nhãn vai trò, hai kịch bản K3 | SV3, câu (a), (b), (d), (e) | §12, §15 |

Hướng đổi so với draft5: D6-7 làm họ K1 bớt một phép so (Oracle), nên hiệu chỉnh Holm cho N1 **lỏng hơn một chút**; lý do là DPP không thể "thắng"
một mốc có hindsight. Draft5 chưa ghi Wilcoxon một hay hai phía; D6-8 chọn hai phía, bản chặt hơn. Các mục khác không đổi cách quyết N1, R1.

### 23.2 Các chỗ draft6 để mở

Chín mục draft6 để mở đã chốt ở §24, trừ kết quả so hai file dở của lượt DPU (§0).

## 24. Sửa ngày 21/12 (draft7)

SV1 chốt các chỗ chưa định nghĩa mà việc viết code mô phỏng làm lộ ra, và ghi câu trả lời của SV2. Viết sau khi nhóm đã thấy DS2 của cả hai đường;
chưa có kết quả mô phỏng nào trên số đo thật (code mới chạy trên LUT giả). Chỉ D7-1 dùng số DS2. Cột "Hướng" cho biết sửa đổi làm DPP có lợi hay
bất lợi so với cách hiểu còn lại.

| Mã | Sửa | Căn cứ | Hướng | Mục |
|---|---|---|---|---|
| D7-1 | **[sau DS2]** Ngoại lệ "vẫn giữ" của s0 `raw` áp cho cả `rice`, kèm cùng đánh dấu; báo thêm kết quả không có `rice` | `rice` không mất nên trùng dự đoán với `raw` ở mọi nhịp; theo câu chữ cũ thì cách mã rẻ hơn của cùng một hành động bị loại | mọi phương pháp gửi s0 dùng chung M | §3.1 |
| D7-2 | Viết công thức dự báo T̂, Ê | draft6 không ghi T̂ | trung tính, dùng chung | §8.2 |
| D7-3 | Đổi PHY trước, tham số sau; thất bại thì giữ nguyên trạng thái cũ; trả E_sw như lần thành công | câu cũ cho tổ hợp (PHY cũ, tham số mới) không có trong C, và tính thiếu so với H5 (12,6 mJ so với 14,3 và 15,4 mJ đo) | bất lợi nhẹ | §3.2 |
| D7-4 | Đang kết nối lại vẫn chạy s10; đích khác `base` trả thêm E_sw | op RECONNECT của H5 kết thúc ở `base` | bất lợi nhẹ | §5.2 |
| D7-5 | Trễ gói trạng thái phân bố đều; tuổi tính từ lúc nhận | đồng hồ 500 ms của edge không đồng bộ với connection event; ở k 50 và 100 ms pha gần cố định trong một kết nối, chỉ mất tính độc lập | trung tính | §6 |
| D7-6 | Mỗi ablation tự chọn V; quét p thì chọn lại mọi phương pháp | dùng V của DPP cho biến thể khác làm biến thể yếu đi | bất lợi | §10.3, §11, §13 |
| D7-7 | edge-only chọn payload và radio cùng lúc theo tiêu chí của static-best | draft6 không nói chọn radio theo tiêu chí nào | bất lợi | §10.2 |
| D7-8 | Bỏ phần dongle B; hạn chế "một dongle" | nhóm quyết không mua dongle thứ hai (18/12) | không | §17, §18 |
| D7-9 | g = goodput ô 100 ms chia trung bình trace đứng yên 1 m, chặn trên 1; trace đo ở `base`, luôn có dữ liệu chờ | SV2 câu 1 | không | §5.2 |
| D7-10 | t_switch tạm 0,355 ms cho G5-early | SV2 câu 2 | không | §5.1 |
| D7-11 | Độ nhạy E_sw ×{0,5; 1; 2}, chỉ báo | E_sw ở H5 phụ thuộc trạng thái xuất phát | không | §11 |
| D7-12 | §0: SV2 khai thời điểm biết số DS2 đường CPU; lý do s1 bị ngắt | SV2 câu 5 | không | §0 |
| D7-13 | Thêm luật ở lại `off`; chi phí rời `off` = E_link, cộng E_sw(c') nếu c' ≠ `base` | draft6 chỉ có luật vào `off`, nên khi W·Δ̄·(P_conn − P_off) ≤ E_link thiết bị bật kết nối lại cho một epoch không gửi gì (với L9 và W = 50: Δ̄ dưới khoảng 735 ms); công thức chọn c' không khớp hạch toán §5.2 | luật ở lại: có thể lợi rất nhẹ; chi phí rời `off`: trung tính | §8.3 |
| D7-14 | Giá trị đầu r̂₀ = 1, Δ̄₀ = 800 ms | draft6 không ghi; lấy từ trace thì Δ̄₀ phụ thuộc vị trí nhịp hợp lệ đầu tiên của bản ghi | trung tính, dùng chung | §8.4 |
| D7-15 | Thời điểm nhịp khi nối bản ghi: dời theo tổng độ dài các bản ghi đứng trước | draft6 không ghi; cả 48 bản ghi MITDB dài 650 000 mẫu ở 360 Hz | trung tính, dùng chung trace | §9 |

### Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2-draft1 | 01/12/2026 | Nháp đầu theo hướng 19–20/11, biên bản TC3 27/11, R đóng 28/11 | thấy số tuần 9–11, Π DS1, pilot DPP, thống kê EnHANTs; chưa thấy H5, DS2, kết quả mô phỏng |
| v2-draft2 | 01/12/2026 | SV1 chốt 6 quyết định §19: K4 phụ, N1 so static-best ở K1, fixed budget chỉ báo, κ = 1,0, static-best mạnh hơn (chọn cả tỉ lệ tại chỗ, gom nhịp ở K5), W = 50, R1 ở K1 hoặc K5; pin và thu năng lượng chỉ là mô phỏng | như draft1 |
| v2-draft3 | 03/12/2026 | Sửa theo review SV3 và review bước đầu SV2 (§20) | như draft2, thêm số H6 của SV2 (tin 03/12) và bảng chi phí bản 2 của SV3; chưa thấy H5, DS2, kết quả mô phỏng |
| v2-draft4 | 03/12/2026 (tối) | R18 (đổi PHY có thể thất bại), nguồn số H5 cho E_sw, E_link, E_tx,full (§3.2, §5.2); ba điểm soát của SV3 (§21) | như draft3, **thêm số H5** (`results/week12/device`); chưa thấy DS2, kết quả mô phỏng |
| v2-draft5 | 17/12/2026 | Khai số DS2 đã biết; sửa công thức năng lượng (draft4 cộng hai lần event cuối); bỏ P3 và K4; thêm `s10-int8`; hạn Rice 03/01; luật gộp phiên và lab C; S12 (§22) | như draft4, **thêm số DS2 đường CPU (SV1, SV3)**, lab A, thử đường DPU trên DS1 val; chưa thấy DS2 đường DPU, riêng tư DS2, kết quả mô phỏng |
| v2-draft6 | 20/12/2026 | Góp ý của SV3 cho draft5: khai và in số DS2 hai đường, `validation_all`, cận trên lượt gom, q̂ lúc kết nối lại, S12 tách hai sai số, họ Holm, quy ước Wilcoxon (§23) | như draft5, **thêm số DS2 đường DPU (SV1, 20/12)** và dự đoán từng nhịp đường CPU; chưa thấy riêng tư DS2, `s10-int8`, kết quả mô phỏng trên số đo thật |
| v2-draft7 | 21/12/2026 | Chốt các chỗ chưa định nghĩa: `rice` theo `raw`, T̂, đổi PHY thất bại, lúc kết nối lại, trễ gói trạng thái, V của ablation, edge-only, một dongle, luật ở lại `off`, Δ̄₀, nối bản ghi; câu trả lời của SV2 (§24) | như draft6; chưa thấy riêng tư DS2, `s10-int8`, kết quả mô phỏng trên số đo thật |
| **v2** | 22/12/2026 | **Bản khóa.** Nháp 7 + §0: kết quả so hai file DS2 dở (trùng), dòng G2 chạy thử, dẫn thêm §24 và D7-1; đổi mã và trạng thái. Không đổi định nghĩa, tiêu chí hay tham số | như draft7, thêm G2 chạy thử (chỉ khớp nhãn); chưa thấy riêng tư DS2, `s10-int8`, kết quả mô phỏng trên số đo thật |
