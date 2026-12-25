# Protocol mô phỏng G5 — v2.4 (lấy mẫu lại năng lượng thật)

Mã tài liệu: `ASI-G5-SIM-PROTOCOL v2.4`. Người lập: SV1 (Lê Hải Châu), ngày 25/12/2026. SV1 quyết theo ủy quyền của GVHD.
Trạng thái: **ĐÃ KHÓA** từ commit đưa file này vào repo, trước khi có LUT thật (`g5-early-r0`) và trước mọi lượt mô phỏng trên LUT thật. Sửa
tiếp theo §18 của v2.

## 1. Quan hệ với các bản trước

- v2.4 làm rõ cách thực hiện §5.3 (năng lượng thật lấy mẫu lại từ chu kỳ đo) cho mọi kịch bản. Luật của các phương pháp không đổi gì.
- Có **hai chỗ khác** v2, đều nêu ở mục 3: nguồn số đo ở `base` cho G5-early (H5) và độ dài khung Rice (H8).
- Các văn bản sau giữ nguyên và còn hiệu lực:
  - `protocol_v2.md`, SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64`
  - `protocol_v2_1.md`, SHA-256 `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983`
  - `protocol_v2_2.md`, SHA-256 `54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779`
  - `protocol_v2_3.md`, SHA-256 `96b58120e1946e28afd1a761bdb762aceebf518ec39ab603ebdfbe5bef0ce54d`
- Định dạng LUT không đổi. Contract I3 v1 (SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6`) giữ nguyên; LUT tiếp tục ghi `id` và
  `sha256` của v2. Kế hoạch của mỗi lượt eval ghi SHA-256 của cả năm văn bản và của bộ chu kỳ đo.

## 2. Trạng thái dữ liệu lúc viết

- **Chưa có** LUT thật, chưa có lượt mô phỏng nào trên LUT thật.
- Các số đo dùng ở H5 đã có từ trước (tuần 9–13) và SV1 đã biết; danh sách phiên lấy theo luật gộp phiên của v2 §17.1, không chọn theo giá trị.
- Các luật H1–H7 được viết thành mã trước lần chạy đầu tiên và không sửa sau khi thấy kết quả. Đã chạy thử trên LUT giả với chu kỳ giả, chỉ seed dev 1–10.

## 3. Nội dung

### 3.1 H1: cấu hình và phiên đo

- "Cấu hình" ở §5.3 là: cặp (hành động, trạng thái radio) với E_dev và C; trạng thái radio với P nền và E_sw; một cấu hình duy nhất với E_link; hành động với E_enc.
- Mỗi seed rút đều một phiên đo cho mỗi cấu hình (luồng `session:<cấu hình>`) và giữ phiên đó cả lượt. Vì vậy lệch giữa các phiên (R4) đi vào độ biến thiên giữa các seed, không
  bị lấy trung bình mất trong một lượt.

### 3.2 H2: mỗi nhịp một chu kỳ đo

- Nhịp thứ n ở cấu hình (a, c) rút một chu kỳ trong phiên đã gán. Số thứ tự của chu kỳ chỉ phụ thuộc (seed, cấu hình, n), không phụ thuộc thứ tự gọi. Vì vậy
  mọi phương pháp chọn cùng hành động ở cùng nhịp thì gặp đúng một chu kỳ, và phép so ghép cặp theo seed giữ được nghĩa.
- E_dev và C đo trong cùng chu kỳ thì cũng rút cùng nhau. Khi hai đại lượng lấy từ hai phép đo khác nhau thì mỗi đại lượng rút riêng.
- Giá trị thật = giá trị LUT + (chu kỳ được rút − giá trị gộp của ô có chu kỳ). Ô được đo trực tiếp thì đó chính là chu kỳ được rút. Ô ước lượng thì đó là "giá
  trị ước lượng cộng phần dư" của §5.3.
- Ô có chu kỳ, theo thứ tự: chính (a, c); rồi (a, `base`); hành động chưa đo (`rice`, `s0c`) thì của s0 `raw`. Ở `off` chỉ dùng chu kỳ đo lúc radio tắt.

