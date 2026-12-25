# Báo cáo SV1/Device (Châu)

| Tuần | Báo cáo | Kết quả |
|---:|---|---|
| 1 | [Nền tảng firmware cho nRF52840 Dongle](sv1_device_week1_report.md) | — |
| 2 | [Đo dòng bằng PPK2](sv1_device_week2_report.md) | [`results/week2/device`](../../results/week2/device/README.md) |
| 3 | [Đầu suy luận FP32 trên Dongle](sv1_device_week3_report.md) | [`results/week3/device`](../../results/week3/device/) |
| 4 | [11 điểm cắt FP32](sv1_device_week4_report.md) | [`results/week4/device`](../../results/week4/device/README.md) |
| 5 | [Lượng tử hóa activation](sv1_device_week5_report.md) | [`results/week5/device`](../../results/week5/device/README.md) |
| 6 | [BLE Device–laptop, P1 C và nonce](sv1_device_week6_report.md) | [`results/week6/device`](../../results/week6/device/README.md) |
| 7 | [Marker D0–D4, công cụ PPK2, năng lượng từng pha](sv1_device_week7_report.md) | [`results/week7/device`](../../results/week7/device/README.md) |
| 8 | [G2 Dongle → BLE → KV260 với 100 mẫu](sv1_device_week8_report.md) | [`results/week8/device`](../../results/week8/device/README.md) |
| 9 | [E_dev(s) cho mọi s, khóa bàn đo PPK2](sv1_device_week9_report.md) | [`results/week9/device`](../../results/week9/device/README.md) |
| 10 | [E_prot, E_wait theo hàng đợi, chu kỳ mọi s lúc radio bật](sv1_device_week10_report.md) | [`results/week10/device`](../../results/week10/device/) |
| 11 | [Chuẩn bị lab trạng thái BLE, S0c, mô hình E_tx. §3.3–3.4 có đính chính ở báo cáo tuần 13, §9](sv1_device_week11_report.md) | [`results/week11/device`](../../results/week11/device/) |
| 12 | [Lab trạng thái BLE H4 + H5, nháp protocol G5 v2 và I3 v1](sv1_device_week12_report.md) | [`results/week12/device`](../../results/week12/device/) |
| 13 | [Head gói A, lượt DS2, G2 r3, D0(b), khóa protocol G5 v2](sv1_device_week13_report.md) | [`results/week13/device`](../../results/week13/device/) |
| 14 | [Sửa mô hình năng lượng G5, đặc tả I1 v2 r1, khung mô phỏng và controller](sv1_device_week14_report.md) | không có phiên đo; lab A và ước lượng k100 ở [`results/week13/device`](../../results/week13/device/) |
| 15 | [Hoàn thiện bộ mô phỏng G5, protocol v2.1–v2.5, đặc tả controller kèm định lý](sv1_device_week15_report.md) | [`results/week15/device`](../../results/week15/device/); lab B và D0(b) ở [`results/week13/device`](../../results/week13/device/) |

Tiêu chí, quyết định và runbook của mỗi tuần nằm ở phụ lục báo cáo tuần đó.

## Đường dẫn cũ

Ngày 22/12/2026, các báo cáo chuyển từ `docs/` vào `docs/sv1/`, giữ nguyên tên file. Nội dung chỉ đổi ở link tương đối, thêm một cấp `../`.
Tuần 5, 11 và 12 không có link nên giữ nguyên từng byte. SHA-256 tính trên bản LF, trước khi chuyển là tại commit `88cc863`.

| Tuần | SHA-256 ở `docs/` | SHA-256 ở `docs/sv1/` | Số dòng đổi link |
|---:|---|---|---:|
| 1 | `082eb7723ad87d64d70862d41106d84413db97c7091e54b3b8cd21d46e8148d6` | `c5245110c0f844834877bb737fb3b4f86029ee276b449b37dbbef5c69587166b` | 9 |
| 2 | `884cab75e4f0d510f6a6da7a38c245bf546e1917dd02dc9168f75ea66b0f8a45` | `7a7e4978fa5f110a86311ea38101a8b30f613119c308a50825a43605b50c7c31` | 6 |
| 3 | `bf88fedbadc6a697b1f44a62ad93d0751094230821ebf69562072fe525dd84ea` | `44660e642c6cb97618713502a9646d8dfc9bf22bd7e8c01ed63a932837ca6f54` | 38 |
| 4 | `2088deaa98c6af940510ab3f490573e914fb07ff36d80c9b57e86f857beead98` | `088c99016aba43d115965e0eb715f3aab8049c4954551ea46bb9e056da9fe73f` | 32 |
| 5 | `bf3e0fdb9ba83e4f9aa1a76919c9d10169b085458493f54d6b26c636dfb551d0` | như cũ | 0 |
| 6 | `095a7aaeecaa617b114ada8e6fa8774f5db26c03d33eeda16db27dc838efd6f7` | `eb64c3671899b49301c35739ffde99b4c9e83f3ee649170ec07098f835f88e99` | 17 |
| 7 | `40041de04cc086ad48938c8cae6d61a1d7cf5c04026dcb216332e1fe6b6ebce6` | `e41ef4a388d58d8165ae7839f3ccca37169094b9c3e12c5633498c9919a2389b` | 20 |
| 8 | `27010d50e42cd41f2d060e3488ff11150e8a2e6cd2239871af615c8e9a060f1b` | `4b7c5a20110a196463ec2cca5ae995b57a0549928649e29829214b5b8d0035d8` | 15 |
| 9 | `cbde034d6154fd8ea12a31ce0e84640ec06bc03fdfea1a6332eb542d8cc6d891` | `f4f216a68fb8331dbcf15dbee7ae5ec5404b636ee7b66ad646e7d3b5b630278c` | 16 |
| 10 | `9e225a2c877fdd522853219c25510cec4b5e894380fd815dbeaf38d19bb2d6db` | `238e33b5871c8e50382663c374e6121f7474f26d89f66379f77af25f97297666` | 6 |
| 11 | `19919a5cb70f0ab99e676be06b6b8e25ae705a1c26521fd2adfa97b86e636517` | như cũ | 0 |
| 12 | `594721b4cb196ab89a2d1cefab17d02f935951f440fc8c9696598ad891cbedc4` | như cũ | 0 |

Một số file vẫn ghi đường dẫn cũ `docs/sv1_device_weekN_report.md` và **không sửa**. Khi gặp, thêm `sv1/` sau `docs/`:

- Có SHA trong hồ sơ: `contracts/sv3_sv1_week3_model_handoff.md`, `ml/docs/week3_release.md`, `ml/docs/week3_sv2_split_audit.md`, `results/week5/device/README.md`,
  `device/scripts/publish_week5_acceptance.py`, `edge/export_week8_evidence.py`. Script tuần 5 nếu chạy lại sẽ ghi báo cáo ra đường dẫn cũ.
- Hồ sơ lịch sử: `ml/provenance/`, tin nhắn và tài liệu trong `docs/sv3_archive/`, `results/week8/edge/`, registry r2, `ml/configs/layer_cost_model_criteria_v3_r1.json`.
- Chú thích trong firmware `device/week8/main.c`.
