# Báo cáo SV1 tuần 12 — lab trạng thái kênh BLE H4 + H5, protocol G5 v2 nháp, I3 v1 nháp, khởi động ICISN

> **Nghiệm thu 03/12/2026: 8/8 TC đạt về phía SV1.** Còn hai việc Châu gửi tin: TC2 (khung ICISN v0 cho hai bạn)
> và TC5 (bàn giao số H5 cho SV3).
> - H4 (30/11, không PPK2) và H5 (03/12, PPK2, 2 phiên) chạy đúng plan W11-D6 (SHA plan s0 `4054816b…`, s1 `862808fb…`).
>   Hai phiên dùng: `s0-1555` (15/15 khối) và `s1-1659` (15/15 khối).
> - Có hai quyết định sau khi thấy dữ liệu, ghi rõ ở §2: W12-D7 (chốt trước khi chạy lại phiên 1) và W12-D8 (đề xuất
>   03/12 tối, sau khi import log KV260; Châu xác nhận cùng ngày). Công cụ tuần 11 đã khóa không bị sửa; hai luật nằm trong
>   `device/scripts/week12_h5.py` (file mới).
> - Kết quả ở `results/week12/device`; manifest tính SHA-256 trên bản LF trong Git. raw.bin (4 × ~560 MB), btsnoop và
>   btmon nằm ngoài Git, có SHA-256 trong manifest.

| TC | Nội dung | Kết quả | Bằng chứng |
|---|---|---|---|
| TC1 | Khởi động ICISN: tài liệu cho hai bạn, hỏi thầy, kiểm CMT | **ĐẠT** 30/11: thầy trả lời (tác giả, liên hệ, phí); CMT đã kiểm; quyết định không gửi thư BTC | §6 |
| TC2 | Khung ICISN (06/12) | **ĐẠT** 01/12: `.private/ICISN/khung/` (llncs v2.24, Bảng 1 sinh từ CSV, abstract v0 193 từ), PDF 7 trang; tên bài W12-D6. **Châu gửi** PDF + zip + 2 tin | §6 |
| TC3 | H4 chạy thử chung | **ĐẠT** 30/11: central cấp đủ 14 trạng thái, 8/8 RECONNECT, 1.260/1.260 echo ghép đúng | §1 |
| TC4 | H5 hai phiên PPK2 + results + manifest | **ĐẠT** 03/12: 2 phiên dùng PASS theo W12-D7/D8; `results/week12/device` (104 file, 7,3 MB) | §2, §3 |
| TC5 | Bàn giao số lab trong 24 h | **ĐẠT về số liệu** 03/12 tối (bảng ở §3, file commit có SHA); **Châu gửi** tin cho SV3 | §3, §7 |
| TC6 | Protocol G5 v2 nháp | **ĐẠT**: draft1–2 (01/12), draft3 (03/12, review SV3 + SV2), draft4 (03/12 tối, R18 + nguồn số H5 + 3 điểm SV3) | §4 |
| TC7 | I3 v1 nháp | **ĐẠT**: draft1 (01/12), draft2 (03/12), draft3 (03/12 tối, câu hỏi SV3); test 31 ca sai bị từ chối | §5 |
| TC8 | Báo cáo, test host, PR | **ĐẠT**: báo cáo này; test host PASS (§8); PR `dev/device-sv1` → `main` | §8 |

## 1. H4 — chạy thử chung với KV260 (30/11, không PPK2)

Image `link-usb s1` (dongle cắm USB laptop, có console). Lượt hợp lệ `h4-1612` (16:12): 1.361/1.362 op OK; check FAIL
chỉ vì khối `coded-k30` bị từ chối khi KV260 chưa bật Coded (i = 311). Kiểm nhanh 16:37 (`h4-phycheck-1637`, cùng kết
nối, cấu hình KV260 cuối): `coded-k30` → Coded, `coded-k30-len27` → Coded 27 B, `base` → 2M, 9 ECHO 233 B ack OK.
Không chạy lại H4.

- Central cấp: base, 1M-k30, tx-8, k100, k30, L9, len27, k50, L4, coded-k30-len27, k7.5, L2, 1M, base sau kết nối lại;
  8 RECONNECT OK trong 5,9–6,2 s. Phiên (SESSION BEGIN → END) 945,8 s; ước lượng chậm 22,9 phút → H5 `--seconds 1400`.
