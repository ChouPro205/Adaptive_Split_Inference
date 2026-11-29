# Nhánh R: bảng quyết định H9

Ngày 29/11/2026. Người lập: SV3. Nhánh `dev/ml-sv3`.

**Đọc trước.**
- Đây là phần bàn giao H9 theo mục 3 tin 28/11 của SV1 (lưu đúng byte ở `ml/provenance/m1-sv1-evidence-20261128/`, SHA `1be930c1…`). Hạn push là 02/12, thay hạn 11/12 cũ.
- Số liệu lấy từ lượt phần c trên DS1 ngày 27/11 (receipt `2e571b70…`). Không có lượt chạy hay huấn luyện mới; DS2 chưa mở.
- Bảng do script sinh từ receipt, nên mọi số đều truy được về hồ sơ (mục 7).

## 1. Tiêu chí khai trước

Nguồn: protocol r5 `ml/configs/mitdb_m1_attack_protocol_v3_r5.json` (SHA `9235b795…`), khóa ngày 26/11 (file khóa `b3a89cbb…`), mục `part_c_rho2_and_s0c_noise_control.action_set_rules_declared_before_run`. Script chép nguyên văn luật vào `h9_decision_table.json`.

- **Đạt trên DS1** ở mức α khi: macro-F1 ≥ 19/20 × F1_A = 0,5398, Π ≥ 0,5 và Π_k10 ≥ 0,5. Cả ba so bằng ước lượng điểm, theo kẻ tấn công, cách gộp và chế độ chọn nhịp mạnh nhất.
- Π_k10 lấy trường hợp xấu nhất trên mọi kẻ tấn công (kể cả kẻ tấn công sạch ρ0) × {đa số, mềm, trung bình} × {liên tiếp, rải rác}.
- **Cách đọc:**
  - C0c đạt ở một mức α → ưu tiên S0c + nhiễu.
  - Chỉ R2 đạt → S2 + ρ2 là ứng viên.
  - Không cấu hình nào đạt ("neither") → kết quả âm cho cơ chế và phạm vi đã thử, kèm Π theo nhịp, Π_k10 và đường cong của cả hai cấu hình.

## 2. Tám điểm

α chọn trên phần utility (DS1 validation) để đạt 99/98/97/95 % macro-F1 của checkpoint A.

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

Không nhiễu (phần b, ρ0): Π(s2) = 0,068 (0,062–0,073), Π(S0c) = 0,075 (0,069–0,081).

- Cả 8 điểm qua cổng macro-F1, nhưng Π chỉ 0,067–0,078 và Π_k10 ≤ 0,006, xa Π_min = 0,5. Nhiễu ở các mức này gần như không nâng Π so với lúc không nhiễu.
- Π theo nhịp: kẻ tấn công mạnh nhất ở cả 8 điểm là B-composite-adaptive ghép sang s8.
- Π_k10: điểm nặng nhất luôn thuộc chế độ rải rác, gộp đa số.
  - Rải rác: mỗi bệnh nhân rút 200 lần, mỗi lần 10 nhịp không lặp trong phần test, tổng 4.400 khối. Khoảng là phân vị 2,5–97,5 % trên 200 giá trị Π; mỗi giá trị tính từ 22 khối (một khối mỗi bệnh nhân), nên khoảng thô: 0–0,048 ở mọi điểm.
  - Liên tiếp: 2.438 khối 10 nhịp không chồng nhau, cho Π_k10 0,031–0,037.
  - Ở mọi điểm, chế độ rải rác cho Π_k10 thấp hơn chế độ liên tiếp. Chênh lệch này không do lấy mẫu; một cách giải thích có thể là nhịp rải rác ít tương quan với nhau hơn nên bỏ phiếu hiệu quả hơn.
- Mức dựng lại (decoder A1 thích nghi, chỉ báo, không là điều kiện đạt): Pearson ≥ 0,972 ở mọi điểm.
- Số byte C0c (thân Rice trên DS1 validation, chưa cộng 2 B scale): trung bình 36,7–38,0 B, tối đa 44–46 B. Chỉ báo, không quyết gì.

## 3. Bảng quyết định (Hướng xử lý ASI bản 3, mục 2)

| Kết quả tại macro-F1 ≥ 0,5398 | Đúng trên DS1 | Quyết định theo bảng |
|---|---|---|
| Chỉ S2 + ρ2 đạt Π ≥ 0,5 theo nhịp và khi gộp 10 nhịp | Không | S2 + ρ2 vào tập ứng viên; SV1 đo điện và độ trễ |
| S0c + nhiễu đạt cùng hai điều kiện | Không | Ưu tiên S0c + nhiễu |
| Không cấu hình nào đạt | **Có** | Kết quả âm cho cơ chế và phạm vi đã thử, kèm Π theo nhịp, Π_k10 và đường cong |

