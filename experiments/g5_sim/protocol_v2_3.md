# Protocol mô phỏng G5 — v2.3 (kịch bản K2, ô không tắc nghẽn, kiểm tính chất K1)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.3`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, trước khi có LUT thật (`g5-early-r0`), trước khi có trace kênh thật và trước mọi
lượt mô phỏng trên số đo. Sửa tiếp theo §18 của v2.

## 1. Quan hệ với các bản trước

- v2.3 định nghĩa đủ phần kênh của **K2**, cách chạy ô **φ = 0** (kiểm S9) và cách kiểm tính chất của tải **K1** (§12). K1, K3 và K5 không đổi gì:
  mã sau khi sửa chạy lại trùng từng số với trước khi sửa.
- Các văn bản sau giữ nguyên và còn hiệu lực. Chỗ nào khác nhau về kênh có g = 0 thì theo v2.3.
  - `protocol_v2.md`, SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`
  - `protocol_v2_1.md`, SHA-256 `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983`
  - `protocol_v2_2.md`, SHA-256 `54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779`
- Không đổi nội dung nào của LUT. Contract I3 v1 (SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`) giữ nguyên; LUT tiếp
  tục ghi `id` và `sha256` của v2. Kế hoạch của mỗi lượt eval ghi SHA-256 của cả bốn văn bản.

## 2. Trạng thái dữ liệu lúc viết

- **Chưa có** LUT thật, chưa có trace kênh thật, chưa có lượt mô phỏng nào trên số đo.
- Các luật G1–G3 được viết thành mã trước lần chạy K2 đầu tiên và không sửa sau khi thấy kết quả. K2 đã chạy trên LUT giả với kênh tổng
  hợp, chỉ seed dev 1–10. Seed eval 101–130 chưa chạy ở K2.
- G4 sửa một lần **sau** lần chạy K2 đó, vì kiểm S22 (kênh dựng tay) cho thấy bản đầu báo kênh tốt hơn thực tế: sàn 0,05 cao hơn g thật, và sau mỗi lần r̂
  hết hạn thì EMA cần khoảng 12 nhịp trễ mới nhận ra kênh vẫn xấu. Bản đầu: sàn 0,05, r̂ về 1 rồi lấy EMA như thường.
- Không điều nào ở mục 3 dành riêng cho DPP; mọi phương pháp chịu cùng luật.

## 3. Nội dung

### 3.1 G1: khung gửi khi kênh xấu (làm rõ §5.2)

g là goodput của ô 100 ms chia cho trung bình trace đứng yên 1 m, lớn hơn 1 thì lấy 1, làm tròn 0,01.

- Khung sẵn sàng lúc t₁. Khung bắt đầu phát ở thời điểm sớm nhất s ≥ t₁ có g > 0 và tính như B/g(s) byte, với g đọc một lần tại s.
- Tính từ t₁ quá 5 s mà khung chưa gửi xong thì nhịp đó là lỗi (tính trễ hạn). Năng lượng khung tính theo phần đã phát kịp trong 5 s; khung chưa bắt đầu thì
  bằng 0. Edge không nhận request này.
- Kết quả xong lúc g = 0 thì chờ ở edge tới khi kênh trở lại. Giới hạn 5 s chờ kết quả của §6 giữ nguyên.
- Trong lúc chờ kênh (trước khi phát hoặc khi đợi kết quả) thiết bị trả nền của trạng thái radio cộng δ_w. Không cộng năng lượng phát lại: ở BLE,
  peripheral chỉ phát sau khi nghe được central, nên khi mất hẳn kênh thì nó chỉ mở cửa sổ nhận như lúc giữ kết nối.
- Đơn giản hóa: kênh mất giữa lúc đang phát một khung thì khung đó vẫn tính là gửi xong, vì g chỉ đọc một lần.

### 3.2 G2: mất kết nối (thêm vào §5.2 và §6)

