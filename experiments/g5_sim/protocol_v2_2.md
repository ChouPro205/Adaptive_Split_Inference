# Protocol mô phỏng G5 — v2.2 (kịch bản K5)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.2`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, trước khi có LUT thật (`g5-early-r0`) và trước mọi lượt mô phỏng trên số đo.
Sửa tiếp theo §18 của v2.

## 1. Quan hệ với v2 và v2.1

- v2.2 chỉ định nghĩa đủ **kịch bản K5 (Holter)**. K1, K2, K3 không đổi gì: mã sau khi sửa chạy lại trùng từng số với trước khi sửa.
- `protocol_v2.md` (SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`) và `protocol_v2_1.md` (SHA-256
  `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983`) giữ nguyên và còn hiệu lực, trừ các điều ở mục 3. Chỗ nào khác nhau
  về K5 thì theo v2.2.
- Không đổi nội dung nào của LUT. Contract I3 v1 (SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`) giữ nguyên;
  LUT tiếp tục ghi `id` và `sha256` của v2.
- Kế hoạch của mỗi lượt eval ghi SHA-256 của cả ba văn bản.

## 2. Trạng thái dữ liệu lúc viết

- **Chưa có** LUT thật và chưa có lượt mô phỏng nào trên số đo.
- **Đã thấy** mô phỏng K5 trên LUT giả, chỉ với seed dev 1–10. Seed eval 101–130 chưa chạy ở K5.
- **Đã tính tay** trên số đo đã commit (tuần 9, tuần 10, H5), không mô phỏng: năng lượng trung bình mỗi nhịp ở K5 của bản không hành động
  radio và của lịch khối (F6), edge rảnh, D_r = 10 s, p = 0,25. Khối 200 nhịp ít hơn bản không hành động radio khoảng 2–5 % với head FP32 và
  3–7 % với head INT8 ước lượng (gói trạng thái giả định 0–0,15 mW); khối dài vô hạn khoảng 2,5–5,5 % và 4–7,5 %. Khoảng rộng vì ba đại lượng chưa đo: năng lượng s10 INT8, giá của gói
  trạng thái hàng đợi, và chênh lệch năng lượng s10 giữa radio bật và tắt trong cùng một ngày.
- Vì vậy F6 mang dấu **[sau mô phỏng LUT giả và tính tay trên số đo]**. Các điều còn lại là lấp chỗ v2 chưa định nghĩa.

Điều quan sát được trên LUT giả:

1. Khi nhịp tại chỗ rải đều theo thời gian, hành động radio ở K5 gần như không đem lại gì: một trạng thái kết nối và một cỡ gom cố định đã sát mức
   tốt nhất. Phần còn lại nằm ở **thứ tự** các nhịp: dồn nhịp tại chỗ thành khối thì tắt được radio trong cả khối.
2. Oracle tự tìm ra lịch khối. Ở cấu hình chính, ngay cả Oracle cũng chỉ hơn bản không hành động radio một khoảng cỡ ngưỡng của R1.
3. Ở p nhỏ (0 và 0,1), giữ hạn bằng nhịp s10 lúc edge nghẽn tốn hơn nhiều so với chấp nhận vài nhịp trễ, nên DPP có thể thua các phương pháp
   chấp nhận trễ về N_ok.

## 3. Các điều định nghĩa thêm hoặc thay đổi

Cột "Hướng" cho biết điều đó làm DPP có lợi hay bất lợi.

| Mã | Nội dung | Hướng | Mục của v2 / v2.1 |
|---|---|---|---|
| F1 | Hẹn giờ gửi, dùng chung cho mọi phương pháp | trung tính; baseline được lợi nhiều nhất | §3.2, §8.3 |
| F2 | Thời gian và năng lượng của một lượt gom | trung tính | §3.2, §5.2 |
| F3 | Kiểm hạn gồm cả hạn chờ phản hồi 5 s | trung tính, dùng chung | §6, §8.2 |
| F4 | Hàm mục tiêu khi H = ∞ | không đổi luật, chỉ nêu hệ quả | §8.1, §8.2 |
| F5 | Y đếm lúc phân nhịp | trung tính | §8.2; v2.1 §3.2 |
| F6 | Khối tại chỗ | **có lợi cho DPP và cho R1** | §8.3; v2.1 §3.1 |
| F7 | Baseline và biến thể ở K5 | bất lợi: static-best cũng được dùng khối, bản không hành động radio vét đủ cỡ gom | §10.2, §10.3 |
| F8 | Oracle ở K5 | mốc tham khảo | §10.2 |
| F9 | Trace, N_arr và kết thúc lượt | trung tính, dùng chung | §9, §12, §14.2 |
| F10 | Luật v2 không chạy ở K5 | chỉ báo | v2.1 §3.9 |
| F11 | Chọn tham số trên dev ở K5 | trung tính | §13 |