Script tính lại cách đọc từ 8 điểm và so với receipt: `selected_on_DS1` rỗng cho cả R2 và C0c, cách đọc "neither", trùng với `reading_declared_before_run` của lượt chạy.

## 4. Quyết định của SV1 ngày 28/11

SV1 (theo ủy quyền của GVHD) quyết **đóng nhánh R ngày 28/11**, không chờ 13/12 (tin 28/11, mục 3). Lý do: cách đọc "neither" đã khai trước, và không cách đọc nào của số DS2 đưa được điểm nào trong 8 điểm lên 0,5. Hệ quả:
- Không có hành động có nhiễu nào vào tập hành động; không có chế độ che danh tính. Ngân sách Y giữ đúng nghĩa tỉ lệ nhịp xử lý tại chỗ ≥ p.
- Lượt DS2 riêng tư (tuần 14) chỉ gồm phần a, b, d như r5 đã khóa. Phần c không chạy trên DS2.
- Phần c trên DS1 vào bài như một kết quả âm, kèm đường Π–macro-F1 của cả hai cấu hình; mục hạn chế ghi rõ phần c chỉ có trên DS1.
- Phần công còn lại của nhánh R chuyển sang bảng chi phí từng lớp và related work.

## 5. Số ngày công

**2 ngày công**, tính từ lúc khóa r5 (26/11) tới khi chạy xong phần c (27/11). SV3 tự báo ngày 29/11, không có sổ ghi giờ chi tiết:
- 26/11: khóa r5; code, test, smoke cho phần a–d (dùng chung với a, b, d);
- 27/11: file cho phép chạy, lượt phần c, kết quả.

Không tính công lập bảng này ngày 29/11. Trần của nhánh R là 1,5 tuần công tính từ lúc khóa (protocol r5; hướng dẫn tuần 11–24 mục 3.1 ý 9).

## 6. Hạn chế

- Chỉ có trên DS1 (N = 22). Bệnh nhân DS1 đã có trong tập train của checkpoint A. Phần c không chạy lại trên DS2.
- Số epoch: 15 trên 164 lần train thích nghi dừng trước epoch 20, đều là B-composite-adaptive → s8 (16–39 epoch); đây cũng là kẻ tấn công mạnh nhất theo nhịp ở cả 8 điểm. Kẻ tấn công thấy ít lần rút nhiễu hơn thì chỉ có thể yếu hơn, nên Π báo ra là cận trên. Ở Π ≈ 0,07 so với Π_min = 0,5, cách đọc "neither" không phụ thuộc vào điểm này (tin 28/11, mục 2b).
- Bộ phân loại đóng băng; chưa thử fine-tune có nhiễu.

## 7. Cách chạy lại và phép kiểm

Thư mục `ml/provenance/m1-attack-v3-h9-decision-20261129/`:

| File | SHA-256 | Nội dung |
|---|---|---|
| `make_h9_table.py` | `d7af111f…` | Script; chỉ đọc JSON đã commit, không đọc MITDB |
| `h9_decision_table.json` | `7bc78e9d…` | Bảng đầy đủ: tiêu chí, 8 điểm, Π_k10 theo chế độ, số epoch, quyết định, số ngày công, SHA đầu vào |
| `h9_decision_table.md` | `ab7c7119…` | Hai bảng ở mục 2 và 3 |
| `SHA256SUMS.txt` | `6f80f2ad…` | SHA của ba file trên |

Chạy từ gốc repo:

```bash
python -I -B ml/provenance/m1-attack-v3-h9-decision-20261129/make_h9_table.py --check
```

Script kiểm theo thứ tự:
1. SHA ghim sẵn của protocol r5, file khóa, hai receipt và tin 28/11 của SV1.
2. SHA từng file kết quả, so với `tracked_copies` trong receipt.
3. Tính lại cổng macro-F1 bằng phân số đúng, luật đạt và cách đọc, rồi so với kết quả của lượt chạy.

Kết quả kiểm ngày 29/11:
- `--check` thoát mã 0 ở chế độ thường và `-O`.
- Trên một bản chép tạm, 7 trường hợp sai cố ý đều bị từ chối (mã thoát 1): sửa protocol, tin của SV1, `part-c-result.json`, một file điểm, `part-b-result.json`, file `.md` và file `.json` đầu ra.

## 8. Sửa so với bản kết quả DS1 ngày 27/11

Hàng C0c 98 % ở bảng phần c của [kết quả DS1 27/11](sv3_m1_attack_v3_ds1_results_20261127.md) ghi Π = 0,075. Giá trị trong receipt là 0,07449, làm tròn đúng là **0,074**. Bản 27/11 giữ nguyên; số đúng đưa vào kết quả DS1 bản 2. Kết luận không đổi.
