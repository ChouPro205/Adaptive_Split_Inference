# Báo cáo SV1 tuần 13 — head gói A trên dongle, lượt DS2, chuẩn bị G2 r3, khóa protocol G5 v2

> **BẢN NHÁP, cập nhật 24/12/2026, chưa nghiệm thu.** Chỗ ghi **[CHỜ]** cần xác nhận registry r3 của SV2, SV3 hoặc PR.
> Mọi số khác lấy từ file đã có, nguồn ghi tại chỗ.
> - Tuần 13 theo lịch là 07–13/12. Phần cần cho bài hội nghị xong đúng tuần. Phần còn lại hoãn tới sau 17/12 theo
>   quyết định của Châu (W13-D10, §1).
> - Báo cáo này **đính chính §3.3–3.4 của báo cáo tuần 11** (§9). Báo cáo tuần 11 giữ nguyên, không sửa.
> - Kết quả lab A ở `results/week13/device/lab-a` (42 file), lab B ở `results/week13/device/lab-b` (30 file)
>   và `results/week13/device/lab-b-20261224` (hai phiên D0(b) ngày 24/12); manifest tính
>   SHA-256 trên bản LF. Dữ liệu 100 nhịp DS2 của G2 nằm ngoài Git; repo chỉ có số gộp và SHA.

