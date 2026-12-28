# Lượt DS2 riêng tư: chạy, tính lại, biên nhận và dòng LUT

Ngày 29/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Plan: `ml/configs/mitdb_m1_ds2_privacy_plan_v1.json` (nháp đọc: [`sv3_ds2_privacy_plan_draft_v3_20261228.md`](sv3_ds2_privacy_plan_draft_v3_20261228.md)).

**Đọc trước.**
- Ba script dưới đây viết **trước** lượt chạy, khi chưa có số riêng tư nào trên DS2. Ra số rồi thì chỉ gọi, không sửa mã.
- Chúng không nằm trong 14 file mà file cho phép ghim, và không đổi file nào trong đó. Runner vẫn tự kiểm file cho phép như cũ.
- Mới thử trên dữ liệu giả. Chưa mở DS2, chưa có file cho phép.

## 1. Ba script

| Script | Làm gì |
|---|---|
| `ml/scripts/ds2_privacy_receipt.py` | `launch`: kiểm trước khi chạy, ghi log, gọi runner một lần. `receipt`: kiểm đầu ra, tính lại, chép số tổng hợp, ghi biên nhận |
| `ml/scripts/recompute_ds2_privacy.py` | tính lại các số từ dự đoán từng nhịp đã lưu, không dùng mã của runner |
| `ml/scripts/make_i3_ds2_rows.py` | tạo dòng LUT DS2 theo contract I3 v1, lấy số riêng tư qua biên nhận đã commit |

## 2. Các bước ngày 05/01

Điều kiện: plan đã khóa; file cho phép của SV1 đã commit đúng byte vào `ml/provenance/` và đã push; không file nào trong Git bị sửa dở.

```bash
AUTH=ml/provenance/<thư mục file cho phép>/<file cho phép>.json
RUN=ml/provenance/m1-ds2-privacy-run-20270105

python -B ml/scripts/ds2_privacy_receipt.py launch  --part attack   --authorization $AUTH --output $RUN
python -B ml/scripts/ds2_privacy_receipt.py receipt --part attack   --authorization $AUTH --output $RUN
python -B ml/scripts/ds2_privacy_receipt.py launch  --part s10-int8 --authorization $AUTH --output $RUN
python -B ml/scripts/ds2_privacy_receipt.py receipt --part s10-int8 --authorization $AUTH --output $RUN
```

Commit và push `$RUN`, rồi tạo dòng LUT:

```bash
python -B ml/scripts/make_i3_ds2_rows.py --attack-receipt $RUN/attack/receipt.json --s10-receipt $RUN/s10-int8/receipt.json --output ml/results/i3-ds2-rows
```

- `attack` gồm các mục a, b17, k17, dự kiến khoảng 40 phút. `s10-int8` khoảng 10 phút.
- Tên thư mục phải bắt đầu bằng `ml/provenance/m1-ds2-privacy-run-`, để `.gitattributes` giữ nguyên byte của log.
- Nếu mục s10 bị bỏ: thay `--s10-receipt` bằng `--without-s10 "<lý do>"`. File dòng LUT ghi lý do vào `gaps.json`.
- **Lượt chạy bị dừng giữa chừng** thì không có biên nhận. Log và thư mục được giữ lại. Báo SV1, xin file cho phép mới có `attempt` lớn hơn, dùng thư mục `$RUN` mới. Biên nhận của lượt sau tự liệt kê file mà lượt trước để lại.

## 3. Mã tự kiểm gì

**Trước khi chạy:** file cho phép đã commit; HEAD đã ở trên GitHub; không file nào trong Git khác bản commit; thư mục log chưa có. Sai một điểm thì dừng, chưa mở DS2.

**Khi lập biên nhận:**
- Mã thoát 0; HEAD lúc chạy, SHA file cho phép và SHA của mọi file được ghim đều khớp.
- Số đếm nhịp bằng plan; golden đủ; phép tái lập kẻ tấn công đạt; nhãn "cận trên" còn ở s1, s3, s6, s7.
- Đủ và đúng danh sách file đầu ra: 76 file ở `attack`, 2 file ở `s10-int8`.
- Tính lại ở chế độ thường và `-O`, hai lần cho cùng kết quả.
- Không chép file JSON nào có danh sách dài hơn 500 phần tử, để dữ liệu từng nhịp không lọt vào repo.

