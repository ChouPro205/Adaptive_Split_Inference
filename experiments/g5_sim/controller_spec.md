# Đặc tả controller của G5 và phần định lý

Mã tài liệu: `ASI-G5-CONTROLLER v1`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. Thay bản 05/11/2026.

- Tài liệu gom luật của controller vào một chỗ, chứng minh những gì luật đó bảo đảm, và quy định bản C chạy trên nRF52840.
- Luật gốc nằm ở [protocol v2](protocol_v2.md) §8 và các bản sửa [v2.1](protocol_v2_1.md), [v2.2](protocol_v2_2.md), [v2.3](protocol_v2_3.md),
  [v2.5](protocol_v2_5.md), [v2.6](protocol_v2_6.md). Chỗ nào tài liệu này khác protocol thì theo protocol. Mã tham chiếu: `g5sim/policies.py` (lớp `DPP`), `g5sim/predict.py`, `g5sim/holter.py`.
- Mọi mệnh đề (M) và định lý (D) được kiểm bằng số trên từng lượt chạy: `python -B experiments/g5_sim/check_theory.py --lut <lut.json>`.

## 1. Bài toán

Mỗi nhịp tim n, đến lúc τ_n, thiết bị chọn một **hành động** a: gửi nhịp đi ở điểm cắt s0…s9 (với một cách đóng gói), hoặc chạy trọn mạng tại chỗ (s10). Mỗi
**epoch** W = 50 nhịp, thiết bị chọn một **trạng thái radio** c: một bộ (PHY, chu kỳ kết nối, peripheral latency, cỡ gói), hoặc `off`.

Mục tiêu là phục vụ được nhiều nhịp đúng hạn nhất tới khi hết pin hoặc hết thời gian phải chạy H, với ba điều kiện:

- độ trễ mỗi nhịp T ≤ D = 500 ms;
- tỉ lệ nhịp xử lý tại chỗ ≥ p (ràng buộc riêng tư Y, p chính 0,25);
- năng lượng trong pin b(0).

## 2. Controller thấy gì

| Tín hiệu | Nghĩa | Nguồn |
|---|---|---|
| LUT | năng lượng và thời gian của từng (a, c), giá trị gộp phiên | đo trước, nạp sẵn |
| q̂, bận, t̂_svc | số job đang chờ ở edge, edge có đang chạy job không, thời gian phục vụ | gói trả lời hoặc gói trạng thái mỗi 500 ms, dùng gói nhận gần nhất |
| r̂ | goodput so với danh nghĩa, trong [0,01; 1] | EMA 0,3 của số đo ở mỗi lần gửi; sau W nhịp không gửi, hoặc sau khi kết nối lại, thì về 1 và lần gửi kế tiếp thay hẳn |
| Δ̄ | khoảng cách nhịp | EMA 0,3, bắt đầu từ 800 ms |
| t_wait | thời gian nhịp này đã chờ thiết bị rảnh | đồng hồ |
| b̂ | pin còn lại, lượng tử xuống 1 % của b(0) | fuel gauge; trên phần cứng là bộ đếm ảo (v2 §7.1) |
| N_rem | (H − τ_n)/Δ̄_dài, ít nhất 1 (v2.5) | tính từ thời gian còn lại |

Controller **không** thấy: số nhịp tương lai, tải tương lai, kênh tương lai, năng lượng thật của từng chu kỳ (chỉ qua b̂).

Trạng thái trong: hai hàng đợi ảo Z̃ (năng lượng) và Q_Y (riêng tư), hai bộ đếm nguyên n và n_loc (số nhịp đã phục vụ, số nhịp đã chạy tại chỗ), E_b, r̂, Δ̄, trạng
thái kết nối dùng gần nhất.

## 3. Luật

### 3.1 Mỗi nhịp

