# Kết quả Edge tuần 12

Các bảng dẫn xuất từ hồ sơ đã kiểm checksum. Phạm vi và trạng thái ở
[báo cáo tuần 12](../../../docs/sv2_edge_week12_report.md).

| File | Nội dung |
|---|---|
| `h5_summary.json` | Số log KV260 và quyết định SV1 cho năm bộ capture/thử. |
| `h5_echo_by_block.csv`, `h5_reconnect.csv` | ECHO ghép thứ tự plan, thời gian trả echo và thời gian từ mất link đến connected/CCC. |
| `h6_summary.json`, `h6_label_check.csv` | Thống kê q=0 và đối chiếu nhãn FP32/KV260 trên cùng payload. |
| `h7_summary.json`, `h7_t6_comparison.csv` | Hash và audit 10 xmodel, trạng thái T6/T7, profiling trước/sau. |
| `provenance.json`, `sha256sum_export.txt` | Hash inventory của nguồn và checksum của export. |

## SV2 TỰ LÀM — kiểm và xem trên PC

Chạy `(cd results/week12/edge && sha256sum -c sha256sum_export.txt)`.
[Notebook](../../../experiments/notebooks/sv2_edge_week12.ipynb) đọc export.
Các bảng H5 có biên đo phía KV260. Số đo PPK2 và phán quyết W11-D8 thuộc hồ sơ SV1.
Raw log, model và dữ liệu đầu vào nằm ở kho evidence cục bộ.

Tái tạo khi có thư mục nguồn đã niêm, dùng output mới:

```bash
python3 -B edge/export_week12_evidence.py \
  --input /path/to/week12 --output /path/to/new-export
```
