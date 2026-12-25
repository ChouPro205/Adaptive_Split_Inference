# Bộ chu kỳ đo của G5

Mỗi file JSON (`g5-energy-cycles/1`) chứa các chu kỳ đo theo từng phiên, dùng để lấy mẫu lại **năng lượng thật** trong mô phỏng
([protocol v2.4](../protocol_v2_4.md)). Controller và mọi baseline không đọc file này, chúng chỉ thấy LUT.

| File | Dùng cho | Phiên |
|---|---|---|
| [`early-r0.json`](early-r0.json) | G5-early | `base`: năm phiên (19/11, 22/12, 24/12); `off`: sáu phiên (29/10, 11/12); radio: hai phiên H5 (03/12) |

- Mọi số là gross ở 5 V VBUS. E tính µJ, P tính mW. Mỗi ô `hành động|trạng thái` có 50 chu kỳ mỗi phiên; `E_dev[i]` và `C[i]` của một phiên là cùng một chu kỳ.
- C = E_tx,D2 + E_wait,D3 − P_conn·(t_tx + t_wait), với P_conn của chính phiên đó (§5.2).
- Phiên lấy theo luật gộp phiên §17.1: mọi phiên hợp lệ, không chọn. File nguồn và SHA-256 (bản LF trong Git) ghi ở `sources`.
- LUT của cùng lượt phải lấy giá trị gộp từ chính file này; lệch quá 0,1 % thì mô phỏng từ chối chạy.
- Có số đo mới (lab C) thì ghi file mới, không sửa file cũ.

Dựng lại:

```
python -B experiments/g5_sim/make_energy_cycles.py --out experiments/g5_sim/cycles/<tên mới>.json
```
