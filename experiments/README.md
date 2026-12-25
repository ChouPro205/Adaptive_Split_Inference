# Experiments

Nơi lưu cấu hình thí nghiệm, metadata, dữ liệu đo đã xử lý và kết quả có thể tái lập. Không commit dữ liệu thô hoặc dataset lớn.

## Mô phỏng G5 (SV1)

[Protocol v1](g5_sim/protocol_v1.md), khóa ngày 12/11/2026 trước khi có Π thử và số đo tuần 10–11:
mô hình, controller, baseline, ablation, trace, tiêu chí G5, thống kê. Code mô phỏng viết sau, theo đúng file này.

[Protocol v2](g5_sim/protocol_v2.md) (khóa 22/12/2026): thay v1.1 theo hướng xử lý 19–20/11 và
biên bản TC3 (hành động gồm trạng thái radio, ràng buộc tỉ lệ tại chỗ ≥ p, tiêu chí G5 v2). Kiểm công thức năng lượng của
draft5 trên số đã commit: `python -B experiments/g5_sim/draft5_energy_check.py`.

[Protocol v2.1](g5_sim/protocol_v2_1.md) (25/12/2026): bản sửa đổi, đọc kèm v2. Sửa ngưỡng vào `off`, thêm chốt đếm cho ràng buộc riêng tư,
thêm baseline `greedy-count`, báo kết quả của cả luật v2. Không đổi nội dung LUT nên I3 v1 và các file ghi SHA của v2 giữ nguyên.

[Protocol v2.2](g5_sim/protocol_v2_2.md) (25/12/2026): chỉ định nghĩa đủ kịch bản K5 (Holter): hẹn giờ gửi, lượt gom, khối nhịp tại chỗ với radio tắt,
baseline và Oracle ở K5. K1–K3 không đổi. Mã: `g5sim/holter.py`, `g5sim/holter_oracle.py`.
[Protocol v2.3](g5_sim/protocol_v2_3.md) (25/12/2026): kênh mất và mất kết nối ở K2, ô không tắc nghẽn `S9-phi0.00`, kiểm tính chất tải K1. K1, K3, K5 không đổi.
[Protocol v2.4](g5_sim/protocol_v2_4.md) (25/12/2026): năng lượng thật của mô phỏng lấy mẫu lại từ [chu kỳ đo theo phiên](g5_sim/cycles/README.md), controller chỉ thấy LUT gộp.
[Protocol v2.5](g5_sim/protocol_v2_5.md) (25/12/2026): số nhịp còn lại của controller suy từ thời gian còn lại, không đọc từ trace.

[Đặc tả controller](g5_sim/controller_spec.md) (25/12/2026): luật đầy đủ, các mệnh đề và định lý kèm chứng minh, yêu cầu của bản C. Thay bản 05/11.

Trace thật (nhịp MITDB, tải và kênh của SV2) đọc theo [bộ trace đã khóa SHA](g5_sim/traces/README.md); LUT thật không chạy được trên trace tổng hợp.

Kiểm tra trước khi đọc kết quả của một LUT (protocol §16, S1–S11), chỉ dùng seed dev:
`python -B experiments/g5_sim/check_sanity.py --lut <lut.json> --trace-set <set.json> --energy-cycles <cycles.json>`.
Kèm phép kiểm các mệnh đề và định lý của đặc tả (S28), cùng tham số: `python -B experiments/g5_sim/check_theory.py --lut <lut.json> …`.
Riêng S6 (phát lại chu kỳ đo): `python -B experiments/g5_sim/replay_s6.py`; [kết quả 25/12](../results/week15/device/s6-20261225/README.md).

## SV2 tuần 5–6

Cấu hình thực thi: [configs/sv2_edge_week6.json](configs/sv2_edge_week6.json).
Notebook chỉ đọc tóm tắt đã kiểm checksum: [sv2_edge_week5_week6.ipynb](notebooks/sv2_edge_week5_week6.ipynb).
Các số tổng hợp nằm tại `results/week5/edge` và `results/week6/edge`; raw giữ cục bộ, không di chuyển evidence gốc.

## SV2 tuần 7

[Cấu hình file pipeline và socket smoke](configs/sv2_edge_week7.json),
[notebook chỉ đọc](notebooks/sv2_edge_week7.ipynb),
[hồ sơ SV2](../results/week7/edge/README.md) và
[báo cáo](../docs/sv2_edge_week7_report.md). Không dùng notebook để chạy lại model.

## SV2 tuần 8

[Cấu hình đã chạy](configs/sv2_edge_week8.json),
[notebook chỉ đọc](notebooks/sv2_edge_week8.ipynb),
[hồ sơ](../results/week8/edge/README.md), [báo cáo](../docs/sv2_edge_week8_report.md).
Notebook đọc export Git, không cần raw/key/board và không chạy thí nghiệm.

## SV2 tuần 9

[Cấu hình](configs/sv2_edge_week9.json), [CSV λ(t) và backend pins](configs/sv2_edge_week9/),
[notebook chỉ đọc](notebooks/sv2_edge_week9.ipynb),
[hồ sơ](../results/week9/edge/README.md), [báo cáo](../docs/sv2_edge_week9_report.md).
Notebook kiểm checksum rồi đọc bảng Git; không cần board, NPZ hay gói W10.
Midpoint/biên và ngoại lệ đều được giữ; mean đạt không có nghĩa p95/max đạt.

Nếu muốn xem bằng JupyterLab, dùng kernel PC/WSL có NumPy/Matplotlib; không cài
lên KV260. Tại repo root, trong môi trường Jupyter riêng đã chuẩn bị:

```bash
python -m jupyterlab --notebook-dir=. --port=8889
```

Giữ terminal server hoạt động, mở URL `http://localhost:8889/lab?...` được in
trong terminal bằng browser; không chia sẻ token. Trong file browser mở
`experiments/notebooks/sv2_edge_week9.ipynb`, chọn kernel Python của môi trường
đó, chạy từng ô bằng Shift+Enter. Các ô chỉ đọc/hiển thị, không gọi inference
hoặc tạo lượt đo. Template không lưu output; nếu muốn lưu kết quả hiển thị,
dùng Save As sang thư mục làm việc cục bộ bị ignore. Việc xem notebook tùy chọn,
không phải điều kiện của báo cáo hoặc W10.

## SV2 / Edge tuần 10

[Cấu hình](configs/sv2_edge_week10.json), [notebook](notebooks/sv2_edge_week10.ipynb) và [kết quả](../results/week10/edge/README.md).

## SV2 / Edge tuần 11

[Cấu hình](configs/sv2_edge_week11.json), [notebook chỉ đọc](notebooks/sv2_edge_week11.ipynb) và [kết quả đã kiểm SHA](../results/week11/edge/README.md).

## SV2 / Edge tuần 12

[Cấu hình](configs/sv2_edge_week12.json), [notebook chỉ đọc](notebooks/sv2_edge_week12.ipynb) và [kết quả đã kiểm SHA](../results/week12/edge/README.md).

Mở notebook trong JupyterLab trên laptop/WSL, chọn kernel Python có Matplotlib
và chạy từng ô bằng Shift+Enter. Ô đầu kiểm SHA trước khi các ô sau đọc kết quả.
