"""Mô phỏng sự kiện của protocol G5 v2 §5–§7 (đồng hồ ms float64).

Hạch toán năng lượng: công suất nền chạy liên tục theo trạng thái nguồn (P_conn + ΔP_st + ΔP_sec khi kết nối, P_off khi
tắt, E_link/t_link lúc kết nối lại, E_sw/t_sw lúc đổi trạng thái); mỗi nhịp cộng phần TRÊN nền:
    cửa sổ thiết bị: E_ctrl + E_dev(s, c) + E_enc(m) − P_nền(c)·(t_ctrl + t_dev + t_enc)
    gửi và chờ:      C(a, c; B/g) + δ_w·(t_q + t_switch)
Khi không có chồng lấn, tổng này đúng bằng công thức §5.2 (E_n + P_conn × thời gian ngoài cửa sổ ctrl, head, enc).

`cycles` (§5.3, v2.4): sổ năng lượng và pin dùng chu kỳ đo lấy mẫu lại theo seed; mọi thứ chính sách thấy vẫn là LUT. Không có `cycles` thì năng
lượng thật bằng LUT.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field
from fractions import Fraction

from .edge import Edge
from .energy import Cycles, SeedEnergy
from .lut import Model
from .predict import EdgeView, Predictor
from .rng import hash_uniform
from .traces import BeatTrace, ChannelTrace, LoadTrace


@dataclass
class Config:
    seed: int = 1
    D: float = 500.0
    p: Fraction = Fraction(1, 4)
    W: int = 50
    K: int | None = 100                 # None = ∞ (fixed budget)
    timeout_ms: float = 5000.0
    status_period_ms: float = 500.0
    ema: float = 0.3
    delta0_ms: float = 800.0            # Δ̄₀: giá trị đầu của Δ̄, không lấy từ trace (§8.4)
    r_floor: float = 0.01               # sàn của r̂ = độ phân giải của g (v2.3)
    p_fail: float = 2 / 11              # đổi PHY 1M → 2M thất bại (§3.2, R18)
    battery_uJ: float = math.inf
    gauge_step: float = 0.01            # fuel gauge lượng tử 1 % của b(0) (§7.1)
    keep_beats: bool = False
    actions: tuple[str, ...] | None = None   # tập hành động của lượt (sau lọc tiện ích, một bản s10); None = mọi hành động


class Ctx:
    """Những gì controller thấy lúc chọn hành động cho một nhịp. q̂ (ev) chỉ tính khi chính sách đọc tới."""
    __slots__ = ("n", "now", "tau", "t_wait_dev", "radio", "allowed", "_ev", "_ev_fn", "delta_bar", "r_hat",
                 "b_hat", "b0", "n_rem", "D")

    def __init__(self, n, now, tau, t_wait_dev, radio, allowed, ev, delta_bar, r_hat, b_hat, b0, n_rem, D):
        self.n, self.now, self.tau, self.t_wait_dev, self.radio, self.allowed = n, now, tau, t_wait_dev, radio, allowed
        self._ev, self._ev_fn = (ev, None) if isinstance(ev, EdgeView) else (None, ev)
        self.delta_bar, self.r_hat, self.b_hat, self.b0, self.n_rem, self.D = delta_bar, r_hat, b_hat, b0, n_rem, D

    @property
    def ev(self) -> EdgeView:
        if self._ev is None:
            self._ev = self._ev_fn()
        return self._ev

    @ev.setter
    def ev(self, value: EdgeView) -> None:
        self._ev = value


@dataclass
class Result:
    policy: str
    seed: int
    n_arr: int
    n_srv: int = 0
    n_ok: int = 0
    n_late: int = 0
    n_timeout: int = 0
    n_local: int = 0
    n_f_empty: int = 0
    n_y_guard: int = 0                  # nhịp mà chốt đếm của Y (v2.1 §8.2) loại các hành động gửi
    died_at_ms: float | None = None
    t_end_ms: float = 0.0
    energy_uJ: float = 0.0
    energy_hat_uJ: float = 0.0
    ledger: dict = field(default_factory=dict)
    time_ledger: dict = field(default_factory=dict)
    action_counts: dict = field(default_factory=dict)
    radio_beats: dict = field(default_factory=dict)
    batch_counts: dict = field(default_factory=dict)      # K5: cỡ lượt gom -> số lượt
    n_radio_changes: int = 0
    n_phy_requests: int = 0
    n_phy_fail: int = 0
    n_frames_extrapolated: int = 0
    n_send_fail: int = 0                # khung không gửi xong trong 5 s (v2.3), đã tính trong n_timeout
    n_link_loss: int = 0                # số lần mất kết nối vì kênh (v2.3)
    q_y_end: float = 0.0
    T_ms: list = field(default_factory=list)
    beats: list = field(default_factory=list)

    @property
    def local_frac(self) -> float:
        return self.n_local / self.n_srv if self.n_srv else 0.0

    @property
    def late_frac(self) -> float:
        return self.n_late / self.n_srv if self.n_srv else 0.0

    @property
    def e_per_beat(self) -> float:
        return self.energy_uJ / self.n_srv if self.n_srv else math.nan


class Sim:
    def __init__(self, model: Model, beats: BeatTrace, load: LoadTrace, channel: ChannelTrace, cfg: Config, policy,
                 cycles: Cycles | None = None):
        self.m, self.beats, self.channel, self.cfg, self.policy = model, beats, channel, cfg, policy
        self.pred = Predictor(model)
        self.true = SeedEnergy(cycles, model, cfg.seed, self.pred.t_ctrl) if cycles is not None else None
        self.src = self.true or model            # nơi lấy E_sw, E_link thật
        self.edge = Edge(load, model.t_svc_nominal())
        self.connected = sorted(r for r, rad in model.radios.items() if rad.connected)
        acts = model.actions if cfg.actions is None else {a: model.actions[a] for a in cfg.actions}
        s10 = [a for a in acts if acts[a].s == 10]
        if len(s10) != 1:
            raise ValueError(f"mỗi lượt đúng một bản s10 (§3.1), có {s10}")
        self.order = sorted(acts, key=lambda a: (acts[a].s, acts[a].frame_B))
        self._terms: dict = {}
        self._air: dict = {}
        self._watt: dict = {}
        self._usable = {r: [a for a in self.order if model.usable(a, r)] for r in list(model.radios) + ["connecting"]
                        if r != "connecting"}
        self._usable["connecting"] = self._usable["off"]

    # ------------------------------------------------------------------ nền
    def _power(self, key: str) -> float:
        kind, _, arg = key.partition(":")
        if kind == "sw":
            return self.src.E_sw(arg) / self.m.t_sw(arg)
        if kind == "link":
            return self.src.E_link() / self.m.t_link()
        return self.P(key)

    def P(self, c: str) -> float:
        """Công suất nền thật của trạng thái c."""
        return self.true.P(c) if self.true else self.m.P_base(c)

    def _accrue(self, t: float) -> None:
        while self.trans and self.trans[0][0] <= t:
            tt, key = self.trans.pop(0)
            self._integrate(tt)
            self.pkey = key
        self._integrate(t)

    def _integrate(self, t: float) -> None:
        dt = t - self.t_acc
        if dt < 0:
            raise ValueError("thời gian lùi trong hạch toán nền")
        if dt > 0:
            p = self._watt.get(self.pkey)
            if p is None:
                p = self._watt[self.pkey] = self._power(self.pkey)
            e = p * dt
            self._spend(f"base:{self.pkey}", e)
            self.res.time_ledger[self.pkey] = self.res.time_ledger.get(self.pkey, 0.0) + dt
            self.t_acc = t

    def _spend(self, cat: str, e: float) -> None:
        self.res.ledger[cat] = self.res.ledger.get(cat, 0.0) + e
        self.b -= e

    def _schedule(self, t: float, key: str) -> None:
        self.trans.append((t, key))
        self.trans.sort(key=lambda x: x[0])

    # ------------------------------------------------------------------ trạng thái radio
    def _set_connected(self, radio: str, t: float) -> None:
        """Mở một đoạn kết nối [bắt đầu, kết thúc, trạng thái]; đổi trạng thái khi còn kết nối thì hai đoạn liền nhau."""
        self.radio = radio
        if self.conn_hist and self.conn_hist[-1][1] is None:
            self.conn_hist[-1][1] = t
        self.conn_hist.append([t, None, radio])

    def _change_radio(self, target: str, now: float) -> float:
        """Đổi trạng thái ở biên epoch; trả thời điểm thiết bị rảnh lại."""
        cur = self.radio
        if target == cur or (cur == "connecting"):
            return now
        self._accrue(now)
        self.res.n_radio_changes += 1
        if target == "off":
            t_sw = self.m.t_sw("off")
            self.pkey = "sw:off"
            self._schedule(now + t_sw, "off")
            if self.conn_hist and self.conn_hist[-1][1] is None:
                self.conn_hist[-1][1] = now
            self.radio = "off"
            return now + t_sw
        if cur == "off":
            # E_link, t_link của H5 đã gồm việc đưa kết nối về `base`; đích khác `base` trả thêm E_sw, t_sw (§5.2).
            # Không áp p_fail cho lần kết nối lại. Trong cả khoảng này thiết bị chỉ chạy được s10.
            self.pkey = "link"
            self._relink(target, self.channel.up(now + self.m.t_link()))
            return now
        t_sw = self.m.t_sw(target)
        old, new = self.m.radios[cur], self.m.radios[target]
        fail = False
        if old.phy != new.phy:
            self.res.n_phy_requests += 1
            if old.phy == "1M" and new.phy == "2M":
                fail = hash_uniform(self.cfg.seed, "phy", self.res.n_phy_requests) < self.cfg.p_fail
        self.pkey = f"sw:{target}"
        if fail:
            # PHY được xin trước tham số kết nối, nên thất bại thì cả trạng thái giữ như cũ tới hết epoch (§3.2).
            # Trả E_sw, t_sw của trạng thái đích như một lần đổi thành công (cận trên).
            self.res.n_phy_fail += 1
            self._schedule(now + t_sw, cur)
            return now + t_sw
        self._schedule(now + t_sw, target)
        self._set_connected(target, now + t_sw)
        return now + t_sw

    def _relink(self, target: str, up: float) -> None:
        """Đang kết nối lại: có kết nối `base` lúc `up`, rồi đổi sang `target` nếu khác `base`."""
        self.link_done, self.link_target, self.radio = up, target, "connecting"
        if target != "base":
            self._schedule(up, f"sw:{target}")
            self.link_done += self.m.t_sw(target)
        self._schedule(self.link_done, target)

    def _expire_r_hat(self) -> None:
        """r̂ cũ hết hạn (v2.3 G4): dùng 1 cho tới lần gửi kế tiếp, và lần gửi đó thay hẳn giá trị cũ."""
        self.r_hat, self.r_expired, self.n_unsent = 1.0, True, 0

    def _link_events(self, t: float) -> None:
        """Áp mọi việc xảy ra với kết nối tới lúc t: kết nối lại xong, và mất kết nối do kênh (v2.3 G2). Gọi trước khi hạch toán tới t."""
        losses = self.channel.losses
        while True:
            lost = losses[self.loss_i][0] if self.loss_i < len(losses) else math.inf
            if self.radio == "connecting" and self.link_done <= min(lost, t):
                self._set_connected(self.link_target, self.link_done)
                self.link_done = math.inf
                self._expire_r_hat()
            if lost > t:
                return
            back = losses[self.loss_i][1]
            self.loss_i += 1
            if self.radio in ("off", "connecting"):
                continue                                      # không có kết nối để mất; lần kết nối đang chờ đã tính `up`
            lost = max([lost, self.conn_hist[-1][0], *(x for x, _ in self.trans)])      # đang đổi trạng thái thì tính từ lúc đổi xong
            if back <= lost:
                continue
            self.res.n_link_loss += 1
            self.conn_hist[-1][1] = lost
            self._schedule(lost, "link")
            self._relink(self.radio, back)

    # ------------------------------------------------------------------ gói trạng thái (§6)
    def _edge_view(self, now: float) -> EdgeView:
        """q̂ = gói thiết bị nhận gần nhất: gói kèm kết quả hoặc gói định kỳ. Tuổi tính từ lúc nhận (§6). Lúc `off` hoặc
        đang kết nối lại không nhận gì nên giữ gói cũ, tuổi vẫn tăng."""
        best = None                                           # (recv, gen, snapshot)
        if self.res_status is not None and self.res_status[0] <= now:
            best = self.res_status
        periodic = self._last_periodic(now)
        if periodic is not None and (best is None or periodic[0] > best[0]):
            best = periodic
        if best is None:
            return EdgeView(0.0, False, self.m.t_svc_nominal(), now)
        recv, gen, snap = best
        if snap is None:
            snap = self.edge.snapshot(gen)
        q, busy, t_svc = snap
        return EdgeView(float(q), busy, t_svc, now - recv)

    def _last_periodic(self, now: float):
        """Gói định kỳ nhận gần nhất: (nhận, tạo, None). Độ trễ ~ U[0; (L+1)·k]; mất kết nối trước khi nhận thì bỏ gói."""
        P = self.cfg.status_period_ms
        cut = now                                             # thời điểm cuối còn kết nối của chuỗi đoạn liền nhau đang xét
        for i in range(len(self.conn_hist) - 1, -1, -1):
            start, end, radio = self.conn_hist[i]
            if start > now:
                continue
            if end is not None and not (i + 1 < len(self.conn_hist) and self.conn_hist[i + 1][0] == end):
                cut = min(end, now)
            last = min(cut, end) if end is not None else cut
            rad = self.m.radios[radio]
            for jj in range(int(last // P), math.ceil(start / P) - 1, -1):
                gen = jj * P
                if end is not None and gen >= end:
                    continue
                k = bisect.bisect_right(self.inf_req, gen) - 1
                if k >= 0 and self.inf_res[k] >= gen:
                    continue                                  # đang có suy luận: edge không gửi gói định kỳ
                recv = gen + hash_uniform(self.cfg.seed, "status", jj) * (rad.latency + 1) * rad.k_ms
                if self.channel.up_ms and (self.channel.at(gen) == 0 or self.channel.at(recv) == 0):
                    continue                                  # kênh mất: gói này bỏ (v2.3 G3)
                if recv <= cut:
                    return recv, gen, None                    # (L+1)·k < 500 ms nên thứ tự nhận trùng thứ tự gửi
        return None

    # ------------------------------------------------------------------ chạy
    def _start(self) -> None:
        cfg, pol = self.cfg, self.policy
        self.res = Result(pol.name, cfg.seed, len(self.beats.t_ms))
        self.b0 = cfg.battery_uJ
        self.b = self.b0
        self.t_acc = 0.0
        self.trans: list[tuple[float, str]] = []
        self.conn_hist: list[list] = []
        self.inf_req: list[float] = []
        self.inf_res: list[float] = []
        self.res_status = None
        self.radio = pol.start_radio
        self.pkey = pol.start_radio
        if self.radio != "off":
            self._set_connected(self.radio, 0.0)
        if any((r.latency + 1) * r.k_ms >= cfg.status_period_ms for r in self.m.radios.values() if r.connected):
            raise ValueError("trễ gói trạng thái có thể vượt chu kỳ gửi: _last_periodic không còn đúng")
        self.link_done, self.loss_i = math.inf, 0
        self.r_hat, self.r_expired, self.n_unsent = 1.0, False, 0
        pol.bind(self)

    def run(self) -> Result:
        cfg, m, pol = self.cfg, self.m, self.policy
        taus = self.beats.t_ms
        N = len(taus)
        self._start()
        dev_free, delta_bar = 0.0, cfg.delta0_ms
        res = self.res
        for n, tau in enumerate(taus):
            now = max(tau, dev_free)
            if n > 0:
                delta_bar = (1 - cfg.ema) * delta_bar + cfg.ema * (tau - taus[n - 1])
            self._link_events(now)
            target = None
            if res.n_srv % cfg.W == 0 and pol.adaptive_radio:
                target = pol.epoch(self._ctx(n, now, tau, delta_bar, self.r_hat, N))
            elif self.radio == "off" and pol.adaptive_radio:
                target = pol.early_exit(self._ctx(n, now, tau, delta_bar, self.r_hat, N))
            if target is not None:
                now = self._change_radio(target, now)
                self._link_events(now)
            self._accrue(now)
            if self.b <= 0:
                res.died_at_ms = now
                break
            ctx = self._ctx(n, now, tau, delta_bar, self.r_hat, N)
            a, e_hat = pol.choose(ctx)
            act, radio = m.actions[a], self.radio
            rad = "off" if radio in ("off", "connecting") else radio
            t_win, e_win, t_dev_a, t_edge_a = self._win_terms(a, rad)
            if self.true:
                e_win += self.true.win(a, rad, n)
            timeout = False
            if not act.sends_data:
                t_done = now + t_win
                self._link_events(t_done)
                self._accrue(t_done)
                self._spend("window", e_win)
                self.n_unsent += 1
                if self.n_unsent >= cfg.W:
                    self._expire_r_hat()
            else:
                t1 = now + t_win
                g = self.channel.at(t1)
                self.r_hat = max(g if self.r_expired else (1 - cfg.ema) * self.r_hat + cfg.ema * g, cfg.r_floor)
                self.r_expired, self.n_unsent = False, 0
                t_req, t_res, t_done, timeout, B, e_comm, waited_extra = self._exchange(a, radio, t1, t_edge_a, self.edge.submit, n)
                if m.frame_out_of_range(B, radio):
                    res.n_frames_extrapolated += 1
                if t_res is None:
                    res.n_send_fail += 1
                else:
                    self.inf_req.append(t_req)
                    self.inf_res.append(t_res)
                    if not timeout:
                        self.res_status = (t_done, t_res, self.edge.snapshot(t_res))
                self._link_events(t_done)
                self._accrue(t_done)
                self._spend("window", e_win)
                self._spend("comm", e_comm)
                self._spend("wait_q", self.pred.delta_w * waited_extra)
            if self.b <= 0:
                res.died_at_ms = t_done
                break
            T = t_done - tau
            res.n_srv += 1
            res.energy_hat_uJ += e_hat
            res.action_counts[a] = res.action_counts.get(a, 0) + 1
            res.radio_beats[radio] = res.radio_beats.get(radio, 0) + 1
            if not act.sends_data:
                res.n_local += 1
            if timeout:
                res.n_timeout += 1
            if timeout or T > cfg.D:
                res.n_late += 1
            else:
                res.n_ok += 1
            res.T_ms.append(T)
            if cfg.keep_beats:
                res.beats.append((n, a, radio, round(T, 6)))
            pol.update(ctx, a, act.sends_data, e_hat)
            dev_free = t_done
        t_end = self.t_acc if res.died_at_ms is not None else max(self.t_acc, taus[-1] if N else 0.0)
        self._accrue(t_end)
        res.t_end_ms = t_end
        res.energy_uJ = sum(res.ledger.values())
        res.q_y_end = getattr(pol, "QY", 0.0)
        return res

    def _exchange(self, a: str, radio: str, t1: float, t_edge: float, ask, n: int):
        """Gửi khung của a (nhịp n) từ lúc t1 rồi chờ kết quả; `ask` là `Edge.submit` (chạy thật) hoặc `Edge.peek` (Oracle hỏi trước).
        Trả (t_req, t_res, t_done, lỗi, B/g, năng lượng khung, thời gian chờ tính δ_w); t_res = None khi khung không tới edge.

        Kênh (§5.2, v2.3 G1): khung bắt đầu lúc kênh có g > 0 và tính như B/g byte với g của ô đó; tính từ t1 quá 5 s chưa gửi xong thì
        lỗi, trả phần khung đã phát. Kết quả xong lúc g = 0 thì thiết bị nhận sau khi kênh trở lại."""
        lim = self.cfg.timeout_ms
        s = self.channel.up(t1)
        if s - t1 >= lim:
            return t1 + lim, None, t1 + lim, True, self.m.actions[a].frame_B, 0.0, lim
        B = self.m.actions[a].frame_B / self.channel.at(s)
        v = self._air.get((a, radio, B))
        if v is None:
            v = self._air[a, radio, B] = (self.m.t_tx(a, radio, B), self.m.t_air(a, radio), self.m.C(a, radio, B))
        t_req, held, e_frame = s + v[0], s - t1, v[2]
        if self.true:
            e_frame += self.true.comm(a, radio, n)
        if t_req - t1 > lim:
            return t1 + lim, None, t1 + lim, True, B, e_frame * (lim - held) / v[0], held
        st, sw, t_res = ask(t_req, str(self.m.actions[a].s), t_edge, self.pred.t_switch)
        t_rx = self.channel.up(t_res)
        t_done, extra = t_rx + v[1], (st - t_req) + sw + (t_rx - t_res)
        late = t_done - t_req > lim
        if late:
            t_done, extra = t_req + lim, min(extra, lim)
        return t_req, t_res, t_done, late, B, e_frame, extra + held

    def peek(self, a: str, now: float, n: int) -> tuple[float, float]:
        """(t_done, năng lượng trên nền) thật nếu chạy hành động a cho nhịp n lúc `now`, không đổi trạng thái. Chỉ Oracle được gọi;
        phải khớp từng số với nhánh thực thi trong `run` (có test)."""
        rad = "off" if self.radio in ("off", "connecting") else self.radio
        t_win, e_win, _, t_edge_a = self._win_terms(a, rad)
        if self.true:
            e_win += self.true.win(a, rad, n)
        if not self.m.actions[a].sends_data:
            return now + t_win, e_win
        _, _, t_done, _, _, e_comm, extra = self._exchange(a, self.radio, now + t_win, t_edge_a, self.edge.peek, n)
        return t_done, e_win + e_comm + self.pred.delta_w * extra

    def _win_terms(self, a: str, rad: str):
        """Theo LUT: chính sách cũng đọc, nên không chứa phần lệch của năng lượng thật."""
        key = (a, rad)
        v = self._terms.get(key)
        if v is None:
            m = self.m
            t_win = self.pred.t_ctrl + m.t_dev(a) + m.t_enc(a)
            e_win = self.pred.E_ctrl + m.E_dev(a, rad) + m.E_enc(a) - m.P_base(rad) * t_win
            t_edge = m.t_edge(a) if m.actions[a].sends_data else 0.0
            v = self._terms[key] = (t_win, e_win, m.t_dev(a), t_edge)
        return v

    def _ctx(self, n, now, tau, delta_bar, r_hat, N) -> Ctx:
        b_hat = self.b if math.isinf(self.b0) else (
            math.floor(max(self.b, 0.0) / (self.cfg.gauge_step * self.b0)) * self.cfg.gauge_step * self.b0)
        return Ctx(self.res.n_srv, now, tau, now - tau, self.radio, self._usable[self.radio],
                   lambda: self._edge_view(now), delta_bar, r_hat, b_hat, self.b0, N - n, self.cfg.D)