- Ghép log KV260 với console dongle (lượt 16:12): 1.260/1.260 echo, `request_id` liên tiếp, độ dài và chế độ khớp,
  MTU 247 ở cả 9 kết nối, tham số cấp khớp mọi khối, t_edge trung vị 2,25 ms. Dạng log chốt, không sửa normalize.
- Lượt hỏng giữ làm bằng chứng: `h4-1552`, `h4-1608` (KV260 chỉ cho 1M, khối base bị từ chối; SV2 sửa giữa lượt),
  `h4-1606` (dongle chưa rút cắm, timeout READY).
- Bài học: dừng script **không** dừng firmware, phải rút cắm dongle trước lượt mới; KV260 phải bật 1M + 2M + Coded
  **trước** khi kết nối (`btmgmt --index 0 phy LE1MTX LE1MRX LE2MTX LE2MRX LECODEDTX LECODEDRX`, trong btsnoop là
  LE Set Default PHY 0x07). KV260 ghi Coded = 3 (mã HCI), dongle in 4 (mã GAP).

## 2. H5 — hai phiên PPK2 (03/12)

Bàn đo: PPK2 Source Meter 5.000 mV qua breakout VBUS (quyết định PPK2 VBUS), laptop cắm sạc (BatteryStatus 2),
26 °C, KV260 cách dongle 80 cm, service KV260 `9cf29e76…` (SV2), `btmgmt phy` 1M + 2M + Coded. Receipt DFU ở
`results/week12/device/dfu/`.

| Lượt | Image | Kết quả | Dùng |
|---|---|---|---|
| `s0-1503` | link s0 | FAIL: khối `base` đầu bị từ chối (tham số 15 ms cấp sau ~0,4 s, PHY 2M không cấp trong 8 s; lên 2M ở khối L4) | không |
| `phytest-1545`, `phytest-1547-replug` | link-usb s0 (ngoài lượt đo) | 4/4 STATE base OK, `hci_err` 0 | thử PHY |
| `s0-1555` | link s0 | PASS 15/15 khối (check_w12: PASS, thay một check theo W12-D8) | **phiên 0** |
| `s1-1626` | link s1 | 14/15 khối (`tx-8` bị từ chối: sau 1M-k30, PHY 2M không cấp trong 8 s); FAIL `post_radio_off` (1 xung 0,24 ms) | không |
| `s1-1659` | link s1 | 15/15 khối; FAIL `post_radio_off` (1 xung 0,29 ms, lệch idle 0,19 %) → PASS theo W12-D7 | **phiên 1** |

Mọi lượt có log KV260 riêng (bộ của SV2, SHA256SUMS khớp cả 5 bộ). Đã import cả bốn lượt PPK2; hai lượt không dùng
giữ làm bằng chứng.

**W12-D7 (CHỐT 03/12, trước khi chạy lại phiên 1).** Phiên 1 chạy lại tối đa một lần. Lần 2 vẫn FAIL thì dừng và
dùng lần có nhiều khối hợp lệ hơn (bằng nhau thì `s1-1626`). Ngoại lệ cho `post_radio_off`: check sau phiên không
thuộc cửa sổ đo; nếu chỉ có ≤ 1 xung ≤ 0,5 ms ngoài mốc tràn RTC và dòng sau phiên lệch idle < 1 % thì các khối vẫn
dùng. Khối `base` FAIL ở lần 2 thì dùng `s1-1626`. Áp: `s1-1659` có 15 khối hợp lệ > 14 → dùng `s1-1659`. Xung
nằm đúng 254,0 s sau khi plan s1 xong ở **cả hai** lần chạy image s1, không có ở s0 → sự kiện cố định của
firmware/plan s1, không phải radio. Chưa tìm nguồn (không ảnh hưởng số đo).