### 3.3 H3: đại lượng không theo nhịp

P nền, E_sw, E_link lấy trung bình của phiên được gán, không đổi trong cả lượt. E_sw(`off`) = 0, vì E_link được đo từ lúc dongle ngắt kết nối nên đã
gồm phần này. E_sw(`k100`) và E_sw(`L9`) khác nhau 6–8 lần giữa hai phiên (§11 của v2 đã nêu), nên hai trạng thái này biến thiên mạnh nhất giữa các seed.

### 3.4 H4: phần giữ theo LUT

- E_ctrl, δ_w, ΔP_st, ΔP_sec và mọi thời gian lấy theo LUT, không lấy mẫu lại. Độ nhạy của δ_w và E_dev ở §11 giữ nguyên.
- Controller, mọi baseline, Ê và phần dự báo chỉ thấy LUT gộp phiên. Thứ duy nhất của năng lượng thật mà controller thấy là fuel gauge (§7.1), lượng tử 1 % như trước.

### 3.5 H5: bộ chu kỳ đo (thay cột "G5-early" của §17.1 ở E_dev, C và P nền)

- Bộ chu kỳ là file JSON có SHA-256, do `make_energy_cycles.py` lập từ các file đo đã commit. Bộ của G5-early là `cycles/early-r0.json`.
- Theo luật gộp phiên của §17.1, dùng **mọi** phiên hợp lệ:

| Đại lượng | Phiên |
|---|---|
| E_dev, C ở `base` (C: s0–s9; E_dev: thêm `s10-fp32`) | B1, B2 (19/11); D0(b) 22/12 15:25; 24/12 14:49 và 15:08 |
| E_dev ở `off`, P(`off`) | B4-1, B4-2, B4-3 (29/10); D0a 14:44, D4 15:00, D0a2 15:22 (11/12) |
| P(`base`) | năm phiên ở hàng đầu và hai phiên H5 (03/12) |
| P nền các trạng thái khác, E_sw, E_link, E_enc của S0c | hai phiên H5 (03/12) |

- **Khác với bảng ở §17.1 của v2:** bảng đó ghi E_dev ở `base` của G5-early chỉ lấy tuần 10, vì lúc viết chưa có ba phiên D0(b). Nay có thêm ba phiên hợp lệ nên phải gộp cả
  năm. So với chỉ dùng tuần 10, E_dev(s10, `base`) đổi −1,8 % và E_dev(s2, `base`) đổi −4,6 %; C(s0 `raw`, `base`) đổi −3,4 %.
- LUT của cùng lượt **phải** lấy giá trị gộp từ chính bộ chu kỳ này. Mã từ chối chạy khi hai bên lệch quá 0,1 %, hoặc khi một cấu hình dùng được không có chu kỳ.
- Lab C có thêm phiên thì lập file mới, không sửa file cũ. G5-final dùng bộ gộp mọi phiên tới ngày khóa LUT 10/01.

### 3.6 H6: pin và Oracle

- Ē_ref và b(0) (§7.1) của mỗi seed tính trên năng lượng thật của chính seed đó, như §7.1 đã định.
- Oracle biết năng lượng thật (§10.2 của v2), gồm cả chu kỳ được rút ở từng nhịp. Không phương pháp trực tuyến nào biết được điều đó, nên tỉ lệ N_ok so với Oracle thấp hơn so với
  khi Oracle chỉ biết năng lượng trung bình. Bài phải nêu điều này cạnh con số.

### 3.7 H7: lượt gom của K5

Mỗi nhịp trong lượt giữ chu kỳ riêng cho cửa sổ thiết bị. Khung gom lấy một phần dư của C, của nhịp đầu trong lượt.

### 3.8 H8: độ dài khung Rice (khác §5.2 và §17.1 của v2)

