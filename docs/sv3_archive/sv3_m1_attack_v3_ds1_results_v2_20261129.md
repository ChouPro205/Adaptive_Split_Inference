# Attack v3 r5: kết quả phần a, b, c, d trên DS1, bản 2

Ngày 29/11/2026. Người lập: SV3. Nhánh `dev/ml-sv3`.

Bản này thay [bản 27/11](sv3_m1_attack_v3_ds1_results_20261127.md) (giữ nguyên), theo mục 2 và 3 tin 28/11 của SV1 (`ml/provenance/m1-sv1-evidence-20261128/`, SHA `1be930c1…`). Số liệu không đổi, vì không có lượt chạy mới; chỉ đổi cách trình bày, kèm một chỗ sửa làm tròn.

**Đọc trước.**
- Đây là số phát triển trên DS1 (N = 22). Bệnh nhân DS1 đã có trong tập train của checkpoint A.
- Phần a, b, d chỉ để cảnh báo sớm. Số của bài cho các hành động lấy từ lượt DS2 riêng tư (tuần 14), lượt này chỉ gồm a, b, d.
- Phần c: SV1 đóng nhánh R ngày 28/11. Phần c trên DS1 vào bài như kết quả âm và không chạy lại trên DS2.
- DS2 chưa mở.

## Những gì đổi so với bản 27/11

| Mục | Bản 27/11 | Bản này | Theo |
|---|---|---|---|
| Π_k ở k = 1 | Xấu nhất trên hai chế độ. Hàng s5 ra 0,063, lấy từ chế độ rải rác | Π theo nhịp trên toàn bộ nhịp test (= Π_v3; s10 là Π trên logits). Hàng s5 là 0,068 | Tin 28/11 mục 2(a) |
| Hai chế độ chọn nhịp | Gộp vào một số, chỉ kèm khoảng của điểm thắng | Hai bảng riêng (liên tiếp, rải rác), mỗi ô kèm khoảng, có số khối từng chế độ | Tin 28/11 mục 2(a) |
| Π của C0c 98 % | 0,075 | **0,074** (receipt: 0,07449) | Lập bảng H9 |
| Π_k10 phần c | Chỉ số xấu nhất | Thêm Π_k10 theo từng chế độ và kẻ tấn công mạnh nhất cho Π_k10 | Bảng H9 |
| Số epoch | Ghi là một hạn chế | Viết thẳng hệ quả: Π là cận trên; cách đọc "neither" không phụ thuộc vào điểm này | Tin 28/11 mục 2(b) |
| Vai trò phần c | Cảnh báo sớm, chờ quyết định 13/12 | Nhánh R đóng 28/11; kết quả âm trong bài, chỉ trên DS1 | Tin 28/11 mục 3 |

## 1. Lượt chạy và hồ sơ

| | Phần a, b, d | Phần c |
|---|---|---|
| Lệnh | `attack_m1_v3.py run --parts abd` | `noise_m1_v3.py run --part-a-dir <thư mục a, b, d>`, không có `--fallback-R` |
| Commit nguồn | `e55e82b` (commit file cho phép chạy) | `7dba869` (commit receipt a, b, d) |
| Thời gian (UTC) | 06:22–06:44, khoảng 22 phút | 06:57–08:52, khoảng 1 giờ 55 phút |
| Mã thoát, stderr | 0, trống | 0, trống |
| Receipt | `ml/provenance/m1-attack-v3-abd-run-20261127/receipt.json`, SHA `e3996a01…` | `ml/provenance/m1-attack-v3-c-run-20261127/receipt.json`, SHA `2e571b70…` |

- File cho phép chạy: `ml/provenance/m1-attack-v3-run-auth-20261127/`, SHA `6481e9a2…`, commit `e55e82b`. Chỉ DS1, `allow_DS2 = false`, nhiễu sinh mới mỗi epoch. SV1 đã kiểm lại ngày 28/11.
- Môi trường: RTX 5060, torch 2.14.0+cu130, TF32 tắt, chế độ tất định bật.
- `untracked_at_start` của hai receipt có 6 mục: 5 file sót từ tuần 8 (đã chuyển ra khỏi cây ngày 29/11) và chính thư mục provenance của lượt chạy, vì `git status` được chụp sau khi tạo thư mục đó. Không ảnh hưởng kết quả. Lượt DS2 sẽ chụp `git status` trước khi tạo thư mục.