**W12-D8 (đề xuất 03/12 tối sau khi import log KV260; Châu xác nhận cùng ngày).** `week11_ppk2.py import` FAIL check
`kv260_one_echo_record_per_entry` ở cả bốn lượt, chỉ vì vế thời gian: t_rx của KV260 (nhận đủ khung) so với cuối
marker D2 (gói cuối vào bộ đệm controller), lệch quanh trung vị phải < 30 ms hai phía. Giới hạn 30 ms lấy từ tuần 7
(đồng hồ laptop, một interval 15 ms). Ở các trạng thái chậm, gói trong bộ đệm còn xả trên không khí sau khi D2 tắt, nên
KV260 luôn thấy **muộn hơn**: trung vị lệch k7.5 0,3 ms · base −2 ms · k30 13,9 ms · k50 43 ms · k100 45 ms ·
Coded 46–51 ms, tối đa 150 ms (`coded-k30-len27`, 2.048 B). Lệch về phía sớm tối đa −4,7 ms. Mọi vế định danh đều
đạt: số bản ghi = số ECHO (1.260), dãy độ dài và dãy chế độ khớp plan (thứ tự ngẫu nhiên theo seed), `request_id`
liên tiếp, 9 kết nối = 1 + 8 RECONNECT, tham số cấp khớp plan ở mọi khối. Luật mới: vế thời gian chỉ một phía
(KV260 không sớm hơn cuối D2 quá 30 ms); vế muộn báo theo trạng thái (`echo_offsets.csv`), không làm cổng. Luật này
nới đúng phần đo sai bản chất vật lý, không nới vế ghép nào. Ghi vào bài: không.

Check sau khi áp hai luật (`check_w12.json` mỗi phiên): `s0-1555` PASS, `s1-1659` PASS, `s1-1626` PASS (không dùng,
theo W12-D7), `s0-1503` FAIL (base).

### 2.1 R18 — đổi PHY 1M → 2M có thể không được cấp (báo Châu 03/12)

| Kiểu đổi PHY (theo khối STATE, 4 lượt PPK2) | Lần xin | Không cấp trong 8 s |
|---|---:|---:|
| 1M → 2M | 11 | **2** (base đầu `s0-1503`; tx-8 sau 1M-k30 `s1-1626`) |
| 2M → Coded, Coded → 2M, 2M → 1M, 1M → Coded | 24 | 0 |
| Thử ngoài lượt đo (link-usb, 1M → 2M) | 4 | 0 |

Tỉ lệ 1M → 2M trên lượt PPK2 2/11 (Wilson CI95 0,05–0,48). Khi lỗi: firmware nhận `bt_conn_le_phy_update` = 0 (không
có `hci_err`), nhưng không có callback PHY trong 8 s. Phía KV260 (btsnoop, SV2): host không gửi LE Set PHY nào,
và không có LE PHY Update Complete ở bất kỳ status nào trong cửa sổ đó; lần xin sau thì được (khối kế tiếp). Như
vậy thủ tục LL do dongle khởi xướng không hoàn tất; chưa phân biệt được lỗi ở controller của dongle (Zephyr LL) hay
của UB500. Không đo thêm (cần sniffer). Xử lý: protocol G5 v2 draft4 §3.2 mô hình p_fail (thử lại epoch sau, quét
{0; 2/11; 0,5}); bài báo cáo tỉ lệ này. Firmware controller tuần 14–15 cần: hết hạn thì giữ PHY cũ, thử lại sau.

## 3. Số đo H5 (TC5; hai phiên, gross 5 V)

Nguồn: `results/week12/device/summary/summary-h5-20261203/` (`p_conn.csv`, `etx_fits.csv`, `echo_cells.csv`,
`air_rt.csv`, `echo_offsets.csv`, `summary.json`), sinh bằng `week12_h5.py summary` gọi `week11_analysis.summary`
(luật W11-D9…D13 không đổi). P_conn net = gross − P_idle,off (0,127 mW).

