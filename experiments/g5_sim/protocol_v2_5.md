# Protocol mô phỏng G5 — v2.5 (số nhịp còn lại suy từ thời gian)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.5`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, trước khi có LUT thật (`g5-early-r0`) và trước mọi lượt mô phỏng trên LUT thật. Sửa
tiếp theo §18 của v2.

## 1. Quan hệ với các bản trước

- v2.5 định nghĩa N_rem của §8.1 v2, chỗ mà các bản trước để trống. Không điều nào khác thay đổi.
- Các văn bản sau giữ nguyên và còn hiệu lực:
  - `protocol_v2.md`, SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`
  - `protocol_v2_1.md`, SHA-256 `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983`
  - `protocol_v2_2.md`, SHA-256 `54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779`
  - `protocol_v2_3.md`, SHA-256 `96b58120e1946e28afd1a761bdb762aceebf518ec39ab603ebdfbe5bef0ce54d`
  - `protocol_v2_4.md`, SHA-256 `e82c95c92c468d2a3d340f2edf642408f1d0b18b98ecf8e31049ef5c39da003d`
- Contract I3 v1 (SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`) giữ nguyên; LUT tiếp tục ghi `id` và `sha256` của v2. Kế hoạch của mỗi
  lượt eval ghi SHA-256 của cả sáu văn bản.
- Đặc tả đầy đủ của controller, kèm các mệnh đề và định lý, nằm ở [controller_spec.md](controller_spec.md). Chỗ nào đặc tả khác protocol thì theo protocol.

## 2. Trạng thái dữ liệu lúc viết

- **Chưa có** LUT thật, chưa có lượt mô phỏng nào trên LUT thật.
- Lỗ hổng này lộ ra khi viết đặc tả controller, không phải từ kết quả mô phỏng. Sau đó SV1 có chạy thử trên LUT giả, seed dev 1–10, để biết mức ảnh hưởng: nhỏ,
  lúc lợi lúc hại, lớn nhất khi pin thiếu và V nhỏ. Vì vậy J1 mang dấu **[sau mô phỏng, LUT giả]**.

## 3. Nội dung

### 3.1 J1: N_rem

§8.1 đặt E_b = b̂/N_rem mà không nói N_rem lấy từ đâu; mã tới v2.4 dùng đúng số nhịp còn lại của trace. Thiết bị thật không biết số nhịp tương lai, vì nhịp tim đổi.
Nó chỉ biết còn phải chạy bao lâu. Từ v2.5:

N_rem(n) = max{(H − τ_n)/Δ̄_dài, 1},  Δ̄_dài = (100·Δ̄₀ + τ_n − τ_0)/(100 + n).

- H là độ dài lượt (v2.1 §3.5), tức thời gian thiết bị phải chạy giữa hai lần sạc, biết trước. τ_n là lúc nhịp hiện tại đến, tính từ đầu lượt.
- Δ̄_dài là khoảng nhịp trung bình từ đầu lượt, với Δ̄₀ = 800 ms (§8.4) làm giá trị đầu có trọng số 100 nhịp, bằng K. Không có tham số mới để chọn.
- Áp cho DPP và mọi biến thể của §10.3. `fixed-budget` tính một lần ở n = 0, nên E_b = b(0)·Δ̄₀/H.
- **Hướng:** trung tính hoặc bất lợi cho DPP, vì bớt một thông tin tương lai.
- Không tác động tới: các baseline (không dùng N_rem), Oracle (vốn biết trước), K5 (H = ∞), và b(0) = κ·N_arr·Ē_ref (đó là cách đặt pin của kịch bản, không phải thứ
  controller đọc).

### 3.2 J2: các luật được báo

- Kết quả chính dùng luật v2.5. `runs_law_v2.csv` (v2.1 §3.9) vẫn chạy đúng luật v2 lúc khóa, gồm cả cách đếm N_rem cũ.
- Luật v2.1 (chỉ khác v2.5 ở J1) còn trong mã để kiểm hồi quy. Trên LUT thật, chạy thêm luật này ở K1 trên seed dev, cùng V, để ghi mức ảnh hưởng của J1. Chỉ báo.

### 3.3 Kiểm tra thêm (thêm vào §16)

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S27 | Nhân quả: hai trace nhịp giống nhau tới giữa lượt, cùng H, sau đó khác nhau | mọi quyết định trước chỗ khác nhau trùng nhau |
| S28 | `check_theory.py` trên LUT đang dùng, seed dev | mọi mệnh đề và bất đẳng thức của đặc tả đúng trên từng lượt |

S28 phải đạt trước khi đọc kết quả của một LUT, cùng với `check_sanity.py`.

## 4. Đã xem xét và không đổi

Khi đã có chốt đếm (v2.1 E2), hạng Q_Y·1[gửi] trong hàm mục tiêu không còn cần để giữ Y (đặc tả, M1). Trên LUT giả, bỏ nó gần như không đổi kết quả ở V được chọn. Luật
giữ nguyên hạng này: đổi thêm một lần nữa không đem lại gì đo được, còn V nhỏ thì đã bị luật chọn V của §13 loại nếu kém.

N1, R1, κ, φ, p, D, cách chọn tham số, danh sách phương pháp, seed, mô hình độ trễ, năng lượng và kênh giữ như các bản trước.

## 5. Dự đoán ghi trước khi có LUT thật

Không phải tiêu chí: ở K1, J1 đổi N_ok trung bình của DPP dưới 0,5 %.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| v2.1 | 25/12/2026 | E1–E9 | xem v2.1 |
| v2.2 | 25/12/2026 | F1–F11: K5 | xem v2.2 |
| v2.3 | 25/12/2026 | G1–G8: kênh K2, ô S9, kiểm tính chất K1 | xem v2.3 |
| v2.4 | 25/12/2026 | H1–H9: lấy mẫu lại năng lượng thật | xem v2.4 |
| **v2.5** | 25/12/2026 | J1–J2: N_rem suy từ thời gian còn lại | như v2.4, thêm mô phỏng J1 trên LUT giả (seed dev); chưa có LUT thật |
