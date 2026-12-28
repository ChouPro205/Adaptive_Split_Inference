# Plan lượt DS2 riêng tư (KA6), nháp 3 ngày 28/12/2026

Người lập: SV3. Trạng thái: **nháp cuối trước khi khóa, chưa khóa, chưa được phép chạy; gửi SV1 duyệt trước tối 02/01**. Thay nháp 1 và nháp 2 (không đưa vào repo).
- Viết trước khi có bất kỳ số riêng tư nào trên DS2. Mới đọc **metadata** của DS2 để đếm nhịp (mục 2).
- Bản để khóa là file JSON `ml/configs/mitdb_m1_ds2_privacy_plan_v1.json`, cùng nội dung với file này. Hai bản khác nhau ở đâu thì theo JSON, vì mã đọc JSON.
- Lịch: khóa 03/01, chạy 05/01, muộn nhất 10/01. Sau lượt này DS2 đóng hẳn.

**Khác nháp 2:**
1. Π_v3(s9) ≥ 0,5 trên DS2: chỉ báo, không mở lại câu hỏi bottleneck (mục 3).
2. Có số đếm nhịp DS2 tính từ metadata, và tên + SHA đủ của mọi file DS2 dùng ở phần (a) (mục 2).
3. File dự đoán từng nhịp của `s10-int8` nằm trong bàn giao cho SV1, hạn 09/01 (mục 7).
4. Hai câu hỏi ở nháp 2 đã có trả lời, chuyển thành quyết định (mục 8). Golden hạn tối 05/01.
5. Căn cứ ghi SHA của **bảy** văn bản protocol G5 (thêm v2.5, v2.6).
6. Đã có số DS1 của 17 cặp; đã có mã, test và smoke (mục 5).
7. **Bốn điểm mới cần SV1 xác nhận**, lộ ra khi viết mã (mục 9).

## 0. Căn cứ

| Nguồn | Phần dùng |
|---|---|
| Protocol tấn công v3 r5 (`9235b795…`), file khóa `b3a89cbb…` | `official_DS2_privacy_round`: phần a, b, d trên 21 bệnh nhân DS2; cùng cách tấn công, huấn luyện lại trên DS2 |
| Protocol tấn công v2 (`7a174dd9…`), `privacy_metric` và `data.official` | Định nghĩa Π, bootstrap theo khối, chia theo thời gian, N = 21, bộ giải A1 học trên DS1 train, số đếm nhịp |
| Phụ lục b17 (`13f0c15a…`), kết quả DS1 ở `4b5c908` | 17 cặp cho s1, s3, s6, s7; mục b và mục k |
| Quyết định H9 và SV1 ngày 28/11 | Nhánh R đóng: không cấu hình nào của phần c lên DS2 |
| Protocol G5, §3.1 và §14.1 | Dự đoán DS2 của `s10-int8` lấy từ lượt này |
| Plan KA4 (`fe4a33f9…`) và gói `ml/results/s10-int8-v1/` | Phần (b) |
| Lượt DS2 chất lượng 10/12, `summary.json` `5b13a5d3…` | Ngưỡng 19/20 × macro-F1_DS2(A, FP32) |

SHA-256 bảy văn bản protocol G5. v2.1–v2.6 không đổi phần về `s10-int8` ở §3.1 và §14.1:

| Bản | SHA-256 |
|---|---|
| v2 | `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64` |
| v2.1 | `0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983` |
| v2.2 | `54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779` |
| v2.3 | `96b58120e1946e28afd1a761bdb762aceebf518ec39ab603ebdfbe5bef0ce54d` |
| v2.4 | `e82c95c92c468d2a3d340f2edf642408f1d0b18b98ecf8e31049ef5c39da003d` |
| v2.5 | `7c8e2ca1b3abddcba1fbc613908b1ea1509754a42c7afada56f82d3c5942c2e8` |
| v2.6 | `30a69fb1ea2c0502248429ac57954342fc9a6de7b0155bd0965d977fac4121ac` |

## 1. Đã biết gì về DS2 lúc viết

- Cả nhóm đã thấy số **chất lượng** DS2 của đường CPU và đường DPU (protocol G5 v2 §0).
- **Chưa có số riêng tư nào trên DS2.** Chưa có kẻ tấn công nào huấn luyện hay đánh giá trên DS2.
- Chưa có nhãn hay macro-F1 nào của `s10-int8` trên DS2.
- Đã biết mọi số riêng tư DS1, gồm cả 17 cặp: Π cận trên ở s1, s3, s6, s7 đều khoảng 0,068.
- Đã biết số nhịp DS2 theo từng người (bảng ở mục 2), tính từ metadata.

