"""Kịch bản K5 (Holter) của protocol G5: gom nhịp, `off` giữa các lượt gom, hạn D_r, chạy tới khi hết pin (v2 §3.2, §8.3, §12; v2.2).

Khác `Sim` ở ba chỗ, còn lại (hạch toán nền, đổi trạng thái, gói trạng thái, hàng đợi edge) dùng chung:
  - nhịp gửi ở s0 chạy ctrl + head + mã ngay khi tới lượt rồi nằm trong bộ đệm; cả lượt là một khung, một job, một câu trả lời;
  - lượt được gửi khi đủ n nhịp, hoặc khi hẹn giờ: chờ thêm nữa thì nhịp đầu của lượt trễ hạn. Hẹn giờ là cơ chế chung của mọi phương pháp;
  - trace nhịp và trace tải lặp độc lập, mỗi trace theo độ dài của chính nó, tới khi hết pin.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from .edge import Edge
from .policies import LocalGen, Policy, must_stay_local
from .predict import EdgeView
from .sim import Ctx, Result, Sim
from .traces import LoadTrace

N_MAX = 16                                  # trần của I1 v2 r1 (payload 5.760 B)
N_GRID = (1, 2, 4, 8, 12, 16)               # cỡ gom mà static-best vét trên dev ("không hành động radio" vét đủ 1…16)
BLOCKS = (0, 100, 250, 500, 1000)           # độ dài khối tại chỗ (v2.2) chọn trên dev: số nhịp s10 liền nhau với radio tắt; 0 = rải đều


@dataclass(frozen=True)
class Batch:
    """Kế hoạch của một lượt gom: payload, cỡ đích, tắt radio trong lúc đệm hay không."""
    a: str
    n: int
    off: bool = False
    exact: bool = False                     # chỉ Oracle: gửi đúng khi đủ n nhịp, không hẹn giờ
    t_rc: float = math.inf                  # chỉ Oracle, đang `off`: thời điểm bắt đầu kết nối lại


class LoopEdge(Edge):
    """Edge với trace tải lặp theo độ dài của chính nó; job nền được thêm dần khi mô phỏng đi tới."""

    def __init__(self, load: LoadTrace, t_svc_nominal: float):
        if load.period_ms is None or (load.arrival_ms and load.arrival_ms[-1] >= load.period_ms):
            raise ValueError("K5 cần độ dài một vòng của trace tải")
        super().__init__(LoadTrace([], [], load.name), t_svc_nominal)
        self._one, self._pass = load, 0

    def _extend(self, t: float) -> None:
        while self._pass * self._one.period_ms <= t:
            t0 = self._pass * self._one.period_ms
            self.bg_arr.extend(t0 + x for x in self._one.arrival_ms)
            self.bg_svc.extend(self._one.service_ms)
            self._pass += 1

    def advance(self, t: float) -> None:
        self._extend(t)
        super().advance(t)

    def peek(self, t_req, xmodel, t_edge, t_switch):
        self._extend(t_req)
        return super().peek(t_req, xmodel, t_edge, t_switch)


class HolterCtx(Ctx):
    """Thêm: c = trạng thái kết nối sẽ dùng để gửi, buffered = số nhịp đang chờ trong bộ đệm. `n` là số nhịp đã nhận quyết định."""
    __slots__ = ("c", "buffered")


class HolterSim(Sim):
    def __init__(self, model, beats, load, channel, cfg, policy, cycles=None):
        super().__init__(model, beats, load, channel, cfg, policy, cycles)
        if beats.period_ms is None or beats.t_ms[-1] >= beats.period_ms:
            raise ValueError("K5 cần độ dài một vòng của trace nhịp")
        self.edge = LoopEdge(load, model.t_svc_nominal())
        self.loc = next(a for a in self.order if not model.actions[a].sends_data)
        self.t_loc = self.pred.t_ctrl + model.t_dev(self.loc)
        self._sends: dict = {}
        self._cycles: dict = {}

    # ------------------------------------------------------------------ một lượt gom
    def frame(self, a: str, k: int) -> float:
        """Khung gom k nhịp: 68 + 8k + tổng payload (I1 v2 r1); payload mỗi nhịp = khung một nhịp − 76."""
        B = self.m.actions[a].frame_B
        return B if k == 1 else 68.0 + 8.0 * k + k * (B - 76.0)

    def send_terms(self, a: str, c: str, k: int, r_hat: float = 1.0) -> tuple[float, float, float, float]:
        """(t_tx, k·t_edge, t_air, C) của lượt k nhịp ở trạng thái c với khung B/r̂, chưa kể hàng đợi và t_switch."""
        key = (a, c, k, r_hat)
        v = self._sends.get(key)
        if v is None:
            m, B = self.m, self.frame(a, k) / r_hat
            v = self._sends[key] = (m.t_tx(a, c, B), k * m.t_edge(a), m.t_air(a, c), m.C(a, c, B))
        return v

    def t_send_hat(self, a: str, c: str, k: int, ev: EdgeView, r_hat: float) -> float:
        """T̂ từ lúc bắt đầu gửi lượt k nhịp tới lúc có kết quả."""
        tx, edge, air, _ = self.send_terms(a, c, k, round(r_hat, 3))
        return tx + (ev.q + (0.5 if ev.busy else 0.0)) * ev.t_svc + self.pred.t_switch + edge + air

    def link_ms(self, c: str) -> float:
        return self.m.t_link() + (0.0 if c == "base" else self.m.t_sw(c))

    def _send_radio(self) -> str:
        """Trạng thái kết nối mà lượt đang đệm sẽ được gửi ở đó."""
        return self.link_target if self.radio == "connecting" else self.c_plan if self.radio == "off" else self.radio

    def _set_timer(self, ctx) -> None:
        """Hẹn giờ gửi: nhịp đầu của lượt xong đúng hạn cả khi lúc đó thiết bị vừa bắt đầu một nhịp s10."""
        if self.batch.exact:
            self.t_flush, self.t_rc = math.inf, self.batch.t_rc
            return
        k, c, link = len(self.buf), self._send_radio(), 0.0
        if c != self.radio:                                     # trong lúc kết nối lại còn nhịp vào thêm
            link = self.link_ms(c)
            k = min(k + math.ceil(link / ctx.delta_bar), N_MAX)
        self.t_flush = self.buf[0] + self.cfg.D - self.t_send_hat(self.batch.a, c, min(k, N_MAX), ctx.ev, ctx.r_hat) - self.t_loc
        self.t_rc = self.t_flush - link

    def _alive(self, t: float) -> bool:
        if self.b > 0:
            return True
        self.res.died_at_ms = t
        return False

    def _pump(self, tau: float) -> bool:
        """Chạy mọi việc gửi và kết nối lại đến hạn trước khi thiết bị xử lý nhịp đến lúc tau. False nếu hết pin."""
        while self.buf or self.radio == "connecting":
            limit = max(tau, self.dev_free)
            if self.radio == "connecting":
                if self.link_done > limit:
                    return True
                self._set_connected(self.link_target, self.link_done)
                self.link_done, self.drain = math.inf, bool(self.buf) and self.batch.off and not self.batch.exact
                continue
            full = len(self.buf) >= self.batch.n
            if self.radio == "off":
                now = not self.batch.exact and (full or not self.batch.off)
                t = self.dev_free if now else max(self.t_rc, self.dev_free)
            else:
                t = self.dev_free if full or self.drain else max(self.t_flush, self.dev_free)
            if t > limit:
                return True
            if self.radio == "off":
                self.dev_free = self._change_radio(self.c_plan, t)
            else:
                k = min(len(self.buf), N_MAX)
                group, self.buf = self.buf[:k], self.buf[k:]
                first, self.buf_n = self.buf_n[0], self.buf_n[k:]
                self._send(t, self.batch.a, group, first)
                if not self.buf:
                    self.drain = False
                    if self.batch.off:
                        self.dev_free = self._change_radio("off", self.dev_free)
            if not self._alive(max(t, self.t_acc)):
                return False
        return True

    def _send(self, t: float, a: str, taus: list[float], n: int) -> None:
        """Gửi một khung k nhịp (nhịp đầu là nhịp thứ n) từ lúc t và chờ kết quả; k = 1 đúng bằng nhánh gửi của `Sim.run`."""
        m, cfg, res, k = self.m, self.cfg, self.res, len(taus)
        self._accrue(t)
        g = self.channel.at(t)
        self.r_hat = (1 - cfg.ema) * self.r_hat + cfg.ema * g
        B = self.frame(a, k) / g
        res.n_frames_extrapolated += m.frame_out_of_range(B, self.radio)
        tx, edge, air, C = self.send_terms(a, self.radio, k, g)
        if self.true:
            C += self.true.comm(a, self.radio, n)
        t_req = t + tx
        st, sw, t_res = self.edge.submit(t_req, str(m.actions[a].s), edge, self.pred.t_switch)
        t_done = t_res + air
        waited = (st - t_req) + sw + edge * (k - 1) / k          # C đã gồm lúc chờ edge chạy một nhịp
        timeout = t_done - t_req > cfg.timeout_ms
        if timeout:
            t_done, waited = t_req + cfg.timeout_ms, min(waited, cfg.timeout_ms)
        self.inf_req.append(t_req)
        self.inf_res.append(t_res)
        if not timeout:
            self.res_status = (t_done, t_res, self.edge.snapshot(t_res))
        self._accrue(t_done)
        self._spend("comm", C)
        self._spend("wait_q", self.pred.delta_w * waited)
        self.dev_free = t_done
        if self.b > 0:
            self.batches[k] = self.batches.get(k, 0) + 1
            for tau in taus:
                self._served(a, t_done - tau, timeout)

    def _served(self, a: str, T: float, timeout: bool = False) -> None:
        res = self.res
        res.n_srv += 1
        res.action_counts[a] = res.action_counts.get(a, 0) + 1
        res.radio_beats[self.radio] = res.radio_beats.get(self.radio, 0) + 1
        res.n_local += not self.m.actions[a].sends_data
        res.n_timeout += timeout
        if timeout or T > self.cfg.D:
            res.n_late += 1
        else:
            res.n_ok += 1
        res.T_ms.append(T)

    # ------------------------------------------------------------------ chạy
    def _arrivals(self):
        k = 0
        while True:
            t0 = k * self.beats.period_ms
            for x in self.beats.t_ms:
                yield t0 + x
            if math.isinf(self.b0):
                return                                          # pin không giới hạn: đúng một vòng trace
            k += 1

    def run(self) -> Result:
        cfg, m, pol = self.cfg, self.m, self.policy
        self._start()
        res = self.res
        self.buf: list[float] = []
        self.buf_n: list[int] = []                              # số thứ tự của từng nhịp trong bộ đệm
        self.batch: Batch | None = None
        self.batches = res.batch_counts
        self.drain, self.dev_free, self.r_hat = False, 0.0, 1.0
        self.c_plan = pol.radio
        self.t_flush = self.t_rc = math.inf
        delta_bar, prev, n = cfg.delta0_ms, None, 0
        for tau in self._arrivals():
            if prev is not None:
                delta_bar = (1 - cfg.ema) * delta_bar + cfg.ema * (tau - prev)
            prev = tau
            if not self._pump(tau):
                break
            now = max(tau, self.dev_free)
            if pol.adaptive_radio and n % cfg.W == 0:
                self.c_plan = pol.pick_radio(self._hctx(n, now, tau, delta_bar))
                if self.radio in self.connected and self.radio != self.c_plan:
                    now = self._change_radio(self.c_plan, now)
            if not self.buf and self.radio != "connecting" and (self.radio == "off") == pol.radio_on(n):
                now = self._change_radio(self.c_plan if self.radio == "off" else "off", now)
            self._accrue(now)
            if not self._alive(now):
                break
            ctx = self._hctx(n, now, tau, delta_bar)
            a, e_hat = pol.choose(ctx)
            buffer = m.actions[a].s == 0
            rad = "off" if self.radio in ("off", "connecting") else self.radio
            t_win, e_win, _, _ = self._win_terms(a, rad)
            if self.true:
                e_win += self.true.win(a, rad, n)
            self._accrue(now + t_win)
            self._spend("window", e_win)
            if not self._alive(now + t_win):
                break
            self.dev_free = now + t_win
            res.energy_hat_uJ += e_hat
            if buffer:
                if not self.buf:
                    self.batch = pol.batch
                    if self.batch.off and self.radio in self.connected:
                        self.dev_free = self._change_radio("off", self.dev_free)
                self.buf.append(tau)
                self.buf_n.append(n)
                self._set_timer(ctx)
            elif m.actions[a].sends_data:
                self._send(self.dev_free, a, [tau], n)
                if not self._alive(self.dev_free):
                    break
            else:
                self._served(a, self.dev_free - tau)
            pol.update(ctx, a, m.actions[a].sends_data, e_hat)
            n += 1
        else:
            self._pump(math.inf)
        # H = ∞: N_arr là số nhịp đến trước lúc hết pin, gồm cả nhịp còn trong bộ đệm và nhịp đang xử lý dở (v2.2)
        res.n_arr = n if res.died_at_ms is None else max(n + 1, res.n_srv)
        self._accrue(max(self.t_acc, prev if res.died_at_ms is None and prev is not None else self.t_acc))
        res.t_end_ms = self.t_acc
        res.energy_uJ = sum(res.ledger.values())
        res.q_y_end = getattr(pol, "QY", 0.0)
        return res

    def _hctx(self, n, now, tau, delta_bar) -> HolterCtx:
        link, c = self.radio not in self.connected, self._send_radio()
        allowed = [a for a in self._usable[c] if self.m.actions[a].s in (0, 10)] if link else self._usable[c]
        gauge = self.cfg.gauge_step * self.b0
        b_hat = self.b if math.isinf(self.b0) else math.floor(max(self.b, 0.0) / gauge) * gauge
        ctx = HolterCtx(n, now, tau, now - tau, self.radio, allowed, lambda: self._edge_view(now), delta_bar, self.r_hat,
                        b_hat, self.b0, math.inf, self.cfg.D)
        ctx.c, ctx.buffered = c, len(self.buf)
        return ctx


# ---------------------------------------------------------------------- chính sách
class HolterPolicy(Policy):
    """`radio` là trạng thái kết nối dùng để gửi; `batch` là kế hoạch của lượt đang đệm, `choose` đặt khi bộ đệm trống."""

    def __init__(self, radio: str, start_off: bool, name: str):
        self.radio, self.name = radio, name
        self.start_radio = "off" if start_off else radio
        self.batch: Batch | None = None

    def radio_on(self, n: int) -> bool | None:
        """Lúc bộ đệm trống, trước nhịp n: True thì radio phải bật, False thì phải tắt, None thì để kế hoạch gom quyết định."""
        return None

    def local(self, ctx) -> tuple[str, float, float]:
        a = self.sim.loc
        rad = ctx.radio if ctx.radio in self.sim.connected else "off"
        T, E = self.pred.T_E(a, rad, ctx.t_wait_dev, ctx.ev, ctx.delta_bar, 1.0)
        return a, T, E

    def cycle(self, a: str, c: str, n: int, off: bool, share: float, ctx) -> tuple[float, float, float, float]:
        """Dự báo một lượt gom: (T̂ nhịp đầu, T̂ trung bình, Ê mỗi nhịp gửi, Ē mỗi nhịp của cả chu kỳ gồm nhịp tại chỗ).
        Nhịp gửi cách nhau Δ̄/(1 − share); nền tính tới nhịp kế tiếp như §8.2."""
        sim, m = self.sim, self.m
        key = (a, c, off)
        v = sim._cycles.get(key)
        if v is None:
            rad = "off" if off else c
            t_win, e_win, _, t_edge = sim._win_terms(a, rad)
            fixed = (m.E_link() + (0.0 if c == "base" else m.E_sw(c)) + m.E_sw("off")) if off else 0.0
            v = sim._cycles[key] = (t_win, e_win, t_edge, sim._win_terms(sim.loc, rad)[1], m.P_base(rad), sim.link_ms(c) if off else 0.0,
                                    fixed, m.P_base(c), m.P_base("off"), m.t_sw("off"), self.pred.delta_w)
        t_win, e_win, t_edge, e_l, P_rad, link, E_fix, P_c, P_off, t_off, dw = v
        x = ctx.delta_bar / (1.0 - share) if share < 1.0 else math.inf
        k, r = n, round(ctx.r_hat, 3)
        if off:                                                 # nhịp đến trong lúc kết nối lại và gửi đi cùng lượt
            k = min(max(n + int(link / x), math.ceil(link / x)), N_MAX)
        t_send = sim.t_send_hat(a, c, k, ctx.ev, r)
        tx, _, air, C = sim.send_terms(a, c, k, r)
        e = C + dw * (t_send - tx - air - t_edge)
        if off:
            e += E_fix + P_c * t_send - P_off * (link + t_send + t_off)
        wait = ctx.t_wait_dev + t_win + link + t_send
        base = P_rad * ctx.delta_bar
        e_send = e_win + e / k + base
        first = math.inf if t_send - tx > self.cfg.timeout_ms else (n - 1) * x + wait      # quá hạn chờ phản hồi (§6) thì lượt hỏng
        return first, (k - 1) * x / 2 + wait, e_send, (1.0 - share) * e_send + share * (e_l + base)


class HolterStatic(HolterPolicy):
    """Nhịp tại chỗ theo G(r); còn lại một hành động gửi, một trạng thái radio, một cỡ gom, giữ hoặc `off` cố định (static-best, edge-only).
    late_check: heuristic chỉnh, chạy s10 khi gửi được dự báo trễ hạn. block > 0: thay G(r) bằng lịch khối cố định, cứ `block` nhịp tại chỗ
    với radio tắt rồi block·(1 − r)/r nhịp gửi (chỉ static-best, v2.2)."""

    def __init__(self, a: str, radio: str, r: Fraction, n: int = 1, off: bool = False, late_check: bool = False, block: int = 0):
        super().__init__(radio, off or block > 0, f"holter-static[{a}|{radio}|r={r}|n={n}|{f'khối {block}' if block else 'off' if off else 'giữ'}]")
        self.a, self.gen, self.n, self.off, self.late_check, self.block = a, LocalGen(r), n, off, late_check, block

    def is_local(self, n: int) -> bool:
        """Khối thứ j bắt đầu ở nhịp ⌈j·block/r⌉, nên sau N nhịp bất kỳ có ít nhất ⌊r·N⌋ nhịp tại chỗ, như G(r)."""
        if not self.block:
            return self.gen.is_local(n)
        j = n * self.gen.r.numerator // (self.block * self.gen.r.denominator)
        return n < math.ceil(j * self.block / self.gen.r) + self.block

    def radio_on(self, n):
        return False if self.block and self.is_local(n) else None

    def choose(self, ctx):
        if self.is_local(ctx.n) or self.a not in ctx.allowed:
            a, _, E = self.local(ctx)
            return a, E
        if self.m.actions[self.a].s > 0:
            T, E = self.TE(ctx, self.a)
        elif ctx.buffered:
            return self.a, self.e_batch
        else:
            self.batch = Batch(self.a, self.n, self.off)
            self.e_batch = E = self.cycle(self.a, ctx.c, self.n, self.off, float(self.gen.r), ctx)[2]
            T = self.cycle(self.a, ctx.c, 1, self.off, float(self.gen.r), ctx)[0]      # hẹn giờ cắt lượt sớm nhất còn 1 nhịp
        if self.late_check and T > ctx.D:
            a, _, E = self.local(ctx)
            return a, E
        return self.a, E


class HolterAdaptive(HolterPolicy):
    """Mọi phương pháp thích nghi ở K5. Khi bộ đệm trống, chọn (payload, n, giữ hoặc `off`) rồi so với gửi lẻ một nhịp và s10.

    H = ∞ nên N_rem = ∞ và E_b = b̂/N_rem → 0: hàm mục tiêu §8.2 chia cho Z̃/E_b còn lại Ê; V·T̂ chỉ phân hòa, Q_Y không đủ sức nên Y do
    chốt đếm giữ (v2.2). objective "E" là trường hợp đó (DPP, greedy-count, Neurosurgeon-E), "T" là argmin T̂ (Neurosurgeon),
    "VQ" là V·T̂/D_r + Q_Y·1[gửi] (biến thể Z̃ ≡ 0).
    count: Y bằng chốt đếm (v2.1 E2); không thì theo G(p). fixed = (n, off): "không hành động radio".

    block > 0 (v2.2, chỉ khi được đổi radio): ở biên epoch, khi số nhịp tại chỗ làm dư sắp hết, so năng lượng của hai cách giữ Y: rải đều nhịp tại
    chỗ, hoặc làm trước `block` nhịp tại chỗ liền nhau với radio tắt rồi gửi liền cho tới khi hết phần dư."""

    def __init__(self, p: Fraction, radio: str | None = None, objective: str = "E", count: bool = True, fixed: tuple | None = None,
                 V: float = 0.0, two_cut: bool = False, q_zero: bool = False, chan_nominal: bool = False, name: str = "dpp",
                 block: int = 0):
        super().__init__(radio or "base", bool(fixed and fixed[1]), name)
        if objective not in ("E", "T", "VQ"):
            raise ValueError(objective)
        self.adaptive_radio = radio is None
        self.p, self.gen, self.objective, self.count, self.fixed = Fraction(p), LocalGen(p), objective, count, fixed
        self.V, self.two_cut, self.q_zero, self.chan_nominal = V, two_cut, q_zero, chan_nominal
        self.block = block if self.adaptive_radio and 0 < self.p < 1 else 0

    def radio_on(self, n):
        """Hết khối thì nối lại ngay: đang `off` không nhận gói trạng thái, q̂ cũ có thể giữ luật ở s10 mãi."""
        return None if not self.block_end else n >= self.block_end

    def spare(self) -> int:
        """Số nhịp tại chỗ đã làm dư so với mức chốt đếm đòi."""
        return self.n_local - self.n_asg * self.p.numerator // self.p.denominator

    def share(self) -> float:
        """Tỉ lệ nhịp tại chỗ xen giữa các nhịp gửi của lượt sắp gom: 0 khi phần dư đủ cho cả lượt."""
        return 0.0 if self.block and self.spare() > self.p * N_MAX else float(self.p)

    def bind(self, sim):
        super().bind(sim)
        self.block_end = 0
        self.n_asg = self.n_local = 0                           # nhịp trong bộ đệm được tính là nhịp gửi
        self.QY = 0.0
        self.e_batch = 0.0

    def _view(self, ctx):
        if self.q_zero:
            ctx.ev = EdgeView(0.0, False, ctx.ev.t_svc, ctx.ev.age_ms)
        if self.chan_nominal:
            ctx.r_hat = 1.0
        return ctx

    def _key(self, T: float, E: float, sends: bool):
        if self.objective == "E":
            return E, T
        return (T, E) if self.objective == "T" else (self.V * T / self.cfg.D + self.QY * sends, E)

    def best_batch(self, c: str, ctx, share: float) -> tuple[tuple, Batch, float, float, float, float]:
        """Lượt gom tốt nhất ở trạng thái c: (khóa so sánh, kế hoạch, T̂ nhịp đầu, T̂ trung bình, Ê mỗi nhịp gửi, Ē chu kỳ)."""
        # cỡ cố định: hẹn giờ cắt lượt khi sắp hết hạn, nên dự báo theo cỡ lớn nhất còn kịp hạn, cỡ đích giữ nguyên
        top = self.fixed[0] if self.fixed else N_MAX
        plans = [(n, off) for off in ((self.fixed[1],) if self.fixed else (False, True)) for n in range(1, top + 1)]
        best = backup = None
        for a in self.sim._usable[c]:
            if self.m.actions[a].s != 0:
                continue
            for n, off in plans:
                T1, Tm, e, E = self.cycle(a, c, n, off, share, ctx)
                cand = (self._key(Tm, E, True), Batch(a, top if self.fixed else n, off), T1, Tm, e, E)
                if T1 <= ctx.D:
                    if best is None or cand[0] < best[0]:
                        best = cand
                elif backup is None or T1 < backup[2]:
                    backup = cand
        return best or backup

    def pick_radio(self, ctx) -> str:
        """§8.3 ở K5: argmin Ē của chu kỳ gom tốt nhất + E_sw/W."""
        ctx = self._view(ctx)
        conn = [c for c in self.sim.connected if any(self.m.actions[a].s == 0 for a in self.sim._usable[c])]

        def best(share: float) -> tuple[float, str]:
            return min(((self.best_batch(c, ctx, share)[5] + (0.0 if c == ctx.c else self.m.E_sw(c) / self.cfg.W), c) for c in conn),
                       key=lambda x: (x[0], conn.index(x[1])))
        if not self.block or ctx.n < self.block_end or self.spare() >= self.p * self.cfg.W:
            return best(self.share())[1]
        spread, c = best(float(self.p))
        send, c_b = best(0.0)
        m, p, _, e_l, _, _ = self.m, float(self.p), *self.sim._win_terms(self.sim.loc, "off")
        link = m.E_link() + (0.0 if c_b == "base" else m.E_sw(c_b)) + m.E_sw("off")
        mean = (1 - p) * send + p * (m.P_base("off") * ctx.delta_bar + e_l + link / self.block)
        if mean < spread and ctx.b_hat >= 2 * mean * self.block / p:  # pin còn đủ hai chu kỳ, không thì phần làm trước bị phí
            self.block_end = ctx.n + self.block
            return c_b
        return c

    def choose(self, ctx):
        ctx = self._view(ctx)
        loc, T_l, E_l = self.local(ctx)
        if ctx.n < self.block_end:
            return loc, E_l
        forced = must_stay_local(self.p, self.n_asg, self.n_local) if self.count else self.gen.is_local(ctx.n)
        if forced:
            self.sim.res.n_y_guard += self.count
            return loc, E_l
        if ctx.buffered:
            return self.batch.a, self.e_batch                   # vào lượt đang đệm
        _, batch, T1, Tm, e, _ = self.best_batch(ctx.c, ctx, self.share())
        cands = [(batch.a, T1, Tm, e), (loc, T_l, T_l, E_l)]
        if not self.two_cut and not math.isinf(T1):             # gửi lẻ s1…s9; quá hạn chờ phản hồi thì gửi gì cũng hỏng
            cands += [(a, T, T, E) for a in ctx.allowed if 0 < self.m.actions[a].s < 10 for T, E in (self.TE(ctx, a),)]
        feas = [x for x in cands if x[1] <= ctx.D]
        if feas:
            a, _, _, E = min(feas, key=lambda x: self._key(x[2], x[3], x[0] != loc))
        else:
            a, _, _, E = min(cands, key=lambda x: x[1])
        self.batch, self.e_batch = batch, e
        return a, E

    def update(self, ctx, a, sent, e_hat):
        self.n_asg += 1
        self.n_local += not sent
        self.QY = max(self.QY + (1.0 if sent else 0.0) - (1.0 - float(self.p)), 0.0)


class HolterDevice(HolterPolicy):
    """Device-only: luôn s10, radio `off` cả lượt."""

    def __init__(self):
        super().__init__("base", True, "device-only")

    def choose(self, ctx):
        a, _, E = self.local(ctx)
        return a, E