```
1. n ≥ 1:              Δ̄ ← 0,7·Δ̄ + 0,3·(τ_n − τ_{n−1})
2. n mod K = 0:        E_b ← b̂ / N_rem                        # b̂ đọc 0 thì lấy 0,005·b(0)
3. n mod W = 0:        chọn trạng thái radio (mục 3.2)
   ngược lại, đang `off`, Q_Y = 0 và q̂ cũ hơn W·Δ̄: kết nối lại về trạng thái dùng gần nhất
   n mod K = 0 và radio vừa đổi: tính lại E_b của bước 2      # năng lượng đổi trạng thái đã trừ vào pin
4. A ← hành động dùng được ở trạng thái c                      # `off`, đang kết nối lại, mất kết nối: chỉ s10
   nếu n_loc < ⌊p·(n + 1)⌋: A ← {s10}                          # chốt đếm của Y
5. với mỗi a ∈ A: tính T̂(a), Ê(a)                              # mục 3.3
6. F ← {a ∈ A : T̂(a) ≤ D}
   F rỗng:  a_n ← argmin_{a ∈ A} T̂(a)
   khác:    a_n ← argmin_{a ∈ F}  V·T̂(a)/D + Z̃·Ê(a)/E_b + Q_Y·1[a gửi]
   hòa: s nông hơn, rồi khung ngắn hơn
7. chạy a_n
8. Z̃ ← max{Z̃ + Ê(a_n)/E_b − 1, 0};   Q_Y ← max{Q_Y + 1[a_n gửi] − (1 − p), 0}
   n ← n + 1;   n_loc ← n_loc + 1[a_n = s10];   cập nhật r̂
```

Tham số: K = 100 nhịp, W = 50 nhịp, D = 500 ms, V chọn một lần trên seed dev (v2 §13).

### 3.2 Chọn trạng thái radio ở biên epoch

```
với mỗi trạng thái kết nối c có ít nhất một hành động gửi:
    chạy thử bước 4–8 trong W nhịp ở c, từ Z̃, Q_Y, n, n_loc hiện tại; q̂, r̂, Δ̄, E_b giữ nguyên, t_wait = 0
    → Ē_c (năng lượng trung bình mỗi nhịp), trễ_c (tỉ lệ nhịp F rỗng hoặc T̂ > D), s10_c (cả W nhịp đều là s10)
    điểm_c = Ē_c + E_chuyển(c_hiện tại → c)/W
c' ← trạng thái có trễ_c ≤ 5 % và điểm_c nhỏ nhất            # không c nào ≤ 5 %: trễ_c nhỏ nhất. Hòa: thứ tự trong bảng
s10_c' và đang `off`:                                          ở lại `off`
s10_c' và W·Δ̄·(P_c' − P_off) > chi phí đi và về (v2.1 §3.1):  vào `off`
khác:                                                          dùng c'
```