### 3.1 F1: hẹn giờ gửi

Một nhịp được phân cho s0 chạy ctrl và mã hóa ngay, rồi nằm trong bộ đệm. Lượt được gửi khi đủ n nhịp, hoặc khi tới giờ hẹn:

t_flush = τ_đầu + D_r − T̂_gửi(k) − t_ctrl − t_dev(s10),

với τ_đầu là lúc nhịp đầu của lượt đến, k là số nhịp trong bộ đệm. Hai số hạng cuối chừa chỗ cho trường hợp thiết bị vừa bắt đầu một nhịp s10. Giờ hẹn
được tính lại mỗi khi có nhịp vào bộ đệm.

- Đang `off` giữa hai lượt: thiết bị bắt đầu kết nối lại khi đủ n nhịp hoặc lúc t_flush − t_link(c), rồi gửi ngay khi kết nối xong. Nhịp đến trong
  lúc đó đi cùng lượt, tối đa 16 nhịp mỗi khung.
- Hẹn giờ là cơ chế chung của **mọi** phương pháp, kể cả static-best và edge-only, để không baseline nào trễ hạn chỉ vì cỡ gom đặt cứng.
- Với D_r = 5 s, `off` giữa các lượt không khả thi vì t_link ≈ 6 s (H5).

### 3.2 F2: một lượt gom k nhịp

- Khung: 68 + 8k + tổng payload (I1 v2 r1, §2 của v2). Một request, một job, một câu trả lời.
- Thời gian phục vụ: t_switch + k·t_edge (cận trên, như §3.2 của v2).
- Năng lượng: C(a, c, khung) theo §5.2; phần chờ thêm (k − 1)·t_edge, t_switch và thời gian xếp hàng tính ở δ_w; `ctrl` và mã hóa tính cho từng nhịp.
- Quá 5 s không có phản hồi thì **cả lượt** là lỗi (k nhịp trễ hạn), vẫn trừ năng lượng chờ.

### 3.3 F3: chọn lượt gom và kiểm hạn

Khi bộ đệm trống, phương pháp thích nghi so mọi lượt gom (m ∈ M, n ∈ 1…16, giữ kết nối hoặc `off`) với gửi lẻ một nhịp ở s1–s9 và với s10.

- Dự báo của một lượt: nhịp gửi cách nhau Δ̄/(1 − p) khi nhịp tại chỗ xen giữa, hoặc Δ̄ khi đang gửi liền (F6). Năng lượng là trung bình mỗi nhịp
  gửi, gồm nền tới nhịp kế tiếp như §8.2.
- Khả thi khi nhịp **đầu tiên** xong trước D_r (tính cả thời gian nó đã chờ thiết bị) **và** thời gian chờ phản hồi dự báo ≤ 5 s. Không
  phương án nào khả thi thì argmin T̂ như §8.2.
- Nhịp đến khi lượt đang đệm thì vào lượt đó, trừ khi chốt đếm của F5 đòi s10.
- Trạng thái kết nối c xét lại mỗi epoch W = 50 nhịp: argmin năng lượng trung bình mỗi nhịp của lượt gom tốt nhất ở c, cộng E_sw(c)/W nếu c khác c hiện tại.

### 3.4 F4: hàm mục tiêu khi H = ∞

K5 chạy tới khi hết pin nên N_rem = ∞ và E_b = b̂/N_rem → 0. Trong §8.2, số hạng năng lượng lấn át V·T̂ và Q_Y, nên luật rút về **argmin Ê trên các
phương án khả thi**, T̂ chỉ phân hòa, và Y do chốt đếm giữ. Hệ quả khai trước:

- V không có tác dụng ở K5, nên không chọn V.
- `fixed-budget` trùng DPP ở K5 (vẫn chạy, vẫn ghi dòng).
- DPP ở K5 khác `greedy-count` ở đúng hai chỗ: đổi trạng thái kết nối theo epoch và khối tại chỗ. Ở K5, phần đóng góp riêng của hàng đợi Lyapunov bằng 0.

### 3.5 F5: đếm Y (thay gạch đầu dòng K5 ở mục 3.2 của v2.1)

