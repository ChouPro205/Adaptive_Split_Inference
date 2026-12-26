# LUT thật của G5

Mỗi thư mục là một bản LUT (`lut_id`) theo [contract I3 v1](../../../contracts/i3_lut_v1.md): `lut.json` ở dạng chuẩn (L16) và `gaps.json` ghi chỗ còn thiếu số đo. Không sửa bản đã dùng; có số
đo mới thì ra bản mới.

| `lut_id` | Dùng cho | SHA-256 của `lut.json` | Nguồn |
|---|---|---|---|
| [`g5-early-r0`](g5-early-r0/lut.json) | G5-early | `ee9ad5eec4b41f40ce308dfdbf6d60e21fe558a7a4c4c1c9c2f94bbfd5c98cc0` | số đo dongle tuần 9–13, H6 và tuần 10 phía KV260, dòng DS1 của SV3 |

Bản `g5-early-r0`:

- Năng lượng lấy từ [`cycles/early-r0.json`](../cycles/early-r0.json) theo luật gộp phiên §17.1; thời gian ở `base` gộp từ năm phiên radio bật. Mọi số là gross ở 5 V VBUS.
- Trạng thái khác `base` chưa có chu kỳ suy luận thật: C(a, c) do mô phỏng tính theo cách 2 của §5.2, t_air,rt là cận trên từ ECHO (`stat` = `estimate`).
- `s0-rice` không có trong LUT (chưa đo E_enc trên dongle và thời gian giải trên KV260). `s10-int8` có dòng macro-F1 nhưng chưa có E_dev nên mô phỏng không chọn được.
- Phần của controller trong E_ctrl, t_ctrl tạm bằng 0, ΔP_st và ΔP_sec chưa đo (§5.2).

Dựng lại (trùng từng byte) và kiểm:

```
python -B experiments/g5_sim/make_lut_early.py --out <thư mục>
python -B experiments/g5_sim/replay_s6.py --lut experiments/g5_sim/luts/g5-early-r0/lut.json --out <s6.json>
python -B experiments/g5_sim/check_sanity.py --lut <lut.json> --trace-set experiments/g5_sim/traces/early-r0.json --energy-cycles experiments/g5_sim/cycles/early-r0.json
python -B experiments/g5_sim/check_theory.py --lut <lut.json> --trace-set experiments/g5_sim/traces/early-r0.json --energy-cycles experiments/g5_sim/cycles/early-r0.json
```