E_chuyển là E_sw(c), hoặc E_link + E_sw(c)·1[c ≠ `base`] khi đang `off`. Chi phí đi và về gồm E_sw(`off`), E_link, E_sw(c') và phần tốn thêm của
các nhịp bị ép s10 trong ≈ 6 s kết nối lại. Đổi PHY thất bại thì giữ trạng thái cũ tới hết epoch.

### 3.3 Dự báo

```
T̂(a) = t_wait + t_ctrl + t_dev(s) + t_enc(m) + t_tx(B(a)/r̂, c) + t̂_q + t_switch + t_edge(s) + t_air(c)     a gửi
T̂(s10) = t_wait + t_ctrl + t_dev(10)
t̂_q = (q̂ + ½·1[edge bận])·t̂_svc
Ê(a) = E_ctrl + E_dev(s, c) + E_enc(m) + 1[a gửi]·[C(a, c; B(a)/r̂) + δ_w·(t̂_q + t_switch)] + P_c·max{Δ̄ − t_ctrl − t_dev − t_enc, 0}
```

C(a, c; ·) là năng lượng gửi và chờ trên mức giữ kết nối. Không bao giờ cộng thêm E_tx và E_wait đo riêng: event cuối nằm trong cả hai.

### 3.4 K5 (Holter)

Ở K5 lượt chạy tới khi hết pin, nên N_rem = ∞ và E_b → 0: hàm mục tiêu rút về argmin Ê trên F, hàng đợi ảo không còn vai trò. Luật gồm gom nhịp (tối đa 16),
giữ hoặc tắt radio giữa hai lượt gom, và khối tại chỗ; xem v2.2 F1–F6. Y vẫn do chốt đếm giữ. Phần định lý ở mục 5 **không** áp dụng cho K5.

## 4. Tính chất của luật

Quy ước: O_n là tập lựa chọn thật sự của nhịp n, tức F sau chốt đếm, hoặc {argmin T̂} khi F rỗng. Với a ∈ O_n đặt x_n(a) = T̂_n(a)/D, ε_n(a) = Ê_n(a)/E_b,
y(a) = 1[a gửi]. Luật chọn a_n = argmin trên O_n của V·x + Z̃·ε + Q_Y·y.

### M1. Ràng buộc riêng tư luôn đúng

**n_loc(N) ≥ ⌊p·N⌋ sau mọi nhịp N**, với mọi tải, kênh, pin và mọi V.

*Chứng minh.* Quy nạp. Giả sử đúng ở n. Nếu n_loc(n) < ⌊p(n+1)⌋ thì chốt ép s10, nên n_loc(n+1) = n_loc(n) + 1 ≥ ⌊pn⌋ + 1 ≥ ⌊p(n+1)⌋ vì p ≤ 1. Nếu không thì
n_loc(n+1) ≥ n_loc(n) ≥ ⌊p(n+1)⌋. ∎

*Hệ quả cho Q_Y.* Gọi u(n) = n_loc(n) − p·n là phần làm dư. Khai triển phép cập nhật Q_Y được **Q_Y(N) = max_{m ≤ N} u(m) − u(N)**. Vậy Q_Y đo mức tụt của phần dư so
với đỉnh của nó, không đo mức vi phạm Y: nó có thể lớn trong khi Y đang dư. Y do chốt đếm bảo đảm; Q_Y chỉ làm controller dùng phần dư chậm lại.

### M2. Bỏ được hành động bị áp đảo mà không đổi quyết định nào

Ở trạng thái c, a' áp đảo a khi với mọi r̂ ∈ [0,01; 1], mọi q̂ và mọi Δ̄: T̂(a') ≤ T̂(a), Ê(a') ≤ Ê(a), y(a') ≤ y(a) (bằng nhau hết thì a' đứng trước trong thứ tự
phá hòa). Khi đó a không bao giờ được chọn, với mọi V, Z̃, Q_Y, E_b.

*Chứng minh.* Hàm mục tiêu không giảm theo từng thành phần x, ε, y; a ∈ F thì a' ∈ F; và F rỗng thì argmin T̂ cũng không chọn a. s10 không bị hành động gửi nào áp đảo
vì y(s10) = 0, nên chốt đếm không bị ảnh hưởng. ∎

Điều kiện kiểm được trước khi chạy, trên bảng: mọi hành động gửi có chung t̂_q, t_switch và δ_w·t̂_q nên hiệu giữa hai hành động gửi không phụ thuộc hàng đợi; so với
s10 thì trường hợp khó nhất là q̂ = 0; hiệu Ê đơn điệu theo Δ̄ nên chỉ cần xét hai đầu. Bảng của bản C chỉ chứa các hành động còn lại (hàm `prune` của
`check_theory.py`). Ở cấu hình đo tuần 10 (2M, 15 ms), s0 rẻ và nhanh hơn mọi s1…s8, s10 rẻ và nhanh hơn s9, nên chỉ còn s0 và s10.

### M3. Khoảng cách tới lựa chọn rẻ nhất

Gọi ε_min là ε nhỏ nhất trên O_n. Khi Z̃ > 0:

**Ê(a_n) − Ê_min ≤ E_b·(V + Q_Y)/Z̃.**

