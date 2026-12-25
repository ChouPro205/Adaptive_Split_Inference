"""Controller DPP (protocol v2 §8, sửa ở v2.1 và v2.5) và các baseline của §10.2, ablation của §10.3.

Mỗi chính sách có: `name`, `start_radio`, `adaptive_radio`, `bind(sim)`, `choose(ctx) -> (action, Ê)`,
`update(ctx, action, sent, Ê)`; chính sách đổi radio có thêm `epoch(ctx)` và `early_exit(ctx)`.
Hòa: chọn s nông hơn rồi khung nhỏ hơn (thứ tự `sim.order`), so sánh chặt nên phần tử đầu thắng.
"""
from __future__ import annotations

import math
from dataclasses import replace
from fractions import Fraction

import numpy as np

from .predict import EdgeView
from .sim import Ctx


class LocalGen:
    """Bộ sinh nhịp tại chỗ tất định G(r) của §10.1: nhịp thứ n là tại chỗ khi ⌊(n+1)·r⌋ > ⌊n·r⌋."""

    def __init__(self, r: Fraction):
        self.r = Fraction(r)
        self.num, self.den = self.r.numerator, self.r.denominator

    def is_local(self, n: int) -> bool:
        return (n + 1) * self.num // self.den > n * self.num // self.den


def must_stay_local(p: Fraction, n_srv: int, n_local: int) -> bool:
    """Chốt đếm của Y (v2.1 §8.2): sau n_srv nhịp đã phục vụ, gửi thêm nhịp này thì số nhịp tại chỗ dưới ⌊p·(n_srv + 1)⌋, tức dưới
    mức của bộ sinh G(p). Chỉ dùng số nguyên. Giữ chốt ở mọi nhịp thì n_local(N) ≥ ⌊p·N⌋ với mọi N, kể cả khi hết pin giữa lượt."""
    return n_local < (n_srv + 1) * p.numerator // p.denominator


def r_grid(p: Fraction) -> list[Fraction]:
    """R_p = {p, p + 0,05, …} ∩ [p, 1] ∪ {1}."""
    out, r = [], Fraction(p)
    while r <= 1:
        out.append(r)
        r += Fraction(1, 20)
    if out[-1] != 1:
        out.append(Fraction(1))
    return out


class Policy:
    name = "policy"
    start_radio = "base"
    adaptive_radio = False

    def bind(self, sim) -> None:
        self.sim, self.pred, self.m, self.cfg = sim, sim.pred, sim.m, sim.cfg

    def TE(self, ctx: Ctx, a: str, radio: str | None = None, ev: EdgeView | None = None, t_wait: float | None = None):
        return self.pred.T_E(a, radio or ctx.radio, ctx.t_wait_dev if t_wait is None else t_wait,
                             ctx.ev if ev is None else ev, ctx.delta_bar, ctx.r_hat)

    def local_action(self, ctx: Ctx) -> str:
        return next(a for a in ctx.allowed if not self.m.actions[a].sends_data)

    def update(self, ctx, a, sent, e_hat) -> None:
        pass


class DeviceOnly(Policy):
    """Luôn s10, radio `off` cả lượt (§10.2)."""
    name = "device-only"
    start_radio = "off"

    def choose(self, ctx):
        a = self.local_action(ctx)
        return a, self.TE(ctx, a)[1]


class StaticMix(Policy):
    """Nhịp tại chỗ theo G(r), còn lại một hành động gửi cố định, ở một trạng thái radio cố định. Dùng cho edge-only
    (r = p, s0) và cho từng ứng viên của static-best."""

    def __init__(self, action: str, radio: str, r: Fraction, name: str | None = None):
        self.action, self.start_radio, self.gen = action, radio, LocalGen(r)
        self.name = name or f"static[{action}|{radio}|r={r}]"

    def choose(self, ctx):
        a = self.local_action(ctx) if (self.gen.is_local(ctx.n) or self.action not in ctx.allowed) else self.action
        return a, self.TE(ctx, a)[1]


class Neurosurgeon(Policy):
    """Nhịp tại chỗ theo G(p); còn lại argmin T̂ (mode 'T') hoặc argmin Ê thỏa T̂ ≤ D (mode 'E', Neurosurgeon-E)."""

    def __init__(self, radio: str, p: Fraction, mode: str = "T"):
        self.start_radio, self.gen, self.mode = radio, LocalGen(p), mode
        self.name = "neurosurgeon" if mode == "T" else "neurosurgeon-e"

    def choose(self, ctx):
        if self.gen.is_local(ctx.n):
            a = self.local_action(ctx)
            return a, self.TE(ctx, a)[1]
        te = {a: self.TE(ctx, a) for a in ctx.allowed}
        if self.mode == "T":
            a = min(ctx.allowed, key=lambda x: te[x][0])
        else:
            feas = [x for x in ctx.allowed if te[x][0] <= ctx.D]
            a = min(feas, key=lambda x: te[x][1]) if feas else min(ctx.allowed, key=lambda x: te[x][0])
        return a, te[a][1]


