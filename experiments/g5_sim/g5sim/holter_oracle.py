"""Oracle của K5: biết trước nhịp, tải và năng lượng thật; cùng không gian hành động với DPP (trạng thái radio, `off`, gom nhịp).

H = ∞ và pin cố định nên N_ok lớn nhất là N_ok/năng lượng lớn nhất, với tỉ lệ tại chỗ ≥ p. Viết lại thành cực tiểu E + θ·(số nhịp trễ), θ = b(0)/N_ok là
năng lượng của một nhịp đúng hạn (Dinkelbach): khi edge nghẽn, một nhịp trễ có thể rẻ hơn một nhịp s10. Thêm nhân tử ν cho mỗi nhịp gửi (Y), rồi quy hoạch
động ngược theo nhịp:
    trạng thái   radio đang ở trạng thái kết nối c, hoặc `off`
    bước         một nhịp s10; hoặc một lượt n ≤ 16 nhịp liền nhau gửi ngay sau nhịp cuối. Đang `off` thì nối lại vừa kịp nhịp cuối, gửi xong
                 tắt lại hoặc ở lại c
    chuyển       đổi c ở biên epoch; tắt kết nối ở mọi nhịp
ν tìm bằng chia lưới; phần lẻ của ràng buộc Y lấy bằng cách nối hai lời giải kề nhau, đoạn nhiều nhịp tại chỗ đi trước; điểm nối
rơi vào giữa một khối `off` mà lời giải sau không có thì nối lại kết nối ngay ở đó (các khối gần như đồng giá nên nếu không cắt thì cả khối lật cùng lúc). Kế hoạch được chạy trong chính
`HolterSim`; pin hết sớm hoặc muộn hơn tầm nhìn thì giải lại với tầm nhìn mới. Mốc tham khảo, KHÔNG phải tối ưu chứng minh được: bỏ qua tải của chính
thiết bị, thời gian thiết bị bận chờ phản hồi và các lượt có xen nhịp tại chỗ; ở hạn ngắn (D_r = 5 s) phần bỏ qua này gây thêm nhịp trễ ngoài
kế hoạch nên vài seed có thể kém DPP một chút. Tỉ lệ tại chỗ dùng đúng p, không dùng dung sai 0,005 của §4: ở K5 phần lớn năng lượng là
head s10 nên dung sai đó tự nó đáng hơn 1 %, lớn hơn cả khoảng cách cần đo (v2.2).
"""
from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from .holter import N_MAX, Batch, HolterAdaptive, HolterSim
from .sim import Result

MARGIN_MS = 5.0
N_NU, NU_ROUNDS = 8, 5


class OracleK5(HolterAdaptive):
    """Chạy một kế hoạch; sống lâu hơn kế hoạch thì chạy tiếp như DPP."""

    def __init__(self, p, plan):
        super().__init__(p, name="oracle", block=0)
        self.starts, self.local_at, self.radio_at, self.off_at, self.n_plan = plan
        self.b_left = None                                      # pin còn lúc hết kế hoạch

    def radio_on(self, n):
        return False if n in self.off_at else None

    def pick_radio(self, ctx):
        return self.radio_at[ctx.n] if ctx.n < self.n_plan else super().pick_radio(ctx)

    def choose(self, ctx):
        if ctx.n >= self.n_plan:
            if self.b_left is None:
                self.b_left = max(self.sim.b, 0.0)
            return super().choose(ctx)
        if self.local_at[ctx.n]:
            a, _, E = self.local(ctx)
            return a, E
        if ctx.n in self.starts:
            self.first = ctx.n
        if not ctx.buffered:                                    # nhịp đầu lượt đã đi cùng lượt trước (gửi muộn hơn dự kiến) thì gom phần còn lại
            c, batch = self.starts[self.first]
            self.batch = replace(batch, n=batch.n - (ctx.n - self.first))
            if ctx.radio == "off" or self.batch.off:
                self.sim.c_plan = c
            self.e_batch = self.cycle(self.batch.a, c, self.batch.n, self.batch.off, 0.0, ctx)[2]
        return self.batch.a, self.e_batch