## 2. Dữ liệu

**File** (`ml/data/processed/mitdb-ds1ds2-m1-v3-r2/`, đúng bộ mà lượt chất lượng đã dùng):

| File | Dùng ở | SHA-256 |
|---|---|---|
| `test_aux22_X.npy` | (a), bỏ bản ghi 202; (b), đủ 22 bản ghi | `0068168834593bc58dd8fd18385e9557c2ebdafee673e9c9814a4460281483fb` |
| `test_aux22_metadata.csv` | như trên | `6bf4963acb6a37df83d6a7da92fa1b6560456bc74c72a3e21c3e845b597801ca` |
| `test_aux22_y.npy` | chỉ (b), nhãn lớp | `2a8d930149d533815ee52f2621d2b919532416be0dabb8983a68f6ee4447f9b3` |
| `train_X.npy` (DS1) | chỉ bộ giải A1 | `de7be152afcd01ae453ddc1e42655c21bd05bc6e46c633893095cd9a342393b9` |
| `train_metadata.csv` (DS1) | chỉ bộ giải A1 | `da94f4bb273305c957798049e0f9a09799ae4c03f4bd467a8262fc0f9147737b` |

**Danh tính và cách chia của phần (a).**
- DS2 bỏ bản ghi 202 (cùng người với 201 của DS1 train), N = 21.
- Phần kẻ tấn công r_peak_sample < 314200; phần test r_peak_sample > 335800; bỏ đoạn giữa. Validation của kẻ tấn công là ⌈0,2 n⌉ nhịp cuối phần kẻ tấn công của mỗi bản ghi. Cùng luật với DS1.

**Số đếm từ metadata** (protocol v2 `data.official.counts`; tính ngày 28/12, không mở mảng tín hiệu, không chạy mô hình):

| | DS2 (lượt này) | DS1 (lượt thử) |
|---|---|---|
| Số người | 21 | 22 |
| Tổng số nhịp | 47.552 | 50.995 |
| Bị bỏ quanh mẫu 325.000 | 1.562 (3,3 %) | 1.681 (3,3 %) |
| Phần kẻ tấn công | 23.071 (18.448 huấn luyện + 4.623 validation) | 24.839 |
| Phần test | 22.919 | 24.475 |
| Mỗi người, phần kẻ tấn công | 731–1.592 | 767–1.637 |
| Mỗi người, phần test | 736–1.549 | 799–1.613 |
| Tỉ lệ người đông nhất | 6,83 % | 6,59 % |

Người ít nhất vẫn có 736 nhịp test, đủ cho khối k = 100.

**Dữ liệu của bộ giải A1** (protocol v2: DS1 train): 18 bản ghi, 41.472 nhịp, chia 33.170 huấn luyện và 8.302 validation. Không người nào của DS2 nằm trong đó.

## 3. Phần (a): tái định danh trên DS2

**Cặp đo, chỉ ở ρ0 (checkpoint A).**

| Khối | Nội dung | Huấn luyện trên DS2? |
|---|---|---|
| a1. B_naive | s0, s2, s4, s5, s8, s9, s10 (logits), s0c; mỗi điểm 3 seed | Có, 24 kẻ tấn công |
| a2. A1 | Bộ giải học trên DS1 train; chỉ báo, không vào Π | Không, chỉ DS1 |
| a3. B_composite của r5 | 27 cặp nguồn–đích | Không, dùng kẻ tấn công a1 ở điểm đích |
| a4. B_composite bổ sung | 17 cặp: s1 (6), s3 (5), s6 (3), s7 (3) | Không, như trên |
| a5. Bỏ phiếu k nhịp | Phần d của r5, thêm bốn nguồn của a4; k ∈ {1, 2, 5, 10, 20, 50, 100}, liên tiếp và rải rác, gộp hard, soft, mean | Không |

**Chỉ số** (định nghĩa đã khóa, không đổi):
- Π = 1 − Adv, Adv = (bacc − 1/N)/(1 − 1/N), trung bình 3 seed; CI95 bootstrap theo khối 10 nhịp, 2.000 lần, seed 20261105.
- Π_v3(s) = 1 − max Adv giữa B_naive và B_composite.
- **Ở s1, s3, s6, s7, Π và Π_k10 chỉ là cận trên**, vì không có kẻ tấn công huấn luyện riêng ở đó. Mọi bảng ghi rõ điều này cạnh số.
- Π_k10 = 1 − max trên {hard, soft, mean} × {liên tiếp, rải rác}.
- `s10-fp32`, `s10-int8`: Π = 1 theo cấu tạo vì không gửi gì. LUT không có dòng này; bảng trong bài ghi 1 kèm chú thích. Π của logits báo riêng.
- `rice` giải ra đúng tensor của s0 thô nên cùng Π với s0 theo cách đo này. Độ dài khung Rice lộ một phần loại nhịp; phép đo này không tính điều đó, bài ghi ở hạn chế.
- Π_min = 0,5 chỉ để đối chiếu, không lọc hành động.