*Chứng minh.* So a_n với lựa chọn rẻ nhất a°: Z̃·(ε(a_n) − ε_min) ≤ V·(x(a°) − x(a_n)) + Q_Y·(y(a°) − y(a_n)) ≤ V + Q_Y, vì O_n có hơn một phần tử thì mọi
x ∈ (0; 1]. ∎

Vậy khi pin càng thiếu (Z̃ lớn), DPP càng gần luật tham lam có cùng chốt đếm (`greedy-count`). Đặt hai luật vào cùng một đầu vào: nhịp nào có chênh lệch năng lượng giữa lựa
chọn rẻ nhất và rẻ nhì vượt E_b·(V + Q_Y)/Z̃ thì chúng chọn giống hệt nhau. Chúng chỉ có thể khác nhau ở các nhịp mà lựa chọn rẻ nhất không phải lựa chọn nhanh nhất, hoặc khi Q_Y > 0.

### M4. Với s0 và s10, controller là một luật ngưỡng trên hàng đợi

Khi chỉ còn một hành động gửi (thường là s0 sau M2) và s10, gọi A và E₀ là T̂ và Ê của nó khi edge rảnh và t_wait = 0, T₁₀ và E₁₀ là của s10. Nếu chốt đếm không chạm và
s10 kịp hạn thì controller gửi khi và chỉ khi

**t̂_q ≤ min{ D − t_wait − A ,  [V·(T₁₀ − A)/D + Z̃·(E₁₀ − E₀)/E_b − Q_Y] / [V/D + Z̃·δ_w/E_b] }.**

*Chứng minh.* Viết hiệu hai giá trị của hàm mục tiêu; nó tuyến tính theo t̂_q với hệ số V/D + Z̃·δ_w/E_b > 0. ∎

- Pin dư (Z̃ = Q_Y = 0): ngưỡng là T₁₀ − A, tức chọn cách nhanh hơn, như Neurosurgeon.
- Pin thiếu (Z̃ lớn): ngưỡng tiến tới (E₁₀ − E₀)/δ_w, cỡ hàng chục giây, nên chỉ còn hạn D chặn: gửi bất cứ khi nào còn kịp.
- Q_Y kéo ngưỡng xuống: chạy tại chỗ sớm hơn.
- Khi Q_Y = 0, pin chỉ có tiếng nói trong **vùng đánh đổi** T₁₀ − A < t̂_q ≤ D − t_wait − A. Bề rộng của vùng là D − t_wait − T₁₀, không phụ thuộc trạng thái radio.
  Ở cấu hình đo tuần 10, A = 83 ms và T₁₀ = 384 ms, nên vùng là 301–417 ms, rộng 116 ms. Head s10 càng nhanh thì vùng càng rộng.

### M5. Đổi trạng thái radio

- Mỗi biên epoch đổi nhiều nhất một lần, mỗi lần vào `off` có nhiều nhất một lần ra sớm trong epoch đó, nên số lần đổi ≤ 2·⌈N/W⌉. Không tính các lần kết nối lại do kênh mất.
- Khi trạng thái hiện tại có dự báo trễ ≤ 5 %, năng lượng dự báo của epoch sau khi đổi, đã cộng chi phí đổi, không lớn hơn khi ở lại. Suy thẳng từ argmin.
- Vào `off` chỉ khi phần nền tiết kiệm được trong một epoch lớn hơn chi phí đi và về, nên một epoch toàn s10 rồi kết nối lại ngay vẫn có lời theo dự báo.

### M6. K5: khi nào khối tại chỗ có lợi

Với các đại lượng của v2.2 F6, khối K_b nhịp rẻ hơn rải đều khi và chỉ khi mẫu số dưới đây dương và

**K_b > p·E_nối / [Ē_rải − (1 − p)·Ē_gửi − p·Ê(s10, `off`)].**

Suy thẳng từ Ē_khối < Ē_rải. Mẫu số không dương thì không độ dài khối nào có lợi.

## 5. Định lý

