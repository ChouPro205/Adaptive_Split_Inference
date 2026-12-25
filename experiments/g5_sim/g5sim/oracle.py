"""Oracle của §10.2: biết trước tải, kênh và năng lượng thật; thư giãn Lagrange theo hai nhân tử μ (năng lượng), ν (Y).

Mỗi nhịp cực tiểu hóa M·1{T > D} + T + μ·E + ν·1[gửi]. Cách giải cho một seed:
 1. Bảng: T, E của mọi (nhịp, trạng thái radio, hành động) với hàng đợi edge chỉ gồm job nền, thiết bị rảnh lúc nhịp đến. Nhịp giữ
    thiết bị quá lâu làm nhịp sau trễ thì cộng thêm M cho mỗi nhịp bị kéo trễ.
 2. Với (μ, ν) cho trước, chuỗi trạng thái radio theo epoch là lời giải quy hoạch động, gồm chi phí đổi trạng thái, `off` và kết nối lại.
 3. ν tìm bằng chia đôi. Nhiều nhịp có chi phí bằng nhau nên ν nhảy bậc; phần còn thiếu lấy các nhịp có (chi phí tại chỗ − chi phí gửi)
    nhỏ nhất, đúng bằng nghiệm ngưỡng của ν. μ quét lưới log rồi chia đôi quanh điểm tốt nhất; giữa hai μ kề nhau thì chia thời gian theo epoch.
 4. Vài kế hoạch tốt nhất theo bảng được chạy trong chính bộ mô phỏng (T, E thật từng nhịp qua `Sim.peek`, gồm cả tải do thiết bị gây ra);
    kết quả là lượt có N_ok lớn nhất trong các lượt thỏa Y, hòa thì T trung bình nhỏ hơn.

Kênh mất (v2.3): bảng gồm cả khung chờ kênh, khung lỗi và các khoảng mất kết nối, nên Oracle biết trước cả ba.

Đây là mốc tham khảo, KHÔNG phải tối ưu chứng minh được: bảng bỏ qua tải của chính thiết bị, và `off` chỉ vào, ra ở biên epoch. Oracle
của K5 ở `holter_oracle.py`. Oracle không
dùng kết quả của phương pháp nào khác, nên S7 là phép kiểm thật. Ở lượt rất ngắn và thiếu pin (300 nhịp, 6 epoch) có thể bị vượt 1–4 nhịp.
"""
from __future__ import annotations

import bisect
import math
from dataclasses import dataclass

import numpy as np

from . import sim as sim_mod
from .policies import Policy
from .rng import hash_uniform

M = 1.0e6                                   # ms cho mỗi nhịp trễ: lớn hơn mọi T (≤ 5 s + chờ) và mọi μ·E khi μ < 10²
MU_GRID = (0.0, *(10.0 ** (x / 2) for x in range(-6, 11)))
PHY_LAYERS = 12                             # đếm tối đa 11 lần xin PHY; quá thì bảng coi như không hỏng, bộ mô phỏng vẫn tính thật
Y_TOL = 0.005                               # cùng ngưỡng "thỏa Y" của §4 như mọi phương pháp


@dataclass
class Plan:
    radio: list[str]                        # trạng thái đích ở từng epoch
    local: np.ndarray                       # nhịp nào bắt buộc xử lý tại chỗ
    mu: np.ndarray                          # μ theo epoch
    y_min: float
    n_ok: int = 0                           # theo bảng
    T_mean: float = math.inf
    n_srv: int = 0
    y_ok: bool = True                       # đủ Y trên các nhịp được phục vụ trước khi hết pin
    cum_E: np.ndarray | None = None


