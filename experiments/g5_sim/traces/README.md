# Bộ trace thật của G5

Mỗi file JSON ở đây là một **bộ trace** (`g5-trace-set/1`): SHA-256 của mọi file nguồn, bản ghi nào là dev, bản ghi nào là eval. Dữ liệu không nằm trong Git:
nhịp ở `ml/data/` (dựng lại bằng `ml/scripts/mitdb_ds1ds2_m1_v3.py`), tải và kênh ở `experiments/g5_sim/data/`. Lúc chạy, file nào khác SHA thì dừng.

| File | Nhịp | Tải | Kênh K2 |
|---|---|---|---|
| [`early-r0.json`](early-r0.json) | DS1, 11 bản ghi dev / 11 bản ghi eval | chưa có, dùng bộ sinh của §9 | chưa có, dùng kênh tổng hợp |

LUT thật chỉ chạy được trên bộ trace có cả nhịp và tải. Có thêm trace thì ghi file mới (`early-r1.json`…), không sửa file cũ:

```
python -B experiments/g5_sim/make_trace_set.py --load-root experiments/g5_sim/data/load-40000s --out experiments/g5_sim/traces/early-r1.json
python -B experiments/g5_sim/select_dev.py --trace-set experiments/g5_sim/traces/early-r1.json --lut <lut.json> --scenario K1 --out <select_K1.json>
python -B experiments/g5_sim/run_eval.py plan --trace-set experiments/g5_sim/traces/early-r1.json ...
```

## Nhịp

- Nguồn: `train_metadata.csv` và `val_metadata.csv` của `mitdb-ds1ds2-m1-v3-r2`, tức danh sách nhịp sau bộ lọc M1 v4. Chỉ đọc `record_id` và `r_peak_sample`, không đọc nhãn.
- Chia 11/11 (§9, seed 20261113). Protocol không ghi thứ tự đầu vào nên cách làm được chốt ở đây, trước khi có LUT thật: sắp 22 bản ghi DS1 tăng dần, trộn Fisher–Yates bằng luồng `ds1-split` của seed đó,
  11 bản đầu là dev.
  - dev: 106, 109, 114, 115, 124, 205, 208, 209, 220, 223, 230 (25.522 nhịp)
  - eval: 101, 108, 112, 116, 118, 119, 122, 201, 203, 207, 215 (25.473 nhịp)
- Mỗi seed nối 11 bản ghi theo một hoán vị (luồng `records`); bản ghi thứ j dời đi đúng j × 650.000 mẫu. H = 19.861,1 s.
- Seed dev (1–10) chỉ đọc được phần dev, seed eval (101–130) chỉ đọc được phần eval.

## Tải edge

Thư mục `<kịch bản>/<seed>/` gồm `trace.csv` (`t_arrival_ms,job_id,service_ms_nominal`) và `manifest.json`, do `edge/server/week15/generate.py` ghi. K1, K2, K5 dùng trace `K1`; ô không tắc nghẽn dùng `light`;
dòng độ nhạy φ = 0,5 (§11) dùng `S11-phi0.50`, thiếu thì vẫn lập được bộ trace nhưng ô đó không chạy được.
Lúc lập bộ trace, thời điểm đến được đối chiếu với bộ sinh đã khóa, và trace phải dài ít nhất H + 60 s.

## Kênh K2

- CSV `t_ms,goodput_B,rssi_dbm`, mỗi dòng một ô 100 ms, `t_ms` = 0, 100, 200… `goodput_B` là số byte nhận được trong ô. Không bỏ ô nào, ô không nhận được gì ghi 0. `rssi_dbm` để trống khi mất kết nối.
- Mỗi phiên một cặp: đứng yên 1 m (`still`, để chia tỉ lệ) và xa dần tới mất kết nối (`away`). Một phiên cho dev, một phiên cho eval. Chỉ có một phiên thì dùng chung, và bộ trace ghi `"shared": true`.
- Mỗi seed bắt đầu ở một ô ngẫu nhiên của trace `away` rồi lặp cho đủ H + 60 s.