## 2. Phần a và b: Π theo nhịp (ρ0)

Không đổi so với bản 27/11.

| Nguồn gửi | Π_v3 | CI95 | Kẻ tấn công mạnh nhất | Adv B-naive |
|---|---|---|---|---|
| S0c | 0,075 | 0,069–0,081 | B-naive ở S0c | 0,925 |
| s0 | 0,068 | 0,062–0,073 | ghép s0 → s8 | 0,817 |
| s2 | 0,068 | 0,062–0,073 | ghép s2 → s8 | 0,900 |
| s4 | 0,068 | 0,062–0,073 | ghép s4 → s8 | 0,919 |
| s5 | 0,068 | 0,062–0,073 | ghép s5 → s8 | 0,924 |
| s8 | 0,068 | 0,062–0,073 | B-naive ở s8 | 0,932 |
| s9 | 0,102 | 0,095–0,110 | B-naive ở s9 | 0,898 |
| s10 (logits FP32) | 0,287 | 0,279–0,298 | B-naive ở s10 | 0,713 |

## 3. Phần d: Π khi gộp k nhịp (ρ0), theo từng chế độ

Bảng do `make_part_d_tables.py` sinh từ receipt a, b, d (mục 8). Mỗi ô là Π_k của kẻ tấn công và cách gộp mạnh nhất trong chế độ đó, kèm khoảng.
- **Liên tiếp:** các khối k nhịp liền nhau, không chồng, trong phần test của từng bệnh nhân. CI95 bootstrap khối trong bệnh nhân, 2000 lần.
- **Rải rác:** mỗi bệnh nhân rút 200 lần, mỗi lần k nhịp không lặp, tổng 22 × 200 = 4.400 khối. Khoảng là phân vị 2,5–97,5 % trên 200 lần rút. Mỗi lần rút chỉ có 22 khối (một khối mỗi bệnh nhân), nên Π của một lần rút chỉ nhận vài giá trị rời nhau và khoảng rộng.
- **k = 1** lấy trên toàn bộ nhịp test (Π_v3 của phần b; s10 là Π trên logits của phần a). Ở chế độ liên tiếp, k = 1 trùng từng bit với Π_v3; script kiểm điều này. Giá trị rải rác ở k = 1 chỉ là một mẫu 4.400 nhịp của cùng đại lượng nên không báo; 0,063 của hàng s5 ở bản 27/11 đến từ mẫu này.

**Liên tiếp**

| Hàng | k = 1 (toàn bộ nhịp) | k = 2 | k = 5 | k = 10 | k = 20 | k = 50 | k = 100 |
|---|---|---|---|---|---|---|---|
| S0c | 0,075 (0,069–0,081) | 0,053 (0,050–0,056) | 0,044 (0,040–0,049) | 0,036 (0,031–0,042) | 0,029 (0,022–0,036) | 0,023 (0,013–0,033) | 0,017 (0,004–0,030) |
| s0 | 0,068 (0,062–0,073) | 0,048 (0,045–0,050) | 0,039 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,022 (0,012–0,033) | 0,017 (0,004–0,030) |
| s2 | 0,068 (0,062–0,073) | 0,048 (0,045–0,050) | 0,039 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,022 (0,012–0,032) | 0,017 (0,004–0,030) |
| s4 | 0,068 (0,062–0,073) | 0,048 (0,045–0,050) | 0,038 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,022 (0,012–0,033) | 0,017 (0,004–0,030) |
| s5 | 0,068 (0,062–0,073) | 0,048 (0,045–0,050) | 0,038 (0,034–0,043) | 0,035 (0,030–0,040) | 0,029 (0,022–0,037) | 0,022 (0,012–0,032) | 0,017 (0,004–0,030) |
| s8 | 0,068 (0,062–0,073) | 0,062 (0,059–0,065) | 0,041 (0,037–0,045) | 0,035 (0,030–0,040) | 0,030 (0,023–0,037) | 0,025 (0,015–0,035) | 0,023 (0,010–0,037) |
| s9 | 0,102 (0,095–0,110) | 0,071 (0,067–0,075) | 0,058 (0,052–0,064) | 0,052 (0,044–0,059) | 0,046 (0,036–0,055) | 0,040 (0,025–0,055) | 0,034 (0,016–0,053) |
| s10 (logits FP32) | 0,287 (0,279–0,297) | 0,218 (0,212–0,225) | 0,160 (0,151–0,169) | 0,140 (0,129–0,153) | 0,120 (0,104–0,137) | 0,102 (0,080–0,125) | 0,080 (0,054–0,108) |
| Số khối | 24.475 | 12.230 | 4.886 | 2.438 | 1.214 | 477 | 231 |