| Trạng thái | PHY | k (ms) | L | Gói | P_conn gross / net (mW) | Lệch 2 phiên | E_tx,full α (µJ) + β (µJ/B), R² | t_air,rt trung vị (ms) |
|---|---|---:|---:|---:|---|---:|---|---:|
| base | 2M | 15 | 0 | 251 | 1,575 / 1,448 | 0,14 % | 40,7 + 0,212, 0,996 | 18,6 |
| k7.5 | 2M | 7,5 | 0 | 251 | 3,026 / 2,899 | 0,38 % | 28,0 + 0,212, 0,999 | 11,0 |
| k30 | 2M | 30 | 0 | 251 | 0,853 / 0,726 | 0,03 % | 46,4 + 0,203, 0,998 | 48,3 |
| k50 | 2M | 50 | 0 | 251 | 0,563 / 0,436 | 0,60 % | 56,4 + 0,192, 0,998 | 98,3 |
| k100 | 2M | 100 | 0 | 251 | 0,385 / 0,258 | 0,15 % | 47,9 + 0,200, 0,997 | 148,3 |
| L2 | 2M | 15 | 2 | 251 | 0,617 / 0,490 | 0,57 % | 46,3 + 0,202, 0,999 | 18,4 |
| L4 | 2M | 15 | 4 | 251 | 0,453 / 0,326 | 1,63 % | 40,7 + 0,202, 0,999 | 18,3 |
| L9 | 2M | 15 | 9 | 251 | 0,304 / 0,177 | 0,43 % | 40,8 + 0,216, 1,000 | 18,4 |
| 1M | 1M | 15 | 0 | 251 | 1,848 / 1,721 | 1,97 % | 59,6 + 0,351, 0,989 | 18,3 |
| 1M-k30 | 1M | 30 | 0 | 251 | 1,013 / 0,886 | 0,24 % | 43,9 + 0,350, 1,000 | 48,3 |
| len27 | 2M | 15 | 0 | 27 | 1,575 / 1,448 | 0,17 % | 95,8 + 0,429, 0,989 | 18,6 |
| tx-8 (chỉ báo) | 2M | 15 | 0 | 251 | 1,567 / 1,440 | 0,18 % | 56,9 + 0,203, 0,993 | 18,6 |
| coded-k30 | Coded S8 | 30 | 0 | 251 | 2,119 / 1,991 | 0,10 % | 80,2 + **4,125**, 1,000 | 78,3 |
| coded-k30-len27 | Coded S8 | 30 | 0 | 27 | 2,119 / 1,992 | 0,52 % | 109,6 + **4,174**, 1,000 | 78,3 |

E_tx,full = E_burst (luật W11-D10, ECHO ack, 7 cỡ của thầy, mọi trạng thái R² ≥ 0,98). t_air,rt = t_D3 − (t_result −
t_req_done)_KV260 (protocol §5.1), ECHO ack, mọi cỡ; với cỡ ≤ 256 B trung vị gần như bằng (Coded: 48,6 ms).

Các bảng khác (cùng nguồn):
- **RECONNECT** (16 lần, 2 phiên): cửa sổ op 6,13 s (±0,09), E 6,51 mJ gross (±0,21), marg so với giữ `base` −3,11 mJ.
  Cửa sổ gồm cả thời gian chờ của firmware sau khi kết nối lại; log KV260 cho mất kết nối → CCC sẵn sàng 1,2–1,9 s.
- **S0c**: mã một nhịp 5,53 µJ gross (marg 4,89), 0,40 ms; năng lượng lõi 5,0–5,2 µJ (lệch 2 phiên 4 %).
- **Nhận (base, echo full)**: E_rx(B) = −34 + 0,478 µJ/B (R² 0,999).
- **Latency L > 0, bật vs tắt trong WAIT**: t_wait chênh +0,8…+5,5 ms, E_wait thấp hơn 4–11 µJ khi bật.
- t_edge của ECHO (KV260) trung vị 2,1 ms; t_result − t_req_done trung vị 0,51 ms ở mọi trạng thái.

Đối chiếu với số cũ: P_conn base 1,575 mW khớp tuần 10 (1,57–1,58). E_tx,full base của H5 (40,7 + 0,212 µJ/B)
**thấp hơn** TC5 tuần 11 (113 + 0,236 µJ/B; chu kỳ suy luận thật). Lý do: ECHO của H5 đóng khung (kèm SHA-256 của ack)
trong cửa sổ CTRL, còn chu kỳ suy luận đóng khung I1 trong cửa sổ D2 (TC5: CPU 56 + 0,034·B µJ). Hệ quả: dùng
H5 cho **hiệu theo trạng thái**, TC5 cho mức tuyệt đối của đường suy luận (protocol draft4 §5.2; đã báo SV3 cho
bảng chi phí bản 3).