Các kết quả dưới đây đúng **trên từng lượt chạy**: không giả thiết tải, kênh hay nhịp tim là ngẫu nhiên dừng, độc lập hoặc có phân bố biết trước. Kỹ thuật là phân tích
drift-plus-penalty theo đường mẫu với mốc nhìn trước T nhịp của Neely [1, 2], không nhận là mới. Phần làm thêm cho luật ở mục 3: bộ lọc hạn giữ hạng phạt trong (0; 1] nên
không cần giả thiết độ trễ bị chặn, và D3 cho việc tính lại ngân sách từ fuel gauge.

Đặt L = ½(Z̃² + Q_Y²), L(0) = 0. Trên một lượt N nhịp:

- ε̄ = max ε_n(a) trên mọi n < N, a ∈ O_n;  d_Z = max{1, ε̄ − 1};  d_Q = max{p, 1 − p};
- **B = ½(d_Z² + d_Q²)**.

Mỗi nhịp Z̃ đổi không quá d_Z, Q_Y đổi không quá d_Q.

### Bổ đề 1 (một nhịp)

Với mọi b ∈ O_n:

L(n+1) − L(n) + V·x_n(a_n) ≤ ½[(ε_n(a_n) − 1)² + (y(a_n) − (1 − p))²] + V·x_n(b) + Z̃(n)·(ε_n(b) − 1) + Q_Y(n)·(y(b) − (1 − p)).

*Chứng minh.* max{u, 0}² ≤ u² nên ½Z̃(n+1)² ≤ ½Z̃(n)² + Z̃(n)(ε − 1) + ½(ε − 1)², tương tự cho Q_Y. Cộng V·x_n(a_n), rồi dùng việc a_n đạt nhỏ nhất của V·x + Z̃·ε + Q_Y·y
trên O_n. ∎

### Bổ đề 2 (khung T nhịp)

Với khung bắt đầu ở n₀ và **mọi** dãy lựa chọn b_n ∈ O_n:

L(n₀+T) − L(n₀) + V·Σ x_n(a_n) ≤ B·T² + V·Σ x_n(b_n) + Z̃(n₀)·Σ(ε_n(b_n) − 1) + Q_Y(n₀)·Σ(y(b_n) − (1 − p)).

*Chứng minh.* Cộng Bổ đề 1 trên khung. Ở nhịp thứ j của khung, thay Z̃(n) bằng Z̃(n₀) sai không quá j·d_Z·d_Z, thay Q_Y sai không quá j·d_Q². Tổng sai số
≤ (d_Z² + d_Q²)·[T/2 + T(T − 1)/2] = B·T². ∎

### D1 (độ trễ so với mốc nhìn trước)

Chia lượt thành R khung T nhịp. Gọi X*_r là tổng x nhỏ nhất mà một chính sách **biết trước cả khung** đạt được khi chọn b_n ∈ O_n, thỏa trong khung đó cả hai ràng buộc
Σ ε ≤ T và Σ y ≤ (1 − p)·T. Nếu khung nào cũng có dãy thỏa hai ràng buộc thì

**(1/RT)·Σ T̂_n(a_n)/D ≤ (1/RT)·Σ_r X*_r + B·T/V.**

*Chứng minh.* Dùng Bổ đề 2 với dãy đạt X*_r: hai hạng nhân Z̃(n₀), Q_Y(n₀) không dương. Cộng R khung và bỏ L(RT) ≥ 0. ∎

Khi có tập khung J không thỏa được (nghẽn dài, pin thiếu), kết quả đúng trên các khung còn lại, cộng thêm (1/V)·Σ_{r ∈ J}[L cuối khung − L đầu khung] vào tổng.

### D2 (hàng đợi ảo và ngân sách)

Gọi η_r là số lớn nhất sao cho trong khung r có dãy lựa chọn với Σ(ε − 1) ≤ −η_r·T và Σ(y − (1 − p)) ≤ −η_r·T; η_r âm khi khung không thỏa được. Với **mọi** khung:

L(n₀+T) − L(n₀) ≤ B·T² + V·T − η_r·T·(Z̃(n₀) + Q_Y(n₀)).