class Tables:
    def __init__(self, model, beats, load, chan, cfg, N: int, theta: float, cycles=None):
        s = HolterSim(model, beats, load, chan, cfg, HolterAdaptive(cfg.p), cycles)
        src, true = s.src, s.true                                # năng lượng thật: LUT, hoặc chu kỳ đo của seed (v2.4)
        if chan.g:
            raise ValueError("Oracle K5 mới có cho kênh đứng yên")
        self.s, self.cfg, self.N, m = s, cfg, N, model
        one = np.asarray(beats.t_ms)
        reps = -(-(N + N_MAX) // len(one))
        self.tau = tau = np.concatenate([k * beats.period_ms + one for k in range(reps)])[: N + N_MAX]
        s.edge._extend(tau[-1] + cfg.D + cfg.timeout_ms)
        arr, fin, free = np.asarray(s.edge.bg_arr), np.empty(len(s.edge.bg_arr) + 1), 0.0
        fin[0] = 0.0
        for i, (t, v) in enumerate(zip(s.edge.bg_arr, s.edge.bg_svc)):
            free = max(free, t) + v
            fin[i + 1] = free
        self.conn = conn = [c for c in s.connected if any(m.actions[a].s == 0 for a in s._usable[c])]
        C, n = len(conn), np.arange(1, N_MAX + 1)
        self.P = np.array([s.P(c) for c in conn])
        self.Po = s.P("off")
        states = [*conn, "off"]
        w = np.array([s._win_terms(s.loc, c)[1] for c in states])
        self.w, self.top = np.tile(w, (N, 1)), float(w.max())    # một nhịp s10 trên nền: [nhịp, trạng thái]; mức lớn nhất, để đặt khoảng tìm ν
        if true is not None:
            self.w += np.stack([true.array("win", s.loc, c, N) for c in states], axis=1)
            self.top = float(self.w.mean(axis=0).max())
        self.E_sw, self.E_off = np.array([src.E_sw(c) for c in conn]), src.E_sw("off")
        self.link = np.array([s.link_ms(c) for c in conn])
        self.E_on = np.array([src.E_link() + (0.0 if c == "base" else src.E_sw(c)) for c in conn])
        self.act, self._cum = np.empty((2, N_MAX, C), dtype=object), {}
        self.K_on, self.K_off = np.full((N, N_MAX, C), np.inf), np.full((N, N_MAX, C), np.inf)
        self.K_stay = np.full((N, N_MAX, C), np.inf)              # như K_off nhưng gửi xong ở lại c, tính theo thế P·τ của `solve`
        self.t_rc = np.zeros((N, N_MAX, C))
        t0 = tau[:N]
        dw, sw = s.pred.delta_w, s.pred.t_switch
        for ni in range(N_MAX):
            last = tau[ni: N + ni]                               # nhịp cuối của lượt bắt đầu ở i
            nxt = tau[ni + 1: N + ni + 1] if ni + 1 + N <= len(tau) else np.append(tau[ni + 1:], np.inf)
            fits = np.arange(N) + ni + 1 <= N
            for ci, c in enumerate(conn):
                for off in (0, 1):
                    best = None
                    for a in s._usable[c]:
                        if m.actions[a].s == 0:
                            t_win, e_win, _, t_edge = s._win_terms(a, "off" if off else c)
                            tx, edge, air, Cc = s.send_terms(a, c, int(n[ni]))
                            cost = n[ni] * e_win + Cc + dw * (sw + edge - t_edge)
                            if true is not None:
                                cost = cost + self._shift(true, a, "off" if off else c, c, ni + 1)
                            if best is None or np.mean(cost) < best[0]:
                                best = (np.mean(cost), cost, a, t_win, tx, edge + air + sw)
                    _, cost, self.act[off, ni, ci], t_win, tx, rest = best
                    start = last + t_win
                    if off:
                        rc = np.maximum(t0 + t_win, last + t_win - self.link[ci])
                        self.t_rc[:, ni, ci] = rc
                        start = rc + self.link[ci]
                    t_req = start + tx
                    wait = np.maximum(fin[np.searchsorted(arr, t_req, "right")] - t_req, 0.0)
                    ok, lost = fits.copy(), wait + rest > cfg.timeout_ms - MARGIN_MS
                    back = np.minimum(wait + rest, cfg.timeout_ms)
                    late = np.clip(np.searchsorted(tau, t_req + back - cfg.D + MARGIN_MS) - np.arange(N), 0, ni + 1)
                    val = cost + dw * np.minimum(wait, cfg.timeout_ms) + theta * np.where(lost, ni + 1, late)
                    if off:
                        ok &= start <= nxt
                        self.K_stay[:, ni, ci] = np.where(ok, val + self.E_on[ci] - (self.P[ci] - self.Po) * rc - self.P[ci] * self.link[ci], np.inf)
                        busy = tx + back
                        val = val + self.E_on[ci] + self.E_off + self.P[ci] * busy - self.Po * (self.link[ci] + busy + m.t_sw("off"))
                    (self.K_off if off else self.K_on)[:, ni, ci] = np.where(ok, val, np.inf)
        self.K_off_c = np.argmin(self.K_off, axis=2)
        self.K_off = np.take_along_axis(self.K_off, self.K_off_c[:, :, None], 2)[:, :, 0]

    def _shift(self, true, a: str, rad: str, c: str, k: int) -> np.ndarray:
        """Phần lệch của lượt k nhịp bắt đầu ở mỗi nhịp i < N: cửa sổ của k nhịp ở trạng thái `rad` và một khung gửi ở c."""
        if (a, rad) not in self._cum:
            self._cum[a, rad] = np.append(0.0, np.cumsum(true.array("win", a, rad, self.N + N_MAX)))
        cum = self._cum[a, rad]
        return cum[k: self.N + k] - cum[: self.N] + true.array("comm", a, c, self.N)

    def solve(self, nus: np.ndarray):
        """Quy hoạch động ngược cho nhiều ν: (bước, chuyển) theo (nhịp, ν, trạng thái), trạng thái cuối là `off`; và bước nối lại tốt nhất.
        U_c = chi phí còn lại + P_c·τ nên nền giữa các nhịp tự triệt tiêu."""
        N, K, C, W = self.N, len(nus), len(self.conn), self.cfg.W
        U = np.full((N + N_MAX + 1, K, C + 1), np.inf)
        tN = self.tau[N]
        U[N, :, :C], U[N, :, C] = self.P * tN, self.Po * tN
        code, jump = np.zeros((N, K, C + 1), dtype=np.int16), np.full((N, K, C + 1), -1, dtype=np.int8)
        rejoin = np.zeros((N, K), dtype=np.int16)
        nu_n = np.arange(1, N_MAX + 1)[:, None] * nus[None, :]
        E_off = self.E_off
        dP = self.P - self.Po
        P_diff = self.P[:, None] - self.P[None, :]                # [đang ở, đích]
        eye = np.eye(C, dtype=bool)
        for i in range(N - 1, -1, -1):
            nxt = U[i + 1: i + 1 + N_MAX]
            u = nxt[0] + self.w[i]
            h = self.K_on[i][:, None, :] + nu_n[:, :, None] + nxt[:, :, :C]
            k = h.argmin(axis=0)
            v = np.take_along_axis(h, k[None], 0)[0]
            better = v < u[:, :C]
            code[i, :, :C] = np.where(better, k + 1, 0)
            u[:, :C] = np.where(better, v, u[:, :C])
            o = self.K_off[i][:, None] + nu_n + nxt[:, :, C]
            k = o.argmin(axis=0)
            v = o[k, np.arange(K)]
            better = v < u[:, C]
            code[i, :, C] = np.where(better, k + 1, 0)
            u[:, C] = np.where(better, v, u[:, C])
            h = (self.K_stay[i][:, None, :] + nu_n[:, :, None] + nxt[:, :, :C]).transpose(1, 0, 2).reshape(K, -1)
            k = h.argmin(axis=1)
            v = h[np.arange(K), k]
            better = v < u[:, C]
            rejoin[i] = np.where(np.isfinite(v), N_MAX + 1 + k, 0)
            code[i, :, C] = np.where(better, N_MAX + 1 + k, code[i, :, C])
            u[:, C] = np.where(better, v, u[:, C])
            t = self.tau[i]
            r = u.copy()
            if i % W == 0:
                x = u[:, None, :C] + (P_diff * t + np.where(eye, 0.0, self.E_sw))[None]
                k = x.argmin(axis=2)
                v = np.take_along_axis(x, k[:, :, None], 2)[:, :, 0]
                better = v < r[:, :C] - 1e-9
                jump[i, :, :C] = np.where(better, k, -1)
                r[:, :C] = np.where(better, v, r[:, :C])
            v = u[:, C:] + dP * t + E_off
            better = v < r[:, :C] - 1e-9
            jump[i, :, :C] = np.where(better, C, jump[i, :, :C])
            r[:, :C] = np.where(better, v, r[:, :C])
            U[i] = r
        return code, jump, rejoin

    def trace(self, tables, k_hi: int, k_lo: int, split: int, lo_off: np.ndarray | None = None):
        """Đi xuôi theo lời giải k_hi tới nhịp `split` rồi theo k_lo; `lo_off`: nhịp nào k_lo đang `off`, để cắt khối ở điểm nối.
        Trả kế hoạch, số nhịp tại chỗ và mảng trạng thái `off`."""
        code, jump, rejoin = tables
        C, W = len(self.conn), self.cfg.W
        x = self.conn.index("base") if "base" in self.conn else 0
        starts, local_at, radio_at, off_at, i, n_loc = {}, np.zeros(self.N, dtype=bool), {}, set(), 0, 0
        is_off = np.zeros(self.N, dtype=bool)
        last_c = self.conn[x]
        while i < self.N:
            k = k_hi if i < split else k_lo
            j = jump[i, k, x]
            if j >= 0:
                x = int(j)
                if x == C:
                    off_at.add(i)
            if x < C:
                last_c = self.conn[x]
            n = int(code[i, k, x])
            is_off[i] = x == C
            if n == 0 and x == C and lo_off is not None and i >= split and not lo_off[i]:
                n = int(rejoin[i, k])
            if n == 0:
                local_at[i] = True
                n_loc += 1
                n = 1
            else:
                off, stay = x == C, n > N_MAX
                if stay:
                    n, ci = (n - N_MAX - 1) // C + 1, (n - N_MAX - 1) % C
                    x, last_c = ci, self.conn[ci]
                else:
                    ci = int(self.K_off_c[i, n - 1]) if off else x
                is_off[i: i + n] = off
                starts[i] = (self.conn[ci], Batch(self.act[int(off), n - 1, ci], n, off and not stay, True,
                                                  float(self.t_rc[i, n - 1, ci]) if off else math.inf))
            for e in range(i + (-i) % W, i + n, W):
                radio_at[e] = last_c
            i += n
        return (starts, local_at, radio_at, off_at, self.N), n_loc, is_off

    def best_plan(self, y: float, near: float | None = None):
        """Kế hoạch có số nhịp tại chỗ nhỏ nhất mà vẫn ≥ y·N, và ν đã dùng. near: ν của lần giải trước, để bắt đầu từ khoảng hẹp."""
        need = math.ceil(y * self.N - 1e-9)
        top = self.top
        full, narrow = (-top, 2.0 * top, NU_ROUNDS), near is not None
        lo, hi, left = (near - top / 100, near + top / 100, NU_ROUNDS - 2) if narrow else full
        while True:
            nus = np.linspace(lo, hi, N_NU)
            tab = self.solve(nus)
            loc = [self.trace(tab, k, k, 0)[1] for k in range(N_NU)]
            k = next((k for k in range(N_NU) if loc[k] >= need), None)
            if narrow and k in (None, 0):
                narrow, (lo, hi, left) = False, full
                continue
            narrow = False
            if k is None:
                return self.trace(tab, N_NU - 1, N_NU - 1, 0)[0], hi
            if k == 0:
                return self.trace(tab, 0, 0, 0)[0], lo
            lo, hi, left = float(nus[k - 1]), float(nus[k]), left - 1
            if not left or loc[k] == need:
                break
        lo_off = self.trace(tab, k - 1, k - 1, 0)[2]
        a, b = 0, self.N                                         # nối ở a thì thiếu Y, ở b thì đủ
        while b - a > 1:
            mid = (a + b) // 2
            a, b = (a, mid) if self.trace(tab, k, k - 1, mid, lo_off)[1] >= need else (mid, b)
        near_b = [self.trace(tab, k, k - 1, x, lo_off) for x in range(max(b - 2 * N_MAX, 0), min(b + 2 * N_MAX, self.N) + 1)]
        return min((x for x in near_b if x[1] >= need), key=lambda x: x[1])[0], hi


def solve(model, beats, load, chan, cfg, rounds: int = 5, cycles=None) -> tuple[Result, dict]:
    """Oracle K5 cho một trace: giải với tầm nhìn N, chạy thật, chỉnh N để hết kế hoạch đúng lúc hết pin (nhịp tại chỗ xếp ở đầu nên lệch
    tầm nhìn là phí phần làm trước). Lấy lượt có N_ok lớn nhất trong các lượt thỏa Y."""
    if not math.isfinite(cfg.battery_uJ):
        raise ValueError("Oracle K5 cần pin hữu hạn")
    N, done, p = None, [], float(cfg.p)
    N = max(int(HolterSim(model, beats, load, chan, cfg, HolterAdaptive(cfg.p, block=0), cycles).run().n_arr * 1.03), N_MAX)
    theta = cfg.battery_uJ / N
    e_loc = model.E_dev(next(a for a in model.actions if a in (cfg.actions or model.actions) and not model.actions[a].sends_data), "off")
    nu = None
    for _ in range(rounds):
        plan, nu = Tables(model, beats, load, chan, cfg, N, theta, cycles).best_plan(p, nu)
        pol = OracleK5(cfg.p, plan)
        r = HolterSim(model, beats, load, chan, cfg, pol, cycles).run()
        done.append((r.n_local >= math.floor(p * r.n_srv), r.n_ok, -len(done), r, N))
        if pol.b_left is not None:                              # còn pin sau kế hoạch: nới theo năng lượng mỗi nhịp của chính kế hoạch
            nxt = int(N * cfg.battery_uJ / (cfg.battery_uJ - pol.b_left)) if pol.b_left < 0.9 * cfg.battery_uJ else 4 * N
        else:                                                   # hết pin sớm: đuôi kế hoạch hầu hết là nhịp gửi
            tail = (r.energy_uJ - r.n_local * e_loc) / max(r.n_srv, 1)
            nxt = max(int(N * cfg.battery_uJ / (cfg.battery_uJ + (N - r.n_arr) * tail)), N_MAX)
        if abs(nxt - N) <= max(N // 2000, 2):
            break
        N, theta = nxt, cfg.battery_uJ / max(r.n_ok, 1)
    best = max(done, key=lambda x: x[:3])
    return best[3], {"n_executed": len(done), "horizon": best[4], "n_ok_rounds": [d[1] for d in done]}