**Phần được tính lại:** Adv, Π và kẻ thắng của 24 kẻ tấn công và 44 cặp ghép; CI95; mọi phiếu hard và soft ở mọi k; CI95 của phiếu ở k = 10; bảng so DS2 với DS1; macro-F1, CI95, cổng và tỉ lệ trùng nhãn của s10 INT8. **Không tính lại được:** cách bỏ phiếu "mean" (cần chạy mô hình) và bộ giải A1.

## 4. Dòng LUT DS2

49 dòng khi có đủ hai phần:

| Nhóm | Số dòng | Ghi chú |
|---|---|---|
| macro-F1 đường DPU: s0 raw, s0c, s1–s9 | 11 | đường của G5-final. s0 raw mang dấu trượt cổng; s0c, s1, s2, s3 ghi "bị loại" |
| macro-F1 đường CPU | 12 | s10-fp32 là đường của G5-final; 11 dòng còn lại chỉ để so |
| macro-F1 của s10 INT8 | 1 | từ lượt DS2 riêng tư |
| Cỡ payload S0c | 3 | trung bình, p95, lớn nhất |
| Π và Π_k10 | 22 | 11 hành động có gửi dữ liệu; s1, s3, s6, s7 là cận trên |
| **Tổng** | **49** | |

- Π_k10 dùng đủ mọi cách bỏ phiếu. Ở s0, s2, s4, s5, s8, ghi chú của dòng có thêm số chỉ dùng các cách chung với DS1.
- File từng nhịp không nằm trong `sources`, vì không đưa lên GitHub. `gaps.json` liệt kê tên và SHA-256 của chúng để SV1 ghép.
- Dòng DPU cần SV2 xác nhận theo I3 v1 mục 2.

## 5. Đã kiểm, chỉ trên dữ liệu giả

- 35 test đạt ở chế độ thường và `-O` (Python 3.11.9): 15 của biên nhận, 11 của phần tính lại, 9 của dòng LUT.
- Đi trọn chuỗi trong một repo Git tạm: gọi runner thế chỗ, ghi log, lập biên nhận, commit, tạo dòng LUT. Runner thế chỗ giao lại đầu ra thật của runner DS2 chạy trên ba bệnh nhân giả.
- Script tính lại chạy trên đầu ra smoke **đúng cỡ DS2** (21 người giả, 22.947 nhịp test): 7.368 số khớp trong sai số 10⁻¹², mất 12 giây.
- Phần Π của script dòng LUT chạy trên file kết quả DS1: ra đúng 22 dòng của LUT DS1 r2 mà SV1 đã nhận.
- Bộ kiểm I3 đã khóa nhận cả hai trường hợp: đủ 49 dòng, và 48 dòng khi bỏ mục s10.
- Sửa sai 52 chỗ trong ba script, mỗi lần một chỗ: test bắt được cả 52. Sáu chỗ lúc đầu lọt, đã thêm test.

| File | SHA-256 |
|---|---|
| `ml/scripts/ds2_privacy_receipt.py` | `1a866df8a5b87329ab9bc1f381a95ae27a313cb561e8380aa475b155f7427981` |
| `ml/scripts/test_ds2_privacy_receipt.py` | `96e7829f51ef680f66ebf3883e2951d826a762b5a5bd3b6d9f788fea0754f204` |
| `ml/scripts/recompute_ds2_privacy.py` | `c3d714ee2db4e57d8c7bd3d9c0a347d7fc19f9a78583b5d6d489ad5ced53d03e` |
| `ml/scripts/test_recompute_ds2_privacy.py` | `a069082f9c4120a09a27f60a58ea1949334d0cb5bd4c28cce1f89d07a33bc394` |
| `ml/scripts/make_i3_ds2_rows.py` | `3942f7140638cb3e13f202142c1d1313332f0a6963ca85a18c76df8b47fbe441` |
| `ml/scripts/test_make_i3_ds2_rows.py` | `bf5722c44b4d673bd48920a1d39b11548a60e05957e62edcbaf0ae7b9856ca1b` |

## 6. Chưa kiểm

- Chưa chạy với file cho phép thật, chưa chạy trên DS2.
- Trường hợp đủ 49 dòng dùng một kết quả s10 thế chỗ (lấy số của đường FP32), vì chưa có kết quả s10 INT8 thật trên DS2.
- Bảng so DS2 với DS1 chưa thử ở đúng cỡ, vì lượt smoke không tạo bảng này; mới thử trên lượt ba bệnh nhân giả.
