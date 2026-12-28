# Mô tả tail DPU: logit chạm trần và nhịp hòa

Ngày 29/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`. Hồ sơ: `ml/provenance/dpu-tail-description-20261229/`.

**Đọc trước.**
- **Chỉ là mô tả, viết sau khi đã thấy số DS2.** Không đổi cổng tiện ích, tập hành động hay mô hình, và không thử biện pháp nào cho tail DPU.
- Script được commit và push (`e7e5a5f`) trước khi chạy. Script chỉ đọc file dự đoán đã có: 11 file DPU của SV2 và `predictions.csv` của lượt CPU. Không chạy suy luận, không mở mảng đầu vào DS2.
- "Đi kèm" ở dưới không có nghĩa là "gây ra". Các nhịp của cùng một người không độc lập nên không tính CI cho tỉ lệ.

## 1. Đếm gì

- **Chạm trần:** logit DPU bằng 127/8 = 15,875, giá trị lớn nhất của định dạng. Ô bằng −16 đếm riêng.
- **Hòa:** hai logit lớn nhất trong năm logit bằng nhau.
- **Lệch nhãn:** nhãn của `dpu_s<k>` khác `int8_s<k>` của đường CPU; `dpu_s0c` so với `s0c`.

Hàng chính là `test_main` (47.552 nhịp, bỏ bản ghi 202). DS1 validation lấy từ lượt thử 09/12, bỏ bản ghi 118, còn 7.246 nhịp của 3 bản ghi.

## 2. Kết quả trên DS2

| Đường | Nhịp lệch nhãn | Chạm trần: lệch / trùng | Hòa: lệch / trùng | Có ít nhất một trong hai: lệch / trùng |
|---|---|---|---|---|
| s0 | 2.839 (5,97 %) | 3,6 % / 2,0 % | 9,4 % / 1,1 % | 10,8 % / 3,1 % |
| s1 | 2.528 (5,32 %) | 3,7 % / 2,0 % | 10,0 % / 1,1 % | 11,3 % / 3,1 % |
| s2 | 2.488 (5,23 %) | 3,8 % / 2,0 % | 11,2 % / 1,0 % | 12,5 % / 3,0 % |
| s3 | 1.637 (3,44 %) | 8,8 % / 2,1 % | 23,9 % / 0,9 % | 25,8 % / 2,9 % |
| s4 | 1.569 (3,30 %) | 9,1 % / 2,2 % | 25,9 % / 0,8 % | 27,7 % / 3,0 % |
| s5 | 1.545 (3,25 %) | 9,3 % / 2,3 % | 26,3 % / 0,8 % | 28,3 % / 3,0 % |
| s6 | 1.513 (3,18 %) | 9,4 % / 2,3 % | 27,3 % / 0,7 % | 29,2 % / 2,9 % |
| s7 | 1.172 (2,46 %) | 13,0 % / 2,6 % | 35,0 % / 0,9 % | 36,1 % / 3,4 % |
| s8 | 825 (1,73 %) | 22,7 % / 2,9 % | 67,3 % / 0,8 % | 67,4 % / 3,5 % |
| s9 | 707 (1,49 %) | 26,7 % / 2,9 % | 72,0 % / 0,8 % | 72,0 % / 3,5 % |
| s0c | 1.844 (3,88 %) | 4,7 % / 2,1 % | 18,2 % / 1,1 % | 19,1 % / 3,1 % |

1. **Cả hai dấu hiệu gặp nhiều hơn ở nhóm lệch nhãn.** Hòa chênh rõ nhất: 9–72 % nhóm lệch, chỉ khoảng 1 % nhóm trùng. Chạm trần: 3,6–27 % so với 2–3 %.
2. **Nhưng ở các điểm cắt sớm, chúng không đi kèm phần lớn số nhịp lệch.** Ở s0–s2, 88–89 % số nhịp lệch không chạm trần cũng không hòa; ở s3–s7 là 64–74 %. Ở s8 và s9 thì ngược lại: 67–72 % có ít nhất một dấu hiệu. Script này không cho biết phần còn lại lệch vì sao.
3. **Lệch nhãn tập trung ở ít người.** Bản ghi 213 chiếm 6,8 % số nhịp nhưng 41–45 % số nhịp lệch ở s0–s7, 35 % ở s0c và 19–21 % ở s8, s9. Bản ghi này cũng chiếm 36–51 % số nhịp chạm trần. Chín trong 21 bản ghi không có ô chạm trần nào, ở mọi đường.
4. **Theo lớp thật:** ô chạm trần chủ yếu ở lớp V (51–62 %) và N (31–40 %).
5. **Chặn dưới gần như không xảy ra:** nhiều nhất 29 ô trên một đường (s8), trong 237.760 ô.

## 3. So với DS1 validation

- Tỉ lệ lệch nhãn trên DS1 validation chỉ 0,2–0,9 %, so với 1,5–6,0 % trên DS2.
- Xu hướng của nhịp hòa giống nhau: 8–52 % ở nhóm lệch, 0,2–0,3 % ở nhóm trùng.
- Chạm trần thì khác: trên DS1 validation gần như không nhịp lệch nào chạm trần (nhiều nhất 1 nhịp mỗi đường).
- DS1 validation chỉ có 3 bản ghi ở hàng chính, và 86–100 % số nhịp lệch nằm ở bản ghi 223. Nhóm lệch chỉ có 16–63 nhịp mỗi đường, nên các tỉ lệ này dao động mạnh.

## 4. Câu dùng được cho Limitations

> Trên DS2, nhãn của đường DPU lệch đường CPU ở 1,5–6,0 % số nhịp. Các nhịp lệch có logit chạm trần của định dạng 8 bit hoặc có hai logit lớn nhất bằng nhau thường xuyên hơn các nhịp trùng, nhưng ở s0–s2 chỉ 11–13 % số nhịp lệch có một trong hai dấu hiệu này. Khoảng hai phần năm số nhịp lệch ở s0–s7 thuộc một bệnh nhân. Mô tả này được viết sau khi đã thấy kết quả DS2, và bài không thử biện pháp khắc phục nào.

## 5. Kiểm

- Chạy thường và `-O` cho file trùng từng byte, ở cả hai bộ dữ liệu.
- Script ghim SHA của mọi file đầu vào qua báo cáo chấm đã commit. Số nhịp trùng nhãn khớp báo cáo đó ở cả 11 đường.
- Tính lại bằng mã riêng, đọc thẳng CSV: 2.970 số trên DS2 và 1.584 số trên DS1 validation đều khớp.
- 10 test trên dữ liệu giả đạt. Sửa sai 16 chỗ trong mã, test bắt được cả 16.
- Không commit file theo từng nhịp.

Bảng đủ, gồm số theo từng bản ghi và hàng có bản ghi 202: `ds2/table.md`, `ds2/by_record.csv`, `ds2/description.json` trong thư mục hồ sơ.
