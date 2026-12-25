# S6: phát lại chu kỳ đo qua mô hình năng lượng của mô phỏng G5 (25/12/2026)

Phép kiểm S6 của [protocol G5 v2](../../../../experiments/g5_sim/protocol_v2.md) §16. Không đo gì mới, không phải kết quả mô phỏng: mỗi chu kỳ đã đo ở `base`
(2M, 15 ms, L 0) đi qua đúng mã của controller và của sổ năng lượng, với thời gian lấy từ log của chính chu kỳ đó và năng lượng lấy từ giá trị gộp phiên của
[`cycles/early-r0.json`](../../../../experiments/g5_sim/cycles/early-r0.json).

**ĐẠT** (ngưỡng 5 %):

| Phần | n | Lệch lớn nhất của Ê so với E đo |
|---|---|---|
| Cả chu kỳ s0…s10, năm phiên | 250 mỗi s | 0,04 % |
| Cả chu kỳ s0…s10, riêng hai phiên tuần 10 | 100 mỗi s | 3,58 % (s2) |
| Cửa sổ chờ của s2 khi có hàng đợi (A1, A2), q trung bình 0; 1,0; 6,9 | 103; 163; 96 | 1,09 % |

Hàng đầu gần 0 là đương nhiên, vì giá trị gộp lấy từ chính các chu kỳ này. Hàng cuối cũng không độc lập, vì δ_w fit từ A1, A2. Các phép đoán chéo, chỉ báo:

- Bỏ một phiên, dùng bốn phiên còn lại để đoán nó: lệch tới 6,8 % (s2, phiên 24/12 14:49), các phiên khác ≤ 5 %. Đây là độ lệch giữa các ngày đo.
- C lấy từ ECHO của H5 (đo ngày khác, firmware khác) thay cho C đo trong chu kỳ: lệch ≤ 1,7 %.
- δ_w fit ở A1 rồi đoán A2 và ngược lại: lệch ≤ 1,9 %.
- E_ctrl = 0 (giá trị tạm của LUT G5-early): thấp hơn 2,0 % ở s0, dưới 0,4 % ở các s khác.

Dựng lại: `python -B experiments/g5_sim/replay_s6.py --out <s6.json>`. Phải chạy lại với `--lut` khi có LUT thật.