**Rải rác**

| Hàng | k = 2 | k = 5 | k = 10 | k = 20 | k = 50 | k = 100 |
|---|---|---|---|---|---|---|
| S0c | 0,042 (0,000–0,111) | 0,020 (0,000–0,063) | 0,011 (0,000–0,048) | 0,009 (0,000–0,032) | 0,003 (0,000–0,032) | 0,001 (0,000–0,016) |
| s0 | 0,036 (0,000–0,096) | 0,014 (0,000–0,048) | 0,006 (0,000–0,048) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s2 | 0,042 (0,000–0,143) | 0,014 (0,000–0,048) | 0,003 (0,000–0,032) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s4 | 0,038 (0,000–0,127) | 0,016 (0,000–0,048) | 0,005 (0,000–0,048) | 0,002 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s5 | 0,043 (0,000–0,095) | 0,014 (0,000–0,048) | 0,005 (0,000–0,048) | 0,001 (0,000–0,016) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s8 | 0,044 (0,000–0,127) | 0,014 (0,000–0,048) | 0,004 (0,000–0,048) | 0,001 (0,000–0,032) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s9 | 0,040 (0,000–0,111) | 0,017 (0,000–0,063) | 0,006 (0,000–0,048) | 0,003 (0,000–0,032) | 0,000 (0,000–0,000) | 0,000 (0,000–0,000) |
| s10 (logits FP32) | 0,178 (0,048–0,318) | 0,094 (0,000–0,190) | 0,063 (0,000–0,143) | 0,040 (0,000–0,095) | 0,028 (0,000–0,080) | 0,019 (0,000–0,063) |
| Số khối | 4.400 | 4.400 | 4.400 | 4.400 | 4.400 | 4.400 |

- Ở mọi hàng và mọi k ≥ 2, chế độ rải rác cho Π thấp hơn chế độ liên tiếp. Vì vậy giá trị xấu nhất theo định nghĩa đã khóa (dùng cho luật đạt ở phần c) chính là hàng rải rác; giá trị này vẫn có trong `part_d_tables.json`.
- **Rải rác:** ở k = 10, Π_k ≤ 0,011 ở mọi điểm gửi, trừ logits s10 (0,063). Gộp 10 nhịp rải rác là đủ để nhận đúng người gần như chắc chắn.
- **Liên tiếp:** Π giảm chậm hơn nhiều: khoảng 0,035 ở k = 10 và 0,017 ở k = 100 cho s0–s5. Chênh lệch này không do lấy mẫu. Một cách giải thích có thể là các nhịp liền nhau tương quan với nhau, nên một khối liên tiếp có thể bị nhận sai cùng lúc; nhịp rải rác trên cả phần test thì độc lập hơn. Mình chưa kiểm giả thuyết này.
- Cả hai chế độ đều ủng hộ ý "không che danh tính" trong threat model: ở k = 10, Π_k của mọi hàng đều dưới 0,15, kể cả ở chế độ liên tiếp.

## 4. Phần c: nhánh R (S2 + ρ2) và đối chứng C0c

Bảng lấy từ [bảng quyết định H9](sv3_m1_route_r_h9_decision_20261129.md) (sinh bằng script từ receipt phần c). Hàng C0c 98 % đã sửa thành 0,074.