class OraclePolicy(Policy):
    """Chạy một kế hoạch trong bộ mô phỏng, chọn hành động bằng T, E thật."""
    name = "oracle"
    adaptive_radio = True

    def __init__(self, plan: Plan, t_min: dict[str, float]):
        self.plan, self.t_min = plan, t_min

    def bind(self, sim):
        super().bind(sim)
        self.late_at = {c: [t + self.cfg.D - tm for t in sim.beats.t_ms] for c, tm in self.t_min.items()}
        self.n_local = 0

    def epoch(self, ctx):
        e = ctx.n // self.cfg.W
        return self.plan.radio[min(e, len(self.plan.radio) - 1)]

    def early_exit(self, ctx):
        return None

    def choose(self, ctx):
        n, pl = ctx.n, self.plan
        loc = self.local_action(ctx)
        if n < len(pl.local):
            force = bool(pl.local[n])
        else:                                                   # sống lâu hơn kế hoạch: giữ đúng tỉ lệ Y
            force = self.n_local < pl.y_min * (n + 1)
        a = loc
        if not force:
            mu = pl.mu[min(n // self.cfg.W, len(pl.mu) - 1)]
            late_at = self.late_at["off" if ctx.radio == "connecting" else ctx.radio]
            best = math.inf
            for x in ctx.allowed:
                t_done, e = self.sim.peek(x, ctx.now, n)
                T = t_done - ctx.tau
                bad = (T > ctx.D) + max(bisect.bisect_left(late_at, t_done) - (n + 1), 0)
                cost = M * bad + T + mu * e
                if cost < best:
                    a, best = x, cost
        self.n_local += a == loc
        return a, self.TE(ctx, a)[1]


class Table:
    """T, E theo bảng của mọi (nhịp, radio, hành động) và chi phí đổi trạng thái."""

    def __init__(self, model, beats, load, chan, cfg, cycles=None):
        s = sim_mod.Sim(model, beats, load, chan, cfg, Policy(), cycles)
        src, true = s.src, s.true                                    # năng lượng thật: LUT, hoặc chu kỳ đo của seed (v2.4)
        self.m, self.cfg, m = model, cfg, model
        self.tau = tau = np.asarray(beats.t_ms)
        self.N, self.W = N, W = len(tau), cfg.W
        self.radios = [*s.connected, "off"]
        self.send = [a for a in s.order if m.actions[a].sends_data]
        self.loc = next(a for a in s.order if not m.actions[a].sends_data)
        self.first = np.arange(0, N, W)
        self.P = np.array([s.P(c) for c in self.radios])
        self.dt = np.append(np.diff(tau), 0.0)
        nc = len(self.radios)
        arr = np.asarray(load.arrival_ms)
        fin, free = np.empty(len(arr) + 1), 0.0
        fin[0] = 0.0
        for i, (t, v) in enumerate(zip(load.arrival_ms, load.service_ms)):
            free = max(free, t) + v
            fin[i + 1] = free
        g = np.asarray(chan.g) if chan.g else np.ones(1)
        slot = lambda t: np.clip(t // chan.slot_ms, 0, len(g) - 1).astype(int)      # noqa: E731
        up = (lambda t: np.where(g[slot(t)] > 0, t, np.asarray(chan.up_ms)[slot(t)])) if chan.up_ms else (lambda t: t)
        lim = cfg.timeout_ms
        T_s, E_s = np.full((N, nc, len(self.send)), np.inf), np.full((N, nc, len(self.send)), np.inf)
        T_l, E_l = np.empty((N, nc)), np.empty((N, nc))
        idle = {}
        for ci, c in enumerate(self.radios):
            t_win, e_win, _, _ = s._win_terms(self.loc, c)
            T_l[:, ci], E_l[:, ci] = t_win, e_win if true is None else e_win + true.array("win", self.loc, c, N)
            idle[c] = t_win
            for ai, a in enumerate(self.send):
                if a not in s._usable[c]:
                    continue
                t_win, e_win, _, t_edge = s._win_terms(a, c)
                t1 = tau + t_win
                begin = up(t1)
                never = begin - t1 >= lim                           # khung không bắt đầu được trong 5 s
                begin = np.where(never, t1, begin)
                gs, inv = np.unique(np.where(never, 1.0, g[slot(begin)]), return_inverse=True)
                fb = m.actions[a].frame_B
                tx = np.array([m.t_tx(a, c, fb / x) for x in gs])[inv]
                t_req, held = begin + tx, begin - t1
                fail = never | (t_req - t1 > lim)
                wait = np.maximum(fin[np.searchsorted(arr, t_req, "right")] - t_req, 0.0) + s.pred.t_switch
                res = t_req + wait + t_edge
                wait = wait + (up(res) - res)
                back = wait + t_edge + m.t_air(a, c)
                over = back > lim
                part = np.where(never, 0.0, np.where(fail, (lim - held) / tx, 1.0))
                T_s[:, ci, ai] = np.where(fail, t1 + lim, t_req + np.where(over, lim, back)) - tau
                frame = np.array([m.C(a, c, fb / x) for x in gs])[inv]
                if true is not None:
                    e_win, frame = e_win + true.array("win", a, c, N), frame + true.array("comm", a, c, N)
                E_s[:, ci, ai] = (e_win + frame * part + s.pred.delta_w * np.where(
                    never, lim, np.where(fail, held, held + np.where(over, np.minimum(wait, lim), wait))))
                for lost, ret in chan.losses:                       # mất kết nối: chỉ còn s10
                    T_s[(tau >= lost) & (tau < ret + (0.0 if c == "base" else m.t_sw(c))), ci, ai] = np.inf
                idle[c] = min(idle[c], t_win + m.t_tx(a, c) + s.pred.t_switch + t_edge + m.t_air(a, c))
        self.t_min = idle
        late_at = [tau + cfg.D - idle[c] for c in self.radios]
        nxt = np.arange(1, N + 1)
        self.T_l, self.T_s = T_l, T_s
        self.bad_l = np.stack([(T_l[:, ci] > cfg.D) + np.maximum(np.searchsorted(late_at[ci], tau + T_l[:, ci]) - nxt, 0)
                               for ci in range(nc)], axis=1)
        self.bad_s = np.stack([(T_s[:, ci] > cfg.D) + np.maximum(np.searchsorted(late_at[ci], tau[:, None] + T_s[:, ci]) - nxt[:, None], 0)
                               for ci in range(nc)], axis=1)
        ground = self.P * self.dt[:, None]                          # nền tới nhịp kế tiếp
        end = np.append(tau, tau[-1])
        p_link = src.E_link() / m.t_link()
        for ci, c in enumerate(self.radios[:-1]):
            for lost, ret in chan.losses:                           # mất kết nối: nền là E_link/t_link, rồi đổi về trạng thái cũ
                over = lambda a, b: np.maximum(np.minimum(end[1:], b) - np.maximum(end[:-1], a), 0.0)      # noqa: E731
                ground[:, ci] += (p_link - self.P[ci]) * over(lost, ret)
                if c != "base" and math.isfinite(ret):
                    ground[:, ci] += (src.E_sw(c) / m.t_sw(c) - self.P[ci]) * over(ret, ret + m.t_sw(c))
        self.E_l = E_l + ground
        self.E_s = E_s + ground[:, :, None]
        # đổi trạng thái: năng lượng thêm so với nền của trạng thái đích, số nhịp trễ vì thiết bị bận t_sw, khoảng chỉ chạy s10
        off = nc - 1
        self.dE, self.dbad = np.zeros((nc, nc)), np.zeros((len(self.first), nc))
        self.link_ms = np.zeros(nc)
        for c2, r in enumerate(self.radios):
            t_sw = m.t_sw(r)
            for c1 in range(nc):
                if c1 == c2:
                    continue
                if c1 == off:
                    extra = r != "base"
                    self.link_ms[c2] = m.t_link() + (t_sw if extra else 0.0)
                    self.dE[c1, c2] = src.E_link() + (src.E_sw(r) if extra else 0.0) - self.P[off] * self.link_ms[c2]
                else:
                    self.dE[c1, c2] = src.E_sw(r) - self.P[c2] * t_sw
            self.dbad[:, c2] = np.maximum(np.searchsorted(late_at[c2], tau[self.first] + t_sw) - self.first, 0)
        since = tau - tau[self.first][np.arange(N) // W]
        ready = tau[self.first] + m.t_link()
        more = np.minimum(up(ready) - ready, 1e9)                    # kênh đang mất: kết nối lại xong muộn hơn
        self.in_link = since[:, None] < (self.link_ms + more[:, None])[np.arange(N) // W]        # nếu epoch này vừa rời `off`
        self.late_link = (p_link - self.P[off]) * more               # năng lượng thêm của phần muộn đó
        # đổi PHY: lần xin nào tăng bộ đếm, kiểu đổi nào có thể hỏng, và lần thứ j có hỏng không (cùng luồng với `Sim`)
        phy = [None if c == "off" else m.radios[c].phy for c in self.radios]
        self.asks = np.array([[a is not None and b is not None and a != b for b in phy] for a in phy])
        self.risky = np.array([[a == "1M" and b == "2M" for b in phy] for a in phy])
        self.fail = np.array([False] + [hash_uniform(cfg.seed, "phy", j) < cfg.p_fail for j in range(1, PHY_LAYERS)] + [False])
        self.dE_fail = np.array([[0.0 if c == "off" else src.E_sw(c) - p * m.t_sw(c) for c in self.radios] for p in self.P])
        self.layers, self._cached = 1, None

    # ------------------------------------------------------------------ một cặp (μ theo epoch, ν)
    def costs(self, mu: np.ndarray):
        mun = np.repeat(mu, self.W)[: self.N]
        c_l = M * self.bad_l + self.T_l + mun[:, None] * self.E_l
        c = M * self.bad_s + self.T_s + mun[:, None, None] * np.where(np.isfinite(self.E_s), self.E_s, 0.0)
        ai = np.argmin(c, axis=2)
        return c_l, np.take_along_axis(c, ai[:, :, None], 2)[:, :, 0], ai

    def _moves(self):
        """Mọi bước (số lần đã xin PHY, trạng thái, trạng thái xin) và nhóm bước dẫn tới cùng một đích, độn cho đều độ dài."""
        J, nc = self.layers, len(self.radios)
        if self._cached is None or self._cached[0] != J:
            jj, src, want = np.meshgrid(np.arange(J), np.arange(nc), np.arange(nc), indexing="ij")
            ask = self.asks[src, want]
            fail = ask & self.risky[src, want] & self.fail[np.minimum(jj + 1, len(self.fail) - 1)] & (J > 1)
            real = np.where(fail, src, want)
            land = (np.minimum(jj + ask, J - 1) * nc + real).ravel()
            groups = [np.flatnonzero(land == k) for k in range(J * nc)]
            size = max(map(len, groups))
            into = np.array([np.append(g, np.full(size - len(g), land.size)) for g in groups])       # chỉ số cuối = vô cực
            self._cached = (J, fail, real, want.ravel(), into)
        return self._cached[1:]

    def path(self, mu, c_l, c_s, nus, H: int, start: int) -> tuple[np.ndarray, np.ndarray]:
        """Quy hoạch động theo epoch trên H nhịp đầu cho nhiều ν cùng lúc: (trạng thái thật, trạng thái xin), mỗi hàng một ν, mỗi cột một
        epoch. Khi có lần đổi PHY hỏng thì thêm số lần đã xin PHY vào trạng thái, vì lần xin thứ j hỏng hay không là do luồng ngẫu
        nhiên của seed (§3.2)."""
        nus = np.atleast_1d(np.asarray(nus, dtype=float))
        K, nc, J = len(nus), len(self.radios), self.layers
        off = nc - 1
        fail, real, want, into = self._moves()
        first = self.first[self.first < H]
        best = np.minimum(c_l[None, :H], c_s[None, :H] + nus[:, None, None])
        stay = np.add.reduceat(best, first, axis=1)
        pen = np.add.reduceat(np.where(self.in_link[:H], c_l[:H, off:off + 1] - best, 0.0), first, axis=1)
        eye, rows = np.eye(nc, dtype=bool), np.arange(K)[:, None]
        V = np.full((K, J * nc), np.inf)
        V[:, start] = 0.0
        back = np.empty((len(first), K, J * nc), dtype=int)
        tot = np.full((K, J * nc * nc + 1), np.inf)
        for e in range(len(first)):
            tr = np.repeat((mu[e] * self.dE + M * np.where(eye, 0.0, self.dbad[e]))[None], K, axis=0)
            tr[:, off] = mu[e] * (self.dE[off] + np.where(eye[off], 0.0, self.late_link[e])) + np.where(eye[off], 0.0, pen[:, e])
            tr = tr[:, None]
            if J > 1:
                tr = np.where(fail, mu[e] * self.dE_fail + M * self.dbad[e], tr)
            tot[:, :-1] = (V.reshape(K, J, nc)[:, :, :, None] + tr + stay[:, e][:, real]).reshape(K, -1)
            cand = tot[:, into]
            pick = np.argmin(cand, axis=2)
            back[e] = into[np.arange(J * nc), pick]
            V = tot[rows, back[e]]
        out, ask_for = np.empty((K, len(first)), dtype=int), np.empty((K, len(first)), dtype=int)
        k = np.argmin(V, axis=1)
        for e in range(len(first) - 1, -1, -1):
            q = back[e, np.arange(K), k]
            out[:, e], ask_for[:, e] = k % nc, want[q]
            k = q // nc
        return out, ask_for

    def hits_failure(self, path, start: int) -> bool:
        """Đường đi có lần xin PHY nào sẽ hỏng không."""
        j, cur = 0, start
        for c in path:
            j += self.asks[cur, c]
            if self.risky[cur, c] and self.fail[min(j, len(self.fail) - 1)]:
                return True
            cur = c
        return False

    def finish(self, mu, c_l, c_s, ai, path, ask_for, H: int, y_min: float, b0: float, start: int) -> Plan:
        """Đủ số nhịp tại chỗ cho Y rồi tính N_ok, năng lượng cộng dồn theo bảng."""
        n = np.arange(H)
        ep = n // self.W
        off = len(self.radios) - 1
        r = path[ep]
        prev = np.concatenate(([start], path[:-1]))
        linking = (prev[ep] == off) & (r != off) & self.in_link[n, r]
        r = np.where(linking, off, r)
        l, s = c_l[n, r], c_s[n, r]
        local = l <= s
        short = math.ceil(y_min * H - 1e-9) - int(local.sum())
        if short > 0:
            gap = np.where(local, np.inf, l - s)
            local[np.argsort(gap, kind="stable")[:short]] = True
        a = ai[n, r]
        E = np.where(local, self.E_l[n, r], self.E_s[n, r, a])
        first = self.first[: len(path)]
        E[first] += np.where(prev == ask_for, 0.0, np.where(path == ask_for, self.dE[prev, ask_for], self.dE_fail[prev, ask_for]))
        E[first] += np.where((prev == off) & (path != off), self.late_link[: len(path)], 0.0)
        E[0] += self.P[start] * self.tau[0]
        cum = np.cumsum(E)
        srv = int(np.searchsorted(cum, b0, "left"))
        bad = np.where(local, self.bad_l[n, r], self.bad_s[n, r, a]).astype(float)
        bad[first] += np.where((prev != ask_for) & (prev != off), self.dbad[np.arange(len(path)), ask_for], 0)
        T = np.where(local, self.T_l[n, r], self.T_s[n, r, a])
        return Plan([self.radios[c] for c in ask_for], local, mu, y_min, max(srv - int(bad[:srv].sum()), 0),
                    float(T[:srv].mean()) if srv else math.inf, srv,
                    bool(srv) and local[:srv].mean() >= y_min - 1e-9, cum)

    def solve(self, mu: np.ndarray, y_min: float, b0: float) -> Plan:
        """Kế hoạch tốt nhất ở μ cho trước: chia đôi ν, và rút ngắn tầm nhìn H khi pin không đủ cả lượt."""
        start = self.radios.index("base")
        c_l, c_s, ai = self.costs(mu)

        def at(H: int) -> Plan:
            paths = search(H)
            if self.layers == 1 and any(self.hits_failure(p, start) for p, _ in paths):
                self.layers = PHY_LAYERS
                paths = search(H)
            return max((self.finish(mu, c_l, c_s, ai, p, q, H, y_min, b0, start) for p, q in paths), key=rank)

        def search(H: int) -> list:
            n, ep = np.arange(H), np.arange(H) // self.W

            def tries(nus):
                p, q = self.path(mu, c_l, c_s, nus, H, start)
                r = p[:, ep]
                return p, q, np.mean(c_l[n, r] <= c_s[n, r] + np.asarray(nus)[:, None], axis=1) >= y_min
            p, q, ok = tries([0.0, 1e8])
            lo, hi = (p[0], q[0]), (p[1], q[1])
            if ok[0]:
                return [lo]
            a, b = -3.0, 8.0
            for _ in range(6):                                   # mỗi vòng chia 16 khoảng: 6 vòng = 24 lần chia đôi
                x = np.linspace(a, b, 17)
                p, q, ok = tries(10.0 ** x[1:-1])
                k = int(np.argmax(ok)) if ok.any() else 15       # ν nhỏ nhất đủ Y
                if k < 15:
                    hi = p[k], q[k]
                if k > 0:
                    lo = p[k - 1], q[k - 1]
                a, b = x[k], x[k + 1]
            return [lo, hi]

        best = pl = at(self.N)
        lo, hi = 0, self.N                                       # tầm nhìn còn đủ pin / không đủ pin
        for _ in range(7):                                       # hết pin sớm: Y chỉ tính trên nhịp được phục vụ, phải tìm lại H
            if pl.n_srv >= len(pl.local):
                lo = len(pl.local)
            else:
                hi = len(pl.local)
            if hi - lo <= max(self.N // 500, 1) or lo == self.N:
                break
            H = int(len(pl.local) * b0 / pl.cum_E[-1])
            pl = at(H if lo < H < hi else (lo + hi) // 2)
            best = max(best, pl, key=rank)
        return best


def rank(p: Plan):
    return (p.y_ok, p.n_ok, -p.T_mean)


def search(tab: Table, y_min: float, b0: float) -> list[Plan]:
    """Mọi kế hoạch theo bảng ở một ngân sách (pin b0, tỉ lệ tại chỗ y_min): lưới μ, chia đôi quanh μ tốt nhất, chia thời gian."""
    n_ep = len(tab.first)
    cache: dict[float, Plan] = {}

    def at(x: float) -> Plan:
        if x not in cache:
            cache[x] = tab.solve(np.full(n_ep, x), y_min, b0)
        return cache[x]

    grid = list(MU_GRID)
    for _ in range(5):
        i = max(range(len(grid)), key=lambda j: rank(at(grid[j])))
        for j in (i - 1, i):
            if 0 <= j < len(grid) - 1:
                a, b = grid[j], grid[j + 1]
                grid.append(math.sqrt(a * b) if a > 0 else b / 10)
        grid.sort()
    i = max(range(len(grid)), key=lambda j: rank(at(grid[j])))
    out = list(cache.values())
    for j in (i - 1, i + 1):                                     # chia thời gian giữa hai μ kề nhau
        if 0 <= j < len(grid):
            for x1, x2 in ((grid[i], grid[j]), (grid[j], grid[i])):
                for share in sorted({max(n_ep * k // 6, 1) for k in range(1, 6)}):
                    out.append(tab.solve(np.where(np.arange(n_ep) < share, x1, x2), y_min, b0))
    return out


def solve(model, beats, load, chan, cfg, n_exec: int = 3, rounds: int = 5, cycles=None) -> tuple[sim_mod.Result, dict]:
    """Oracle cho một trace. Trả kết quả mô phỏng thật và thông tin lời giải.

    Bảng thiếu tải của chính thiết bị nên năng lượng thật lệch bảng cỡ 1 %. Nếu lượt thật hết pin sớm hơn bảng hoặc hụt Y thì chỉnh
    ngân sách theo tỉ lệ lệch đo được rồi tìm lại từ đầu, kể cả μ (chỉ giải lại ở μ cũ thì kẹt sát mép pin)."""
    if not beats.t_ms:
        raise ValueError("trace rỗng")
    tab = Table(model, beats, load, chan, cfg, cycles)
    y_min = max(float(cfg.p) - Y_TOL, 0.0)
    b, y, done, seen, n_solved = cfg.battery_uJ, y_min, [], set(), 0
    for _ in range(rounds):
        plans = search(tab, y, b)
        n_solved += len(plans)
        order = sorted(plans, key=rank, reverse=True)
        # thêm kế hoạch tốn ít năng lượng nhất trong các kế hoạch cùng N_ok cao nhất: còn dư pin nếu bảng tính thiếu
        order.insert(n_exec, min((q for q in plans if rank(q)[:2] == rank(order[0])[:2]), key=lambda q: q.cum_E[-1]))
        lead = None
        picked = 0
        for pl in order:
            sig = (tuple(pl.radio), pl.local.tobytes(), pl.mu.tobytes())
            if sig in seen:
                continue
            seen.add(sig)
            r = sim_mod.Sim(model, beats, load, chan, cfg, OraclePolicy(pl, tab.t_min), cycles).run()
            done.append((r.local_frac >= y_min, r.n_ok, -math.fsum(r.T_ms) / max(len(r.T_ms), 1), -len(done), pl, r))
            lead = lead or (pl, r)
            picked += 1
            if picked > n_exec:
                break
        if lead is None or lead[1].n_srv == 0:
            break
        pl, r = lead
        early = r.died_at_ms is not None and r.n_srv < pl.n_srv
        short = r.local_frac < y_min
        if not (early or short):
            break
        if early:
            b *= min(pl.cum_E[r.n_srv - 1] / r.energy_uJ, 1.0) * 0.9995
        if short:
            y = min(y + (y_min - r.local_frac) + 1.0 / r.n_srv, 1.0)
    best = max(done, key=lambda x: x[:4])
    pl = best[4]
    return best[5], {"mu": float(pl.mu[0]), "mu_end": float(pl.mu[-1]), "n_solved": n_solved, "n_executed": len(done),
                     "n_ok_table": pl.n_ok, "phy_layers": tab.layers}