Nếu mọi khung có η_r ≥ η > 0 thì ở mọi thời điểm

**√(Z̃² + Q_Y²) ≤ (B·T + V)/η + 2T·√(2B)**,

và năng lượng trung bình mỗi nhịp tính theo ngân sách vượt 1 không quá [(B·T + V)/η + 2T·√(2B)]/N.

*Chứng minh.* Phần đầu: Bổ đề 2 với dãy đạt η_r, và x_n(b_n) − x_n(a_n) ≤ 1 (O_n một phần tử thì hiệu bằng 0; nhiều phần tử thì mọi x ∈ (0; 1]). Phần sau: đặt
w = √(Z̃² + Q_Y²) và G = (B·T + V)/η. Đầu khung mà Z̃ + Q_Y > G thì w giảm qua khung; ngược lại w ≤ Z̃ + Q_Y ≤ G và qua một khung w tăng không quá T·√(2B). Vậy w ở
mọi đầu khung ≤ G + T·√(2B), và bên trong khung thêm không quá T·√(2B). Phần năng lượng: Z̃(N) ≥ Σ(ε_n − 1). ∎

### D3 (pin và thời gian sống)

Gọi khối i là K nhịp bắt đầu ở n_i, dùng chung E_b = b̂/N_rem tính ở đầu khối; ΔZ̃ là mức tăng của Z̃ từ đầu khối.

1. Sau m nhịp bất kỳ của khối: **Σ Ê ≤ E_b·(m + ΔZ̃)**.
2. Giả sử pin hết trước H. Gọi i là khối cuối cùng mà fuel gauge còn đọc > 0 ở đầu khối, m là số nhịp phục vụ được trong khối đó, g = 1 % là một bước gauge. Số nhịp theo
   kế hoạch sau m nhịp này thỏa

   **N_rem − m ≤ ΔZ̃ + (e_i + g·b(0)·1[pin hết ở khối sau])/E_b**,

   với e_i là năng lượng thật đã dùng trong khối trừ Σ Ê của m nhịp đó (gồm sai số LUT, chi phí đổi radio và nhịp đang chạy dở).

*Chứng minh.* (1) Z̃ tăng ít nhất Σ(ε − 1) và E_b không đổi trong khối. (2) Fuel gauge làm tròn xuống nên N_rem·E_b = b̂ ≤ pin thật ở đầu khối. Pin thật ở cuối khối bằng 0, hoặc dưới
g·b(0) khi khối sau đọc gauge bằng 0. Vậy b̂ ≤ Σ Ê + e_i + g·b(0)·1[…] ≤ E_b·(m + ΔZ̃) + e_i + g·b(0)·1[…]. ∎

Ý nghĩa: vì ngân sách được tính lại từ pin thật mỗi K nhịp, **sai số của LUT chỉ tính trong một khối, không cộng dồn cả lượt**. Với `fixed-budget`, khối đó là cả lượt nên sai
số cộng dồn. Bước lượng tử của gauge góp g·b(0)/E_b, tức cỡ 1 % số nhịp của lượt khi ngân sách ít đổi. Phần còn lại là ΔZ̃: pin chỉ hết sớm khi trong khối đó controller
buộc phải tiêu vượt ngân sách. Số nhịp ở đây là theo kế hoạch N_rem; số nhịp mất thật còn tùy sai số của N_rem.

## 6. Định lý không nói gì

1. **Không bảo đảm T ≤ D cho từng nhịp.** F dùng độ trễ dự báo và có thể rỗng. Tỉ lệ trễ hạn là số đo, không phải hệ quả của định lý.
2. D1 nói về độ trễ dự báo trung bình, không nói về N_ok. Phần liên quan trực tiếp tới N_ok là D3 (số nhịp mất vì hết pin); số nhịp trễ hạn thì không có cận.
3. Mốc nhìn trước dùng **đúng dãy trạng thái mà controller gặp**, gồm cả dãy trạng thái radio nó đã chọn. Định lý không so với một cách chọn radio khác, và không tính việc
   một hành động làm đổi t_wait, r̂ hay tuổi của q̂ ở nhịp sau. Lợi ích của hành động radio chỉ được đánh giá bằng mô phỏng và phần cứng (R1).