Hệ quả cho bài (báo Châu):
- Coded: β ≈ 4,1 µJ/B (≈ 19 × 2M), P_conn ×2,5 so với 2M cùng k30. R16 (cần β > ~17 µJ/B để s10 FP32 thắng s0) vẫn
  đúng: **không có điểm giao s0 ↔ s10 FP32 trên trục β**, kể cả Coded. Với INT8 (ước lượng 1,3–3,3 mJ) thì s10 chỉ
  có thể thắng s0 `raw` ở đầu thấp của dải; s0 Rice (~141 B) vẫn rẻ hơn (ước lượng, chưa đo INT8).
- Cổng K (09/12): S1F giải 160,8 ms (H6 SV2) đã trái điều kiện "tail không chậm hơn s0". Ước lượng thô ở Coded k30,
  Δ 0,8 s, kể cả giữ kết nối: s1 + P3 rẻ hơn s0 Rice khoảng 5–10 %, dưới ngưỡng 15 %. Coded chỉ đo ở k30, L 0; chưa có
  cấu hình Coded tốt nhất (k, L) nên đây chưa phải phép tính cổng. SV3 tính theo ngưỡng của mình trước 09/12.
- Điều chỉnh peripheral latency (L9: 0,30 mW, −81 % so với base) và interval lớn rẻ hơn nhiều so với hạ TX power
  (tx-8: −0,5 %). Với D = 500 ms, k100 có t_air,rt 148 ms: còn trong hạn với s0 nhưng không với s1/S1F khi có hàng đợi.

## 4. Protocol G5 v2 nháp (TC6)

`experiments/g5_sim/protocol_v2.md`, nhánh `dev/device-sv1`:

| Bản | Commit | Nội dung |
|---|---|---|
| draft1 | `8bdb1bf` (01/12) | nháp đầu theo hướng 19–20/11, TC3 27/11, R đóng 28/11 |
| draft2 | `cb42a3f` (01/12) | W12-D5 (§19): K4 phụ, N1 so static-best ở K1, fixed budget chỉ báo, pin mô phỏng, κ = 1,0, W = 50 |
| draft3 | `bb3dada` (03/12) | review SV3 (A1…E) + review bước đầu SV2 (1–4), §20 |
| draft4 | commit tuần 12 cuối (03/12 tối) | §21: R18 p_fail đổi PHY; nguồn số H5 cho E_sw, E_link, E_tx,full; 3 điểm soát SV3 (S0c lệch SHA, Y + trễ hạn từng seed, chu kỳ G(r)) |

