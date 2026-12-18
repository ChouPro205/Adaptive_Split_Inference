"""Dự báo T̂(a) và Ê(a) từ LUT cho controller và baseline (protocol §8.2).

Protocol nháp 5 chưa ghi công thức T̂; ở đây dùng (đề xuất đưa vào §8.2 khi khóa):
    T̂(a) = t_wait,dev + t_ctrl + t_dev(s) + t_enc(m) + t_tx(B/r̂, c) + t̂_q + t_switch + t_edge(s, m) + t_air,rt(c)
    t̂_q  = (q̂ + ½·1[edge bận]) · t̂_svc,    t_switch luôn cộng (job nền xen giữa hai request là trường hợp thường gặp)
    T̂(s10) = t_wait,dev + t_ctrl + t_dev(10)
    Ê(a) = E_ctrl + E_dev(s, c) + E_enc(m) + C(a, c; B/r̂) + δ_w·(t̂_q + t_switch) + P_nền(c)·max(Δ̄ − t_ctrl − t_dev − t_enc, 0)
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .lut import Model


@dataclass(frozen=True)
class EdgeView:
    q: float = 0.0          # q̂: số job đang chờ
    busy: bool = False
    t_svc: float = 0.0      # t̂_svc
    age_ms: float = 0.0


class Predictor:
    def __init__(self, model: Model):
        self.m = model
        self.t_ctrl, self.E_ctrl = model.t_ctrl(), model.E_ctrl()
        self.t_switch, self.delta_w = model.t_switch(), model.delta_w()
        self._static = lru_cache(maxsize=None)(self._static_terms)

    def _static_terms(self, a: str, radio: str, r_hat: float) -> tuple[float, float, float, float]:
        """(t cố định của a ngoài hàng đợi, E cố định ngoài hàng đợi và nền, t các cửa sổ thiết bị, P nền)."""
        m, act = self.m, self.m.actions[a]
        rad = "off" if radio in ("off", "connecting") else radio
        t_win = self.t_ctrl + m.t_dev(a) + m.t_enc(a)
        e = self.E_ctrl + m.E_dev(a, rad) + m.E_enc(a)
        t = t_win
        if act.sends_data:
            B = act.frame_B / r_hat
            t += m.t_tx(a, radio, B) + self.t_switch + m.t_edge(a) + m.t_air(a, radio)
            e += m.C(a, radio, B) + self.delta_w * self.t_switch
        return t, e, t_win, m.P_base(rad)

    def T_E(self, a: str, radio: str, t_wait_dev: float, ev: EdgeView, delta_bar: float,
            r_hat: float = 1.0) -> tuple[float, float]:
        t, e, t_win, p = self._static(a, radio, round(r_hat, 3))
        if self.m.actions[a].sends_data:
            tq = (ev.q + (0.5 if ev.busy else 0.0)) * ev.t_svc
            t += tq
            e += self.delta_w * tq
        return t_wait_dev + t, e + p * max(delta_bar - t_win, 0.0)
