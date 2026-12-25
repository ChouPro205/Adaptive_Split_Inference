# Protocol mô phỏng G5 — v2.1 (sửa đổi của v2)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.1`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, trước khi có LUT thật (`g5-early-r0`) và trước mọi lượt mô phỏng trên số đo.
Sửa tiếp theo §18 của v2.

## 1. Quan hệ với v2

- v2.1 là **bản sửa đổi**, không phải bản thay. `protocol_v2.md` (SHA-256
  `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`) giữ nguyên và còn hiệu lực, trừ các điều ở mục 3 dưới đây. Chỗ nào hai
  bản khác nhau thì theo v2.1.
- v2.1 không đổi đại lượng đo, đơn vị, luật gộp phiên hay tập hành động, tức không đổi nội dung nào của LUT. Vì vậy contract I3 v1
  (`contracts/i3_lut_v1.md`, SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`), file LUT ví dụ và mọi file của SV2,
  SV3 đã ghi SHA của v2 vẫn hợp lệ. LUT tiếp tục ghi `id` và `sha256` của v2.
- Kế hoạch của mỗi lượt eval ghi SHA-256 của **cả hai** văn bản.

## 2. Trạng thái dữ liệu lúc viết

- **Chưa có** LUT thật và chưa có lượt mô phỏng nào trên số đo.
- **Đã thấy** mô phỏng trên LUT giả (`experiments/g5_sim/fake/`, số tổng hợp, không phải số đo). Ngày 24–25/12, seed 101–130 được chạy để thử
  mã eval và Oracle; quan sát 1 dưới đây lộ ra lần đầu ở đó. Tìm nguyên nhân và chọn cách sửa chỉ dùng seed dev 1–10. Vì đã
  thấy kết quả mô phỏng, mọi sửa đổi luật ở mục 3 mang dấu **[sau mô phỏng, LUT giả]** và kết quả của cả hai luật đều được báo (mục 3.9).
- So với lúc khóa v2, nhóm đã thấy thêm: kết quả lượng tử hóa của `s10-int8` trên DS1 validation (đạt cổng tiện ích của §3.1), LUT DS1 bản
  r1 của SV3, bảng nhãn DPU cho 100 nhịp của lab B (SV2, trích từ lượt DS2 đã khai ở v2). Chưa thấy lượt DS2 riêng tư và năng lượng của `s10-int8`.
- Theo §18, số từ LUT giả không được ghi ở đây; chỉ ghi điều quan sát được bằng lời.

Điều quan sát được trên LUT giả:

1. Ở tải lệch và khi pin thiếu, DPP v2 kém chính nó khi khóa cứng radio. Nguyên nhân nằm ở luật, không ở mã: bản viết lại riêng của §8
   cho đúng từng quyết định của mã. Luật vào `off` rẻ hơn thực tế, vì trong khoảng 6 s kết nối lại mọi nhịp bị ép chạy s10.
2. Ở p lớn (0,5 và 0,75), DPP v2 có thể không có V nào thỏa Y: khi pin không đủ cho tỉ lệ tại chỗ p, Z̃ và Q_Y cùng tăng và kéo ngược nhau.
3. Phần DPP hơn heuristic và Neurosurgeon-E chủ yếu đến từ cách đếm Y. DPP tính cả các nhịp chạy tại chỗ vì trễ hạn vào phần p; bộ sinh
   G(p) thì không. Một luật tham lam có cùng bộ đếm, không có hàng đợi ảo, cho kết quả gần như DPP.
4. Ở K1 với κ = 1, bản khóa radio ở trạng thái rẻ nhất đã gần chạm trần, nên hành động radio gần như không còn chỗ để hơn.

## 3. Các điều thay đổi

Cột "Hướng" cho biết sửa đổi làm DPP có lợi hay bất lợi so với v2.

| Mã | Sửa | Hướng | Mục của v2 |
|---|---|---|---|
| E1 | Ngưỡng vào `off` tính đủ chi phí của lần kết nối lại | có lợi khi tải lệch hoặc pin thiếu | §8.3 |
| E2 | Chốt đếm giữ Y ở mọi nhịp | có lợi ở p lớn; ở p nhỏ gần như không đổi | §8.2 |
| E3 | Định nghĩa E_b khi fuel gauge đọc 0 | không đáng kể | §8.1 |
| E4 | Thêm baseline tham lam có bộ đếm (`greedy-count`) | **bất lợi**: có thể là baseline mạnh nhất | §10.2, §14.3, §15 |
| E5 | Trace tải phủ hết H, không lặp ở K1–K3 | trung tính, dùng chung | §9 |
| E6 | Phép so với phương pháp trượt Y không được kết luận "đạt" | bất lợi hoặc trung tính | §4, §14.3 |
| E7 | Kết quả của bản không hành động radio khi R1 không đạt | chỉ báo | §14.3 |
| E8 | Nhãn và họ Holm của kết quả không có Rice | chỉ báo | §3.1, §15 |
| E9 | Báo thêm kết quả theo luật v2 | bắt buộc theo §18 | §18 |

### 3.1 E1: ngưỡng vào `off` (thay gạch đầu dòng thứ hai của §8.3, phần "Vào `off`")

Gọi c' là trạng thái kết nối tốt nhất do công thức của §8.3 chọn tại biên epoch đó. Vào `off` khi dự báo cả epoch tới chỉ gồm nhịp s10 và

W·Δ̄·(P_conn(c') − P_off) > E_link + E_sw(`off`) + E_sw(c')·1[c' ≠ `base`] + n_link·max{Ê(s10, c') − Ê_min(c'), 0},

trong đó n_link = ⌈(t_link + t_sw(c')·1[c' ≠ `base`])/Δ̄⌉ là số nhịp bị ép chạy s10 trong lúc kết nối lại, Ê_min(c') = min Ê(a, c') trên các
a có T̂(a) ≤ D (không có a nào thì lấy Ê(s10, c')). Ê và T̂ ở vế phải tính với q̂ = 0 và edge rảnh, vì lúc cần kết nối lại là lúc muốn gửi.

- Luật ở lại `off` và luật ra khỏi `off` sớm giữ như v2. Ra sớm thì về trạng thái kết nối dùng gần nhất trước khi vào `off` (v2 không ghi).
- Luật riêng của K5 (giữ kết nối hoặc `off` cho từng lượt gom) không đổi.
- Căn cứ không phụ thuộc LUT giả: theo số H5 và tuần 10, với W = 50, Δ̄ = 0,8 s và c' = k100, vế trái ≈ 10 mJ, E_link ≈ 6,5 mJ, còn 8 nhịp
  bị ép tốn thêm khoảng 50 mJ (s10 FP32) hoặc khoảng 20 mJ (s10 INT8, ước lượng). Luật v2 sẽ vào `off` ở đúng chỗ bị lỗ.
- Hệ quả khai trước: ở K1–K3 với W = 50 luật này gần như không bao giờ vào `off`. Phần p của các nhịp bị ép (chúng cũng được tính là tại
  chỗ) không được trừ vào vế phải, nên ngưỡng nghiêng về phía giữ kết nối.

### 3.2 E2: chốt đếm của Y (thêm vào §8.2, trước bước lập F)

DPP giữ hai bộ đếm nguyên: n = số nhịp đã phục vụ, n_loc = số nhịp đã chạy tại chỗ.

```
nếu n_loc < ⌊p·(n + 1)⌋: A_c ← {s10}          # gửi nhịp này thì tụt dưới mức của bộ sinh G(p)
```

- Chốt đứng trước mọi luật khác, kể cả nhánh F rỗng, và được chạy cả trong dự báo Ē_epoch(c) của §8.3. Q_Y giữ nguyên trong hàm mục tiêu.
- Khi đó n_loc(N) ≥ ⌊p·N⌋ **sau mọi nhịp**, kể cả khi hết pin giữa lượt: tỉ lệ tại chỗ ≥ p − 1/N, bằng đúng mức mà các baseline có được từ
  G(p). Điều kiện "≥ p − 0,005" của §4 chắc chắn đúng khi N_srv ≥ 200.
- Áp cho DPP và mọi biến thể của §10.3 (gồm "không hành động radio") và fixed budget. Ở p = 0 chốt không bao giờ chạm.
- K5: với một lượt gom n_g nhịp, điều kiện xét tại nhịp cuối của lượt (n_loc ≥ ⌊p·(n + n_g)⌋).
- Báo thêm số nhịp mà chốt loại các hành động gửi (`n_y_guard`).

### 3.3 E3: E_b khi fuel gauge đọc 0 (thêm vào §8.1)

Fuel gauge lượng tử xuống 1 % của b(0) nên đọc 0 khi pin thật còn dưới 1 %; khi đó v2 chia cho 0. Lúc tính E_b, giá trị đọc 0 được thay
bằng nửa bước lượng tử, 0,005·b(0). Các giá trị đọc khác giữ nguyên.

### 3.4 E4: baseline tham lam có bộ đếm (thêm vào §10.2)

| Tên | Luật | Ghi chú |
|---|---|---|
| **Tham lam có bộ đếm** (`greedy-count`) | nếu chốt đếm của mục 3.2 chạm thì s10; ngược lại argmin Ê(a) trên mọi s, m (kể cả s10) thỏa T̂(a) ≤ D (không có thì argmin T̂), ở trạng thái radio của static-best | Neurosurgeon-E với cách đếm Y của DPP. Không có hàng đợi ảo, không có tham số. Đo riêng phần đóng góp của hàng đợi Lyapunov |

- Ở K5: chọn cỡ gom và giữ kết nối hoặc `off` bằng argmin năng lượng trung bình mỗi nhịp của lượt gom, thỏa hạn D_r, vẫn theo chốt đếm.
- Là một baseline của §10.2 nên thuộc họ Holm K1 và là baseline không hindsight. Trong câu cho abstract và ở nhánh 1 của §14.3, "baseline
  không hindsight mạnh nhất" lấy trong edge-only, Neurosurgeon, Neurosurgeon-E, heuristic chỉnh **và** `greedy-count`.
- Khi mean d so với `greedy-count` ở K1 dưới 1 % hoặc CI95 của nó chứa 0, bài ghi rõ: phần hơn các baseline khác đến từ cách đếm Y và chọn năng
  lượng nhỏ nhất, còn hàng đợi Lyapunov không thêm lợi ích đo được trong kịch bản pin chỉ xả.

### 3.5 E5: độ dài trace (thêm vào §9)

- H là độ dài trace nhịp của lượt. Mỗi bản ghi 1805,6 s, nên H ≈ 19 861 s ở G5-early (dev và eval đều 11 bản ghi); ở G5-final,
  H ≈ 39 722 s cho dev (22 bản ghi DS1) và ≈ 37 917 s cho eval (21 bản ghi DS2).
- K1, K2, K3: trace tải phải dài ít nhất H + 60 s, không lặp và không nối; ngắn hơn thì lượt đó chưa chạy.
- Trace kênh thật chỉ dài vài phút mỗi lần đo nên được lặp cho đủ H + 60 s; số lần lặp ghi trong manifest.
- K5 (H = ∞): trace nhịp và trace tải lặp độc lập, mỗi trace theo độ dài của chính nó, tới khi hết pin.

### 3.6 E6: phương pháp làm mốc trượt Y (làm rõ §4 và §14.3)

Nếu static-best (với N1) hoặc bản không hành động radio (với R1) có tỉ lệ tại chỗ < p − 0,005 ở **bất kỳ** seed eval nào thì phép so đó vẫn
báo số nhưng không được kết luận "đạt".

### 3.7 E7: khi R1 không đạt (làm rõ nhánh 2 của §14.3)

Khi R1 không đạt, bài trình bày bản không hành động radio làm bản controller khuyến nghị, và báo thêm N_ok của bản đó so với static-best ở K1,
tính bằng đúng cách của N1 (mean d, CI95, Wilcoxon, Y và trễ hạn trên từng seed; chạy lại `g5_stats.py` với vai trò `dpp` là
`no-radio`). Phép so này chỉ báo, không thay N1: N1 vẫn xét trên DPP đủ hành động radio. Bản DPP đủ hành động radio vẫn được chạy và báo ở mọi kịch bản.

### 3.8 E8: kết quả không có Rice (thêm vào §3.1 và §15)

- "Một bản không có `rice`" ở §3.1 chạy ở cấu hình s10 chính, ở mọi kịch bản và mọi p đã chạy, với tham số chọn lại trên dev theo §13. Cột
  `s10_config` ghi `s10-fp32-norice` hoặc `s10-int8-norice`. b(0) giữ nguyên vì chính sách tham chiếu dùng s0 `raw`.
- **Họ không Rice:** mọi phép so của cấu hình này, ở mọi kịch bản và mọi p, kể cả hai phép so với "không hành động radio", gộp thành **một** họ
  Holm, chỉ báo. Họ này tách khỏi họ cấu hình phụ của §15.
- CSV theo seed có 15 nhãn vai trò: `DPP`, `static-best`, `no-radio`, `oracle`, `edge-only`, `device-only`, `neurosurgeon`, `neurosurgeon-e`,
  `heuristic`, `greedy-count`, `fixed-budget`, `two-cuts`, `no-Z`, `no-q`, `no-channel`.

### 3.9 E9: báo cả hai luật (thực hiện §18)

- Ở mọi ô (kịch bản, cấu hình, p) của kết quả chính, DPP và bản không hành động radio chạy thêm bằng luật v2, với V và trạng thái radio chọn lại
  trên dev theo §13, trên cùng trace và cùng b(0). Kết quả ghi ở `runs_law_v2.csv`, cùng thư mục với `runs.csv`; các phương pháp không
  phụ thuộc luật chép nguyên dòng sang. N1 và R1 tính lại trên file này được báo ở phụ lục.
- Kết luận N1, R1 của bài dùng luật v2.1. Ô nào luật v2 không có V hợp lệ trên dev thì ghi "không đạt ràng buộc", không có dòng.
- Các biến thể chỉ báo của §10.3 không chạy lại bằng luật v2.

### 3.10 Kiểm tra thêm (thêm vào §16)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S13 | Chốt đếm: DPP và `greedy-count` ở mọi p, pin thiếu, kênh xấu | n_loc(N) ≥ ⌊p·N⌋ sau **từng** nhịp |
| S14 | Edge rảnh, pin không giới hạn, V rất lớn | DPP và `greedy-count` gửi đúng các nhịp mà G(p) gửi |
| S15 | Luật v2 sau khi sửa mã so với mã trước khi sửa | mọi lượt trùng từng số |

## 4. Điều không đổi

Tiêu chí N1 (≥ 10 % so với static-best ở K1) và R1 (≥ 5 % ở K1 hoặc K5), κ = 1, định nghĩa K1, φ, p, D, W, K, lưới và luật chọn V, seed dev
và eval, trạng thái radio, mô hình độ trễ và năng lượng đều giữ như v2. SV1 không chỉnh K1, b(0) hay ngưỡng nào để R1 dễ đạt hơn.

## 5. Dự đoán ghi trước khi có LUT thật

Ghi ở đây để đối chiếu, không phải tiêu chí:

1. R1 **nhiều khả năng không đạt** ở K1: tính tay trên số đo tuần 10 và H5, bản khóa ở k100 dùng khoảng 60 % pin nên sống hết H. Ở K5, `off` chỉ có
   lời khi gom khoảng 30 nhịp trở lên, trong khi trần là 16. Khi đó đi nhánh 2 của §14.3.
2. DPP gần bằng `greedy-count` ở K1.
3. DPP hơn static-best rõ ở K1, vì static-best không tránh được nhịp trễ hạn trong đợt tải cao.

Luật chọn cỡ gom của K5 (§8.3 của v2) chưa có mã. Nếu lúc viết mã lộ ra chỗ chưa định nghĩa thì sửa ở v2.2, trước khi dựng LUT thật.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| **v2.1** | 25/12/2026 | E1–E9 | như v2, thêm mô phỏng trên LUT giả, `s10-int8` trên DS1 validation, LUT DS1 r1, kiểm s0c thật; chưa có LUT thật, chưa có mô phỏng trên số đo |
