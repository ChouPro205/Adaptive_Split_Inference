# Báo cáo SV1 tuần 14 — sửa mô hình năng lượng của protocol G5, đặc tả I1 v2 r1, khung mô phỏng và controller

> Hoàn tất 24/12/2026. Tuần 14 theo lịch là 14–20/12, chạy chồng với phần còn lại của tuần 13.
> - Tuần này **không có phiên đo PPK2 nào**. Số đo trong báo cáo lấy từ tuần 10–13, nguồn ghi tại chỗ.
> - Mô phỏng mới chạy trên **LUT giả** để thử code, nên báo cáo không nêu số nào của controller.
> - Image và đầu vào G2 làm trong tuần này đã báo ở [báo cáo tuần 13, §5](sv1_device_week13_report.md); ở đây chỉ ghi trạng thái.
> - Tuần 14 không lập bảng tiêu chí riêng từ trước. TC1–TC4 lấy từ cột "xong khi" của lịch nhóm chốt 17/12; TC5–TC7 là việc
>   làm sớm hơn hạn; TC8 là việc kế hoạch 03/12 đặt vào tuần 14.

| TC | Nội dung | Kết quả | Mục |
|---|---|---|---|
| TC1 | Kết quả lab A vào repo; quyết định về dongle thứ hai (hạn 18/12) | **ĐẠT, đổi nội dung**: 42 file, 11/11 báo cáo kiểm PASS; Châu quyết không mua dongle thứ hai (18/12) | §2 |
| TC2 | Nháp 5 protocol G5 v2 và nháp 4 I3 v1 (hạn 19/12) | **ĐẠT** 17/12 (`a3a4109`); nháp 6 theo góp ý của SV3 ngày 20/12, không commit riêng mà nằm trong nháp 7 | §3 |
| TC3 | Image `ble`, `ble-usb` với head gói A; 100 nhịp cho G2; VERIFY trên dongle (hạn 21/12) | **ĐẠT** 20/12 | §7 |
| TC4 | Bộ mô phỏng và controller Python (hạn 27/12) | **Xong phần khung** 18–20/12, 30 test đạt. Phần còn lại thuộc tuần 15 | §6 |
| TC5 | Đặc tả I1 v2 bổ sung r1 kèm mã Python, C, vector | **ĐẠT bản nháp** 17/12 (`c9d135c`); khóa 29/12 | §4 |
| TC6 | CMSIS-NN của NCS có trùng số học của gói s10 INT8 không | **ĐẠT trên máy host** 17/12: 44/44 trường hợp trùng từng byte | §5 |
| TC7 | Ước lượng năng lượng mỗi nhịp ở interval 100 ms | **ĐẠT** 14/12; là ước lượng, chưa phải số đo chu kỳ | §8 |
| TC8 | G5-early (W13-D5 đặt ở tuần 14) | **KHÔNG LÀM trong tuần 14**, dời sang 03/01. Protocol phải khóa trước khi dựng LUT, mà khóa ngày 22/12 | §1 |
| TC9 | Báo cáo, kiểm lại, PR | **ĐẠT**; PR `dev/device-sv1` → `main` mở kèm báo cáo này | phụ lục C |

## 1. Phạm vi và các việc đổi lịch

Đầu tuần (14–16/12) dành cho bài hội nghị. Ngày 17/12 nhóm chốt lại lịch tới khi nộp bài tạp chí, và từ đó tuần 14 có bốn việc của SV1:
TC1–TC4. Mốc G5 tuần 19 (18–24/01) không đổi.

Vài việc từng được ghi ở "tuần 14" hoặc "tuần 14–15" trong tài liệu cũ nay có hạn mới. Chúng **không** tính là đã xong:

| Việc | Ghi ở đâu | Hạn mới |
|---|---|---|
| G5-early | W13-D5 | 03/01 |
| Firmware đổi trạng thái radio, giữ PHY cũ khi xin PHY lỗi | báo cáo tuần 12, §2.1 | 03/01 |
| Mã Rice và gom nhịp trên dongle; đo E_enc | kế hoạch cũ | firmware 03/01, đo ở lab C (04–09/01) |
| Mã hóa BLE (SMP) | nháp mô hình đe dọa của SV3 | ghép đôi muộn nhất 05/01, quá hạn thì dùng số không mã hóa (protocol §5.2) |
| Lượt DS2 riêng tư (SV3) | báo cáo tuần 11, báo cáo SV3 tuần 12 | khóa plan 03/01, chạy 05/01 |