**Khai trước cách đọc.**
- Bảng ΔΠ = Π_DS2 − Π_DS1 cho cả 12 dòng (s0, s0c, s1 … s9, logits), kèm CI95 của hai bên, không ngưỡng. N khác nhau (21 và 22) nên chỉ so Adv đã chuẩn hóa.
- Số DS2 là số chính của bài; số DS1 là số phát triển.
- Dự kiến: trên DS1 s0 … s8 đều có Π ≈ 0,07, nên DS2 nhiều khả năng cũng thấp và không điểm cắt nào có gửi dữ liệu đạt 0,5.
- Π_logits < 0,5 thì ghi là tính chất của bài toán, không hạ Π_min.
- **Π_v3(s9): chỉ báo, kể cả khi ≥ 0,5; không mở lại câu hỏi bottleneck.** Câu "mở lại" trong r5 dành cho phần a trên DS1 và đã đọc xong (Π_v3(s9) = 0,102). r5 cũng cấm chọn cấu hình theo DS2. r5 giữ nguyên, không sửa.

**Không chạy trên DS2:** ρ1, ρ2, phần c (R2, C0c), p3, và khoảng Π theo seed phòng thủ (mục 3(c) của protocol v2, chỉ dành cho ρ1).

## 4. Phần (b): macro-F1 của s10-int8 trên DS2

- **Điều kiện chạy.** Cổng DS1 validation đã đạt ngày 24/12 (0,5641, ngưỡng 0,5398). SV1 xác nhận dongle cho đúng từng byte như bản tham chiếu, **muộn nhất tối 05/01**.
  - Nhánh thiết bị đã có kết quả đạt ngày 25 và 26/12 (`results/week16/device/int8/`, commit `b4d7ed6`): 375/375 lớp và 200/200 nhịp ngẫu nhiên, đúng gói `85320b92…`. Kết quả này chưa vào main và chưa được SV1 xác nhận cho plan này.
  - Lỗi firmware: SV1 sửa firmware. Lỗi gói INT8, hoặc tối 05/01 chưa đạt: bỏ phần (b), không lượng tử lại, G5 dùng s10 FP32, DS2 đóng.
- **Đầu vào:** ba file `test_aux22_*` ở mục 2 (49.687 nhịp), và gói INT8:
  - `s10_int8_params.npz` `6fa369a2f1f18e04a9a4982830fb60e2b7a6ad71a0c9b230daa8a5271f3624f4`;
  - `s10_int8_ref.py` `663e848926ec3f4d2d7b813effebb6b2d877bc9e55cb39ff5e8f15b196ce41f2`;
  - `manifest.json` `85320b92d09ff6511b7ee4649a036e0c3813a69bd1306e0bc85db968ae52913c`.
- **Trước khi mở DS2:** 20 nhịp golden trùng ở cả 15 lớp; chấm lại DS1 validation và phải ra đúng từng số trong `quality.json` của gói.
- **Chạy:** bản tham chiếu số nguyên trên CPU, hai lượt chia lô khác nhau, phải trùng từng byte. Ra 49.687 dòng, cùng cột và thứ tự với `predictions.csv` của lượt chất lượng, tên đường `s10-int8`.
- **Chấm:** hàm `rows_report` của `evaluate_ds2_quality_v2.py`, hai dòng `test_main` (47.552 nhịp) và `test_aux22`:
  - macro-F1 bốn lớp bằng phân số chính xác, CI95 bootstrap theo bệnh nhân;
  - cổng 19/20 × macro-F1_DS2(A, FP32) = 4785141311126511/13040530639568560 ≈ 0,366944;
  - tỉ lệ khớp nhãn với `fp32_A`.
- Kết quả chỉ dùng cho điều kiện (2) ở §3.1 của protocol G5 v2 và làm đường dự đoán của `s10-int8` ở G5-final. Đạt hay không đều báo.

## 5. Mã nguồn, kiểm thử, máy

