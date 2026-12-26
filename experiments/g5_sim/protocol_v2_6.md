# Protocol mô phỏng G5 — v2.6 (thời gian gửi ngoài dải khung đã đo)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.6`. Người lập: SV1 (Lê Hải Châu), ngày 26/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, **sau khi có LUT thật** (`g5-early-r0`, bản dựng đầu ngày 26/12), trước mọi lượt chọn tham số và mọi lượt eval
trên LUT đó. Sửa tiếp theo §18 của v2.

## 1. Quan hệ với các bản trước

- v2.6 đổi đúng một luật: cách ngoại suy thời gian gửi t_tx(B, c) với khung dài hơn cỡ lớn nhất đã đo (§5.1, §5.2 của v2). Không điều nào khác thay đổi.
- Các văn bản sau giữ nguyên và còn hiệu lực:
  - `protocol_v2.md`, SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`
  - `protocol_v2_1.md`, SHA-256 `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983`
  - `protocol_v2_2.md`, SHA-256 `54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779`
  - `protocol_v2_3.md`, SHA-256 `96b58120e1946e28afd1a761bdb762aceebf518ec39ab603ebdfbe5bef0ce54d`
  - `protocol_v2_4.md`, SHA-256 `e82c95c92c468d2a3d340f2edf642408f1d0b18b98ecf8e31049ef5c39da003d`
  - `protocol_v2_5.md`, SHA-256 `7c8e2ca1b3abddcba1fbc613908b1ea1509754a42c7afada56f82d3c5942c2e8`
- Contract I3 v1 (SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`) giữ nguyên; LUT chứa số đo như cũ và tiếp tục ghi `id`, `sha256` của v2. Kế
  hoạch của mỗi lượt eval ghi SHA-256 của cả bảy văn bản.

## 2. Trạng thái dữ liệu lúc viết

- **Đã có** LUT thật bản dựng đầu (số đo tuần 9–13, dòng DS1 của SV3), chưa commit.
- **Trước khi viết U1**, SV1 đã thấy trên LUT đó: S6 (đạt), S28 (`check_theory.py`, seed dev 1–2: controller có sống hết lượt hay không, Z̃, Q_Y), và S1–S11 dừng giữa chừng
  vì lỗi ở mục 3.
- **Sau khi U1 đã viết và cài vào mã**, lượt S1–S11 chạy lại đạt hết và in ra dòng của S7 (N_ok của từng phương pháp so với Oracle, tính theo %) và S9 (lựa chọn khi φ = 0). Các dòng
  này dùng seed dev 1–2, tham số đặt sẵn (chưa chọn trên dev) và tải tổng hợp. U1 không đổi sau khi thấy chúng.
- **Chưa thấy**: so sánh phương pháp với tham số đã chọn trên dev, kết quả ở seed eval. Chưa có trace tải và trace kênh thật.
- Vì vậy U1 mang dấu **[sau LUT thật, trước chọn tham số]**.

## 3. U1: ngoại suy thời gian gửi

**Lỗi.** §5.2 quy định khung ngoài dải 64–4096 B thì kéo dài đoạn cuối, và §5.1 dùng cùng cách cho t_tx. Cửa sổ gửi ECHO ở k100 (H5, n = 12 mỗi cỡ) có trung bình
85,0 ms ở 2048 B nhưng 67,5 ms ở 4096 B, nên đoạn cuối có độ dốc âm. Trung vị của hai ô là 52,6 và 60,4 ms, tăng như phải có; hai lượt gửi lại (146 và 348 ms) kéo
trung bình của ô 2048 B lên. Kênh xấu tính khung như B/g byte, nên ở g thấp thời gian gửi ngoại suy ra số âm. Phép kiểm thứ tự thời gian của mô phỏng chặn lượt chạy.

**Luật mới.** Với B > B_max (cỡ lớn nhất đã đo ở trạng thái c):

t_tx,echo(B, c) = t_tx,echo(B_max, c) + max{độ dốc đoạn cuối, a(c)}·(B − B_max),

a(c) là thời gian phát tối thiểu trên không cho mỗi byte, tính từ đặc tả BLE chứ không chọn: một gói dữ liệu đầy, 150 µs, gói rỗng của central, 150 µs, chia cho số byte ATT gói
đó chở (244 B với gói 251 B).

| Trạng thái | Độ dốc đoạn cuối, ms/B | a(c), ms/B | Dùng |
|---|---|---|---|
| base | 0,0060 | 0,0057 | đo |
| k7.5 | 0,0074 | 0,0057 | đo |
| k30 | 0,0022 | 0,0057 | a(c) |
| k50 | 0,0038 | 0,0057 | a(c) |
| **k100** | **−0,0085** | 0,0057 | a(c) |
| L2 | 0,0049 | 0,0057 | a(c) |
| L4 | 0,0055 | 0,0057 | a(c) |
| L9 | 0,0091 | 0,0057 | đo |
| 1M | 0,0114 | 0,0101 | đo |
| 1M-k30 | 0,0105 | 0,0101 | đo |
| len27 | 0,0309 | 0,0189 | đo |
| Coded-k30 | 0,168 | 0,073 | đo |
| Coded-k30-len27 | 0,171 | 0,132 | đo |

- Trong dải đã đo giữ nguyên trung bình đo, kể cả chỗ không tăng. Không bỏ lượt gửi lại nào: chúng là một phần của kênh.
- Đường năng lượng M(B, c) giữ luật cũ: độ dốc đoạn cuối dương ở cả 13 trạng thái (0,21–3,8 µJ/B).
- **Tác động:** chỉ tới khung dài hơn 4096 B, tức kênh xấu (K2), lượt gom dài của K5, và s1, s3, s5 ở k30, k50, k100, L2, L4. Ở K1, K3 với s0 thì không đổi gì.
- **Hướng:** bất lợi hoặc trung tính cho mọi phương pháp dùng năm trạng thái đó khi kênh xấu. DPP là phương pháp đổi trạng thái được nên có thể mất nhiều nhất: luật cũ làm nó tưởng
  k100 gửi nhanh hơn khi kênh xấu đi.

## 4. Kiểm tra thêm (thêm vào §16)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S29 | t_tx(B/g, c) của mọi hành động gửi, mọi trạng thái, g từ 1 xuống 0,01 | dương; và khung dài hơn B_max thì không giảm khi B tăng |

## 5. Ghi nhận cho lab C, không phải luật

Cửa sổ gửi của khung dài ở k50 và k100 gần như không đổi giữa các lần lặp (49,3 ms với 1024 B ở cả hai trạng thái): lịch đo của H5 bắt đầu mỗi op ở cùng một pha so với connection
event. Nhịp tim thì không đồng bộ với radio. Chu kỳ thật của lab C phải bắt đầu ở pha ngẫu nhiên trong một connection interval.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| v2.1 | 25/12/2026 | E1–E9 | xem v2.1 |
| v2.2 | 25/12/2026 | F1–F11: K5 | xem v2.2 |
| v2.3 | 25/12/2026 | G1–G8: kênh K2, ô S9, kiểm tính chất K1 | xem v2.3 |
| v2.4 | 25/12/2026 | H1–H9: lấy mẫu lại năng lượng thật | xem v2.4 |
| v2.5 | 25/12/2026 | J1–J2: N_rem suy từ thời gian còn lại | xem v2.5 |
| **v2.6** | 26/12/2026 | U1: ngoại suy thời gian gửi không nhanh hơn thời gian phát của PHY | LUT thật bản dựng đầu, S6 và S28 trên seed dev; S7, S9 (seed dev 1–2) chỉ thấy sau khi đã cài U1 |