## 2. Lab A vào repo và quyết định về dongle (TC1)

- `results/week13/device/lab-a` có 42 file kèm manifest tính trên bản LF (`1463547`). Commit `32bc5cb` thêm sáu file kiểm build mà `.gitignore` đã
  chặn. Kiểm lại ngày 24/12: 42/42 SHA-256 khớp blob trong Git, 11/11 báo cáo kiểm PASS. Kết quả lab A nằm ở báo cáo tuần 13, §4.
- Lịch ngày 17/12 định mua dongle thứ hai. Ngày 18/12 Châu quyết **không mua**. Hệ quả: bài không có phép lặp giữa hai thiết bị và phải ghi
  hạn chế "một thiết bị"; dongle hỏng thì mọi việc phần cứng dừng.

## 3. Nháp 5 protocol G5 v2 (TC2)

Danh sách thay đổi đầy đủ nằm ở protocol §22 (nháp 5) và §23 (nháp 6). Điểm quan trọng nhất là một lỗi trong mô hình năng lượng.

**Lỗi.** Nháp 4 cộng năng lượng gửi E_tx,full với năng lượng chờ E_wait. Cả hai đều chứa event dữ liệu cuối, nên event đó bị tính hai lần. Lỗi nặng
nhất ở s0, vì chu kỳ của s0 ngắn, và làm s0 trông đắt hơn thật, tức thiên vị s10.

**Cách sửa.** Nháp 5 tách phần gửi và chờ, C(a, c), ra khỏi mức giữ kết nối. Kiểm bằng `experiments/g5_sim/draft5_energy_check.py`, so với chu kỳ đo
ở tuần 10 (`base`, q = 0):

| s | Khung (B) | Đo (µJ) | Nháp 4 lệch: theo đường / theo điểm TC5 | Nháp 5, thay C bằng số H5: cả chu kỳ lệch |
|---|---:|---:|---:|---:|
| s0 | 436 | 299,5 | +55,8 % / +34,2 % | −1,5 % |
| s1 | 5956 | 1891,6 | +5,2 % / +3,1 % | −1,4 % ¹ |
| s2 | 3076 | 1705,9 | +5,2 % / +5,6 % | −0,0 % |
| s3 | 6084 | 3053,3 | +2,2 % / +2,2 % | −1,0 % ¹ |
| s4 | 3204 | 3284,7 | +2,8 % / +2,8 % | +0,6 % |
| s5 | 4772 | 4458,9 | +1,7 % / +1,6 % | +0,3 % ¹ |
| s6 | 2612 | 5133,7 | +1,3 % / +1,9 % | +0,5 % |
| s7 | 3460 | 6253,7 | +0,6 % / +1,4 % | +0,2 % |
| s8 | 1988 | 7059,4 | +0,7 % / +1,3 % | +0,7 % |
| s9 | 356 | 6738,1 | +1,8 % / +1,7 % | +0,1 % |

¹ Khung dài hơn 4096 B, ngoài vùng H5 đã đo, nên là ngoại suy.

Phép kiểm này dùng hai bộ số đo độc lập: chu kỳ suy luận thật ở tuần 10 và ECHO của H5 ở tuần 12. Phần chờ theo hàng đợi ở s2 cũng khớp:
lệch +1,1 %, +1,7 % và +0,8 % ở 0, 15 và 30 job/s.

Lỗi được sửa trước khi có LUT và trước mọi mô phỏng trên số đo thật, nên không kết quả nào phải tính lại. Bài hội nghị không dính lỗi này vì tính theo
marker, event cuối chỉ đếm một lần.

**Các thay đổi khác của nháp 5:** tính mọi chi phí BLE theo độ dài cả khung; thêm `s10-int8` với bốn điều kiện; bỏ điểm cắt s1 nén S1F và kịch bản thu năng
lượng; khai số DS2 đường CPU mà nhóm đã biết. Nháp 6 khai thêm số DS2 đường DPU và nhận góp ý của SV3 về thống kê. Tiêu chí N1, R1, ngưỡng và
seed không đổi. Bản khóa ngày 22/12 thuộc tuần 15 và đã báo ở báo cáo tuần 13, §7.

## 4. I1 v2 bổ sung r1 (TC5)

[`contracts/i1_device_edge_packet_v2_addendum_r1.md`](../../contracts/i1_device_edge_packet_v2_addendum_r1.md), **nháp**, thêm ba thứ mà không dời byte nào của
frame cũ:

1. **s0 nén Rice**, không mất dữ liệu, nên edge phải cho logits trùng từng bit với s0 thô.
2. **Một khung chứa 1–16 nhịp** cho kịch bản K5.
3. **Trạng thái hàng đợi của edge**, kèm theo kết quả và gửi định kỳ 500 ms khi rảnh.

Độ dài trên DS1 (`contracts/i1v2_r1_ref/rice_sizes_ds1.json`):

| Tập | Số nhịp | Thân Rice trung bình | Dài nhất | Khung trung bình | s0 thô |
|---|---:|---:|---:|---:|---:|
| DS1 train | 41.472 | 162 B | 300 B | 238 B | 436 B |
| DS1 validation | 9.523 | 157 B | 240 B | 233 B | 436 B |

Không nhịp nào phải quay về gửi thô. Theo số H5, khung Rice rẻ hơn khung thô 61 µJ ở `base`, 58 µJ ở k100 và 780 µJ ở Coded k30, **chưa trừ** năng lượng mã
hóa trên dongle vì phần này chưa đo.

Độ dài thân Rice phụ thuộc hình dạng nhịp: trên DS1 train, trung bình lớp N là 161 B, S là 182 B, F là 152 B. Người nghe lén vì vậy vẫn đoán được một phần
loại nhịp dù đường truyền có mã hóa. Điểm này đã ghi vào hạn chế của protocol.

Bản Python và C cho cùng kết quả trên vector cố định, dữ liệu ngẫu nhiên và khung hỏng (14 test). Chưa chạy trên dongle hay KV260.

## 5. Số học của s10 INT8 (TC6)

Trước khi SV3 dựng gói s10 INT8, cần biết thư viện trên dongle có tính đúng như plan của gói đó không. `device/scripts/test_week14_cmsis_nn_host.py` biên dịch
CMSIS-NN của NCS v3.4.0 (commit `d20117c9…`) trên máy host và so với phép tính số nguyên của plan, dùng tensor ngẫu nhiên có đúng kích thước các lớp của
checkpoint A. Kết quả: **44/44 trường hợp trùng từng byte**.

Phép kiểm chỉ phủ đường C thuần. Đường DSP của Cortex-M4 phải kiểm trên dongle bằng golden, ở tuần 16.

## 6. Khung mô phỏng và controller (TC4)

`experiments/g5_sim/g5sim/` (`c7c366b`, 18/12; `4fc13a6`, 20/12):

- Đọc LUT theo I3, sinh trace tổng hợp, hàng đợi FIFO ở edge, mô phỏng theo sự kiện có sổ năng lượng.
- Controller DPP theo protocol §8, bản float64 và float32, chọn trạng thái radio theo epoch, có `off`.
- Baseline: device-only, static-mix, edge-only, hai bản Neurosurgeon, heuristic; các ablation bật bằng cờ.
- `select_dev.py`: lọc tiện ích, tính pin ban đầu, chọn static-best và V chỉ trên seed phát triển.

Ở commit cuối tuần (`4034314`) có 30 test, phủ tám kiểm thử của protocol §16: S1–S5, S8, S10, S11. **Còn thiếu ở thời điểm đó:** S6, S7 (Oracle), S9; kịch bản K2, K3, K5;
lượt eval 30 seed; đọc trace thật. Mã lúc đó viết theo nháp 5; phần cập nhật theo các bản sau là commit `88cc863` ngày 21/12.

Việc viết code làm lộ những chỗ protocol chưa định nghĩa, và chúng đã được chốt ở nháp 7 trước khi khóa.

## 7. Image và đầu vào G2 (TC3)

- 17/12: image `ble`, `ble-usb` với head gói A (`1463547`).
- 20/12: chọn 100 nhịp DS2 (chạy đúng một lần), dựng đầu vào và image G2 (`9da050b`), VERIFY trên dongle đạt.
- 20/12, 21:24: commit bộ kiểm G2 (`4034314`) **trước** khi chạy G2 ngày 22/12.

Luật chọn mẫu, cổng và kết quả G2 nằm ở báo cáo tuần 13, §5.

## 8. Ước lượng mỗi nhịp ở interval 100 ms (TC7)

`device/scripts/week13_icisn_keepalive.py` ghép chu kỳ s0 đo ở tuần 10 với hiệu trạng thái đo ở H5. Một nhịp mỗi 0,8 s, năng lượng gross 5 V:

