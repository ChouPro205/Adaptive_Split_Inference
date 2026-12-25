"""Hàng đợi edge: FIFO một server, không giới hạn (protocol §6, R14), job nền theo trace tải và request của thiết bị.

Job được xử lý theo thứ tự đến nên thời điểm bắt đầu và kết thúc không giảm; q(t), cờ bận và t_svc ước lượng tại một
thời điểm bất kỳ đã qua tra bằng tìm nhị phân. q là số job ĐANG CHỜ, không gồm job đang chạy (§2).
"""
from __future__ import annotations

import bisect

from .traces import LoadTrace

T_SVC_WINDOW = 32          # t_svc gửi kèm = trung bình 32 job nền xong gần nhất (§6)


class Edge:
    def __init__(self, load: LoadTrace, t_svc_nominal: float):
        self.bg_arr, self.bg_svc = load.arrival_ms, load.service_ms
        self.t_svc_nominal = t_svc_nominal
        self.next_bg = 0
        self.free_at = 0.0
        self.last_xmodel = "bg"
        self.arr: list[float] = []
        self.start: list[float] = []
        self.end: list[float] = []
        self.bg_end: list[float] = []
        self.bg_svc_cum: list[float] = [0.0]
        self.horizon = 0.0          # mọi job nền đến ≤ horizon đã được xếp lịch

    def advance(self, t: float) -> None:
        i, bg_arr = self.next_bg, self.bg_arr
        if i < len(bg_arr) and bg_arr[i] <= t:
            bg_svc, n, free, cum = self.bg_svc, len(bg_arr), self.free_at, self.bg_svc_cum[-1]
            while i < n and bg_arr[i] <= t:
                a, svc = bg_arr[i], bg_svc[i]
                st = free if free >= a else a
                free = st + svc
                cum += svc
                self.arr.append(a); self.start.append(st); self.end.append(free)
                self.bg_end.append(free)
                self.bg_svc_cum.append(cum)
                i += 1
            self.next_bg, self.free_at, self.last_xmodel = i, free, "bg"
        if t > self.horizon:
            self.horizon = t

    def _append(self, a: float, st: float, en: float) -> None:
        self.arr.append(a); self.start.append(st); self.end.append(en)
        self.free_at = en

    def submit(self, t_req: float, xmodel: str, t_edge: float, t_switch: float) -> tuple[float, float, float]:
        """Request của thiết bị nhận đủ lúc t_req. Trả (bắt đầu phục vụ, t_switch thực, t_result)."""
        if t_req < self.horizon:
            raise ValueError("request đến trước thời điểm edge đã xếp lịch: vi phạm thứ tự thời gian")
        self.advance(t_req)
        st = max(self.free_at, t_req)
        sw = t_switch if self.last_xmodel != xmodel else 0.0
        en = st + sw + t_edge
        self._append(t_req, st, en)
        self.last_xmodel = xmodel
        return st, sw, en

    def peek(self, t_req: float, xmodel: str, t_edge: float, t_switch: float) -> tuple[float, float, float]:
        """Như `submit` nhưng không đổi trạng thái: Oracle biết trước tải nên hỏi được nhiều hành động cho một nhịp."""
        i, free, last = self.next_bg, self.free_at, self.last_xmodel
        while i < len(self.bg_arr) and self.bg_arr[i] <= t_req:
            free = max(free, self.bg_arr[i]) + self.bg_svc[i]
            last = "bg"
            i += 1
        st = max(free, t_req)
        sw = t_switch if last != xmodel else 0.0
        return st, sw, st + sw + t_edge

    def snapshot(self, g: float) -> tuple[int, bool, float]:
        """(q, có job đang chạy, t_svc) tại thời điểm g ≤ thời điểm hiện tại của mô phỏng."""
        self.advance(g)
        n_arr = bisect.bisect_right(self.arr, g)
        n_start = bisect.bisect_right(self.start, g)
        n_end = bisect.bisect_right(self.end, g)
        c = bisect.bisect_right(self.bg_end, g)
        if c == 0:
            t_svc = self.t_svc_nominal
        else:
            lo = max(0, c - T_SVC_WINDOW)
            t_svc = (self.bg_svc_cum[c] - self.bg_svc_cum[lo]) / (c - lo)
        return n_arr - n_start, n_start > n_end, t_svc
