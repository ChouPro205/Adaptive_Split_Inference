# Báo cáo SV2 / Edge tuần 12 · 30/11–06/12/2026

SV2 phụ trách central BLE và thời gian xử lý trên KV260. Báo cáo chốt số
đã thu đến 03/12. [Cấu hình](../experiments/configs/sv2_edge_week12.json) ·
[Notebook](../experiments/notebooks/sv2_edge_week12.ipynb) ·
[Hồ sơ có checksum](../results/week12/edge/README.md)

| Mốc | Kết quả đã xác minh | Trạng thái |
|---|---|---|
| H4 | Châu ghép 1.260/1.260 echo lượt 16:12 ngày 30/11, 9 kết nối MTU 247, 8 reconnect. | Đã xác nhận kỹ thuật. |
| H5 | Hai lượt được SV1 chọn, mỗi lượt 1.260 echo đúng thứ tự plan, 9 kết nối/8 reconnect. | SV1 chốt dùng phiên 0 lần 2 và phiên 1 lần 2. |
| H6 | 200 lượt hợp lệ mỗi đường, xmodel A trên KV260. | Đã đo, chờ review hai mẫu S0c lệch nhãn. |
| H7 | 10 xmodel đã khóa, T6 và T7 PASS trên KV260. | Đã kiểm kỹ thuật, xác nhận nhận gói theo quy trình nhóm. |

## H4–H5 · central BLE phối hợp với SV1

H4 xác nhận echo full/ACK, MTU và CCC sau reconnect. Đã thấy Coded ở
`coded-k30-len27` cùng 27 B ở cả hai chiều. Kết quả H4 dựa trên ghép console
dongle với trace thật. H5 dùng cùng bàn đo ở khoảng cách 80 cm, UB500 hci0
và PHY mặc định 1M/2M/Coded cả TX/RX. Central H5 là commit `9cf29e7`.
Hai capture được chọn dùng cùng tiến trình central và mỗi lượt có file riêng.

| Bản ghi | Kết luận |
|---|---|
| Phiên 0 lần 1 | Base không nhận callback lên 2M trong cửa sổ 8 s dù interval 15 ms đã cấp. Giữ bằng chứng lượt bị loại. |
| Thử PHY qua USB | 4 lần đạt 2M/2M, gồm kết nối đầu, hai reconnect và một lần rút/cắm. |
| Phiên 0 lần 2 | SV1 xác nhận PASS 15/15 khối, base lên và có Coded. |
| Phiên 1 lần 1 | 14/15 khối hợp lệ, `tx-8` không nhận callback PHY trong 8 s. SV1 ghi FAIL của phiên do xung sau plan. |
| Phiên 1 lần 2 | 15/15 khối hợp lệ, `tx-8` đạt. SV1 đối chiếu xung 0,3 ms lặp ở +254 s sau plan của image s1 và chốt dùng lần 2. |

Kiểm độc lập phía Edge so từng echo với CSV plan đã khóa. Hai phiên dùng
chính thức đều có 1.224 ACK và 36 full. ID liên tiếp, bốn mốc monotonic đúng
thứ tự, 9 kết nối đều MTU 247 và CCC. Export cho biết thời gian từ nhận đủ
khung echo đến BlueZ trả về, và thời gian từ mất kết nối đến kết nối hoặc
CCC sẵn sàng. Đây là mốc Edge. Ghép chính xác từng STATE/IDLE với dữ liệu
PPK2, nghiệm thu W11-D8 và số công suất do SV1 phụ trách.

Trong trace phiên 0 lần 1, không thấy `LE Set PHY` từ host hoặc `LE PHY Update Complete`
trong 90 s đầu sau kết nối. Callback đầu tiên 2M/2M status 0x00 ở +122,17 s.
Với phiên 1 lần đầu, từ lúc interval 15 ms của `tx-8` được cấp, cửa sổ 8 s
cũng thiếu cả lệnh đổi PHY từ host và callback PHY. Sự kiện tiếp theo là
Coded của khối sau. Các quan sát chưa đủ để xác định nguyên nhân gốc.

## H6 · giải mã và tail gói A trên KV260

Phát lại khung H2 dự thảo đầy đủ trên board, tại q=0, 20 warm-up rồi 200 lượt
mỗi đường. Bộ giải Python/NumPy chạy trên CPU ARM, tail chạy qua worker
thường trú gói A. Tail trong bảng gồm thời gian gọi worker, chọn model và IPC.
Báo cáo JSON có thêm thời gian tail do worker đo riêng.

| Đường | n | Decode TB / p50 / p95 (ms) | Tail TB / p50 / p95 (ms) | Tổng TB / p50 / p95 (ms) |
|---|---:|---|---|---|
| S0c | 200 | 32,750 / 32,733 / 32,835 | 49,846 / 49,824 / 49,967 | 82,737 / 82,709 / 82,884 |
| S1F | 200 | 160,799 / 160,736 / 161,027 | 55,595 / 55,592 / 55,697 | 216,536 / 216,473 / 216,803 |

Mốc tuần 10 là 57,4 ms (S0) và 99,5 ms (S1), với payload và biên đo khác.
Phần ngoài decode và tail khoảng 0,14 ms, gồm khoảng chuyển giữa các mốc
và lấy nhãn sau worker. Dataset DS1 validation được tái tạo khớp manifest
gói A. Chọn trước 20 nhịp mỗi bản ghi 118/119/205/223, seed 20261130.
Golden khớp 20/20 cho mỗi đường. DS1 validation khớp FP32 A 78/80 ở
S0c và 80/80 ở S1F. Tất cả tensor giải mã khớp từng byte. Hai ca S0c lệch
`223:348989` và `223:564891` tái hiện cùng logits với trình chạy một mẫu
trên board. Giữ trong tập kết quả và chuyển review.

## H7 · gói A và kiểm tra trên board

Checkpoint A và manifest được kiểm trước calib. Preflight CPU đạt 200/200
cặp split–golden. Calib 1.000 activation DS1 train mỗi split. Build Vitis AI
2.5 và audit đạt cả 10 split, tất cả có DPU và CPU. T6 có 5.000 lượt, với
bảng trước/sau theo từng split và pha. So sánh dùng cùng cấu hình profiler,
input gói A và input tuần 6 khác nhau. T7 đạt 50 vector offline I1 P0,
khớp từng bit với runner chạy từng mẫu cùng xmodel và worker exit 0.
Bảng hash từng model nằm trong `h7_summary.json`.

## SV2 TỰ LÀM — kiểm hồ sơ và xem kết quả

Từ repo root, kiểm `(cd results/week12/edge && sha256sum -c sha256sum_export.txt)`.
Notebook chỉ đọc export và chạy được trên PC. Raw capture, worker log,
checkpoint và xmodel được giữ cục bộ cùng manifest gốc.

## CẦN PHỐI HỢP — CHỜ REVIEW/XÁC NHẬN với Châu và nhóm

Châu xác nhận nhận đủ hồ sơ H5 và giữ bảng PPK2 theo phiên. Nhóm review hai
ca lệch H6, xác nhận bản H7 và hash model trước lần đánh giá DS2. Dừng trước
khi đánh dấu nghiệm thu H6 hoặc merge PR nếu chưa có phản hồi. SV2 vẫn có
thể xem kết quả, kiểm nguồn và chuẩn bị DS2/ICISN theo lịch trong lúc chờ.