| File | SHA-256 |
|---|---|
| `ml/configs/mitdb_m1_ds2_privacy_plan_v1.json` | `86111f14cbbb1e8737855200cc5d74ce1b57b6f9f8f63b28364dfeabb81b52c1` |
| `ml/manifests/mitdb-ds2-privacy-m1-v1/plan-manifest.json` | `08f5938e6524b15cb9dd584c46f048bd8e7b6662aa00a91fa03dfbaf2c97b279` |
| `ml/scripts/attack_m1_v3_ds2.py` | `c237a387086fc6843786b55671069601514289af658ce9f53b2fd4fbf2482628` |
| `ml/scripts/test_attack_m1_v3_ds2.py` | `71904560898bf1595771c15436aa4e89cba5087b1adbdd0517d16cdd6a0ccf60` |
| `ml/scripts/score_s10_int8_ds2.py` | `7bd6af708a79f9ab0b6646cfb208aaca9a7670828765773501b6af28824de474` |
| `ml/scripts/test_score_s10_int8_ds2.py` | `b4cadc5f54e40403ecbecb9334f7a62513afc7cf094151635ddbd0e423a03131` |

- `attack_m1_v3_ds2.py` không tự tính số nào mới. Mọi số do hai runner đã khóa tính (`attack_m1_v3.py` `edb73a06…`, `attack_m1_v3_b17.py` `25a0f767…`); hai file đó không sửa. File mới chỉ thêm phần đọc DS2, bộ giải A1 học trên DS1 train, cổng file cho phép, biên bản và bảng ΔΠ.
- Seed: kẻ tấn công 20261030, 20261031, 20261101; A1 20261030; bootstrap 20261105; nhịp rải rác SeedSequence([20261120, 4, pair_key, k]), pair_key như r5 và 101, 103, 106, 107 cho s1, s3, s6, s7. Không có dòng ngẫu nhiên mới.
- Máy: i5-12400F, RTX 5060 8 GB, Windows 11, Python 3.11.9, torch 2.14.0+cu130. Huấn luyện trên GPU, đánh giá composite trên CPU.
- **Đã kiểm ngày 28/12, chỉ trên dữ liệu giả:** 35 test đạt ở chế độ thường và `-O`; test của hai runner cũ vẫn đạt (17 và 34); một lượt `run` trọn vẹn với bộ đọc dữ liệu giả; smoke hai lần cho kết quả trùng nhau.
  - B_naive của file mới trùng từng số với runner v2 (s0, s2, s8) và v3 (s9, logits, s0c) trên cùng dữ liệu.
  - Đổi các nhịp phía kẻ tấn công của DS2 thì A1 không đổi, tức bộ giải không học từ DS2.
  - Cột DS1 của bảng ΔΠ trùng LUT DS1 r2 ở cả 11 hành động (Π, hai đầu CI95 và Π_k10).
- **Smoke đúng cỡ DS2 trên nhịp giả:** phần (a) kèm 17 cặp mất 38 phút (47.544 nhịp của 21 người giả, tối đa 50 epoch, đủ mọi k), RAM đỉnh 8,4 GB, GPU 1,0 GB. Phần (b) khoảng 9 phút, ngoại suy từ 2.000 nhịp. Chưa tính thời gian băm file và kiểm S0c từng nhịp.
- **Chưa kiểm:** chưa chạy trên dữ liệu MITDB; phép chấm lại DS1 validation ở phần (b) mới thử bằng dữ liệu giả, lượt thật sẽ chạy nó trước khi mở DS2.
- Kiểm trước khi ra số: SHA và trạng thái commit của mọi file; số đếm ở mục 2; golden 20 nhịp ở s0 … s10 và s0c trùng từng bit; kẻ tấn công nạp lại cho đúng dự đoán đã lưu. Sai một chỗ thì dừng.

## 6. Lỗi kỹ thuật

- Chỉ chạy lại khi có lỗi kỹ thuật: crash, mất điện, hết bộ nhớ, sai SHA đầu vào. Báo SV1 nguyên nhân **trước** khi chạy lại; cùng seed, thư mục mới, giữ log cả hai lần.
- Mã tự chặn: thư mục của một lượt đã bắt đầu thì không dùng lại; lượt sau cần file cho phép mới ghi `attempt` lớn hơn và `rerun_reason`.
- Lượt đã chạy xong là kết quả cuối, dù số thế nào. Mã từ chối chạy lại.
- Lỗi trong mã phát hiện sau khi thấy số: báo SV1, sửa thành phiên bản mới, chạy lại phần bị ảnh hưởng, báo cả hai kết quả.

## 7. File cho phép và bàn giao