| Cấu hình | Mục tiêu | α_t | macro-F1 | Π (CI95) | Kẻ tấn công mạnh nhất (Π) | Π_k10 | Kẻ tấn công mạnh nhất (Π_k10) | Π_k10 liên tiếp / rải rác | Dựng lại NRMSE / Pearson | Đạt trên DS1 |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 + ρ2 (R2) | 99 % | 0,0705 | 0,5679 | 0,067 (0,061–0,072) | B_composite_adaptive s8 | 0,005 | clean rho0 attacker at s8; rải rác, đa số | 0,034 / 0,005 | 0,057 / 0,998 | Không |
| S2 + ρ2 (R2) | 98 % | 0,2190 | 0,5601 | 0,070 (0,064–0,076) | B_composite_adaptive s8 | 0,003 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,035 / 0,003 | 0,098 / 0,995 | Không |
| S2 + ρ2 (R2) | 97 % | 0,3260 | 0,5575 | 0,072 (0,066–0,077) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,031 / 0,006 | 0,125 / 0,991 | Không |
| S2 + ρ2 (R2) | 95 % | 0,4114 | 0,5433 | 0,074 (0,068–0,080) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,033 / 0,006 | 0,143 / 0,989 | Không |
| S0c + nhiễu (C0c) | 99 % | 0,0353 | 0,5631 | 0,070 (0,065–0,076) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,034 / 0,006 | 0,191 / 0,980 | Không |
| S0c + nhiễu (C0c) | 98 % | 0,0628 | 0,5571 | 0,074 (0,068–0,081) | B_composite_adaptive s8 | 0,005 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,036 / 0,005 | 0,207 / 0,976 | Không |
| S0c + nhiễu (C0c) | 97 % | 0,0775 | 0,5512 | 0,078 (0,072–0,085) | B_composite_adaptive s8 | 0,005 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,036 / 0,005 | 0,217 / 0,974 | Không |
| S0c + nhiễu (C0c) | 95 % | 0,0912 | 0,5420 | 0,075 (0,069–0,081) | B_composite_adaptive s8 | 0,004 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,037 / 0,004 | 0,226 / 0,972 | Không |

- Mốc macro-F1 0,5398; Π_min = 0,5. Cả 8 điểm qua cổng macro-F1, nhưng Π chỉ 0,067–0,078 và Π_k10 ≤ 0,006. `selected_on_DS1` rỗng, cách đọc khai trước là "neither".
- So với lúc không nhiễu (Π(s2) = 0,068, Π(S0c) = 0,075), nhiễu ở các mức này gần như không nâng Π.
- **Quyết định:** SV1 đóng nhánh R ngày 28/11. Không hành động có nhiễu nào vào tập hành động. Trong bài, phần này là kết quả âm cho cơ chế và phạm vi đã thử, kèm đường Π–macro-F1 của cả hai cấu hình.

## 5. Số epoch thực chạy của các biến thể thích nghi (patience 5, tối đa 50)

| Điểm | Số biến thể thích nghi | Ít nhất | Nhiều nhất | Dừng trước epoch 20 |
|---|---|---|---|---|
| R2 99 % | 19 | 17 | 50 | 2 |
| R2 98 % | 19 | 19 | 50 | 2 |
| R2 97 % | 19 | 17 | 50 | 1 |
| R2 95 % | 19 | 19 | 50 | 3 |
| C0c 99 % | 22 | 16 | 50 | 3 |
| C0c 98 % | 22 | 18 | 50 | 1 |
| C0c 97 % | 22 | 17 | 50 | 2 |
| C0c 95 % | 22 | 16 | 50 | 1 |