class Heuristic(Policy):
    """Deadline-greedy: s10 khi s0 dự báo trễ hạn; ngoài ra G(r_fill); còn lại s0 với payload của edge-only."""

    def __init__(self, send_action: str, radio: str, r_fill: Fraction):
        self.action, self.start_radio, self.gen = send_action, radio, LocalGen(r_fill)
        self.name = f"heuristic[r_fill={r_fill}]"

    def choose(self, ctx):
        t_send, e_send = self.TE(ctx, self.action) if self.action in ctx.allowed else (math.inf, 0.0)      # mất kết nối: s10
        if t_send > ctx.D or self.gen.is_local(ctx.n):
            a = self.local_action(ctx)
            return a, self.TE(ctx, a)[1]
        return self.action, e_send


class GreedyCount(Policy):
    """Tham lam có bộ đếm (v2.1 §10.2): argmin Ê(a) thỏa T̂(a) ≤ D (không có thì argmin T̂) trên các hành động mà chốt đếm của Y cho phép.
    Như Neurosurgeon-E nhưng nhịp tại chỗ vì trễ hạn được tính vào Y; không có hàng đợi ảo, không có V."""

    def __init__(self, radio: str, p: Fraction):
        self.start_radio, self.p, self.name = radio, Fraction(p), "greedy-count"

    def bind(self, sim):
        super().bind(sim)
        self.n_srv = self.n_local = 0

    def choose(self, ctx):
        allowed = ctx.allowed
        if must_stay_local(self.p, self.n_srv, self.n_local):
            allowed = [a for a in allowed if not self.m.actions[a].sends_data]
            self.sim.res.n_y_guard += len(allowed) < len(ctx.allowed)
        te = {a: self.TE(ctx, a) for a in allowed}
        feas = [x for x in allowed if te[x][0] <= ctx.D]
        a = min(feas, key=lambda x: te[x][1]) if feas else min(allowed, key=lambda x: te[x][0])
        return a, te[a][1]

    def update(self, ctx, a, sent, e_hat):
        self.n_srv += 1
        self.n_local += not sent