4. **Cận lỏng.** D1 chỉ có nội dung khi V > B·T. Ví dụ với số đo tuần 10 (s0 1,43 mJ, s10 7,20 mJ mỗi nhịp, p = 0,25, κ = 1): ngân sách ≈ 2,87 mJ, ε̄ ≈ 2,5, B ≈ 1,4, nên khung
   20 nhịp cần V trên 28. Khi E_b giảm thì B tăng. Bài báo khoảng cách đo được, không dẫn cận như một con số hiệu năng.
5. Điều kiện η > 0 của D2 là điều kiện về pin: phải có cách chạy vừa rẻ hơn ngân sách vừa xử lý tại chỗ nhiều hơn p. Trong đợt nghẽn hoặc khi pin thiếu, nhiều khung không thỏa; lúc đó Z̃
   và Q_Y tăng, chỉ còn bất đẳng thức từng khung, M1 và D3.
6. K5 không dùng hàng đợi ảo (mục 3.4).
7. Định lý **không** cho thấy hàng đợi ảo hơn luật tham lam có cùng chốt đếm; M3 còn chỉ ra khi nào hai luật trùng nhau. So sánh đó là việc của baseline `greedy-count`.

## 7. Bản C trên nRF52840

### 7.1 Giao diện

```c
void          ctrl_init  (ctrl_t *c, const ctrl_lut_t *lut, const ctrl_cfg_t *cfg);
uint8_t       ctrl_epoch (ctrl_t *c, const ctrl_obs_t *o);     /* bước 1–3: trạng thái radio cần có; gọi ở mọi nhịp */
ctrl_action_t ctrl_select(ctrl_t *c, const ctrl_obs_t *o);     /* bước 4–6, trong pha CTRL, marker D4 */
void          ctrl_commit(ctrl_t *c, const ctrl_result_t *r);  /* bước 8 */
void          ctrl_charge(ctrl_t *c, float uJ);                /* năng lượng ngoài nhịp: đổi trạng thái, kết nối lại */
```

- `ctrl_obs_t`: τ_n và lúc bắt đầu (ms, `uint32_t`), q, bận, t_svc, tuổi của gói trạng thái, trạng thái kết nối thật (đang dùng, đang kết nối lại, đã mất).
- `ctrl_result_t`: đã gửi hay không, mẫu goodput của lần gửi (0,01 đến 1).
- `ctrl_charge`: gọi ngay sau khi radio đổi trạng thái hoặc kết nối lại xong, với năng lượng lấy từ LUT, trước `ctrl_select` của nhịp đó. Bộ mô phỏng tính lại E_b sau khi trừ
  phần này; bỏ qua thì E_b của 100 nhịp đầu lệch 1 % và số nhịp trùng tụt xuống 99,3 % ở V nhỏ, pin thiếu.
- `ctrl_cfg_t`: V, p (tử và mẫu, số nguyên), D, H, b(0), tập trạng thái được phép.
- Controller không gọi radio, timer hay flash, không cấp phát động. Firmware đọc số đo và thực thi; `ctrl_epoch` chỉ trả trạng thái mong muốn, `ctrl_select` dùng trạng thái
  kết nối thật do firmware báo lại.

### 7.2 Số học

- float32 cho T̂, Ê, Z̃, Q_Y, r̂, Δ̄, E_b. Thời gian tuyệt đối và bộ đếm nhịp là số nguyên 32 bit; đổi sang float sau khi lấy hiệu.
- **Pin ảo giữ bằng số nguyên 64 bit, đơn vị nJ.** b(0) cỡ 7·10⁷ µJ; ở mức đó float32 chỉ phân giải 8 µJ, mỗi lần trừ sai tới 4 µJ.
- Chốt đếm chỉ dùng số nguyên: `n_loc < (n + 1) * num / den` với phép chia nguyên.
- Biên dịch với `-ffp-contract=off`, không `-ffast-math`: Cortex-M4F có lệnh nhân cộng gộp, để trình biên dịch tự gộp thì kết quả lệch bản trên máy tính.
- r̂ làm tròn 0,001 trước khi tra bảng, như bản Python.