- g = 0 liên tục 4 s (supervision timeout của firmware, giống nhau ở mọi trạng thái radio) thì thiết bị biết đã mất kết nối.
- Từ lúc đó tới khi g > 0: thiết bị chỉ chọn được s10, không nhận gói trạng thái, nền là E_link/t_link như lúc đang kết nối lại (§5.2). **Không cộng
  thêm một lần E_link**: thời gian kết nối lại đã nằm trong các ô g = 0 của trace đo, vì ô chỉ có goodput sau khi kết nối xong.
- Khi kênh trở lại thì kết nối ở `base`; trạng thái đang dùng khác `base` thì trả thêm E_sw(c), t_sw(c), trong lúc đó vẫn chỉ chọn được s10.
- Biến thể và baseline có radio cố định cũng tự kết nối lại về đúng trạng thái của mình.
- Đang chủ động kết nối lại từ `off` mà kênh mất thì kết nối xong khi kênh trở lại.
- Nhịp bị ép s10 vì mất kết nối vẫn tính vào Y. Các phương pháp dùng G(r) không trừ phần này nên xử lý tại chỗ nhiều hơn mức cần; `greedy-count` và DPP
  thì trừ. Vì vậy ở K2 phép so có ý nghĩa nhất là DPP với `greedy-count`, và bài phải nêu điều này.

### 3.3 G3: gói trạng thái

Gói định kỳ có lúc tạo hoặc lúc nhận rơi vào ô g = 0 thì bỏ. Tuổi của q̂ vẫn tăng.

### 3.4 G4: r̂ (thêm vào §8.4)

- r̂ là EMA 0,3 của g(t₁) ở mỗi lần gửi, kể cả g = 0, với sàn 0,01 (độ phân giải của g).
- r̂ chỉ được cập nhật khi gửi, nên một giá trị thấp có thể tự giữ nó mãi: r̂ thấp → chọn s10 → không gửi → r̂ không đổi. Vì vậy r̂ hết hạn sau **W nhịp liên
  tiếp không gửi**, và sau mỗi lần kết nối lại: controller dùng r̂ = 1 cho tới lần gửi kế tiếp, và g của lần gửi đó thay hẳn giá trị cũ (không lấy EMA).
  Kênh vẫn xấu thì mỗi epoch chỉ mất một nhịp để đo lại.
- Dùng chung cho mọi phương pháp có r̂. Ở K1, K3, K5 kênh đứng yên nên r̂ luôn bằng 1 và luật này không tác động. Với kênh Gilbert–Elliott thì có tác động.

### 3.5 G5: kịch bản K2

- Tải như K1 (φ = 0,2), D = 500 ms, κ = 1, p quét như §11. K2 chỉ khác K1 ở kênh. Tham số chọn riêng trên dev của K2 (§13). K2 là kịch bản phụ, không có
  ngưỡng đạt.
- **Trace đo:** dùng loại "xa dần/qua tường tới mất kết nối", ít nhất **hai** lần đo ở hai phiên khác nhau, mỗi lần ≥ 10 phút: một cho dev, một
  cho eval. Mỗi trace lặp cho đủ H + 60 s (v2.1 §3.5); điểm bắt đầu trong trace rút đều theo seed. Chỉ có một lần đo thì dev và eval dùng chung, và bài phải
  ghi rõ. 30 seed eval dùng chung một lần đo nên CI95 của K2 **không** gồm độ biến thiên giữa các lần đo kênh.
- Lúc mất kết nối thật do edge ghi lại được so với quy tắc 4 s của G2; lệch thì báo, không sửa trace.
- Trước khi có trace đo: kênh tổng hợp "ở gần, đi xa, ngoài vùng, quay lại" (`walk_away`), chỉ để thử mã, không vào bài. Đến lúc chạy G5-final mà vẫn chưa
  có trace đo thì K2 báo bằng Gilbert–Elliott của §9 và ghi rõ là tổng hợp.