class DPP(Policy):
    """Controller DPP (§8). Tùy chọn cho ablation: fixed_radio (không hành động radio), two_cut, z_zero,
    q_zero (q̂ ≡ 0), chan_nominal (r̂ ≡ 1), fixed_budget (K = ∞), float32 (bản cho port C, kiểm S8).

    law = "v2.5" (mặc định): các sửa đổi của protocol v2.1 (chốt đếm của Y ở §8.2, ngưỡng vào `off` tính cả các nhịp bị ép s10 lúc kết nối lại
    ở §8.3, E_b khi fuel gauge đọc 0 ở §8.1) và N_rem suy từ thời gian còn lại (v2.5). law = "v2" là luật cũ, chạy để báo cả hai kết quả (§18);
    law = "v2.1" chỉ để kiểm hồi quy. Hai luật cũ đọc đúng số nhịp còn lại của trace."""
    adaptive_radio = True
    LAWS = ("v2", "v2.1", "v2.5")
    N_PRIOR = 100                      # trọng số (nhịp) của Δ̄₀ trong Δ̄_dài, bằng K (v2.5)

    def __init__(self, V: float, p: Fraction, fixed_radio: str | None = None, two_cut: bool = False,
                 z_zero: bool = False, q_zero: bool = False, chan_nominal: bool = False, fixed_budget: bool = False,
                 float32: bool = False, name: str | None = None, miss_cap: float = 0.05, law: str = "v2.5"):
        if law not in self.LAWS:
            raise ValueError(f"luật {law!r} không có")
        self.V, self.p, self.p_frac = V, float(p), Fraction(p)
        self.v21, self.causal = law != "v2", law == "v2.5"
        self.fixed_radio = fixed_radio
        self.adaptive_radio = fixed_radio is None
        self.start_radio = fixed_radio or "base"
        self.two_cut, self.z_zero, self.q_zero, self.chan_nominal = two_cut, z_zero, q_zero, chan_nominal
        self.fixed_budget, self.miss_cap = fixed_budget, miss_cap
        self.f = np.float32 if float32 else float
        self.name = name or (f"dpp[V={V:g}]" if self.causal else f"dpp-law-{law}[V={V:g}]")

    def bind(self, sim):
        super().bind(sim)
        f = self.f
        self.Z, self.QY = f(0.0), f(0.0)
        self.Eb = math.inf
        self.n_srv = self.n_local = 0                      # hai bộ đếm nguyên của chốt Y
        self.last_conn = self.start_radio if self.start_radio != "off" else "base"
        self.decisions: list[str] = []

    # -------------------------------------------------------------- §8.1
    def _n_rem(self, ctx: Ctx) -> float:
        """N_rem (v2.5): (H − τ_n)/Δ̄_dài. H là thời gian phải chạy, biết trước; Δ̄_dài là khoảng nhịp trung bình từ đầu lượt, có Δ̄₀ nặng 100 nhịp làm
        giá trị đầu. Luật cũ: số nhịp còn lại của trace, tức biết trước số nhịp tương lai."""
        if not self.causal:
            return max(ctx.n_rem, 1)
        t, d0 = self.sim.beats.t_ms, self.cfg.delta0_ms
        H = self.sim.beats.period_ms or (t[-1] + d0 if t else d0)
        return max((H - ctx.tau) * (self.N_PRIOR + ctx.n) / (self.N_PRIOR * d0 + ctx.tau - (t[0] if t else ctx.tau)), 1.0)

    def _refresh_budget(self, ctx: Ctx) -> None:
        K = self.cfg.K
        if self.fixed_budget:
            if ctx.n == 0:
                self.Eb = ctx.b0 / self._n_rem(ctx)
        elif K is not None and ctx.n % K == 0:
            b = ctx.b_hat
            if self.v21 and b <= 0:                        # gauge đọc 0: lấy nửa bước lượng tử, không bỏ hạng năng lượng (v2.1 §8.1)
                b = 0.5 * self.cfg.gauge_step * ctx.b0
            self.Eb = b / self._n_rem(ctx)

    def _view(self, ctx: Ctx) -> Ctx:
        if self.q_zero:
            ctx.ev = EdgeView(0.0, False, ctx.ev.t_svc, ctx.ev.age_ms)
        if self.chan_nominal:
            ctx.r_hat = 1.0
        return ctx

    def _candidates(self, allowed: list[str]) -> list[str]:
        if self.two_cut:
            return [a for a in allowed if self.m.actions[a].s in (0, 10)]
        return allowed

    # -------------------------------------------------------------- §8.2
    def _must_stay_local(self, n_srv: int, n_local: int) -> bool:
        return self.v21 and must_stay_local(self.p_frac, n_srv, n_local)

    def _local_only(self, allowed: list[str]) -> list[str]:
        return [a for a in allowed if not self.m.actions[a].sends_data]

    def _options(self, allowed, radio, ctx, t_wait):
        """Phần của §8.2 không đổi theo Z̃, Q_Y: (F rỗng, các hành động còn xét (a, Ê, T̂ > D, V·T̂/D, Ê theo kiểu số của controller, 1[gửi])).
        F rỗng thì chỉ còn một hành động: argmin T̂, bỏ qua Q_Y."""
        f, actions = self.f, self.m.actions
        D, V = f(ctx.D), f(self.V)
        te = [(a, *self.pred.T_E(a, radio, t_wait, ctx.ev, ctx.delta_bar, ctx.r_hat)) for a in allowed]
        feas = [x for x in te if x[1] <= ctx.D]
        empty = not feas
        if empty:
            feas = [min(te, key=lambda x: x[1])]
        return empty, [(a, E, T > ctx.D, V * f(T) / D, f(E), f(1.0) if actions[a].sends_data else f(0.0)) for a, T, E in feas]

    def _inv_budget(self):
        return self.f(0.0) if (self.z_zero or math.isinf(self.Eb) or self.Eb <= 0) else self.f(1.0 / self.Eb)

    def _argmin(self, opts, Z, QY, inv_eb):
        """argmin V·T̂/D + Z̃·Ê/E_b + Q_Y·1[gửi]; hòa thì phần tử đầu thắng."""
        if len(opts) == 1:
            return opts[0]
        Zt = self.f(0.0) if self.z_zero else Z
        best = best_obj = None
        for x in opts:
            obj = x[3] + Zt * x[4] * inv_eb + QY * x[5]
            if best is None or obj < best_obj:
                best, best_obj = x, obj
        return best

    def choose(self, ctx):
        self._refresh_budget(ctx)
        ctx = self._view(ctx)
        allowed = self._candidates(ctx.allowed)
        if self._must_stay_local(self.n_srv, self.n_local):
            local = self._local_only(allowed)
            self.sim.res.n_y_guard += len(local) < len(allowed)
            allowed = local
        f_empty, opts = self._options(allowed, ctx.radio, ctx, ctx.t_wait_dev)
        if f_empty:
            self.sim.res.n_f_empty += 1
        return self._argmin(opts, self.Z, self.QY, self._inv_budget())[:2]

    def update(self, ctx, a, sent, e_hat):
        f = self.f
        if not (self.z_zero or math.isinf(self.Eb) or self.Eb <= 0):
            self.Z = max(self.Z + f(e_hat) / f(self.Eb) - f(1.0), f(0.0))
        self.QY = max(self.QY + (f(1.0) if sent else f(0.0)) - f(1.0 - self.p), f(0.0))
        self.n_srv += 1
        self.n_local += not sent
        self.decisions.append(a)

    # -------------------------------------------------------------- §8.3
    def _forecast(self, radio: str, ctx: Ctx) -> tuple[float, float, bool]:
        """Chạy thử §8.2 trong W nhịp ở trạng thái radio với q̂, r̂, Δ̄ hiện tại: (Ē, tỉ lệ trễ hạn, toàn s10)."""
        allowed = self._candidates(self.sim._usable[radio])
        if not any(self.m.actions[a].sends_data for a in allowed):
            return math.inf, 1.0, True
        f = self.f
        Z, QY = self.Z, self.QY
        n_srv, n_local = self.n_srv, self.n_local
        free = self._options(allowed, radio, ctx, 0.0)         # q̂, r̂, Δ̄ giữ nguyên nên T̂, Ê không đổi suốt W nhịp
        local = self._options(self._local_only(allowed), radio, ctx, 0.0)
        inv_eb, zero, y_step = self._inv_budget(), f(0.0), f(1.0 - self.p)
        no_z = self.z_zero or math.isinf(self.Eb) or self.Eb <= 0
        Eb = None if no_z else f(self.Eb)
        tot, miss, all_local = 0.0, 0, True
        W = self.cfg.W
        for _ in range(W):
            f_empty, opts = local if self._must_stay_local(n_srv, n_local) else free
            _, e, late, _, fe, sends = self._argmin(opts, Z, QY, inv_eb)
            tot += e
            miss += (f_empty or late)
            sent = bool(sends)
            all_local &= not sent
            n_srv += 1
            n_local += not sent
            if not no_z:
                Z = max(Z + fe / Eb - f(1.0), zero)
            QY = max(QY + sends - y_step, zero)
        return tot / W, miss / W, all_local

    def _switch_cost(self, cur: str, c: str) -> float:
        """Năng lượng đưa radio từ `cur` về trạng thái kết nối c, đúng như `Sim._change_radio` trừ vào pin (§5.2)."""
        if c == cur:
            return 0.0
        if cur == "off":
            return self.m.E_link() + (0.0 if c == "base" else self.m.E_sw(c))
        return self.m.E_sw(c)

    def _off_cost(self, c: str, ctx: Ctx) -> float:
        """Vế phải của ngưỡng vào `off`, với c là trạng thái kết nối tốt nhất c'. v2: chỉ E_link. v2.1: cộng E_sw(off), E_sw(c')
        và phần tốn thêm của các nhịp bị ép s10 trong lúc kết nối lại, tính với hàng đợi trống."""
        m = self.m
        if not self.v21:
            return m.E_link()
        ev = replace(ctx.ev, q=0.0, busy=False)
        te = {a: self.pred.T_E(a, c, 0.0, ev, ctx.delta_bar, ctx.r_hat) for a in self._candidates(self.sim._usable[c])}
        e_local = min(te[a][1] for a in self._local_only(list(te)))
        e_best = min((e for t, e in te.values() if t <= ctx.D), default=e_local)
        n_link = math.ceil((m.t_link() + (0.0 if c == "base" else m.t_sw(c))) / ctx.delta_bar)
        return m.E_sw("off") + self._switch_cost("off", c) + n_link * max(e_local - e_best, 0.0)

    def epoch(self, ctx):
        self._refresh_budget(ctx)
        ctx = self._view(ctx)
        cur = ctx.radio
        if cur == "connecting":
            return None
        W = self.cfg.W
        scored = []
        for c in self.sim.connected:
            e_bar, miss, all_local = self._forecast(c, ctx)
            if math.isinf(e_bar):
                continue
            sw = self._switch_cost(cur, c) / W
            scored.append((miss > self.miss_cap, e_bar + sw if miss <= self.miss_cap else miss, c, all_local))
        if not scored:
            return None
        scored.sort(key=lambda x: (x[0], x[1], self.sim.connected.index(x[2])))
        _, _, best, all_local = scored[0]
        if all_local and cur == "off":
            return "off"                                   # ở lại không tốn gì, không xét lại ngưỡng vào (§8.3)
        p_gap = self.m.P_base(best) - self.m.P_base("off")
        if all_local and W * ctx.delta_bar * p_gap > self._off_cost(best, ctx):
            return "off"
        self.last_conn = best
        return best

    def early_exit(self, ctx):
        if float(self.QY) == 0.0 and ctx.ev.age_ms > self.cfg.W * ctx.delta_bar:
            return self.last_conn
        return None