### 7.3 Bảng LUT

Sinh tự động từ `lut.json` (I3 v1), không chép tay, sau khi bỏ hành động bị áp đảo (M2). Mỗi hành động ở mỗi trạng thái chỉ cần (T̂, Ê) cố định ở r̂ = 1; phần phụ thuộc r̂ là hai
đường gấp khúc chung cho cả trạng thái (thời gian và năng lượng ECHO theo độ dài khung). Ước lượng với 12 trạng thái kết nối, 3 hành động và 12 cỡ khung: khoảng 1,8 KB.

| Giới hạn | Giá trị | Ước lượng hiện tại |
|---|---|---|
| Flash của bảng | < 4 KB | ≈ 2,4 KB (LUT `g5-early-r0`: 13 trạng thái, 40 dòng) |
| RAM tĩnh | < 512 B | 104 B |
| Mã nguồn | < 300 dòng | 258 |
| Chi phí | < 1 % năng lượng và thời gian của nhịp, đo bằng marker D4 | một lần xét epoch ≈ 2.000 lần tính hàm mục tiêu mỗi 50 nhịp |

### 7.4 Nghiệm thu bản C

1. Python ghi lại đầu vào và quyết định của bản float32 trên trace dev (K1, K2, K3); bản C biên dịch trên máy tính phát lại đúng đầu vào đó: ≥ 99,9 % nhịp trùng cả
   hành động và trạng thái radio, và Z̃, Q_Y của hai bản lệch không quá 1 % (tuyệt đối khi giá trị dưới 1).
2. Cùng tệp đó chạy trên dongle: trùng 100 % với bản C trên máy tính.
3. Chốt đếm: không nhịp nào có n_loc < ⌊p·n⌋ trong mọi lượt phát lại.
4. Ca biên: q̂ chưa nhận lần nào, r̂ hết hạn, b̂ đọc 0, F rỗng, mất kết nối, đổi PHY thất bại, bộ đếm thời gian tràn 32 bit.
5. Chạy 30 phút liên tục trên dongle, không reset, không lệch Y; overhead đo theo bảng trên.

Mẫu goodput của r̂ trên phần cứng tính từ t_tx đo được so với t_tx trong LUT. Thời gian gửi bị lượng tử theo chu kỳ kết nối, nên ngưỡng coi là "danh nghĩa" chốt khi có số đo của
firmware mới, trước lượt chạy phần cứng.

## 8. Khác bản 05/11/2026

| Bản 05/11 | Bản này |
|---|---|
| 8 cặp (s, mức bảo vệ ρ), ràng buộc Π ≥ Π_min mỗi lần | s0…s10 × trạng thái radio; ràng buộc riêng tư dạng đếm, tỉ lệ tại chỗ ≥ p |
| V·T̂ + Z·Ê, Z tính bằng µJ | mọi hạng không thứ nguyên; thêm Q_Y |
| không có hành động radio | trạng thái radio theo epoch, có `off` |
| không bảo đảm riêng tư theo từng lượt | chốt đếm (M1) |
| E_b theo số lần suy luận còn lại | theo thời gian còn lại (v2.5) |
| định lý và `controller.c` chờ GVHD | SV1 làm cả hai, theo ủy quyền của GVHD ngày 24/12 |

## Tài liệu dẫn

[1] M. J. Neely, "Universal scheduling for networks with arbitrary traffic, channels, and mobility," arXiv:1001.0960, 2010.
[2] M. J. Neely, *Stochastic Network Optimization with Application to Communication and Queueing Systems*. Morgan & Claypool, 2010.