- Giữ nguyên hạn chế của §5.2: g áp như nhau cho mọi trạng thái radio, nên K2 không cho thấy lợi thế tầm xa của Coded hay 1M.

### 3.6 G6: ô không tắc nghẽn (S9)

Nhãn `S9-phi0.00`: φ = 0 (chỉ còn job nền thưa, 5 job/s), kênh đứng yên, nhịp cách đều 0,8 s, giữ tham số đã chọn ở K1 (như K3). Chạy trên cùng 30 seed eval, báo
N_ok, tỉ lệ từng hành động và từng trạng thái radio của mọi phương pháp. Ô này đứng riêng, không vào họ kiểm định nào.

### 3.7 G7: kiểm tính chất của tải K1

Lúc chọn tham số K1, trên từng seed dev: (a) q lớn nhất của job nền ≥ 8; (b) chính sách tham chiếu của §7.1 có ít nhất một nhịp s0 trễ hạn. Kết quả ghi
vào manifest (`k1_property`). Có seed dev không đạt thì bước lập kế hoạch từ chối chạy trên LUT thật; khi đó chỉnh bộ sinh tải và khai lại tham số theo §12.
Seed eval không bao giờ được kiểm hay lọc theo tính chất này.

### 3.8 G8: Oracle ở K2

Oracle của K1 mở rộng: bảng gồm cả khung chờ kênh, khung lỗi, khoảng mất kết nối và nền tương ứng, nên Oracle biết trước lúc kênh mất. Các phần bỏ qua giữ như cũ.

### 3.9 Kiểm tra thêm (thêm vào §16)

S3, S5, S7 áp dụng cho cả K2. Thêm:

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S19 | Kênh có g = 1 ở mọi ô so với C-static | trùng từng số |
| S20 | Khung gặp kênh mất, khung quá chậm, kết quả xong lúc kênh mất | thời gian và năng lượng khớp số tính tay |
| S21 | Mất kết nối ≥ 4 s: không nhịp nào gửi trong khoảng đó; thời gian ở nền kết nối lại đúng bằng tổng các khoảng | đúng từng ms |
| S22 | Kênh rất xấu (g = 0,01) một thời gian rồi tốt lại, không mất kết nối; chỉ có s0 thô và s10 | lúc kênh xấu ≥ 90 % nhịp là s10; trong vòng 2 epoch sau khi kênh tốt thì gửi lại |

## 4. Điều không đổi

N1, R1, κ, φ, p, D, cách chọn tham số, danh sách phương pháp, seed, mô hình năng lượng và độ trễ khi g > 0 giữ như v2, v2.1, v2.2.

## 5. Dự đoán ghi trước khi có LUT thật và trace đo

Không phải tiêu chí. Viết sau khi đã thấy K2 và S9 trên LUT giả (seed dev):

1. Ở K2, DPP và bản không hành động radio gần bằng nhau (chênh dưới 1 %), vì mô hình không cho trạng thái radio nào lợi thế về tầm xa.
2. DPP hơn `greedy-count` không quá 2 %; phần hơn các baseline dùng G(r) chủ yếu do cách đếm Y (mục 3.2).
3. Bỏ r̂ (r̂ ≡ 1) kém DPP dưới 1 %: việc biết đã mất kết nối quan trọng hơn ước lượng goodput.
4. Ở `S9-phi0.00`, các phương pháp có gửi s0 khác nhau dưới 1 % về N_ok, và device-only hết pin sớm nhất.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| v2.1 | 25/12/2026 | E1–E9 | xem v2.1 |
| v2.2 | 25/12/2026 | F1–F11: K5 | xem v2.2 |
| **v2.3** | 25/12/2026 | G1–G8: kênh K2, ô S9, kiểm tính chất K1 | như v2.2, thêm mô phỏng K2 và S9 trên LUT giả (seed dev); chưa có LUT thật, chưa có trace kênh thật |