- v2 định cộng M(B_n, c) − M(B̄, c) theo độ dài Rice của từng nhịp. v2.4 dùng độ dài trung bình B̄ = 238 B (DS1 train, 41.472 nhịp, `contracts/i1v2_r1_ref/rice_sizes_ds1.json`)
  cho mọi nhịp, cả năng lượng và thời gian.
- Sai số do cách này, tính bằng đường M của H5 trên các nhịp của trace early: khung trung bình của nhóm dev là 230 B, nhóm eval 244 B, nên năng lượng một nhịp s0
  `rice` (nền 0,8 s cộng khung) lệch −0,6…−0,1 % ở dev và −0,2…+1,5 % ở eval với PHY 2M và 1M; −1,2 % và +1,6 % với Coded. Sai số này như nhau với mọi phương pháp gửi Rice,
  và nhỏ so với phần Rice tiết kiệm được so với gửi thô (4–23 % tùy trạng thái, chưa trừ E_enc).
- Kết quả không có Rice (v2.1 E6) không bị ảnh hưởng. Bài ghi việc này ở phần giả định của mô phỏng.

### 3.9 H9: điều kiện chạy

LUT thật chỉ chạy khi có bộ chu kỳ đo; tên và SHA-256 của bộ ghi vào manifest chọn tham số và vào kế hoạch eval, hai bên phải trùng. Chạy không có bộ chu kỳ
(năng lượng thật bằng LUT) chỉ còn dùng để thử mã trên LUT giả.

### 3.10 Kiểm tra thêm (thêm vào §16)

S3, S5, S7 áp dụng cho cả khi có chu kỳ đo. Thêm:

| Mã | Kiểm | Đạt khi |
|---|---|---|
| S23 | Không dùng bộ chu kỳ | trùng từng số với mã trước v2.4 |
| S24 | Hai phương pháp khác nhau, cùng seed, cùng (hành động, trạng thái) ở cùng nhịp | cùng phần lệch năng lượng; Oracle hỏi trước ra đúng năng lượng của lượt chạy thật |
| S25 | Kỳ vọng của phần lệch (trung bình của các trung bình phiên) ở mọi ô | bằng 0: năng lượng thật và LUT có cùng trung bình |
| S26 | Chính sách cố định, pin vô hạn, có và không có bộ chu kỳ | cùng chuỗi hành động, cùng Ê, cùng độ trễ; chỉ năng lượng thật khác |

## 4. Điều không đổi

N1, R1, κ, φ, p, D, cách chọn tham số, danh sách phương pháp, seed, luật của DPP và baseline, mô hình độ trễ và kênh giữ như v2, v2.1, v2.2, v2.3.

## 5. Dự đoán ghi trước khi có LUT thật

Không phải tiêu chí. Viết sau khi đã thấy K1, K2, S9 và K5 với chu kỳ giả trên LUT giả (seed dev):

1. So với chạy bằng năng lượng LUT, chênh lệch d_static-best trung bình ở K1 đổi dưới 1 điểm phần trăm; CI95 rộng hơn.
2. Tỉ lệ N_ok của DPP so với Oracle giảm, giảm nhiều nhất ở K5.
3. Thứ hạng các phương pháp theo trung bình 30 seed không đổi, trừ các cặp vốn chênh dưới 1 %.

## Lịch sử phiên bản

| Bản | Ngày | Nội dung | Thấy số đo / kết quả? |
|---|---|---|---|
| v2 | 22/12/2026 | Bản khóa | xem v2 |
| v2.1 | 25/12/2026 | E1–E9 | xem v2.1 |
| v2.2 | 25/12/2026 | F1–F11: K5 | xem v2.2 |
| v2.3 | 25/12/2026 | G1–G8: kênh K2, ô S9, kiểm tính chất K1 | xem v2.3 |
| **v2.4** | 25/12/2026 | H1–H9: lấy mẫu lại năng lượng thật | như v2.3, thêm mô phỏng với chu kỳ giả trên LUT giả (seed dev); đã biết số đo năng lượng tuần 9–13; chưa có LUT thật |
