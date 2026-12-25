"""Kiểm bằng số các mệnh đề và định lý của `controller_spec.md` trên từng lượt chạy, và đo khoảng cách thật tới mốc nhìn trước.

    python -B experiments/g5_sim/check_theory.py --lut <lut.json> [--trace-set <set.json>] [--energy-cycles <cycles.json>] [--out <report.json>]

Chỉ dùng seed dev. Mã mục (M1…M5, D1…D3) là mã trong đặc tả. Mọi bất đẳng thức phải đúng trên từng lượt; một chỗ sai nghĩa là mã khác đặc tả hoặc
chứng minh sai. Khoảng cách tới mốc nhìn trước chỉ để báo, không có ngưỡng.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from g5sim import evaluate as ev  # noqa: E402
from g5sim import lut, runner, sim  # noqa: E402
from g5sim import policies as P  # noqa: E402

TOL = 1e-9
FRAMES = (20, 100)                                                         # T của D1 (nhịp)
CODES = ("M1", "M2", "M3", "M4", "M5", "D1", "D2", "D3")


# ---------------------------------------------------------------------- M2: bảng hành động không bị áp đảo
def dominates(m, pred, order, x: str, a: str, radio: str) -> bool:
    """x áp đảo a ở trạng thái radio, với mọi q̂, r̂ ∈ [0,01; 1] (làm tròn 0,001 như `Predictor`), Δ̄, t_wait: T̂ và Ê không lớn hơn, x không gửi khi a
    không gửi; bằng nhau hoàn toàn thì x phải đứng trước trong thứ tự phá hòa."""
    sx, sa = m.actions[x].sends_data, m.actions[a].sends_data
    if sx and not sa:
        return False
    strict = order.index(x) < order.index(a)
    for i in range(10, 1001) if (sx or sa) else (1000,):
        (tx, ex, wx, p), (ta, ea, wa, _) = pred._static(x, radio, i / 1000), pred._static(a, radio, i / 1000)
        d_e = ex - ea                                                      # hiệu Ê đơn điệu theo Δ̄: chỉ cần xét Δ̄ = 0 và Δ̄ → ∞
        hi = max(d_e, d_e + p * (wa - wx))
        if tx > ta or hi > 0 or (not strict and tx == ta and hi == 0):
            return False
    return True


def prune(m, actions, radio: str) -> list[str]:
    """Các hành động còn lại ở một trạng thái radio sau khi bỏ hành động bị áp đảo (M2). Bảng của bản C chỉ chứa các dòng này."""
    pred = sim.Predictor(m)
    order = sorted((a for a in actions if m.usable(a, radio)), key=lambda a: (m.actions[a].s, m.actions[a].frame_B))
    return [a for a in order if not any(x != a and dominates(m, pred, order, x, a, radio) for x in order)]


# ---------------------------------------------------------------------- ghi lại một lượt
class Recorder(P.DPP):
    """DPP giữ nguyên luật, ghi thêm mỗi nhịp: các lựa chọn O_n (x = T̂/D, ε = Ê/E_b, y), lựa chọn được chạy, Z̃ và Q_Y trước nhịp, E_b, pin thật."""

    def bind(self, s):
        super().bind(s)
        self.rows, self.zq, self._on = [], [], False

    def _argmin(self, opts, Z, QY, inv_eb):
        best = super()._argmin(opts, Z, QY, inv_eb)
        if self._on:
            self.rows.append(([(x[3] / self.V, x[4] * inv_eb, x[5]) for x in opts], next(i for i, x in enumerate(opts) if x is best)))
        return best

    def choose(self, ctx):
        self._on, b = True, self.sim.b
        out = super().choose(ctx)
        self._on = False
        self.zq.append((float(self.Z), float(self.QY), float(self.Eb), b, ctx.b_hat))
        return out


class Threshold(P.DPP):
    """M4: với đúng một hành động gửi và s10, luật §8.2 phải trùng luật ngưỡng theo thời gian chờ dự báo t̂_q."""

    def bind(self, s):
        super().bind(s)
        self.n_checked = self.n_bad = 0

    def choose(self, ctx):
        out = super().choose(ctx)
        send = [a for a in ctx.allowed if self.m.actions[a].sends_data]
        if len(send) == 1 and not self._must_stay_local(self.n_srv, self.n_local):
            ev0 = replace(ctx.ev, q=0.0, busy=False)
            (A, E0), (Tl, El) = (self.pred.T_E(a, ctx.radio, 0.0, ev0, ctx.delta_bar, ctx.r_hat) for a in (send[0], self.local_action(ctx)))
            tq = (ctx.ev.q + 0.5 * ctx.ev.busy) * ctx.ev.t_svc
            z = float(self.Z) / self.Eb if math.isfinite(self.Eb) else 0.0
            v = self.V / ctx.D
            lim = min(ctx.D - ctx.t_wait_dev - A, (v * (Tl - A) + z * (El - E0) - float(self.QY)) / (v + z * self.pred.delta_w))
            if Tl + ctx.t_wait_dev <= ctx.D and abs(tq - lim) > 1e-6 * (1 + abs(lim)):
                self.n_checked += 1
                self.n_bad += (out[0] == send[0]) != (tq < lim)
        return out


def arrays(pol: Recorder):
    n, k = len(pol.rows), max(len(o) for o, _ in pol.rows)
    t = np.full((n, k, 3), np.nan)
    pick = np.empty(n, int)
    for i, (o, j) in enumerate(pol.rows):
        t[i, :len(o)] = o
        pick[i] = j
    return t, pick, np.array(pol.zq, float)


def frame_slack(t: np.ndarray, p: float) -> float:
    """η lớn nhất sao cho có dãy lựa chọn với Σ(ε − 1) ≤ −η·T và Σ(y − (1 − p)) ≤ −η·T; âm thì khung không khả thi. Vét số nhịp tại chỗ, năng lượng nhỏ nhất."""
    T = len(t)
    loc = np.where(t[..., 2] == 0, t[..., 1], np.inf).min(1)
    snd = np.where(t[..., 2] == 1, t[..., 1], np.inf).min(1)
    must = np.isinf(snd)                                                   # chỉ còn s10
    can = ~must & ~np.isinf(loc)
    n_loc = int(must.sum()) + np.arange(int(can.sum()) + 1)
    e = np.where(must, loc, snd).sum() + np.append(0.0, np.cumsum(np.sort((loc - snd)[can])))
    return float(np.minimum(1.0 - e / T, n_loc / T - p).max())


def frame_bound(t: np.ndarray, p: float) -> float:
    """Cận dưới của X*(khung khả thi): tổng x nhỏ nhất của mọi dãy lựa chọn thỏa Σ(ε − 1) ≤ 0 và Σ(y − (1 − p)) ≤ 0, tính bằng đối ngẫu Lagrange (giá trị ở
    mọi cặp nhân tử không âm đều là cận dưới đúng)."""
    x, e, y = t[..., 0], t[..., 1] - 1.0, t[..., 2] - (1.0 - p)
    big = np.where(np.isnan(x), np.inf, 0.0)
    x, e, y = (np.nan_to_num(v) for v in (x, e, y))

    def g(mu, nu):
        return np.where(np.isinf(big), np.inf, x + mu[:, None, None] * e + nu[:, None, None] * y).min(2).sum(1)
    lo, hi, top = np.zeros(2), np.array([4.0, 4.0]), -np.inf
    for _ in range(14):                                                   # lưới co dần quanh cực đại của hàm lõm
        ax = [np.linspace(lo[i], hi[i], 7) for i in (0, 1)]
        mu, nu = (v.ravel() for v in np.meshgrid(*ax, indexing="ij"))
        v = g(mu, nu)
        i = int(np.argmax(v))
        top, c, w = max(top, float(v[i])), np.array([mu[i], nu[i]]), (hi - lo) / 3
        grow = np.where(c >= hi - 1e-12, 2.0, 1.0)
        lo, hi = np.maximum(c - w, 0.0), c + w * grow
    return top


# ---------------------------------------------------------------------- kiểm một lượt
def verify(pol: Recorder, r: sim.Result, b_end: float, scn, step: float) -> dict:
    """step: một bước của fuel gauge (µJ)."""
    p, V, K = float(scn.p), pol.V, scn.K
    t, pick, zq = arrays(pol)
    n = r.n_srv                                                            # nhịp chết giữa chừng có dòng ghi nhưng chưa được phục vụ
    die_row = zq[n] if len(zq) > n else None
    t, pick, zq = t[:n], pick[:n], zq[:n]
    x, e, y = (t[np.arange(n), pick, i] for i in range(3))
    Z, Q, Eb = zq[:, 0], zq[:, 1], zq[:, 2]
    Z1, Q1 = np.append(Z[1:], float(pol.Z)), np.append(Q[1:], float(pol.QY))
    many = (~np.isnan(t[..., 0])).sum(1) > 1
    out: dict = {"n": n, "bad": {c: 0 for c in CODES}, "died": r.died_at_ms is not None}
    bad = out["bad"]
    # M1: chốt đếm, và Q_Y = max u − u
    n_loc = np.cumsum(y == 0)
    f = Fraction(scn.p)
    bad["M1"] += int((n_loc < (np.arange(1, n + 1) * f.numerator) // f.denominator).sum())
    u = np.append(0.0, n_loc - p * np.arange(1, n + 1))
    bad["M1"] += int((np.abs(np.maximum.accumulate(u)[1:] - u[1:] - Q1) > 1e-6).sum())
    # M3: phần năng lượng tốn thêm so với lựa chọn rẻ nhất
    cheap = np.nanargmin(t[..., 1], axis=1)
    x0, e0, y0 = (t[np.arange(n), cheap, i] for i in range(3))
    bad["M3"] += int((Z * (e - e0) > V * (x0 - x) + Q * (y0 - y) + TOL * (1 + V + Z * e)).sum())
    # bất đẳng thức một bước, với mọi lựa chọn trong O_n
    lhs = 0.5 * (Z1 ** 2 + Q1 ** 2 - Z ** 2 - Q ** 2) + V * x
    rhs = 0.5 * ((e - 1) ** 2 + (y - (1 - p)) ** 2) + np.nanmin(V * t[..., 0] + Z[:, None] * (t[..., 1] - 1) + Q[:, None] * (t[..., 2] - (1 - p)), axis=1)
    bad["D1"] += int((lhs > rhs + TOL * (1 + np.abs(rhs) + Z ** 2 + Q ** 2)).sum())
    # D1: khung T nhịp
    d_z, d_q = max(1.0, float(np.nanmax(t[..., 1])) - 1.0), max(p, 1 - p)
    B = 0.5 * (d_z ** 2 + d_q ** 2)
    out.update(B=B, x_mean=float(x.mean()), choice=float(many.mean()), not_cheapest=float((e > e0 * (1 + TOL)).mean()), z_max=float(Z1.max()), q_max=float(Q1.max()))
    out["frames"] = {}
    L = 0.5 * np.append(Z ** 2 + Q ** 2, Z1[-1] ** 2 + Q1[-1] ** 2)
    for T in FRAMES:
        R, gap, inf = n // T, [], 0
        for i in range(R):
            s = slice(i * T, (i + 1) * T)
            eta, dl = frame_slack(t[s], p), L[(i + 1) * T] - L[i * T]
            bad["D2"] += dl > (B * T * T + V * T) * (1 + TOL) - eta * T * (Z[i * T] + Q[i * T]) + 1e-6      # đúng cả khi độ dư η âm
            if eta < 0:
                inf += 1
                continue
            d = float(x[s].sum()) - frame_bound(t[s], p)
            bad["D1"] += dl + V * d > B * T * T * (1 + TOL) + 1e-6 * V
            gap.append(d / T)
        out["frames"][T] = {"n": R, "infeasible": inf, "gap_mean": float(np.mean(gap)) if gap else math.nan, "bound": B * T / V}
    # D3: năng lượng theo khối K nhịp, và số nhịp mất khi hết pin
    if math.isfinite(Eb[0]):
        ends = np.append(np.arange(K, n, K), n)
        starts = np.append(0, ends[:-1])[: len(ends)]
        for a, b in zip(starts, ends):
            if b > a:
                dz = Z1[b - 1] - Z[a]
                bad["D3"] += float((e[a:b] * Eb[a:b]).sum()) > Eb[a] * ((b - a) + dz) * (1 + TOL)
        if out["died"]:
            full = np.vstack([zq, die_row]) if die_row is not None else zq
            a = max(i for i in range(0, len(full), K) if full[i, 4] > 0)     # khối cuối cùng mà gauge còn đọc > 0
            _, _, eb, b_start, b_hat = full[a]
            z = min(a + K, n)
            later = a + K < len(full)                                        # pin hết ở khối sau: đầu khối đó còn dưới một bước gauge
            left = full[a + K, 3] if later else b_end
            dz = (Z1[z - 1] - Z[a]) if z > a else 0.0
            excess = (b_start - left) - float((e[a:z] * Eb[a:z]).sum())      # năng lượng thật trừ Σ Ê (gồm đổi radio, nhịp đang chạy dở)
            out["lost"], out["lost_bound"] = float(b_hat / eb - (z - a)), dz + (excess + (step if later else 0.0)) / eb
            bad["D3"] += out["lost"] > out["lost_bound"] + 1e-6
    out["model_err"] = r.energy_uJ / r.energy_hat_uJ - 1.0
    return out


def one(job: tuple) -> dict:
    scn, seed, battery, actions, V, radio = job
    m = runner._MODEL
    cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=actions, keep_beats=True)
    go = lambda cls, acts: (lambda s: (s, s.run()))(sim.Sim(m, *runner._traces(scn, seed), replace(cfg, actions=acts), cls(V, scn.p, fixed_radio=radio), runner._cycles(scn)))   # noqa: E731
    s, r = go(Recorder, actions)
    out = verify(s.policy, r, s.b, scn, cfg.gauge_step * battery)
    left = {a for c in s.connected + ["off"] for a in prune(m, actions, c)}
    r2 = go(P.DPP, tuple(a for a in actions if a in left))[1]                # M2: bỏ hành động bị áp đảo thì không quyết định nào đổi
    out["bad"]["M2"] = sum(a != b for a, b in zip(r.beats, r2.beats)) + abs(len(r.beats) - len(r2.beats))
    sent = [a for a in r.action_counts if a not in left]
    out["bad"]["M2"] += len(sent)
    s0 = min((a for a in left if m.actions[a].s == 0), key=lambda a: m.actions[a].frame_B)
    pol = go(Threshold, (s0, scn.s10))[0].policy
    out["bad"]["M4"], out["m4_checked"] = pol.n_bad, pol.n_checked
    # M5: đổi trạng thái chỉ ở biên epoch (cộng tối đa một lần ra `off` sớm cho mỗi lần vào `off`)
    out["bad"]["M5"] = int(r.n_radio_changes > 2 * (len(s.policy.rows) // scn.W + 1))
    return {"scenario": scn.name, "phi": scn.phi, "kappa": scn.kappa, "p": ev.p_text(scn.p), "seed": seed, "V": V, "radio": radio or "thích nghi",
            "n_ok": r.n_ok, "n_arr": r.n_arr, "changes": r.n_radio_changes, "kept": sorted(left), **out}


def run(pool: runner.Pool, model, seeds, base: runner.Scenario) -> list[dict]:
    k1 = replace(base, name="K1")
    actions, _ = runner.action_set(model, k1)
    runner.check_cycles(pool, model, k1, actions)
    q = Fraction
    cells = [(k1, 1000.0, None), (k1, 10.0, None), (k1, 1.0, None), (k1, 1000.0, "base"), (k1, 10.0, "base"), (replace(k1, name="K2", channel="away"), 1000.0, None),
             (replace(k1, name="K3", phi=0.35), 1000.0, None), (replace(k1, name="K3", phi=0.35), 10.0, "base"), (replace(k1, kappa=0.7), 100.0, None),
             (replace(k1, kappa=0.7), 100.0, "base"), (replace(k1, p=q(0)), 100.0, None), (replace(k1, p=q(1, 2)), 100.0, "base")]
    bat = {x: runner.batteries(pool, x, seeds, actions) for x in dict.fromkeys(x for x, _, _ in cells)}
    return pool.map([(x, s, bat[x][s], actions, V, c) for s in seeds for x, V, c in cells], one)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lut", type=Path, required=True)
    ap.add_argument("--trace-set", type=Path)
    ap.add_argument("--energy-cycles", type=Path)
    ap.add_argument("--dataset", default="DS1_val")
    ap.add_argument("--s10", default="s10-fp32")
    ap.add_argument("--n-beats", type=int, help="mặc định: cả trace thật, hoặc 4500 nhịp tổng hợp")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2], choices=runner.DEV_SEEDS)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    t0, model = time.time(), lut.load(a.lut, a.dataset)
    fake = ev.is_fake(model.lut_id)
    pool = runner.Pool(a.lut, a.dataset, a.workers, a.trace_set, a.energy_cycles)
    try:
        base = runner.Scenario(traces=pool.trace_set.name if pool.trace_set else "synthetic", energy=pool.cycles.name if pool.cycles else "lut", s10=a.s10,
                               n_beats=a.n_beats if a.n_beats is not None else 0 if pool.trace_set else 4500)
        rows = run(pool, model, a.seeds, base)
        ref = {"trace_set": runner.trace_set_ref(pool), "energy_cycles": runner.cycles_ref(pool)}
    finally:
        pool.close()
    print(f"LUT {model.lut_id}{' (GIẢ, chỉ kiểm mã)' if fake else ''}, seed dev {a.seeds}, {len(rows)} lượt")
    for c in CODES:
        n = sum(r["bad"][c] for r in rows)
        print(f"{c}  {'ĐẠT' if n == 0 else f'SAI {n} chỗ'}")
    print("\nkịch bản φ κ p V radio seed | nhịp có lựa chọn, không lấy rẻ nhất | B | khoảng cách tới mốc T=20 (cận), T=100 (cận) | Z̃ max, Q_Y max | nhịp mất thật; theo kế hoạch (cận D3)")
    for r in rows:
        f = r["frames"]
        print(f"{r['scenario']} {r['phi']} {r['kappa']} {r['p']} {r['V']:g} {r['radio']} s{r['seed']} | {100 * r['choice']:.0f} %, {100 * r['not_cheapest']:.1f} % | {r['B']:.2f} | "
              + ", ".join(f"{v['gap_mean']:+.4f} ({v['bound']:.3g}; {v['infeasible']}/{v['n']} khung không khả thi)" for v in f.values())
              + f" | {r['z_max']:.1f}, {r['q_max']:.1f} | " + (f"{r['n_arr'] - r['n']}; {r['lost']:.0f} ({r['lost_bound']:.0f})" if r["died"] else "sống hết"))
    good = all(v == 0 for r in rows for v in r["bad"].values())
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(ev.dump({"schema": "g5-theory/1", "pass": good, "trial_fake_lut": fake, "lut_id": model.lut_id, "lut_sha256": model.lut_sha256, **ref,
                                  "protocol_sha256": ev.protocol_shas(), "code_sha256": ev.code_sha(), "seeds": a.seeds, "runs": rows}), encoding="utf-8", newline="\n")
        print(f"ghi {a.out}")
    print(f"{'ĐẠT HẾT' if good else 'CÓ CHỖ SAI'}, {time.time() - t0:.0f} s")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
