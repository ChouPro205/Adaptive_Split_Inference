# Báo cáo SV1 tuần 15 — hoàn thiện bộ mô phỏng G5, protocol v2.1–v2.5, đặc tả controller kèm định lý

> Hoàn tất 25/12/2026. Tuần 15 theo lịch là 21–27/12.
> - Lab B (22/12), D0(b) (22 và 24/12), registry r3 và việc khóa protocol v2 cũng nằm trong tuần này nhưng đã báo ở
>   [báo cáo tuần 13](sv1_device_week13_report.md). Ở đây chỉ còn phần mô phỏng, controller và nhận hàng của hai bạn. Không có phiên đo mới nào khác.
> - Controller vẫn mới chạy trên **LUT giả** để thử mã. Báo cáo không nêu số hiệu năng nào của nó; điều quan sát được chỉ ghi bằng lời, như trong protocol.
> - Mọi số ở §3, §5, §6 là số đo tuần 9–13 hoặc tính lại từ số đo đó.

| TC | Nội dung | Kết quả | Mục |
|---|---|---|---|
| TC1 | Khóa protocol v2 và I3 v1, lab B, registry r3, báo cáo tuần 13 và 14 | **ĐẠT** 24/12 (PR #59, #60) | báo cáo tuần 13 |
| TC2 | Lượt eval 30 seed có kế hoạch khóa trước; Oracle (S7) | **ĐẠT** 25/12 (`37e9355`, `346c27b`) | §2 |
| TC3 | Vì sao controller đủ hành động radio lại kém bản khóa cứng radio | **ĐẠT** 25/12: lỗi ở luật, không ở mã; sửa ở v2.1 (`85fe427`) | §1 |
| TC4 | Kịch bản K5 (Holter) cho mọi phương pháp, kể cả Oracle | **ĐẠT** 25/12: v2.2 (`592f33b`); có một ngoại lệ ở D_r = 5 s | §1, §2 |
| TC5 | Kịch bản K2 (mất kênh), ô không tắc nghẽn, kiểm tính chất tải K1 | **ĐẠT** 25/12: v2.3 (`79c08f3`) | §1 |
| TC6 | Đọc trace thật | **ĐẠT phần mã và phần nhịp** 25/12 (`f99e6b2`); trace tải và kênh chờ SV2 | §4 |
| TC7 | Năng lượng thật lấy mẫu lại từ chu kỳ đo | **ĐẠT** 25/12: v2.4 (`9a11197`) | §3 |
| TC8 | S1–S11 đạt hết | **ĐẠT** 25/12 (`c6dc461`); chạy lại khi có LUT thật | §2 |
| TC9 | Đặc tả controller và phần định lý | **ĐẠT** 25/12: v2.5 (`f2c0a5a`) | §5 |
| TC10 | Nhận hàng của SV2, SV3; PR của hai bạn vào `main` | **CHƯA XONG**: phần SV3 đạt, PR #61 đã merge; của SV2 còn TR6 (hạn 27/12) và PR | §6 |
| TC11 | Báo cáo, kiểm lại, PR | **ĐẠT**; PR `dev/device-sv1` → `main` mở kèm báo cáo này | phụ lục C |

## 1. Năm bản sửa đổi của protocol

Protocol v2 khóa ngày 22/12 giữ nguyên. Mọi thay đổi nằm trong năm văn bản đi kèm, đều khóa ngày 25/12, **trước khi có LUT thật**. Không bản nào đổi định dạng
LUT, nên contract I3 v1 và các file đã ghi SHA của v2 vẫn dùng được.

| Bản | Nội dung chính | Hướng đối với controller |
|---|---|---|
| [v2.1](../../experiments/g5_sim/protocol_v2_1.md) | Sửa ngưỡng tắt radio; chốt đếm cho ràng buộc riêng tư; thêm baseline `greedy-count`; báo cả kết quả theo luật v2 | hai điều có lợi, hai điều bất lợi |
| [v2.2](../../experiments/g5_sim/protocol_v2_2.md) | Định nghĩa đủ K5; thêm "khối tại chỗ": dồn nhịp s10 và tắt radio cả khối | khối có lợi cho controller và cho R1; static-best cũng được dùng khối |
| [v2.3](../../experiments/g5_sim/protocol_v2_3.md) | Kênh mất và mất kết nối ở K2; ô φ = 0; kiểm tính chất tải K1 | dùng chung cho mọi phương pháp |
| [v2.4](../../experiments/g5_sim/protocol_v2_4.md) | Năng lượng thật lấy mẫu lại từ chu kỳ đo; controller chỉ thấy LUT gộp | dùng chung |
| [v2.5](../../experiments/g5_sim/protocol_v2_5.md) | Số nhịp còn lại suy từ thời gian còn lại | trung tính hoặc bất lợi |

**Lỗi luật ở v2 (TC3).** Khi tải lệch hoặc pin thiếu, controller được đổi radio lại kém chính nó khi khóa cứng radio.
- Kiểm mã: viết lại luật từ câu chữ của protocol rồi chạy song song, hơn 345.000 lần chọn hành động đều trùng (bản viết lại không
  commit). Vậy lỗi không ở mã.
- Nguyên nhân: ngưỡng tắt radio bỏ qua khoảng 6 s kết nối lại, trong đó mọi nhịp bị ép chạy tại chỗ. Theo số H5 và tuần 10, một epoch tắt radio tiết kiệm khoảng 10 mJ,
  còn kết nối lại cộng các nhịp bị ép tốn khoảng 56 mJ (head FP32).
- Cách sửa: tính đủ chi phí đó vào ngưỡng. Hệ quả là ở K1–K3 controller gần như không bao giờ tắt radio.

**Mô phỏng đọc trước tương lai (v2.5).** Khi viết đặc tả mới thấy mã chia pin còn lại cho **đúng** số nhịp còn lại của trace, thứ mà thiết bị thật không biết. Luật
mới ước lượng số nhịp từ thời gian còn lại. Dự đoán ghi trước: ở K1, N_ok trung bình đổi dưới 0,5 %.

**Tiêu chí không đổi.** N1, R1, κ, φ, p, tập seed và mốc G5 giữ như v2. Ba quan sát dưới đây bất lợi cho bài, và Châu quyết không chỉnh R1, κ hay K1 để tránh chúng:

1. Baseline `greedy-count` (tham lam, có cùng bộ đếm nhịp tại chỗ) gần bằng controller trên LUT giả. Phần hơn heuristic chủ yếu đến từ cách đếm, không từ hàng đợi ảo.
2. R1 khó đạt ở K1: bản khóa radio ở 100 ms đã gần chạm trần số nhịp.
3. R1 ở K5 cũng sát ngưỡng 5 %. Tính tay trên số đo, khối 200 nhịp chỉ hơn bản không đổi radio khoảng 2–5 % (FP32) hoặc 3–7 % (INT8, ước lượng).

Nếu R1 không đạt trên LUT thật thì theo nhánh 2 của protocol §14.3: bỏ luận điểm "hành động radio", giữ số đo radio. Nếu quan sát 1 cũng đúng trên LUT thật thì bài mô tả controller là
luật trực tuyến có bộ đếm, và nói thẳng rằng hàng đợi ảo thêm rất ít.

## 2. Bộ mô phỏng và các phép kiểm (TC2, TC4, TC5, TC8)

Bộ mô phỏng nay có đủ K1, K2, K3, K5, ô không tắc nghẽn, Oracle cho từng kịch bản và lượt eval có kế hoạch khóa SHA. `run_eval.py` tách hai bước: lập kế hoạch,
commit kế hoạch, rồi mới chạy một lần.

[`check_sanity.py`](../../experiments/g5_sim/check_sanity.py) chạy S1–S11 của protocol §16 trên một LUT bất kỳ; [`check_theory.py`](../../experiments/g5_sim/check_theory.py)
kiểm các mệnh đề của đặc tả (S28). Cả hai đạt trên LUT giả. Khi có LUT thật, cả hai phải đạt **trước khi** đọc bất kỳ kết quả nào.

Hai điều cần nói rõ:
- **Oracle không phải tối ưu chứng minh được.** Nó là quy hoạch động biết trước cả lượt. Ở K5 với D_r = 5 s, vài seed có phương pháp vượt Oracle tới 1,1 %, vì Oracle
  bỏ qua lúc thiết bị bận chờ. Ở D_r = 10 s (cấu hình chính) và 30 s thì không có lượt nào vượt.
- **K2 chỉ là phép kiểm độ bền.** Mô hình không có trace kênh riêng cho từng PHY, nên K2 không cho thấy lợi ích của việc đổi radio.

## 3. Năng lượng thật từ chu kỳ đo và phép kiểm S6 (TC7, TC8)

Mỗi seed gán một phiên đo cho mỗi cấu hình, mỗi nhịp rút một chu kỳ đã đo trong phiên đó. Controller chỉ thấy giá trị gộp, nên sai số giữa các ngày đo đi thẳng vào CI95.
Bộ chu kỳ là [`cycles/early-r0.json`](../../experiments/g5_sim/cycles/early-r0.json).

**Giá trị gộp đổi so với tuần 10.** Theo luật gộp phiên của v2, ba phiên D0(b) nay cũng phải tính, nên trạng thái `base` gộp năm phiên thay vì hai:

| Đại lượng (`base`, gross 5 V) | Đổi so với chỉ dùng tuần 10 |
|---|---:|
| E_dev(s10) | −1,8 % |
| E_dev(s2) | −4,6 % |
| C(s0 thô), gửi và chờ | −3,4 % |

**S6 đạt.** Phát lại chu kỳ đo qua đúng mã của controller, ngưỡng 5 % ([kết quả](../../results/week15/device/s6-20261225/README.md)):

| Phần | Lệch lớn nhất |
|---|---:|
| Chu kỳ s0…s10, hai phiên tuần 10 | 3,58 % (s2) |
| Cửa sổ chờ của s2 khi edge có hàng đợi | 1,09 % |
| Chỉ báo: bỏ một phiên rồi dùng bốn phiên kia đoán nó | 6,8 % (s2, phiên 24/12 14:49) |

Hàng cuối không phải tiêu chí. Nó cho thấy độ lệch giữa các ngày đo vẫn lớn hơn sai số của mô hình.

**Số liệu còn mỏng.** Năng lượng đổi vào 100 ms mới có hai lần đo, 0,30 và 1,92 mJ; đổi vào latency 9 là 2,84 và 0,37 mJ. Lab C cần đo mỗi phép đổi ít nhất 10 lần.

## 4. Trace thật (TC6)

Mô phỏng đọc trace theo [bộ trace đã khóa SHA](../../experiments/g5_sim/traces/README.md); file nào khác SHA thì dừng. LUT thật bị từ chối nếu bộ trace thiếu nhịp hoặc tải.

- **Nhịp:** 22 bản ghi DS1 chia 11 dev và 11 eval bằng seed đã ghi ở protocol, 25.522 và 25.473 nhịp, mỗi lượt dài 19.861 s (khoảng 5,5 giờ). Chỉ đọc mã bản ghi và vị trí đỉnh R,
  không đọc nhãn.
- **Tải edge:** bộ sinh của SV2 đã có, nhưng trace 600 s quá ngắn. SV2 sinh lại trace dài hơn cả lượt.
- **Kênh K2:** SV2 đo trên phần cứng, ít nhất hai phiên, hạn 03/01. Nếu không có thì K2 báo bằng kênh tổng hợp và ghi rõ như vậy.

## 5. Đặc tả controller và định lý (TC9)

[`controller_spec.md`](../../experiments/g5_sim/controller_spec.md) thay bản 05/11. Nó gồm luật đầy đủ, sáu tính chất M1–M6, ba định lý D1–D3 kèm chứng minh và yêu cầu nghiệm thu
cho bản C trên dongle. Những điểm bài sẽ dùng:

- **M1.** Tỉ lệ xử lý tại chỗ luôn đạt: sau N nhịp có ít nhất ⌊pN⌋ nhịp tại chỗ, với mọi tải, kênh và pin.
- **M3, M4.** Controller chỉ khác luật tham lam khi thời gian chờ ở edge rơi vào một khoảng hẹp. Với số đo tuần 10, khoảng đó là 301–417 ms, rộng 116 ms (hạn 500 ms trừ 384 ms của
  s10 FP32). Head INT8 nhanh hơn sẽ mở rộng nó; ước lượng khoảng 295 ms, chờ đo ở lab C. Đây là lời giải thích cho quan sát 1 ở §1.
- **D3.** Số nhịp mất vì hết pin sớm có cận trên, và sai số của LUT không cộng dồn qua cả lượt vì ngân sách được tính lại từ pin thật.

Kỹ thuật chứng minh là của Neely, đúng trên từng lượt chạy và không nhận là mới. Đặc tả cũng ghi rõ định lý **không** nói gì: không bảo đảm từng nhịp kịp hạn, không so với cách chọn radio khác,
và không cho thấy hàng đợi ảo hơn luật tham lam. Cận của D1 lỏng, nên bài báo khoảng cách đo được thay vì dẫn cận.

## 6. Hàng của SV2 và SV3 (TC10)

**SV3, PR #61, đã merge ngày 25/12 (`55cf9ba`).** Kiểm trước khi merge:
- 108/108 test của PR đạt trên cây đã gộp. SHA khớp, trừ 11 file nhãn DS2 theo nhịp mà nhóm cố ý không đưa lên GitHub.
- DS2 đường DPU và T4: bảng trong báo cáo trùng file JSON; số của SV2 và SV3 bằng nhau ở 425 mục, 0 mục khác.
- s10 INT8: macro-F1 trên DS1 validation 0,5641, so với 0,5682 của FP32 và ngưỡng 0,5398. Golden trên dongle làm ở tuần 16.
- [Bảng chi phí từng lớp bản 3](../sv3_archive/sv3_layer_cost_table_v3_20261225.md): SV1 tính lại từ số đo gốc bằng script riêng, gồm C5 ở cả 14 trạng thái và điểm gần thắng nhất. Không ô nào lệch
  quá 0,1 %.

Bảng chi phí trả lời thẳng câu hỏi của bài. Với 7 mô hình và 14 trạng thái radio, chia mạng **không thắng lần nào** khi so với cả gửi đầu vào lẫn chạy hết tại chỗ với radio tắt. Phép chiếu gần thắng nhất
vẫn đắt hơn 8 %. Số chu kỳ/MAC mà ở đó chạy tại chỗ (radio tắt) tốn bằng gửi đầu vào thô; thấp hơn thì chạy tại chỗ rẻ hơn:

| Trạng thái | C5 (ECG) | KWS (từ khóa) |
|---|---:|---:|
| 2M, 7,5 ms | 2,29 | 4,59 |
| 2M, 15 ms (`base`) | 1,22 | 2,49 |
| 2M, 100 ms | 0,35 | 0,76 |
| Coded, 30 ms | 3,09 | 7,21 |

INT8 dự kiến ở 2–3 chu kỳ/MAC. Với KWS ở `base`, điểm hòa vốn nằm ngay trong dải này, nên số đo INT8 ở lab C có thể quyết định chiều của kết luận.

**Một quan sát khai sau khi thấy số.** MobileNetV2 không vừa flash của dongle, nên "chạy hết tại chỗ" không làm được. Chỉ so với ảnh JPEG thì ở Coded 30 ms, chia mạng rẻ hơn 14–25 %. Châu quyết
đưa vào phần thảo luận của bài, kèm một bản tiêu chí mới ghi rõ là post hoc (SV3, hạn 10/01). Kết quả chính vẫn theo tiêu chí r3, đã commit trước khi tính.

**SV2.** TR4 đạt: bảng nhãn DPU của 100 nhịp trùng 1000/1000 với bản ghép lại từ 10 file gốc. Còn thiếu trace tải dài và lượt phát trên KV260 (TR6, hạn 27/12), PR `dev/edge-sv2`, log HCI của lượt hỏng
`D0b-1443` và script tạo receipt `s0c`.

## 7. Khai báo về dữ liệu đã thấy

- Seed eval 101–130 đã chạy ở K1 và K3 trên **LUT giả** ngày 24–25/12, để thử mã eval và Oracle. Lỗi luật ở §1 lộ ra lần đầu ở đó. Mọi việc tìm nguyên nhân, sửa luật
  và chọn tham số sau đó chỉ dùng seed dev 1–10.
- Các sửa đổi làm sau khi thấy mô phỏng LUT giả đều mang dấu riêng trong protocol. Mỗi lượt eval vẫn chạy thêm luật v2 nguyên bản và ghi vào `runs_law_v2.csv`.
- DS2: ngoài 100 nhịp của lab B (báo cáo tuần 13, §5), tuần này không có lượt suy luận nào. Việc chấm đường DPU ngày 21/12 và TR4 chỉ đọc lại file dự đoán đã có.

## 8. Việc chuyển sang tuần 16 trở đi

| Việc | Hạn |
|---|---|
| Khóa I1 v2 r1 | 29/12 |
| LUT thật từ số tuần 9–12, lấy giá trị gộp từ bộ chu kỳ; G5-early | 03/01 |
| Commit bảng dự đoán năng lượng và thời gian của lab C (S12) trước khi đo | 03/01 |
| Firmware: đổi trạng thái radio, Rice, gom nhịp, mã hóa BLE, s10 INT8 | 03/01 |
| Bộ trace r1 khi có tải của SV2; trace kênh K2 | 27/12; 03/01 |
| Lab C | 04–09/01 |
| Controller C theo đặc tả §7 | 10/01 |

Hạn cuối cho ghép đôi BLE vẫn là 05/01, quá hạn thì dùng số không mã hóa (protocol §5.2). SV2 chuẩn bị phía KV260 trước 30/12, hai bên thử chung sau khi có firmware ngày 03/01.

## Phụ lục A. Quyết định

| Mã | Ngày | Nội dung |
|---|---|---|
| W15-D1 | 25/12 | v2.1: sửa ngưỡng tắt radio, thêm chốt đếm và baseline `greedy-count`. Không đổi R1, κ hay K1 để R1 đạt |
| W15-D2 | 25/12 | v2.2: cho phép khối tại chỗ ở K5, khai là có lợi cho controller; static-best được dùng cùng cơ chế |
| W15-D3 | 25/12 | v2.3: K2 là kịch bản phụ, chỉ để kiểm độ bền |
| W15-D4 | 25/12 | v2.4: `base` gộp năm phiên; Rice tính theo độ dài khung trung bình |
| W15-D5 | 25/12 | v2.5: ước lượng số nhịp còn lại. Giữ hàng đợi Q_Y trong luật dù đã có chốt đếm |
| W15-D6 | 25/12 | Quan sát "mạng không vừa dongle" vào phần thảo luận của bài, ghi là post hoc |
| W15-D7 | 25/12 | Ghép đôi BLE: KV260 chuẩn bị trước 30/12, thử chung sau 03/01 |

## Phụ lục B. Cách chạy lại

Từ gốc repo, `$py = device\host\.venv\Scripts\python.exe`:

```powershell
& $py -B -m unittest discover -s experiments\g5_sim\tests                     # 160 test, khoảng 3 phút
& $py -B experiments\g5_sim\replay_s6.py --out s6.json                        # bảng S6 ở §3
& $py -B experiments\g5_sim\check_sanity.py --lut <lut.json> --trace-set experiments\g5_sim\traces\early-r0.json --energy-cycles <cycles.json>
& $py -B experiments\g5_sim\check_theory.py --lut <lut.json> --trace-set experiments\g5_sim\traces\early-r0.json --energy-cycles <cycles.json>
ml\.venv\Scripts\python.exe -I -B ml\scripts\layer_cost_table_v3.py --output ml\results\layer-cost-v3 --check   # bảng ở §6
```

Trace nhịp cần `ml/data/processed/mitdb-ds1ds2-m1-v3-r2`, dựng lại bằng `ml/scripts/mitdb_ds1ds2_m1_v3.py`.

## Phụ lục C. Kiểm lại

Chạy ngày 25/12/2026 trên bản checkout sạch của `f2c0a5a` gộp `main` mới (`55cf9ba`):

| Kiểm | Kết quả |
|---|---|
| `experiments/g5_sim/tests` | 160 test, bỏ qua 1 vì cần `ml/data` |
| `experiments/g5_sim/replay_s6.py` | đạt, `s6.json` trùng từng byte với file đã commit |
| `contracts/i3_ref/test_i3_lut_v1.py` | file ví dụ hợp lệ; 47 trường hợp sai bị từ chối |
| `contracts/i1v2_ref/test_i1v2.py`, `contracts/i1v2_r1_ref/test_i1v2_r1.py` | 23, 14 test |
| `device/scripts/test_week13_host.py` | 8 test, bỏ qua 2 |
| `device/scripts/test_generate_week13_samples_host.py` | 7 test, bỏ qua 1 |
| `device/scripts/test_week13_g2_host.py` | 12 test, chạy ở cây làm việc vì cần gói A trong `ml/data` |
| `device/scripts/test_week13_d0b_compare_host.py` | 6 test |
| `device/scripts/test_week13_icisn_{energy,whatif,keepalive}_host.py` | 8, 17, 17 test |
| `device/scripts/test_week14_cmsis_nn_host.py` | 44/44 trường hợp trùng từng byte |
| Bảy bộ test của PR #61, `ml/scripts` | 108 test, chạy với bản chép của `ml/data` |
| `ml/scripts/layer_cost_table_v3.py --check` | đạt |

Khi gọi `unittest discover` trên cả thư mục `device/scripts` hoặc `edge/tests` ở bản checkout sạch, nhiều test báo lỗi vì thiếu file sinh lúc build, gói `onnx` hoặc `gcc`. Danh sách
lỗi trước và sau khi gộp PR #61 trùng nhau.