Chốt đếm xét **từng nhịp lúc phân** (không phải ở nhịp cuối của lượt): nếu n_loc < ⌊p·(n + 1)⌋ thì nhịp đó chạy s10, kể cả khi một lượt đang đệm.
n là số nhịp đã phân, tính cả nhịp còn trong bộ đệm. Nhịp s10 xong trước nhịp đang đệm, nên n_loc(N) ≥ ⌊p·N⌋ vẫn đúng sau mọi nhịp **đã phục vụ**.

### 3.6 F6: khối tại chỗ

Gọi phần dư là u = n_loc − ⌊p·n⌋. Tại biên epoch, khi u < p·W, DPP so hai cách giữ Y bằng năng lượng trung bình mỗi nhịp:

- **rải đều:** Ē_rải = min trên c của năng lượng chu kỳ gom, có p phần nhịp tại chỗ xen giữa;
- **khối K_b nhịp:** Ē_khối = (1 − p)·Ē_gửi + p·[Ê(s10, `off`) + E_nối/K_b], với Ē_gửi là năng lượng mỗi nhịp khi gửi liền không xen nhịp tại chỗ,
  Ê(s10, `off`) gồm nền ở `off`, và E_nối = E_link + E_sw(c)·1[c ≠ `base`] + E_sw(`off`).

Mở khối khi Ē_khối < Ē_rải và b̂ ≥ 2·Ē_khối·K_b/p, tức pin còn đủ hai chu kỳ; không thì phần làm trước có thể bị phí lúc hết pin. Trong khối,
K_b nhịp liền nhau chạy s10; radio tắt ngay khi bộ đệm trống. Hết khối thì kết nối lại ngay, vì ở `off` thiết bị không nhận gói trạng thái nên q̂ cũ có thể
giữ luật ở s10 mãi. Sau đó gửi liền cho tới khi u cạn.

- K_b ∈ {0; 100; 250; 500; 1000} chọn trên dev (F11); 0 là rải đều.
- Khối thay luật vào `off` theo epoch của §8.3 và v2.1 §3.1 ở K5. K1–K3 không dùng khối.
- **Ràng buộc Y không đổi:** Y là tỉ lệ nhịp không rời thiết bị, không quy định nhịp nào. Bài phải ghi rõ lịch khối làm nhịp gửi đi và nhịp giữ lại tập trung
  thành từng đoạn dài vài phút tới vài chục phút.
- Khối là hành động radio, nên bản "không hành động radio" không có. Để so công bằng với N1, static-best được dùng lịch khối (F7).

### 3.7 F7: baseline và biến thể ở K5

| Phương pháp | Ở K5 |
|---|---|
| static-best | bước 1: vét (s, m, c, n ∈ {1, 2, 4, 8, 12, 16}, giữ/`off`) ở r = p; bước 2: quanh tổ hợp tốt nhất vét r ∈ R_p, và vét lịch khối cố định (K_b, r) quanh tổ hợp s0 tốt nhất. Lấy N_ok lớn nhất như §10.2 |
| edge-only | tổ hợp s0 tốt nhất ở r = p, không khối |
| device-only | luôn s10, `off` cả lượt |
| Neurosurgeon, Neurosurgeon-E | argmin T̂, argmin Ê trên các phương án của F3; nhịp tại chỗ theo G(p); c của static-best |
| heuristic chỉnh | payload của edge-only; c, n, giữ/`off` của static-best; r_fill chọn trên dev; s10 khi dự báo trễ hạn |
| `greedy-count` | F3 + F5, c của static-best |
| không hành động radio | F3 + F5 với c, n ∈ 1…16 và giữ/`off` cố định, chọn trên dev; không đổi c, không khối |
| Z̃ ≡ 0 | argmin V·T̂/D_r + Q_Y·1[gửi], V chọn trên dev; không V nào đạt thì V = 1 và đánh dấu |
| hai điểm cắt, bỏ q, bỏ kênh | DPP với K_b của DPP; không đạt trên dev thì vẫn chạy và đánh dấu, như §10.3 |

### 3.8 F8: Oracle ở K5

- Pin cố định và H = ∞ nên N_ok lớn nhất tương đương cực tiểu E + θ·(số nhịp trễ), θ = b(0)/N_ok, với tỉ lệ tại chỗ ≥ p. Giải bằng quy hoạch động theo
  nhịp trên trạng thái radio, có nhân tử cho Y; tầm nhìn và θ lặp lại tới khi kế hoạch hết đúng lúc hết pin; kế hoạch chạy trong chính bộ mô phỏng.