| TC | Nội dung | Kết quả | Mục |
|---|---|---|---|
| TC1 | Chuỗi DS2: gói A, chạy thử, file cho phép, kiểm receipt | **ĐẠT, lệch hai điểm**: chạy thử chỉ trên CPU; ký ngày 10/12 thay vì 09/12 | §2 |
| TC2 | Registry r3 | Phần khóa xmodel **ĐẠT** 10/12 (PR #56), G2 **ĐẠT** 22/12. Bản r3 đầy đủ **[CHỜ SV2, SV3 xác nhận]** | §7 |
| TC3 | D0, đo lại khác ngày | (a) radio tắt: **ĐẠT** 11/12. (b) radio bật: **KHÔNG ĐẠT** 22–24/12. Ba phiên hợp lệ đều trượt W9-D11, mỗi phiên có 3–7 trong 11 điểm cắt trong ngưỡng | §4, §6 |
| TC4 | Head gói A: build, golden, VERIFY ALL | **ĐẠT, lệch ba điểm** ghi ở §3 | §3 |
| TC5 | D4, trọng số có làm đổi E_dev không | **ĐẠT** 11/12 | §4 |
| TC6 | 100 nhịp DS2 và G2 r3 | **ĐẠT**: chọn mẫu, image, VERIFY 20/12; G2 qua BLE 22/12, nhãn trùng 1000/1000 | §5 |
| TC7 | Nối GPIO dongle – KV260 | **KHÔNG LÀM**; chuyển thành việc tùy chọn (17/12) | §8 |
| TC8 | Khóa protocol G5 v2 và I3 v1, LUT `g5-early-r0` | Khóa **ĐẠT** 22/12 (`71346f8`). LUT chưa dựng, vì phải khóa trước | §7 |
| TC9 | Bảng quyết định H10 | **ĐẠT, trễ**: chốt 17/12 thay vì 13/12 | §8 |
| TC10 | Phần việc bài hội nghị của tuần 13 | **ĐẠT** | §1 |
| TC11 | Báo cáo, results, test host, PR | results và test host **ĐẠT**; báo cáo và PR **[CHỜ]** | phụ lục C |

## 1. Thứ tự làm việc và lý do lệch lịch

Ngày 04/12 Châu quyết làm bài hội nghị trước (W13-D10). Trong tuần 13 chỉ giữ những việc mà bài cần: chuỗi DS2, khóa xmodel,
image head gói A và lab A. Script chọn 100 nhịp vẫn commit trước lượt DS2 dù chạy sau, vì luật chọn có dùng nhãn dự đoán
(W13-D11). Các việc còn lại (D0(b), G2, registry r3, khóa protocol) chuyển sang tuần 14–15 của lịch. Mốc G5 tuần 19 không dời.

Hệ quả đáng kể nhất là protocol G5 v2 khóa trễ từ 13/12 sang 22/12. Trong thời gian đó nhóm đã thấy số DS2 của cả hai
đường. Protocol §0 khai đầy đủ ai thấy số nào, từ khi nào.

Script tính năng lượng mỗi nhịp và điểm hòa vốn cũng làm trong tuần này (`week13_icisn_energy.py`, `_whatif.py`, `_keepalive.py`;
kết quả ở `results/week13/device/icisn-*`). Chúng chỉ tính lại từ số đo tuần 9–12. Ở 2M, 15 ms, L 0, một nhịp mỗi 0,8 s,
năng lượng gross 5 V, head FP32:

| Đường | Mỗi nhịp (mJ) | Ghi chú |
|---|---:|---|
| s0 | 1,43 | 79 % là giữ kết nối |
| s2 | 2,71 | split rẻ nhất trong s1–s9 |
| s10, giữ kết nối | 7,20 | |
| s10, tắt radio | 5,29 | |

Không split nào (s1–s9) rẻ hơn s0 ở cấu hình này. Ở interval 100 ms, s0 còn khoảng 0,49 mJ mỗi nhịp; đây là ước lượng từ H5, chưa
đo chu kỳ thật.

## 2. Chuỗi DS2 (TC1)

| Ngày | Việc | Bằng chứng |
|---|---|---|
| 03/12 | Gói A tải từ Release, 58/58 file khớp manifest | manifest `f005b3ea…`, checkpoint `fcf3f846…`, `head_parameters.h` `552bc7eb…` |
| 07/12 | SV1 chạy thử `evaluate_ds2_quality_v2.py` trên DS1 validation | trùng từng byte với lượt của SV3: summary `869c12bf…`, predictions `d662cca5…` |
| 10/12 | Khóa 10 xmodel H7, ba người xác nhận từng dòng | `contracts/xmodel_lock_package_a_h7.json` |
| 10/12 | Commit script chọn 100 nhịp, **trước** lượt DS2 | `203c813`, 14:38 |
| 10/12 | Ký file cho phép | `9ea4efb2…`; tin duyệt `23e406e5…` |
| 10/12 | SV3 chạy đường CPU, một lần, 16:21–16:28 | summary `5b13a5d3…`; tin kiểm receipt của SV1 `806ee193…` |
| 11–19/12 | SV2 chạy đường DPU, 11 đường | protocol §0; SV1 và SV3 chấm độc lập, trùng ở 11/11 đường |

Kết quả macro-F1 bốn lớp (47.552 nhịp, 21 bản ghi, bỏ 202). Ngưỡng 19/20 × FP32 = 0,36694:

| Đường | CPU | DPU |
|---|---|---|
| FP32, checkpoint A | 0,3863 [0,313; 0,460] | — |
| s0…s9 | 0,3861…0,3865, cả mười đạt cổng | 0,3600…0,3862; **s0, s1, s2, s3 trượt**, s4…s9 đạt |
| `s0c` | 0,3637, **trượt** | 0,3549, **trượt** |

- Hai seed huấn luyện khác cho 0,4377 và 0,5121. Seed A được chọn trên DS1 validation và **không chọn lại** sau khi thấy
  DS2.
- Cùng tensor cắt INT8 mà tail FP32 thì s0…s9 đều đạt, nên phần tụt ở đường DPU đến từ tail lượng tử. Trên DS1 validation không
  thấy tụt.
- Nhóm không sửa tail và không lượng tử lại sau khi thấy số (W13-D14, chốt 07/12, trước lượt chạy).
- Lượt DPU không được gọi là mù. SV2 đã biết một số kết quả đường CPU trước khi chạy xong, và chạy s0…s9 bằng một runner khác bản đã ký.
  Protocol §0 ghi từng sai khác, gồm hai lượt bị ngắt rồi chạy lại. Hai file dở trùng từng byte với phần đầu của file cuối (so ngày 22/12).

**Lệch tiêu chí.** TC1 yêu cầu chạy thử cả trên RTX 3050. Bước GPU đã bỏ, vì lượt thật khóa ở CPU, một luồng. File cho phép ký ngày
10/12 thay vì 09/12, do bước chạy thử đường DPU gửi trễ; vẫn trước khi mở DS2.

## 3. Head gói A trên dongle (TC4)

Số tuần 9–10 đo với trọng số head tuần 5, còn độ chính xác báo cáo là của gói A. Tuần này thay head bằng gói A và kiểm lại.

Image tuần 13 biên dịch nguyên nguồn tuần 9 và 10, chỉ đổi header trọng số. `check_week13_build.py` đọc danh sách phụ thuộc của ninja
để chứng minh chỉ `head_parameters.h` `552bc7eb…` được biên dịch vào. Cả bốn variant build 0 cảnh báo.

| Phép kiểm | Kết quả |
|---|---|
| Golden 20 nhịp, code C trên máy host | 440/440 trường hợp lệch < 1e-3 (lớn nhất 2,1e-5); s10 trùng nhãn 20/20 |
| VERIFY ALL `dev-usb`, 50 nhịp tuần 8 (11/12) | 550/550 tensor q và scale trùng tham chiếu host |
| Thời gian head so với tuần 9 | −0,10 … +0,40 % ở s0…s10 (tiêu chí ≤ 2 %) |
| VERIFY ALL `ble-usb`, 100 nhịp DS2 (20/12) | 1100/1100 tensor; nhãn s10 trùng PyTorch FP32 100/100 |

**Lệch tiêu chí:**
1. Golden 20 nhịp chỉ chạy trên host. Dongle được nối vào golden qua VERIFY ALL: dongle trùng code C trên host từng bit, và code C
   khớp golden.
2. Cả 20 nhịp golden đều có nhãn dự đoán N, nên golden một mình không kiểm được các lớp khác. Bộ 100 nhịp DS2 bù chỗ này: nhãn dự
   đoán gồm 57 N, 13 S, 27 V, 3 F.
3. Kế hoạch là VERIFY cả `dev-usb` và `ble-usb` trên cả hai bộ mẫu. Thực tế `dev-usb` chạy bộ tuần 8, `ble-usb` chạy bộ DS2.
   Hai variant dùng chung nguồn head và header.

## 4. Lab A: D0(a) và D4 (TC3, TC5; 11/12)

Ba phiên PPK2 cùng ngày theo thứ tự A–B–A, 26 °C, cùng dây, cùng 50 nhịp tuần 8 và cùng plan tuần 9:

- `D0a-1444`: image `dev` tuần 9 (trọng số tuần 5).
- `D4-1500`: image `dev` tuần 13 (trọng số gói A).
- `D0a2-1522`: lặp lại image tuần 9.

Luật W9-D11 khai từ 09/11, xét từng s: lệch thô < 10 %, **và** lệch lõi ≤ 2 % (s ≥ 2) hoặc ≤ 8 % (s ≤ 1). "Lõi" là năng lượng
ngoại suy về lúc bộ ổn áp REG0 không có thời gian nào ở mức cao (báo cáo tuần 9, §3).

| s | Tuần 9 (µJ) | D0a (µJ) | D4 (µJ) | D0a2 (µJ) | D0a / tuần 9: thô, lõi (%) | D4 / trung bình hai D0a: thô, lõi (%) | D0a2 / D0a: thô, lõi (%) |
|---:|---:|---:|---:|---:|---|---|---|
| 0 | 9,8 | 10,4 | 10,4 | 10,5 | +5,4; +3,9 | −0,4; +0,7 | +1,0; −2,3 |
| 1 | 169,1 | 166,7 | 169,8 | 171,8 | −1,4; −1,2 | +0,3; −4,9 | +3,1; +2,9 |
| 2 | 558,5 | 540,5 | 563,9 | 592,8 | −3,2; −0,8 | −0,5; −0,1 | **+9,7**; +1,2 |
| 3 | 1021,0 | 1008,3 | 1061,1 | 1088,0 | −1,2; −0,5 | +1,2; +0,3 | +7,9; +0,4 |
| 4 | 1787,1 | 1763,1 | 1829,3 | 1873,4 | −1,3; −0,5 | +0,6; −0,1 | +6,3; +0,3 |
| 5 | 2443,5 | 2418,5 | 2527,8 | 2521,0 | −1,0; −0,7 | +2,4; +0,5 | +4,2; +0,3 |
| 6 | 3407,3 | 3362,3 | 3491,8 | 3487,2 | −1,3; −0,6 | +2,0; +0,4 | +3,7; −0,2 |
| 7 | 4174,7 | 4120,6 | 4280,5 | 4281,5 | −1,3; −0,6 | +1,9; +0,3 | +3,9; +0,0 |
| 8 | 5131,5 | 5059,8 | 5246,4 | 5233,3 | −1,4; −0,5 | +1,9; +0,4 | +3,4; −0,1 |
| 9 | 5254,2 | 5166,9 | 5345,6 | 5315,3 | −1,7; −0,6 | +2,0; +0,3 | +2,9; −0,0 |
| 10 | 5238,4 | 5159,8 | 5373,4 | 5292,8 | −1,5; −0,3 | **+2,8**; +0,3 | +2,6; −0,3 |

Nguồn: `compare-20261211.json`, `compare-D4-vs-D0a2-20261211.json`. Bốn phép so theo luật đều PASS ở cả 11 điểm cắt.

Kết luận:
1. **E_dev tái lập được sau sáu tuần.** Ở s ≥ 2, D0a lệch tuần 9 tối đa 3,2 % thô và 0,8 % lõi. Ở s0 (chỉ khoảng
   10 µJ), lệch thô 5,4 %.
2. **Đổi trọng số không làm đổi E_dev quá mức trôi của bàn đo.** Đổi trọng số lệch tối đa 2,8 % thô. Hai lượt cùng một image, cùng
   ngày, lệch tới 9,7 %. Số E_dev tuần 9–10 vì vậy dùng được cho gói A.
3. **Trôi thô đi cùng tỉ lệ thời gian REG0 ở mức cao.** Ở s2, tỉ lệ này là 17 %, 23 % và 32 % qua ba phiên. Lõi gần như đứng yên.
4. Ở s1, lõi của D4 thấp hơn hai D0a 3,5 % và 6,3 %, còn trong giới hạn 8 % nhưng không nhỏ. Bài không nên nói "lõi không đổi" cho
   s1.

## 5. G2 r3: 100 nhịp DS2 (TC6)

**Chọn mẫu (20/12, chạy đúng một lần).** Luật W13-D4: bỏ bản ghi 202, bỏ nhịp có nhãn FP32 khác nhãn INT8 ở bất kỳ s nào, thứ tự
theo SHA-256 với seed 20261213.

| Lớp | Có sẵn | Bỏ vì lệch nhãn | Hạn ngạch | Đã chọn |
|---|---:|---:|---:|---:|
| N | 42.175 | 292 | 40 | 40 |
| S | 1.782 | 6 | 25 | 25 |
| V | 3.201 | 11 | 25 | 25 |
| F | 387 | 6 | 8 | 8 |
| Q | 7 | 0 | 2 | 2 |

Tổng 315 nhịp bị bỏ vì lệch nhãn. Vì vậy 100 nhịp này dễ hơn mặt bằng DS2. G2 chỉ kiểm tính đúng của đường truyền và phần cứng,
**không** dùng để nói về độ chính xác.

**Đầu vào và image.** Bộ mẫu `cfd07302…`; plan 100 vòng × 11 điểm cắt `56d7e78a…`, 50 vòng đầu trùng plan tuần 10. Image build từ cây
sạch ở commit `4fc13a6`.

**Chuẩn so sánh.** Nhãn dongle qua BLE và KV260 phải trùng nhãn DPU chạy offline ở ≥ 999/1000 cặp (nhịp, s), gộp s0…s9. Chuẩn
không phải FP32: trên chính 100 nhịp này, nhãn DPU khác FP32 ở 67/1000 cặp. Bộ kiểm `week13_g2_lab.py` commit ngày 20/12
(`4034314`), trước khi chạy dongle. Logits trùng bit chỉ báo, không làm cổng.

**Kết quả G2 qua BLE: ĐẠT, 22/12/2026.** Chạy thử 10 vòng (`g2-thu-1443`), rồi một lượt chính đủ plan (`g2-1452`). Lượt chính chỉ chạy
một lần.

| Mục | Kết quả |
|---|---|
| Lượt chính | 14:52–15:16, 100 vòng × 11 điểm cắt = 1100 chu kỳ; 2M/2M, 15 ms, L 0, MTU 247; một kết nối |
| Nhãn trùng DPU offline, gộp s0…s9 (cổng ≥ 999/1000) | **1000/1000** |
| Nhãn trùng theo từng s | 100/100 ở cả mười điểm cắt |
| s10 so với PyTorch FP32 | 100/100 |
| Request | 1000 `OK`, không mất, không gửi lại |
| Logits trùng bit với DPU offline (chỉ báo) | 996/1000; lệch 1 ở s2, 2 ở s4, 1 ở s6, nhãn không đổi |
| Logits dongle nhận được so với log KV260 | trùng ở cả 1000 request |

Bốn lượt lệch là giữa logits tính lúc chạy qua BLE và logits DPU offline của cùng nhịp. Chiều trả kết quả không làm đổi logits, vì dongle và
KV260 giữ cùng giá trị. Nguyên nhân chưa tìm. Nguồn: `lab-b/g2-1452/week13_g2_session.json`, `lab-b/g2-1452/edge/summary.json`.
Trong mỗi lượt có một `check_session` mang trạng thái FAIL: file này ghi trước khi nhập log KV260, nên thiếu đúng một mục
`kv260_log_imported`. File ghi sau khi nhập log là PASS.

## 6. D0(b): đo lại chu kỳ radio bật khác ngày (TC3)

Image `ble` sạch tuần 10, 2M, 15 ms, L 0, cùng mẫu và plan tuần 10. So với hai phiên B1, B2 (19/11) theo W9-D11.

**Phiên 22/12 (`D0b-1525`): hợp lệ, KHÔNG ĐẠT.** 15:25, 23 °C (B1, B2: 25 °C), KV260 cách 70 cm. Mọi phép kiểm của phiên PASS, 550 chu
kỳ, 500/500 nhãn và logits trùng bit với KV260 offline. Trước lượt này dongle được nạp lại đúng image của B1, B2. Mỗi số tham chiếu là trung bình B1 và B2:

| s | B1, B2 thô (µJ) | 22/12 thô (µJ) | Lệch thô (%) | Lệch lõi (%) | B1 so B2: thô, lõi (%) | REG0 mức cao: B1/B2 → 22/12 (%) | Lệch cả chu kỳ (%) | W9-D11 |
|---:|---:|---:|---:|---:|---|---|---:|---|
| 0 | 9,4 | 7,3 | −22,2 | +7,4 | 8,4; 5,0 | 51 → 21 | −4,3 | **không** |
| 1 | 193,9 | 195,9 | +1,0 | −18,0 | 0,6; 21,3 | 34 → 33 | −3,2 | **không** |
| 2 | 718,7 | 679,6 | −5,4 | +2,2 | 2,5; 0,3 | 60 → 45 | −5,4 | **không** |
| 3 | 1336,0 | 1319,6 | −1,2 | +2,1 | 3,7; 1,2 | 54 → 48 | −3,3 | **không** |
| 4 | 2322,3 | 2280,6 | −1,8 | +2,9 | 3,4; 0,1 | 49 → 43 | −2,1 | **không** |
| 5 | 3126,7 | 3146,0 | +0,6 | +1,9 | 4,5; 0,6 | 42 → 41 | −0,2 | đạt |
| 6 | 4329,7 | 4352,9 | +0,5 | +2,4 | 3,2; 1,6 | 41 → 39 | 0,0 | **không** |
| 7 | 5246,9 | 5267,1 | +0,4 | +2,2 | 4,5; 0,2 | 38 → 36 | −0,2 | **không** |
| 8 | 6452,5 | 6434,3 | −0,3 | +1,5 | 2,8; 0,9 | 37 → 34 | −0,5 | đạt |
| 9 | 6559,6 | 6558,1 | 0,0 | +2,3 | 2,9; 0,6 | 38 → 35 | −0,2 | **không** |
| 10 | 6541,6 | 6477,1 | −1,0 | +1,3 | 4,1; 0,3 | 38 → 33 | −1,0 | đạt |

Nhận xét:
1. **Chỉ s5, s8 và s10 nằm trong ngưỡng.** Ở s0, 22 % chỉ là 2 µJ. Các điểm s2, s3, s4, s6, s7, s9 đạt phần thô nhưng lõi cao hơn 2,1–2,9 %, ngưỡng là 2 %.
2. **Lõi cao hơn một cách có hệ thống ở mọi s ≥ 2**, 1,3–2,9 %, bằng 2,7–5,5 lần sai số của phép ngoại suy trong từng phiên. Đây không phải nhiễu của đường fit.
3. **Phần thô lại thấp hơn ở s0 và s2**, đúng hai điểm có thời gian REG0 ở mức cao giảm nhiều nhất. Cùng hiện tượng đã thấy ở lab A (§4).
4. Ở s1, lõi của B1 và B2 đã tự lệch nhau 21 %, nên lõi khi radio bật không dùng làm thước đo cho s1.
5. **Cả chu kỳ lệch −5,4 % đến 0,0 %.** t_dev dài hơn khoảng 0,3 % ở s ≥ 1. P_conn 1,581 mW (B1, B2: 1,574 và 1,580); dòng nghỉ 24,2 µA (25,5 và 24,8).

Sau phiên này chưa loại được nhiệt độ (23 so với 25 °C), tiếp xúc dây, vị trí và trôi giữa các phiên, nên nhóm đo thêm hai phiên liền nhau. Phiên này không
ghi nhiệt độ cuối và không có ảnh bàn đo.

**Hai phiên ngày 24/12 (`D0b-1449`, `D0b-1508`): hợp lệ, cả hai KHÔNG ĐẠT.** Đo liền nhau, bắt đầu 14:49 và 15:08, 27 °C ở đầu và cuối mỗi
phiên, KV260 cách 70 cm, không động dây giữa hai phiên, không nạp lại dongle từ 22/12. Seed của service là 101 và 102, như B1 và B2. Mọi phép
kiểm của phiên PASS, mỗi phiên 550 chu kỳ, 500/500 nhãn và logits trùng bit. Không có ảnh bàn đo.

Trong mỗi ô, số đầu là `D0b-1449`, số sau là `D0b-1508`; mọi độ lệch so với trung bình B1, B2:

| s | Lệch thô (%) | Lệch lõi (%) | Lệch cả chu kỳ (%) | REG0 mức cao: 22/12; 1449; 1508 (%) | Thô, 1508 so 1449 (%) | Lõi, khoảng ba phiên tháng 12 (%) | W9-D11 |
|---:|---|---|---|---|---:|---:|---|
| 0 | −21,7; −22,8 | +9,1; +9,1 | −4,9; −3,9 | 21; 20; 19 | −1,3 | 1,6 | **không**; **không** |
| 1 | +0,7; +0,8 | −17,8; −31,9 | −3,1; −2,5 | 33; 33; 33 | +0,2 | 18,2 | **không**; **không** |
| 2 | −12,6; −5,1 | +3,3; +1,9 | −9,3; −5,4 | 45; 30; 46 | +8,3 | 1,4 | **không**; đạt |
| 3 | −9,1; −3,5 | +1,7; +2,0 | −7,4; −3,9 | 48; 33; 44 | +6,1 | 0,5 | đạt; đạt |
| 4 | −7,4; −0,6 | +2,0; +2,9 | −6,9; −1,3 | 43; 32; 45 | +7,1 | 0,9 | đạt; **không** |
| 5 | −6,3; +0,1 | +1,4; +1,3 | −5,5; −0,7 | 41; 28; 40 | +6,6 | 0,6 | đạt; đạt |
| 6 | −6,3; −0,7 | +2,0; +2,1 | −6,0; −1,0 | 39; 27; 37 | +5,7 | 0,4 | đạt; **không** |
| 7 | −6,0; −0,7 | +1,7; +2,0 | −5,8; −1,1 | 36; 25; 35 | +5,5 | 0,5 | đạt; đạt |
| 8 | −6,1; −1,5 | +1,8; +1,8 | −6,0; −1,5 | 34; 24; 32 | +4,8 | 0,3 | đạt; đạt |
| 9 | −6,2; −2,0 | +2,3; +2,0 | −6,3; −2,1 | 35; 24; 32 | +4,4 | 0,4 | **không**; đạt |
| 10 | −6,6; −1,3 | +0,9; +1,5 | −6,6; −1,3 | 33; 23; 33 | +5,5 | 0,6 | đạt; đạt |

Cách so và luật kết luận đã ghi trong báo cáo này trước khi đo (`3429fff`), Châu xác nhận giữ trước khi có số: mỗi phiên hợp lệ so riêng với trung
bình B1 và B2, báo mọi phiên, và TC3(b) chỉ đạt khi **mọi** phiên đạt. Cả ba phiên đều trượt, nên **TC3(b) KHÔNG ĐẠT**. Không đo thêm.

Nhận xét trên cả ba phiên:
1. **Lõi lệch ổn định, không trôi giữa các phiên.** Ở s ≥ 2, ba phiên tháng 12 chỉ khác nhau 0,3–1,4 %, nhưng đều cao hơn B1, B2 0,9–3,3 %. t_dev cũng dài hơn
   khoảng 0,3 % ở s ≥ 1 trong cả ba phiên.
2. **Nhiệt độ phòng khó là nguyên nhân chính.** Phiên 23 °C và hai phiên 27 °C cho lõi gần như nhau, còn B1, B2 đo ở 25 °C.
3. **Thô thay đổi ngay trong ngày.** Ở s ≥ 2, hai phiên liền nhau khác nhau 4–8 %, cùng nhiệt độ và không động dây. Phiên có thô thấp hơn cũng có thời gian REG0 ở
   mức cao ít hơn.
4. **s0 và s1 trượt ở cả ba phiên.** Ở s0, lệch 22–23 % chỉ là khoảng 2 µJ. Ở s1, lõi không dùng làm thước đo được: B1, B2 đã tự lệch 21 %, ba phiên tháng 12 lệch 18 %.

**Nguyên nhân gốc của độ lệch lõi giữa 19/11 và 22–24/12 chưa rõ.** Giữa hai đợt, dongle đã được nạp image khác, nạp lại image cũ và lắp lại lên bàn đo; chưa tách
được từng yếu tố. Ngưỡng W9-D11 giữ nguyên. Hệ quả cho bài: chỉ nói lõi lặp lại khoảng 1 % giữa các ngày khi radio tắt và s ≥ 2 (§4, lệch lớn nhất 1,2 %). Khi radio bật,
báo khoảng giữa các phiên. Ở s ≥ 1, độ lệch thô lớn nhất là 12,6 %, nằm trong dải quét E_dev ±15 % của G5; s0 nằm ngoài dải này.

**Một lượt hỏng, không có số.** Lượt 14:43 (`D0b-1443`) dừng trước chu kỳ đầu tiên. KV260 đã kết nối, nhưng service thoát ở bước đọc PHY với lỗi
"HCI event belongs to another command". Nhiều khả năng `hcitool` nhận một sự kiện HCI khác đến cùng lúc; chưa có log HCI của lượt này để xác nhận. Lượt
14:49 dùng lại đúng lệnh và seed.

Nguồn: `lab-b/d0b-compare-20261222`, `lab-b/D0b-1525`, `lab-b-20261224/d0b-compare-20261224`, `lab-b-20261224/D0b-{1449,1508}`. Cột khoảng ba phiên tính lại được bằng
`week13_d0b_compare.py` với cả ba thư mục phiên.

D0(b) thu hẹp so với hướng dẫn gốc. Không đo lại E_prot, vì P1 đã ra khỏi tập hành động. Không đo lại E_wait dưới tải (A1/A2). P_conn đã
có một lần so khác ngày: H5 (03/12) 1,575 mW, tuần 10 là 1,577 mW.

## 7. Protocol G5 v2, I3 v1, registry r3 (TC2, TC8)

| Bản | Ngày | Nội dung chính |
|---|---|---|
| nháp 5 (`a3a4109`) | 17/12 | Khai số DS2 đường CPU; sửa công thức năng lượng; đóng cổng K; bỏ kịch bản thu năng lượng; thêm s10 INT8 |
| nháp 6 | 20/12 | Góp ý của SV3; khai số DS2 đường DPU. Không commit riêng, nội dung nằm trong nháp 7 |
| nháp 7 (`e38d23e`) | 21/12 | Chốt 15 chỗ chưa định nghĩa; câu trả lời của SV2 |
| **`v2`, bản khóa** | 22/12 | commit `71346f8`, SHA-256 `e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64` |
| **I3 `v1`, bản khóa** | 22/12 | commit `71346f8`, SHA-256 `cb25667c29e7212a76859192cd5f04300e72b19485497d10b09f64b0ff55a1d6` |

Hai điểm người đọc cần biết:

- **Lỗi năng lượng trong nháp 4.** Công thức cộng hai lần event dữ liệu cuối, làm chu kỳ s0 cao hơn số đo 34–56 % và thiên vị
  s10. Nháp 5 tách phần gửi và chờ khỏi nền giữ kết nối. Thay số đo tuần 10 bằng số H5 theo công thức mới, cả chu kỳ lệch
  không quá 1,5 % ở s0…s9 (`experiments/g5_sim/draft5_energy_check.py`). Lỗi được sửa trước khi có LUT và mô phỏng trên số đo thật.
- **Một thay đổi có dùng số DS2.** D7-1 giữ `rice` cùng với s0 `raw` dù `raw` trượt cổng ở đường DPU, vì Rice không mất dữ liệu nên
  hai cách mã cho cùng dự đoán. Protocol đánh dấu **[sau DS2]** và yêu cầu báo thêm kết quả không có `rice`. Không tiêu chí, cổng,
  seed hay baseline nào khác đổi vì DS2.

**Registry r3** (`contracts/sv1_sv2_sv3_week13_registry_revision_r3.json`) vẫn là `DRAFT_NOT_VALID`. Phần khóa xmodel đã xác nhận
10/12. Để chuyển sang `CONFIRMED` cần:
1. G2 đạt: **xong** 22/12 (§5).
2. `model_profile_id` 1296651265: **giữ**, Châu chốt 24/12. Lý do: image G2, service KV260 và vector I1 đều dùng số này; đổi thì phải sửa hai
   phía và làm lại G2. Checkpoint mới phân biệt bằng `model_version` và `checkpoint_sha256` của r3. Hạn chế: gói tin trên đường truyền không tự
   cho biết checkpoint; phải đọc receipt của image và SHA xmodel.
3. Ba người xác nhận bản có SHA-256 `ad08862e4df218a4283e6c21dc5d76102d04ceb9997f6511cf4f0c3a08517aaa`: SV1 **xong** 24/12, SV2 **[CHỜ]**, SV3 **[CHỜ]**.
   File r3 giữ nguyên đến khi đủ ba xác nhận, rồi mới ghi cả ba và đổi trạng thái.

## 8. Quyết định H10 (TC9)

Chốt ngày 17/12, trước khi SV1 thấy số DS2 đường DPU.

| Mục | Quyết định | Căn cứ |
|---|---|---|
| Đường K: s1 + bộ nén S1F, PHY Coded | **Đóng** | Mã S0c chỉ tốn 5,5 µJ, trong khi cổng cần chênh ≥ 212 µJ. S1F giải mã + tail 216,5 ms, cổng cần ≤ 40–49 ms |
| Mô hình phụ | **Không làm** | Nhóm tập trung vào một mô hình; hạn chế này ghi trong bài |
| Đường R: che danh tính | Đã đóng 28/11 | Π 0,067–0,078, xa mức 0,5 |
| Gói B: λ, NoPeek, P2 | **Bỏ** (04/12) | Không còn chỗ trong hướng chốt 19/11, và đường R đã đóng |
| Đo đối chứng nguồn thấp hơn 5 V | **Làm ở lab C**, cấp 3,7 V qua VBUS | Bàn đo hiện chỉ có số ở 5 V |
| s10 INT8 | **Làm**, chỉ ở s10, có bốn điều kiện (protocol §3.1) | Ở Coded k30 thứ tự s0 – s10 có thể đảo; mới là phép chiếu |
| Kịch bản thu năng lượng K4 | **Bỏ** | Trace EnHANTs chỉ bù 0,2–11 % |
| Nối GPIO dongle – KV260 (TC7) | **Tùy chọn** | Không cần cho N1, R1; cắt đầu tiên nếu trễ |

## 9. Đính chính báo cáo tuần 11, §3.3 và §3.4

**Câu sai.** §3.3 điểm 3 viết payload 96 B (s9) và 362 B (s0) tốn gần như nhau, "+6,8 µJ cho +266 B (0,026 µJ/B)". §3.4 suy ra: "Với
payload một event, giá theo byte gần như bằng 0", và chênh giữa S0c, Rice, s0 thô "chỉ khoảng vài µJ mỗi nhịp, không phải ~60 µJ".

**Vì sao sai.** Phép so dùng độ dài payload. Thứ được phát là cả khung I1 v2, dài 68 + 8C + C·L byte. Phần đầu tăng theo số kênh C, nên
s9 (32 kênh) có khung 356 B và s0 (1 kênh) có khung 436 B. Hai khung chỉ chênh 80 B, không phải 266 B.

**Số đúng.** H5 đo trực tiếp theo độ dài khung. Bảng ghi năng lượng một lượt gửi và chờ, trên mức giữ kết nối, ± CI95:

| Trạng thái | 112 B (cỡ khung S0c) | 233 B (cỡ khung Rice) | 436 B (s0 thô) | S0c − thô | Rice − thô |
|---|---:|---:|---:|---:|---:|
| `base` (µJ) | 73,0 ± 5,7 | 89,4 ± 3,2 | 150,0 ± 16,2 | **−77** | **−61** |
| k100 (µJ) | 88,5 ± 6,5 | 103,2 ± 2,9 | 161,5 ± 2,0 | **−73** | **−58** |
| Coded k30 (µJ) | 541 ± 9 | 964 ± 12 | 1744 ± 52 | **−1203** | **−780** |

Nguồn: `results/week12/device/summary/summary-h5-20261203/echo_cells.csv`, cột `E_op_marg`. Chưa trừ chi phí mã hóa. Mã S0c
tốn 5,5 µJ (H5); mã Rice chưa đo.

**Kết luận thay thế.** Khung một event vẫn có giá theo byte. Nén s0 bằng Rice tiết kiệm khoảng 60 µJ mỗi nhịp ở 2M và khoảng
780 µJ ở Coded, trước khi trừ chi phí mã. Con số ~60 µJ mà báo cáo tuần 11 bác bỏ thực ra gần đúng.

**Ảnh hưởng:**
- Số đo tuần 10, 11 và các đường fit TC5 không đổi. Chỉ phần diễn giải theo payload bị sai.
- Câu ở §7 báo cáo tuần 11, "không dùng 0,24 µJ/B cho payload một event", cũng không còn hiệu lực.
- Protocol nháp 4 chép lại câu đó; nháp 5 đã sửa (D5-3). SV3 đã nhận đính chính ngày 18/12 và tính bảng chi phí theo khung.
- Rice trở lại là một hành động đáng giá, nên việc đưa bộ mã Rice vào firmware có hạn 03/01.

## 10. Việc làm trước cho tuần 14–15

- **I1 v2 bổ sung r1** (`c9d135c`, NHÁP, khóa 29/12): s0 nén Rice, một khung chứa nhiều nhịp, trạng thái hàng đợi của edge. Có mã Python,
  C và vector. Trên DS1 train, thân Rice trung bình 162 B, dài nhất 300 B; không nhịp nào phải gửi thô.
- **Số học INT8** (`4b56fad`): CMSIS-NN của NCS v3.4.0 trùng từng byte với plan s10 INT8 của SV3 ở 44/44 trường hợp, trên máy host với dữ
  liệu ngẫu nhiên. Chưa chạy trên dongle.
- **Mô phỏng G5** (`c7c366b`, `4fc13a6`, `88cc863`): bộ mô phỏng, controller DPP, baseline và bước chọn tham số. Mới chạy trên **LUT
  giả**, nên chưa có kết quả nào về controller.

## 11. Rủi ro và việc còn mở

| Rủi ro | Trạng thái |
|---|---|
| Protocol khóa sau khi thấy DS2 | Khai đủ ở protocol §0. Các tiêu chí chính đã ở `main` từ 03/12, trước lượt DS2 bảy ngày |
| Phương án rẻ nhất, s0 thô, có macro-F1 thấp nhất trên DPU trong s0…s9 và trượt cổng | Vẫn giữ theo luật có từ nháp 3, đánh dấu ở mọi kết quả và ghi vào hạn chế của bài |
| Macro-F1 DS2 thấp, lệch nhiều giữa các seed | Báo đủ ba seed và CI95. Luận điểm của bài đặt ở năng lượng |
| Chỉ có một dongle | Không mua thêm (18/12). Ghi hạn chế "một thiết bị"; hỏng là dừng mọi việc phần cứng |
| E_dev thô trôi tới 9,7 % trong ngày | G5 quét E_dev ±15 %; kết quả báo cả thô và lõi |
| Radio bật không lặp lại trong ngưỡng W9-D11 (§6) | Mở, TC3(b) không đạt. Cả chu kỳ lệch tối đa 9,3 %; ngoài s0, mọi độ lệch E_dev thô nằm trong dải quét ±15 % |

Việc còn mở để đóng tuần 13:
1. Registry r3: còn xác nhận của SV2 và SV3, rồi đổi trạng thái sang `CONFIRMED`.
2. PR `dev/device-sv1` → `main`, hạn 27/12.

## Phụ lục A. Tiêu chí và quyết định

Kế hoạch lập ngày 03/12. TC1–TC11 như bảng đầu báo cáo.

| Mã | Ngày | Nội dung |
|---|---|---|
| W13-D1 | 03/12 | D0 gồm (a) `dev` tuần 9 và (b) `ble` tuần 10; bỏ E_prot và E_wait A1/A2 |
| W13-D2 | 03/12 | D4 dùng cùng mẫu và plan với D0(a), chỉ đổi header, đo cùng ngày |
| W13-D3 | 03/12 | G2 r3: s0…s10, 100 nhịp DS2, 2M/15 ms/L 0, không bảo vệ I2; cổng ≥ 99,9 % so với DPU offline; S0c không vào G2 |
| W13-D4 | 03/12 | Luật chọn 100 nhịp (§5) |
| W13-D5 | 03/12 | Mô phỏng G5-early chuyển sang tuần 14 |
| W13-D6 | 03/12 | GPIO rẽ nhánh từ marker D2, D3; không làm (§8) |
| W13-D7 | 03/12 | Đề xuất đưa hình P_conn theo interval và latency của H5 vào bài hội nghị; sau bỏ hình vì giới hạn trang, chỉ nêu số trong bài |
| W13-D8 | 03/12 | Dữ liệu DS1/DS2 v3-r2 tái tạo từ MITDB, 12/12 mảng khớp SHA |
| W13-D9 | 03/12 | Thứ tự ưu tiên khi chồng việc |
| W13-D10 | 04/12 | Làm bài hội nghị trước; hoãn phần còn lại |
| W13-D11 | 04/12 | Script chọn mẫu commit trước lượt DS2 dù chạy sau |
| W13-D12 | 04/12 | Lập lại lịch sau bài hội nghị; mốc G5 tuần 19 không dời |
| W13-D13 | 04/12 | Bảng năng lượng theo marker tuần 10; mô hình gửi theo event TC5; năng lượng mỗi nhịp tính từ số đo từng s |
| W13-D14 | 07/12 | Không thử biện pháp sửa đường DPU sau khi thấy DS2, khác hướng dẫn gốc. Lý do: sẽ thành chỉnh trên tập test và lệch file khóa |

## Phụ lục B. Cách chạy lại

Python: `device\host\.venv\Scripts\python.exe -B` (viết tắt `$py -B`), từ gốc repo, `C:\msys64\ucrt64\bin` ở đầu `Path`. Luật lab như phụ lục B
báo cáo tuần 12: laptop cắm sạc và Best performance, không dùng laptop khi đo, rút điện dongle giữa các lượt.

```powershell
$LA = "D:\HUST\ASI_week13\lab-a"; $LB = "D:\HUST\ASI_week13\lab-b"
$W9 = "D:\HUST\ASI_week9"; $W10 = "D:\HUST\ASI_week10"; $smp = "D:\HUST\ASI_week8\samples-20261023-c"

# Lab A. 1) VERIFY ALL, dongle cắm USB laptop
device\scripts\flash_week13.ps1 -Port COM6 -ReportDir "$LA\build-20261211-clean-dev-usb" -ReceiptDir "$LA\dfu"
& $py -B device\scripts\week13_lab.py verify --out "$LA\verify-a-<HHmm>" --samples $smp --refs "$LA\refs-a-20261211" `
  --image "$LA\build-20261211-clean-dev-usb" --week9-verify "$W9\verify-20261029-1223"
# 2) D0(a): nạp dev tuần 9, dongle lên breakout VBUS của PPK2; làm lại lần nữa sau D4
& $py -B device\scripts\week9_ppk2.py session-dev --port COM8 --out "$LA\D0a-<HHmm>" --temp-c <t> `
  --image "$W9\build-20261029-clean-dev" --receipt <dfu week9-dev.json> --samples $smp `
  --refs "$W9\refs-20261029" --dwt-verify "$W9\verify-20261029-1223"
# 3) D4: nạp dev tuần 13
& $py -B device\scripts\week13_lab.py session-dev --port COM8 --out "$LA\D4-<HHmm>" --temp-c <t> `
  --image "$LA\build-20261211-clean-dev" --receipt <dfu week13-dev.json> --samples $smp `
  --refs "$LA\refs-a-20261211" --dwt-verify "$LA\verify-a-<HHmm>"
# 4) So theo W9-D11
& $py -B device\scripts\week13_lab.py compare --d0a "$LA\D0a-<HHmm>" --d4 "$LA\D4-<HHmm>" --output <file mới>

# Lab B. G2: dongle cắm USB laptop, KV260 chạy ble_week13_g2.py
& $py -B device\scripts\week13_g2_lab.py session --inputs "$LB\g2-inputs-20261220" `
  --image "$LB\build-20261220-g2-clean-ble-usb" --out "$LB\g2-<HHmm>"
& $py -B device\scripts\week13_g2_lab.py import-kv260 --inputs "$LB\g2-inputs-20261220" --out "$LB\g2-<HHmm>" `
  --kv260-log <requests.jsonl> --edge-reference "$LB\g2-edge-reference-20261220.jsonl"
# D0(b): nạp ble tuần 10, dongle lên PPK2, KV260 chạy ble_week10.py
device\scripts\flash_week10.ps1 -Port COM6 -ReportDir "$W10\build-20261112-clean-ble" -ReceiptDir "$LB\dfu"
& $py -B device\scripts\week10_ppk2.py session-alls --port COM8 --out "$LB\D0b-<HHmm>" --temp-c <t> `
  --image "$W10\build-20261112-clean-ble" --receipt <dfu week10-ble.json> --samples $smp --plan "$W10\plan-20261112"
# So với B1, B2 (lặp --session cho mỗi phiên), rồi đưa vào repo
& $py -B device\scripts\week13_d0b_compare.py --session "$LB\D0b-<HHmm>" --out "$LB\d0b-compare-<ngày>"
& $py -B device\scripts\publish_week13_lab_b.py --help
```

G2 chạy đủ mà nhãn dưới 999/1000 thì **không** chạy lại để lấy số đẹp; giữ nguyên lượt đó và tìm nguyên nhân.

## Phụ lục C. Test host

Chạy chiều 24/12/2026 trên cây đã gộp `main` (`e5d7adb`) cộng kết quả D0(b) ngày 24/12, 12/12 bộ đạt:

| Test | Kết quả |
|---|---|
| `device/scripts/test_week13_host.py` | 8 test |
| `device/scripts/test_generate_week13_samples_host.py` | 7 test |
| `device/scripts/test_week13_g2_host.py` | 12 test |
| `device/scripts/test_week13_d0b_compare_host.py` | 6 test |
| `device/scripts/test_week13_icisn_{energy,whatif,keepalive}_host.py` | 8, 17, 17 test |
| `device/scripts/test_week14_cmsis_nn_host.py` | 44/44 trường hợp trùng từng byte |
| `contracts/i3_ref/test_i3_lut_v1.py` | file ví dụ hợp lệ; 47 trường hợp sai bị từ chối |
| `contracts/i1v2_ref/test_i1v2.py`, `contracts/i1v2_r1_ref/test_i1v2_r1.py` | 23, 14 test |
| `experiments/g5_sim/tests` | 37 test |

Nếu `main` có commit mới trước khi mở PR thì gộp và chạy lại.