Trace EnHANTs tải từ trang Columbia (`D:\HUST\ASI_week12\enhants-20261201\`, SHA256SUMS); CC BY 4.0 chỉ ghi trên bản
IEEE DataPort → [MỞ] Châu tải bản DataPort để so (không chặn). R17: K4 yếu (6–409 µW ≪ ~3,6 mW) → K4 phụ.
Review đầy đủ của SV2 hạn 11/12; khóa bản `v2` 13/12.

## 5. I3 v1 nháp (TC7)

`contracts/i3_lut_v1.md` + `contracts/i3_ref/` (bộ kiểm stdlib, script sinh file ví dụ, file ví dụ tuần 10, test):

| Bản | Commit | Nội dung |
|---|---|---|
| draft1 | `06c1ffd` (01/12) | schema `asi-i3-lut/1`, từ vựng chỉ số có đơn vị, 16 luật, ví dụ 33 dòng |
| draft2 | `9e27d91` (03/12) | review SV3 + SV2: `payload_B`, `INT8_ref`, `codec_ref`, `percentile_draws`, L17, n = đơn vị lấy mẫu lại |
| draft3 | commit tuần 12 cuối (03/12 tối) | câu hỏi SV3 tin 03/12: path dòng Π = tensor kẻ tấn công thấy; `n_draws` (L13); định nghĩa `payload_B`; Π DS1 được thiếu s1, s3, s6, s7 |

File ví dụ draft3: SHA-256 bản chuẩn `10d444e1…`. Dòng DS1 của SV3 (`sv3_ds1_rows.json`, `5406675`) PASS với bộ kiểm
draft2; với draft3 cần sinh lại 8 dòng Π_k10 (n = 22 `block`, `n_draws` = 200). Ba người xác nhận tuần 13 cùng
registry r3.

## 6. ICISN 2027 (TC1, TC2)

W12-D1 (29/11): ICISN 2027 thay EMBC + VTC, nộp CMT trước 25/12/2026 15:00 (giờ Đông Dương), track "Electronics,
Embedded Systems and IoT". Phân công theo `D:\HUST\ICISN\Phan_cong_ICISN2027_ASI_20261129_v3.pdf`. W12-D2: số trên
`main` `de6c382` (tuần 9–11) + macro-F1 DS2 (nếu lượt 10/12 xong) + **một hình P_conn theo k và L ở 2M từ H5** (Hình 4,
Châu quyết 09/12; điều kiện đủ 2 phiên, check, tham số cấp khớp, manifest — đã có, kèm W12-D7/D8) + thời lượng pin minh
họa. W12-D6 (01/12): tên bài "Where Does the Energy Go? Phase-Resolved Measurement of Device–Edge Split Inference for
ECG Classification over Bluetooth Low Energy"; ≤ 8 trang kể cả tham khảo. Thầy (30/11): tác giả Châu, Trung, Kỳ Anh;
tác giả liên hệ là thầy; thầy lo phí. Còn hỏi: thầy có đứng tên không, thứ tự, đơn vị + email (Châu: tính sau).

## 7. Phối hợp

- SV2 (Trung): H4, H5 đúng hẹn; log 5 bộ + `btmgmt phy` + câu trả lời (a) t_rx = lúc reassembler nhận đủ khung,
  (b) btsnoop quanh lỗi PHY, (c) diff service. Báo cáo SV2 tuần 12 trên `dev/edge-sv2` `99f9f05` (H6: S0c giải
  32,75 + tail 49,85 ms; S1F 160,80 + 55,60 ms; nhãn S0c DS1 val khớp FP32 78/80, tensor 80/80; H7 10 xmodel T6/T7 PASS).
  Trả lời: `D:\HUST\Trung\0312\tra_loi_Trung_H5_H6_20261203.txt`.
- SV3 (Kỳ Anh): tin 03/12 (`dev/ml-sv3` `5406675`): script DS2 v2, bảng chi phí v2 r1 (`--check` đạt trên 3.13.12 ở máy
  SV1, thường và -O; 14 test), tiêu chí v3, dòng LUT DS1 (bộ kiểm PASS 32 dòng), threat model v6. Trả lời:
  `D:\HUST\KyAnh\0312\tra_loi_Ky_Anh_tong_hop_va_so_H5_20261203.txt`.

## 8. Việc còn mở (sang tuần 13)

1. Châu gửi: khung ICISN v0 + 2 tin (TC2); tin SV3 kèm số H5 (TC5); tin SV2; PDF Kiranyaz 2016, Acharya 2017,
   Yildirim 2018 cho Kỳ Anh.
2. [XONG 03/12] Châu xác nhận W12-D8 và các lựa chọn trong hai tin trả lời (protocol draft4 §21, I3 draft3).
3. Dry-run `evaluate_ds2_quality_v2.py` (SHA `013b86eb…`) trên CPU + RTX 3050 ≤ 08/12 → tin duyệt lượt DS2 10/12.
4. Cổng K 09/12 (SV3 tính theo ngưỡng; Châu quyết cùng H6). Hình 4 ICISN 09/12.
5. Review protocol draft4 + I3 draft3 của hai bạn ≤ 11/12; khóa protocol `v2` 13/12; I3 + registry r3 xác nhận tuần 13.
6. Nguồn xung 0,29 ms ở +254 s sau plan s1 (không gấp). raw.bin H5 lên GitHub Release nếu Châu muốn (như tuần 10).

## Phụ lục A. Tiêu chí, quyết định, cách nghiệm thu

Kế hoạch lập 29/11 (CLAUDE.local, không file kế hoạch trong repo). Quyết định:
- W12-D1 (29/11): ICISN thay EMBC + VTC; Châu viết chính; Trung T1–T4, Kỳ Anh K0–K5.
- W12-D2 (29/11, sửa): phạm vi số của ICISN như §6; cấm các khối H5 khác (Coded, 1M, len27, tx-8, E_tx theo cỡ,
  RECONNECT), pilot DPP, Π, S0c trong bài ICISN.
- W12-D3: H5 chạy đúng plan W11-D6; khối central từ chối thì loại theo W11-D8, không sửa plan.
- W12-D4: ưu tiên H4/H5 → G5 v2 → khung ICISN → I3 → báo cáo.
- W12-D5 (01/12): protocol §19 (pin mô phỏng, K4 phụ, N1 so static-best ở K1, …).
- W12-D6 (01/12): tên bài ICISN, ≤ 8 trang.
- W12-D7 (03/12): §2. W12-D8 (03/12 tối, Châu xác nhận cùng ngày): §2.

TC1–TC8 như bảng đầu báo cáo. Test host (TC8): `test_week11_host.py` 5/5, `test_week11_analysis_host.py` 13/13,
`test_week12_h5_host.py` 6/6, `contracts/i3_ref/test_i3_lut_v1.py` PASS (31 ca sai bị từ chối).

## Phụ lục B. Cách chạy lại

Python: `device\host\.venv\Scripts\python.exe -B` (3.11), từ gốc repo.

```powershell
# import log KV260 (mỗi lượt PPK2; thư mục edge/ mới)
week11_ppk2.py import --out D:\HUST\ASI_week12\s0-1555 --kv260-log <h5_phien_0_lan_2>\service\kv260_echo.jsonl `
  --link-events <h5_phien_0_lan_2>\service\kv260_link_events.jsonl --btsnoop <h5_phien_0_lan_2>\link.btsnoop
# W12-D7/D8 → check_w12.json + ops_valid_w12.csv
device\scripts\week12_h5.py accept --session D:\HUST\ASI_week12\s0-1555
device\scripts\week12_h5.py accept --session D:\HUST\ASI_week12\s1-1659
# bảng gộp hai phiên (thư mục mới)
device\scripts\week12_h5.py summary --session D:\HUST\ASI_week12\s0-1555 --session D:\HUST\ASI_week12\s1-1659 `
  --out D:\HUST\ASI_week12\summary-h5-<yyyymmdd>
# results
device\scripts\publish_week12_results.py --lab D:/HUST/ASI_week12 --kv260 D:/HUST/Trung/0312/h5 `
  --zip D:/HUST/Trung/0312/H5_KV260_gui_Chau.zip --summary summary-h5-20261203 --out results/week12/device
```

Bộ log KV260: `h5_phien_0_lan_1` ↔ `s0-1503`, `h5_phien_0_lan_2` ↔ `s0-1555`, `h5_phien_1` ↔ `s1-1626`,
`h5_phien_1_lan_2` ↔ `s1-1659`, `h5_thu_phy` ↔ `phytest-1545/1547`.

Runbook H5 (rút gọn từ `D:\HUST\ASI_week12\H5_runbook_20261203.txt`):
1. Trước buổi: laptop cắm sạc + Best performance (`(Get-CimInstance Win32_Battery).BatteryStatus` = 2); đóng nRF
   Connect Power Profiler; `[System.IO.Ports.SerialPort]::GetPortNames()` (bootloader COM6, app COM7, PPK2 COM8; PPK2
   mất cổng khi cáp lỏng → kiểm trước mỗi phiên).
2. SV2: bật `btmgmt phy` 1M + 2M + Coded **trước** khi dongle kết nối; mỗi phiên một bộ log riêng; **dừng quét** trước
   khi nạp image (dongle quảng bá ngay sau DFU).
3. Nạp: RESET (nút cạnh dài, bấm ngang) → `flash_week11.ps1 -Port <COM_BOOT> -ReportDir <build link-sX>
   -ReceiptDir D:\HUST\ASI_week12\dfu`; rút dongle, cắm breakout VBUS.
4. `week11_ppk2.py session --port <COM_PPK2> --out <mới> --temp-c <°C> --image <build> --receipt <json> --plan
   D:\HUST\ASI_week11\plan-20261127 --session <k> --seconds 1400 --note "..."`; không dùng laptop ~25 phút.
5. Giữa hai phiên: rút điện dongle (dừng script không dừng firmware). Thử PHY nhanh ngoài lượt đo:
   `week11_lab.py cmd --wait-link "STATE 0" "RECONNECT" …` với image `link-usb-sX`.
6. Kết nối đầu: KV260 cấp tham số sau 0,4–3,1 s (hạn STATE 8 s).