| Trạng thái | s0 thô mỗi nhịp | Khoảng ² | Phần giữ kết nối |
|---|---:|---|---:|
| 2M, 15 ms (đo) | 1,43 mJ | — | 79 % |
| 2M, 100 ms (ước lượng) | 0,49 mJ | 0,47–0,50 mJ | 63 % |

² Chỉ gồm CI95 của hiệu năng lượng gửi giữa hai trạng thái.

Ở 100 ms, head s10 FP32 tắt radio phải rẻ đi khoảng 13 lần mới hòa với s0, so với 3,9 lần ở 15 ms. Đây là **ước lượng**: chưa ai đo chu kỳ suy luận thật ở 100 ms.
Lab C sẽ đo trực tiếp. Kết quả ở `results/week13/device/icisn-keepalive-20261214`.

## 9. Việc chuyển sang tuần 15–16

| Việc | Tuần |
|---|---|
| Khóa protocol G5 v2 và I3 v1; chạy G2; đo lại D0(b); registry r3 | 15, **đã xong** 22–24/12 (báo cáo tuần 13) |
| Phần còn lại của bộ mô phỏng (§6) | 15 |
| Khóa I1 v2 r1 | 16 (29/12) |
| Firmware: đổi trạng thái radio, Rice, gom nhịp, mã hóa BLE, s10 INT8 | 16 (03/01) |
| G5-early trên LUT đo | 16 (03/01) |

Rủi ro mở thêm trong tuần: chỉ có một dongle (§2); lộ loại nhịp qua độ dài khung Rice (§4); năng lượng nhận gói trạng thái mỗi 500 ms có thể đáng kể ở k100, nơi giữ
kết nối chỉ tốn 0,385 mW. Lab C sẽ đo khoản cuối bằng cách bật và tắt gói này.

## Phụ lục A. Quyết định

| Mã | Ngày | Nội dung |
|---|---|---|
| W14-D1 | 17/12 | Đóng điểm cắt s1 nén S1F và mô hình phụ; bỏ kịch bản thu năng lượng; GPIO thành tùy chọn. Căn cứ ở báo cáo tuần 13, §8 |
| W14-D2 | 17/12 | Câu hỏi chính của bài: khi nào gửi thô (s0), khi nào xử lý tại chỗ (s10), radio ở trạng thái nào. Các điểm cắt giữa vẫn đo và báo |
| W14-D3 | 17/12 | INT8 chỉ cho s10; hiệu chuẩn trên DS1 train; trần 4 ngày mỗi người |
| W14-D4 | 17/12 | Giữ nguyên luật lọc S0c của nháp 4, không sửa theo số DS2 |
| — | 18/12 | Không mua dongle thứ hai (§2) |

## Phụ lục B. Cách chạy lại

Từ gốc repo, `$py = device\host\.venv\Scripts\python.exe`, `C:\msys64\ucrt64\bin` ở đầu `Path` (cần `gcc`):

```powershell
& $py -B experiments\g5_sim\draft5_energy_check.py                         # bảng §3
& $py -B contracts\i1v2_r1_ref\test_i1v2_r1.py                             # §4
& $py -B device\scripts\test_week14_cmsis_nn_host.py                       # §5, cần D:\ncs\v3.4.0\modules\lib\cmsis-nn
& $py -B -m unittest discover -s experiments\g5_sim\tests                  # §6
```

## Phụ lục C. Kiểm lại

Chạy ngày 24/12/2026 trên bản checkout sạch của commit `4034314`, commit cuối của tuần 14. Tất cả đạt:

| Kiểm | Kết quả |
|---|---|
| `experiments/g5_sim/tests` | 30 test |
| `contracts/i1v2_r1_ref/test_i1v2_r1.py` | 14 test |
| `contracts/i3_ref/test_i3_lut_v1.py` | file ví dụ 83 dòng hợp lệ; 46 trường hợp sai bị từ chối |
| `device/scripts/test_week14_cmsis_nn_host.py` | 44/44 trường hợp trùng từng byte |
| `device/scripts/test_week13_host.py` | 8 test, bỏ qua 2 vì cần file ngoài Git |
| `device/scripts/test_week13_icisn_keepalive_host.py` | 17 test |
| `experiments/g5_sim/draft5_energy_check.py` | chạy lại ra đúng bảng §3 |
| Manifest `results/week13/device/lab-a` | 42/42 SHA-256 khớp blob trong Git |

Bộ test đầy đủ của `main` sau tuần 13 nằm ở báo cáo tuần 13, phụ lục C.