- Dùng đúng p, không dùng dung sai 0,005 của §4: ở K5 phần lớn năng lượng là head s10 nên dung sai đó tự nó đáng hơn 1 %.
- Bỏ qua tải của chính thiết bị, thời gian thiết bị bận chờ phản hồi và lượt gom có nhịp tại chỗ xen giữa. Hệ quả đã thấy trên LUT giả: ở điểm quét D_r = 5 s,
  vài seed DPP vượt Oracle nhẹ (S7 không đạt, nguyên nhân là phần bỏ qua này). Không gọi Oracle là tối ưu chứng minh được.
- Chỉ có cho kênh đứng yên, đúng với K5.

### 3.9 F9: trace và kết thúc lượt

- Tải và kênh của K5: cùng mô tả với K1 (φ = 0,2, kênh đứng yên). Trace nhịp và trace tải lặp độc lập, mỗi trace theo độ dài của nó (v2.1 §3.5).
- b(0) như §7.1: chính sách tham chiếu chạy đúng một vòng trace nhịp.
- Lượt kết thúc khi hết pin. N_arr là số nhịp đến trước lúc đó, gồm nhịp còn trong bộ đệm; các nhịp này không được phục vụ. N_arr khác nhau
  giữa các phương pháp, nên các phép so ở K5 chỉ dùng N_ok, không dùng N_ok/N_arr.

### 3.10 F10: luật v2 không chạy ở K5

v2 không định nghĩa đủ K5 để viết thành mã, nên `runs_law_v2.csv` không có dòng K5. Thay vào đó, ở mọi ô K5, bài báo cả DPP với K_b chọn trên dev **và** bảng dev
của mọi K_b, gồm K_b = 0 (không khối), để thấy riêng phần khối đóng góp.

### 3.11 F11: chọn tham số trên dev

K_b chọn theo đúng bước 1–2 của §13, thay chỗ của V: chỉ xét K_b thỏa Y và trễ hạn ≤ 5 % trên cả 10 seed dev; lấy N_ok trung bình lớn nhất, hòa thì Ē nhỏ hơn, rồi K_b nhỏ
hơn. (c, n, giữ/`off`) của bản không hành động radio chọn cùng luật. Không ứng viên nào qua bước 1 thì ghi lại và báo như §13 bước 3.

### 3.12 Kiểm tra thêm (thêm vào §16)

S3, S5, S7 và S13 áp dụng cho cả K5. Thêm:

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S16 | K5 với n = 1, giữ kết nối, D = 500 ms, một vòng trace, so với bộ mô phỏng của K1–K3 | số nhịp trùng; năng lượng lệch tương đối ≤ 10⁻¹² |
| S17 | Edge gần rảnh: năng lượng dự báo của chu kỳ gom so với năng lượng thật mỗi nhịp | lệch ≤ 2 % |
| S18 | Edge gần rảnh, cỡ gom đặt lớn hơn mức kịp hạn | nhịp trễ < 0,2 % |

## 4. Điều không đổi

R1 (≥ 5 %, CI95 > 0, Holm trên {K1, K5}), N1, κ = 1, định nghĩa b(0), φ, p, D_r = 10 s và dải quét {5; 30}, trần 16 nhịp, seed dev và eval, trạng thái radio, mô hình năng
lượng và độ trễ giữ như v2. SV1 không chỉnh pin, K1, K5 hay ngưỡng nào để R1 dễ đạt hơn. Khối tại chỗ là thay đổi duy nhất có lợi cho R1 và được khai ở F6.

## 5. Dự đoán ghi trước khi có LUT thật

Thay câu về K5 trong dự đoán 1 của v2.1 (viết khi chưa nghĩ tới lịch khối). Không phải tiêu chí:

1. R1 ở K5 **khó đạt với head FP32** (tính tay 2–5 % ở khối 200 nhịp, chưa kể tắc nghẽn) và **có thể đạt với head INT8** nếu gói trạng thái hàng đợi tốn đáng kể.
2. Không có khối thì DPP hơn bản không hành động radio dưới 1 % ở K5.
3. Trạng thái giữ kết nối được chọn nhiều nhất ở K5 là loại có peripheral latency cao (L9).
4. Ở p = 0 và 0,1, DPP kém các phương pháp chấp nhận trễ hạn về N_ok, nhưng các phương pháp đó vượt mức trễ 5 %.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| v2.1 | 25/12/2026 | E1–E9 | xem v2.1 |
| **v2.2** | 25/12/2026 | F1–F11: định nghĩa đủ K5, thêm khối tại chỗ | như v2.1, thêm mô phỏng K5 trên LUT giả (seed dev) và tính tay K5 trên số đo đã commit; chưa có LUT thật, chưa có mô phỏng trên số đo |
