"""Trace nhịp, tải edge và kênh (protocol §9).

Chỉ có bộ sinh TỔNG HỢP: nhịp giả (chưa đọc MITDB), tải on-off L-burst của v1.1, kênh C-static và Gilbert–Elliott.
Trace thật (danh sách nhịp sau lọc M1 v4, trace tải và kênh của SV2) sẽ đọc qua manifest khi có.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass

from .rng import Stream


@dataclass
class BeatTrace:
    t_ms: list[float]                 # thời điểm đến τ_n
    label: list[str] | None = None    # lớp thật N/S/V/F/Q (chỉ trace thật có)
    name: str = "synthetic"
    period_ms: float | None = None    # độ dài một vòng khi lặp trace (K5, H = ∞)


def synthetic_beats(seed: int, n: int, rr_ms: float = 800.0, p_premature: float = 0.05) -> BeatTrace:
    """Nhịp GIẢ: RR quanh rr_ms (dao động chậm ±10 %, nhiễu ±4 %), thỉnh thoảng nhịp sớm 55 % RR rồi nghỉ bù."""
    st = Stream(seed, "beats")
    t, out, drift, k = 0.0, [], 0.0, 0
    while k < n:
        drift = 0.98 * drift + 0.02 * (st.uniform() - 0.5) * 2.0        # AR(1), |drift| < 1 → ±10 %
        rr = rr_ms * (1.0 + 0.1 * drift) * (0.96 + 0.08 * st.uniform())
        if st.uniform() < p_premature and k + 2 <= n:
            t += 0.55 * rr; out.append(t)
            t += 1.45 * rr; out.append(t)
            k += 2
            continue
        t += rr; out.append(t); k += 1
    return BeatTrace(out[:n], None, f"synthetic-seed{seed}", out[n - 1] + rr_ms if n else None)


@dataclass
class LoadTrace:
    arrival_ms: list[float]
    service_ms: list[float]
    name: str = "lburst"
    period_ms: float | None = None    # độ dài một vòng khi lặp trace (K5)


def lburst_load(seed: int, horizon_ms: float, svc_mean_ms: float, phi: float = 0.2, lam_off: float = 5.0,
                lam_on: float = 30.0, on_mean_s: float = 20.0) -> LoadTrace:
    """Tải on-off của v1.1 (§9): OFF λ = 5 job/s, ON λ = 30 job/s, ON trung bình 20 s, tỉ lệ thời gian ON = φ.
    Thời gian phục vụ GIẢ: đều trong [0,5; 1,5] × svc_mean (thay bằng lấy mẫu lại log t_svc của SV2)."""
    st = Stream(seed, "load")
    arr, svc = [], []
    if phi <= 0.0:
        periods = [(False, horizon_ms)]
    else:
        off_mean_s = on_mean_s * (1.0 - phi) / phi
        on = st.uniform() < phi
        periods, t = [], 0.0
        while t < horizon_ms:
            d = st.exponential((on_mean_s if on else off_mean_s) * 1000.0)
            periods.append((on, d)); t += d; on = not on
    t0 = 0.0
    for on, d in periods:
        lam = (lam_on if on else lam_off) / 1000.0
        t = t0
        while True:
            t += st.exponential(1.0 / lam)
            if t >= t0 + d or t >= horizon_ms:
                break
            arr.append(t); svc.append(svc_mean_ms * (0.5 + st.uniform()))
        t0 += d
        if t0 >= horizon_ms:
            break
    return LoadTrace(arr, svc, f"lburst-phi{phi}", horizon_ms)


@dataclass
class ChannelTrace:
    """Goodput tương đối g ∈ (0, 1] theo ô 100 ms (§5.2, kênh xấu). g = 1 là danh định."""
    slot_ms: float
    g: list[float]
    name: str = "static"

    def at(self, t_ms: float) -> float:
        if not self.g:
            return 1.0
        i = min(int(t_ms // self.slot_ms), len(self.g) - 1)
        return self.g[max(i, 0)]


def static_channel() -> ChannelTrace:
    return ChannelTrace(100.0, [], "C-static")


def gilbert_elliott(seed: int, horizon_ms: float, gamma: float = 0.3, bad_mean_ms: float = 2000.0,
                    g_bad: float = 0.3, slot_ms: float = 100.0) -> ChannelTrace:
    """Gilbert–Elliott tổng hợp của v1.1: tỉ lệ thời gian xấu γ, độ dài xấu trung bình bad_mean_ms."""
    st = Stream(seed, "channel")
    p_exit = slot_ms / bad_mean_ms
    p_enter = p_exit * gamma / (1.0 - gamma)
    bad = st.uniform() < gamma
    g = []
    for _ in range(int(horizon_ms // slot_ms) + 1):
        bad = (st.uniform() >= p_exit) if bad else (st.uniform() < p_enter)
        g.append(g_bad if bad else 1.0)
    return ChannelTrace(slot_ms, g, f"GE-gamma{gamma}")


def count_le(xs: list[float], t: float) -> int:
    return bisect.bisect_right(xs, t)