- Biến thể thích nghi gồm B-adaptive và B-composite-adaptive (→ s4, s5, s8, s9, s10; C0c có thêm → s2) cho 3 seed, cộng A1 thích nghi.
- Cả 15 trên 164 lần train dừng trước epoch 20 đều là B-composite-adaptive → s8 (16–39 epoch). Đây cũng là kẻ tấn công mạnh nhất theo nhịp ở cả 8 điểm.
- **Hệ quả:** kẻ tấn công dừng sớm thấy ít lần rút nhiễu hơn, nên chỉ có thể yếu hơn so với khi train đủ. Do đó Π báo ra là cận trên. Ở Π ≈ 0,07 so với Π_min = 0,5, cách đọc "neither" không phụ thuộc vào điểm này.
- Bảng đầy đủ theo từng biến thể và seed: `epochs_run` trong `ml/provenance/m1-attack-v3-c-run-20261127/receipt.json`.

## 6. Lệch GPU − CPU ở epoch 1 (chỉ báo)

Không đổi. Trên 256 hàng mỗi đích s′: max |GPU − CPU| của u_s′ lớn nhất là 0,139 (C0c 98 %); tỉ lệ giá trị lượng tử ở s′ bị lệch không quá 0,16 % ở mọi điểm. Số theo từng điểm và đích nằm ở mục `gpu_cpu_epoch1` của receipt phần c.

## 7. Hạn chế

- **Chỉ DS1** (N = 22, đã có trong tập train của checkpoint A). Phần a, b, d sẽ đo lại trên DS2. Phần c chỉ có trên DS1 và không chạy lại.
- **Số epoch:** Π là cận trên (mục 5).
- **Bộ phân loại đóng băng**, chưa thử fine-tune có nhiễu. Tấn công dựng lại mạnh hơn (decoder có discriminator) không chạy, vì không cấu hình nào đạt.
- **Một phiên mỗi bệnh nhân:** tái định danh trong phiên dễ hơn liên kết giữa các phiên (threat model, Section III).

## 8. Cách chạy lại

Thư mục `ml/provenance/m1-attack-v3-ds1-report-v2-20261129/`:

| File | SHA-256 | Nội dung |
|---|---|---|
| `make_part_d_tables.py` | `01a27a21…` | Script; chỉ đọc JSON đã commit của receipt a, b, d |
| `part_d_tables.json` | `259092dd…` | Π_k theo từng chế độ và k, kẻ tấn công mạnh nhất, khoảng, số khối; giá trị xấu nhất theo định nghĩa đã khóa |
| `part_d_tables.md` | `aa55c0f6…` | Hai bảng ở mục 3 |
| `SHA256SUMS.txt` | `795bec46…` | SHA của ba file trên |

Chạy từ gốc repo:

```bash
python -I -B ml/provenance/m1-attack-v3-ds1-report-v2-20261129/make_part_d_tables.py --check
```

- Script kiểm SHA của receipt a, b, d và tin 28/11, kiểm từng file kết quả theo `tracked_copies` trong receipt. Sau đó nó kiểm hai điều:
  - Π ở k = 1, chế độ liên tiếp, trùng Π_v3;
  - giá trị xấu nhất trên hai chế độ trùng Π_k của `part-d-result.json`.
- Kết quả ngày 29/11:
  - `--check` thoát mã 0 ở chế độ thường và `-O`.
  - Trên một bản chép tạm, 7 trường hợp sai cố ý đều bị từ chối: sửa receipt, tin của SV1, `part-d-result.json`, `part-b-result.json`, `s10-rho0.json`, file `.md` và file `.json` đầu ra.
- Bảng phần c: `ml/provenance/m1-attack-v3-h9-decision-20261129/make_h9_table.py --check`.

Ở lượt DS2 riêng tư, bảng phần d sẽ trình bày theo cùng cách. Script này dùng làm mẫu, đổi đường dẫn và SHA của receipt DS2.

## 9. Chưa làm

- Lượt DS2 riêng tư (tuần 14), chỉ phần a, b, d theo r5 đã khóa. Cần một file cho phép chạy riêng; script kiểm ghim đường dẫn và SHA của tin cho phép của SV1. Cách trình bày Π_k ở mục 3 sẽ được ghi vào file đó trước khi mở DS2.
- Hình Π–macro-F1 của R2 và C0c: số đã đủ (phần c chỉ trên DS1).
- Hình Π theo k: làm khi có số DS2.
