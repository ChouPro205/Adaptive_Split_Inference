# LUT giả để phát triển bộ mô phỏng G5 (KHÔNG PHẢI SỐ ĐO)

`lut_fake_r0.json` do `make_fake_lut.py` sinh từ **công thức tổng hợp**, không đọc file đo nào. Chỉ dùng để viết và
kiểm code mô phỏng (CH6) trước khi protocol G5 v2 khóa. Không dùng số này cho bất kỳ kết luận, hình hay bảng nào.

Giữ đúng dạng I3 v1 (qua bộ kiểm `contracts/i3_ref/i3_lut_v1.py`), đúng cỡ khung I1 v2 của 11 điểm cắt (kiến trúc, không
phải số đo) và thứ bậc độ lớn của các đại lượng, để mô phỏng chạy qua đủ mọi nhánh code.

`cycles_fake_r0.json` do `make_fake_cycles.py` sinh: chu kỳ giả (ba phiên) có trung bình đúng bằng LUT giả, để thử phần lấy mẫu lại năng lượng thật
(protocol v2.4). Bộ chu kỳ đo thật nằm ở [`../cycles/`](../cycles/README.md).