- `M1_DS2_PRIVACY_AUTHORIZATION` do SV1 ký, `allow_DS2 = true`, `attempt = 1`, `allow_items` liệt kê phần được chạy: `a` (a1–a3 và a5 của r5), `b17` (a4), `k17` (a5 cho bốn nguồn mới), `s10` (phần b). `b17` cần có `a`; `k17` cần có `b17`.
- Có mục `s10` thì phải điền `s10_golden_evidence`: nơi ghi kết quả golden trên dongle.
- File ghim đường dẫn và SHA của 14 file: plan JSON, manifest, hai script và hai test mới, hai runner cũ, r5 và file khóa, phụ lục b17, khóa checkpoint, manifest gói INT8, `summary.json` của lượt chất lượng. Cả 14 file phải đã commit.
- Golden được xác nhận trước lúc ký thì chỉ cần **một** file cho phép. Chưa thì ký file thứ nhất không có `s10`; file thứ hai chỉ mở `s10`, trỏ đúng plan đó, chạy một lần vào 06, 08 hoặc 09/01.
- Bàn giao: biên bản, bảng Π, Π_k10, ΔΠ, kết quả phần (b), SHA256SUMS; dòng LUT DS2.
- **File dự đoán từng nhịp của `s10-int8`** (49.687 dòng) gửi SV1 trước hết 09/01, không qua GitHub. G5-final cần nó để ghép macro-F1 theo từng nhịp.
- **File theo từng nhịp chỉ SV1 và SV3 giữ**, không gửi SV2, không đưa lên GitHub. Repo chỉ có số tổng hợp và SHA.

## 8. Quyết định của SV1 đã đưa vào

| Câu hỏi | Quyết định (20/12, 25/12) | Ở mục |
|---|---|---|
| Chỉ đo ρ0 | Đồng ý | 3 |
| Thêm s1, s3, s6, s7 (17 cặp) | Đồng ý; luôn ghi cận trên; đã chạy trước trên DS1 | 3 |
| Mục k của 17 cặp trên DS2 | Đồng ý; không huấn luyện thêm, cùng pair_key, cận trên, chỉ báo | 3 |
| Phần (b) có điều kiện | Được; giữ s10 INT8 trong plan; golden hạn tối 05/01 | 4 |
| Tách hai file cho phép | Đồng ý; plan khóa đủ hai phần ngày 03/01, file thứ hai chỉ mở `s10` | 7 |
| Π_v3(s9) ≥ 0,5 trên DS2 | Chỉ báo, không mở lại | 3 |
| Π của s10 | LUT không có dòng; bảng trong bài ghi 1 theo cấu tạo; logits báo riêng | 3 |
| Ai giữ file từng nhịp | SV1 và SV3; file `s10-int8` gửi SV1 trước hết 09/01 | 7 |

## 9. Bốn điểm cần SV1 xác nhận trước khi khóa

1. **Cách dừng huấn luyện của bộ giải A1.** Protocol v2 chỉ ghi "học trên DS1 train", không ghi dừng theo phần nào. Mình chọn: mỗi bản ghi DS1 train giữ ⌈0,2 n⌉ nhịp cuối để dừng sớm, chuẩn hóa theo phần còn lại. Đây là luật sẵn có của kẻ tấn công, áp sang DS1 train. A1 không vào Π.
2. **Bỏ phiếu soft ở s0, s2, s4, s5, s8.** Trên DS1, lượt thử v2 không lưu xác suất nên B_naive ở năm điểm này không có soft. Trên DS2 thì có. Mình chọn: Π_k10 của DS2 lấy đủ mọi cách gộp (có thể thấp hơn, tức thận trọng hơn); riêng cột ΔΠ_k10 chỉ dùng các cách gộp mà cả hai bên đều có.
3. **Chạy lại sau lỗi cần file cho phép mới** (trường `attempt`). Nháp 2 chỉ yêu cầu báo SV1 trước.
4. **Golden:** SV1 xác nhận kết quả 25–26/12 là đủ cho điều kiện ở mục 4 thì ngày 03/01 ký một file cho cả bốn mục.

## 10. Lịch

| Ngày | Việc |
|---|---|
| 28/12 | Đếm nhịp, mã, test, smoke, nháp này |
| ≤ 02/01 (tối) | SV1 nhận nháp cuối kèm kết quả 17 cặp và `g5_stats.py` |
| 03/01 | Khóa plan, commit, gửi SHA; SV1 ký file cho phép |
| 05/01 (muộn nhất 10/01) | Chạy (a), kèm (b) nếu mục `s10` đã mở; báo số trong ngày |
| 06, 08 hoặc 09/01 | (b), nếu mở bằng file thứ hai |
| 07/01 | Không chạy, không sửa mã |
| 09/01 | Gửi SV1 file từng nhịp của `s10-int8` |
