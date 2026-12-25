"""Chạy các phép kiểm S1–S11 (protocol v2 §16) trên một LUT bất kỳ; phải đạt hết trước khi đọc kết quả của LUT đó.

    python -B experiments/g5_sim/check_sanity.py --lut <lut.json> [--trace-set <set.json>] [--energy-cycles <cycles.json>] [--out <report.json>]

Chỉ dùng seed dev. S7 trên seed eval do `run_eval.py` tự kiểm và ghi vào `run.json`. S12 cần lab C. S13–S26 của các bản v2.x kiểm luật của mã, nằm ở `tests/`.
Tham số của các phương pháp đặt cố định (không chọn trên dev): đây là phép kiểm mã và mô hình, không phải kết quả.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import replay_s6  # noqa: E402
from g5sim import evaluate as ev  # noqa: E402
from g5sim import holter, lut, runner, sim  # noqa: E402
from g5sim import policies as P  # noqa: E402

PS = tuple(Fraction(x) for x in ("0", "1/10", "1/4", "1/2", "3/4"))        # dải quét p của §11
Y_TOL = 0.005
REL = 1e-9
V_DPP = 1000.0
SCARCE = 0.7                                                               # S2, S4 chạy với pin thiếu để hàng đợi Z̃ thực sự hoạt động
HEAVY = {"S7": 0, "S10": 1}                                                 # việc nặng xếp trước để các tiến trình xong cùng lúc


class SpyE(P.DPP):
    """S2: V rất nhỏ thì ở mọi nhịp có Z̃ > 0 và Q_Y = 0, hành động được chọn phải có Ê nhỏ nhất trên F."""

    def bind(self, s):
        super().bind(s)
        self.n_checked = self.n_bad = 0

    def choose(self, ctx):
        a, e = super().choose(ctx)
        local_only = self._must_stay_local(self.n_srv, self.n_local)
        if self.Z > 0 and self.QY == 0 and self.Eb > 0 and not local_only:
            te = {x: self.pred.T_E(x, ctx.radio, ctx.t_wait_dev, ctx.ev, ctx.delta_bar, ctx.r_hat) for x in self._candidates(ctx.allowed)}
            ok = [x for x in te.values() if x[0] <= ctx.D]
            if len(ok) > 1:
                self.n_checked += 1
                gap = te[a][1] - min(x[1] for x in ok)                       # phần V·T̂/D ≤ V chỉ được đổi lựa chọn khi hai Ê bằng nhau trong mức đó
                self.n_bad += gap * self.Z / self.Eb > self.V
        return a, e


class SpyQ(P.DPP):
    """S4: Z̃(n₁) ≥ Z̃(n₀) + Σ(Ê/E_b − 1) và Q_Y(n₁) ≥ Q_Y(n₀) + Σ(1[gửi] − (1 − p)) trên từng epoch."""

    def bind(self, s):
        super().bind(s)
        self.start, self.sum, self.epochs, self.worst, self.z_max = (0.0, 0.0), [0.0, 0.0], 0, 0.0, 0.0

    def update(self, ctx, a, sent, e_hat):
        if ctx.n % self.cfg.W == 0:
            self.start, self.sum = (float(self.Z), float(self.QY)), [0.0, 0.0]
        super().update(ctx, a, sent, e_hat)
        if self.Eb > 0:
            self.sum[0] += e_hat / self.Eb - 1.0
        self.sum[1] += float(sent) - (1.0 - self.p)
        self.z_max = max(self.z_max, float(self.Z))
        if (ctx.n + 1) % self.cfg.W == 0:
            self.epochs += 1
            for now, s0, d in zip((float(self.Z), float(self.QY)), self.start, self.sum):
                self.worst = max(self.worst, (s0 + d - now) / max(1.0, abs(s0 + d)))


# ---------------------------------------------------------------------- một phép kiểm, chạy trong tiến trình con
def simulate(scn, seed, battery, actions, pol, cycles=True):
    m, tr = runner._MODEL, runner._traces(scn, seed)
    cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=actions, keep_beats=True)
    s = (holter.HolterSim if scn.holter else sim.Sim)(m, *tr, cfg, pol, runner._cycles(scn) if cycles else None)
    return s, s.run()


def check(job: tuple) -> dict:
    code, scn, seed, battery, actions, arg = job
    go = lambda pol, b=battery, x=scn: simulate(x, seed, b, actions, pol)                  # noqa: E731
    out = {"code": code, "scenario": scn.name, "seed": seed}
    if code == "S1":
        x = replace(scn, p=Fraction(0))
        a = go(P.DPP(1.0, x.p, fixed_radio=arg, z_zero=True), math.inf, x)[1]
        b = go(P.Neurosurgeon(arg, x.p, "T"), math.inf, x)[1]
        bad = sum(u[1] != v[1] for u, v in zip(a.beats, b.beats)) + abs(len(a.beats) - len(b.beats))
        return {**out, "ok": bad == 0 and len(a.beats) > 0, "detail": f"{arg}: {bad}/{len(a.beats)} nhịp khác argmin T̂"}
    if code == "S2":
        s, r = go(SpyE(1e-9, Fraction(0)), SCARCE * battery, replace(scn, p=Fraction(0)))
        pol = s.policy
        return {**out, "ok": pol.n_bad == 0 and pol.n_checked > 0, "detail": f"{pol.n_bad}/{pol.n_checked} nhịp khác argmin Ê"}
    if code in ("S3", "S5"):
        s, r = go(runner.build_policy(arg, scn))
        if code == "S3":
            e, t = abs((battery - s.b) - r.energy_uJ) / r.energy_uJ, abs(sum(r.time_ledger.values()) - r.t_end_ms) / r.t_end_ms
            return {**out, "ok": max(e, t) <= REL, "detail": f"{arg[0]}: năng lượng {e:.1e}, thời gian {t:.1e}"}
        sha = [hashlib.sha256(json.dumps([runner.summarize(x), x.beats], sort_keys=True).encode()).hexdigest() for x in (r, go(runner.build_policy(arg, scn))[1])]
        return {**out, "ok": sha[0] == sha[1], "detail": f"{arg[0]}: {sha[0][:12]}"}
    if code == "S4":
        x = replace(scn, p=arg)
        s, r = go(SpyQ(V_DPP, x.p), SCARCE * battery, x)
        pol = s.policy
        return {**out, "ok": pol.worst <= REL and pol.epochs > 0 and pol.z_max > 0,
                "detail": f"p {ev.p_text(arg)}: {pol.epochs} epoch, vượt nhiều nhất {pol.worst:.1e}, Z̃ lớn nhất {pol.z_max:.2f}, Q_Y cuối lượt {float(pol.QY):.2f}"}
    if code == "S8":
        a, b = (go(P.DPP(V_DPP, scn.p, float32=f))[1].beats for f in (False, True))
        same = sum(u[1:3] == v[1:3] for u, v in zip(a, b)) / max(len(a), len(b))
        return {**out, "ok": same >= 0.999, "detail": f"{100 * same:.3f} % nhịp trùng (hành động và trạng thái radio)"}
    if code in ("S7", "S9", "S10"):
        label, spec = arg
        r = runner.run_one((scn, spec, seed, battery, actions))
        return {**out, "label": label, "p": ev.p_text(scn.p), **{k: r[k] for k in ("n_ok", "n_srv", "n_late", "local_frac", "q_y_end", "action_counts", "radio_beats")}}
    raise ValueError(code)


def s11(n: int) -> dict:
    grid = sorted({r for p in PS for r in P.r_grid(p)})
    bad = 0
    for r in grid:
        g, k = P.LocalGen(r), 0
        for i in range(n):
            k += g.is_local(i)
            bad += k != math.floor((i + 1) * r)
    return {"code": "S11", "scenario": "-", "seed": 0, "ok": bad == 0, "detail": f"{len(grid)} giá trị r × {n} nhịp, {bad} tiền tố sai"}


# ---------------------------------------------------------------------- gom
def methods(model, scn, actions) -> dict[str, tuple]:
    """Mỗi phương pháp một bộ tham số đặt sẵn: trạng thái radio có nền thấp nhất, khung s0 ngắn nhất."""
    c = min((x for x in model.radios if x != "off" and model.usable("s0-raw", x)), key=model.P_base)
    s0 = min((a for a in actions if model.actions[a].s == 0), key=lambda a: model.actions[a].frame_B)
    p = str(scn.p)
    if scn.holter:
        return {"DPP": ("h-adaptive", (("block", 250),)), "no-radio": ("h-adaptive", (("radio", c), ("fixed", (16, True)))),
                "static": ("h-static", s0, c, p, 16, True, 0), "device-only": ("h-device",)}
    return {"DPP": ("dpp", V_DPP, ()), "no-radio": ("dpp", V_DPP, (("fixed_radio", c),)), "greedy-count": ("gc", c), "static": ("static", s0, c, p),
            "neurosurgeon": ("ns", c, "T"), "neurosurgeon-e": ("ns", c, "E"), "heuristic": ("heur", s0, c, p), "device-only": ("device",)}


def run(pool: runner.Pool, model, seeds, base: runner.Scenario, log=print) -> list[dict]:
    k1 = replace(base, name="K1")
    k2, k5 = replace(k1, name="K2", channel="away"), replace(k1, name="K5", holter=True, D=10_000.0)
    s9 = replace(k1, **ev.S9)
    actions, _ = runner.action_set(model, k1)
    runner.check_cycles(pool, model, k1, actions)
    bat = {x: runner.batteries(pool, x, seeds, actions) for x in (k1, k2, k5, s9)}
    jobs = []
    for s in seeds:
        add = lambda code, x, arg=None: jobs.append((code, x, s, bat[replace(x, p=k1.p)][s], actions, arg))      # noqa: B023, E731
        for c in sorted(c for c in model.radios if c != "off" and model.usable("s0-raw", c)):
            add("S1", k1, c)
        add("S2", k1); add("S8", k1)
        for p in PS:
            add("S4", k1, p)
        for x in (k1, k2, k5):
            for spec in methods(model, x, actions).values():
                add("S3", x, spec); add("S5", x, spec)
        for x in (k1, k2, k5, s9):
            for name, spec in {**methods(model, x, actions), "oracle": ("oracle",)}.items():
                add("S9" if x is s9 else "S7", x, (name, spec))
        for x in (k1, k5):
            for p in PS:
                y = replace(x, p=p)
                for name, spec in methods(model, y, actions).items():
                    add("S10", y, (name, spec))
    jobs.sort(key=lambda j: HEAVY.get(j[0], 2))
    log(f"{len(jobs)} lượt kiểm")
    res = pool.map(jobs, check)
    out = [r for r in res if "ok" in r]
    for x in (k1, k2, k5):                                                    # S7: Oracle ≥ mọi phương pháp thỏa Y
        for s in seeds:
            rows = [r for r in res if r["code"] == "S7" and (r["scenario"], r["seed"]) == (x.name, s)]
            top = next(r["n_ok"] for r in rows if r["label"] == "oracle")
            over = [r["label"] for r in rows if r["n_ok"] > top and r["local_frac"] >= float(x.p) - Y_TOL]
            out.append({"code": "S7", "scenario": x.name, "seed": s, "ok": not over,
                        "detail": "; ".join(f"{r['label']} {100 * r['n_ok'] / top:.1f} %" for r in rows if r["label"] != "oracle") + (f"; VƯỢT: {over}" if over else "")})
    for r in (r for r in res if r["code"] == "S10"):
        out.append({"code": "S10", "scenario": r["scenario"], "seed": r["seed"], "ok": r["local_frac"] >= float(Fraction(r["p"])) - Y_TOL,
                    "detail": f"p {r['p']}, {r['label']}: tại chỗ {r['local_frac']:.4f}, Q_Y cuối {r['q_y_end']:.2f}"})
    for r in (r for r in res if r["code"] == "S9"):                            # §16: ghi lựa chọn, không có ngưỡng; chỉ đòi không phương pháp nào trễ
        top = "; ".join(f"{k} {100 * v / max(r['n_srv'], 1):.0f} %" for k, v in sorted(r["action_counts"].items(), key=lambda t: -t[1])[:3])
        out.append({"code": "S9", "scenario": r["scenario"], "seed": r["seed"], "ok": True,
                    "detail": f"{r['label']}: N_ok {r['n_ok']}, trễ {r['n_late']}, {top}; radio {max(r['radio_beats'], key=r['radio_beats'].get)}"})
    out.append(s11(max(base.n_beats, 25_600)))
    return out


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
    s6 = replay_s6.compute() if fake else replay_s6.compute(a.lut, a.energy_cycles)
    rows.append({"code": "S6", "scenario": "-", "seed": 0, "ok": s6["pass"], "detail": f"{s6['lut_id']}: lệch lớn nhất " + ", ".join(f"{k} {v:.2f} %" for k, v in s6["worst_abs_err_pct"].items())})
    codes = [f"S{i}" for i in range(1, 12)]
    rows.sort(key=lambda r: (codes.index(r["code"]), r["scenario"], r["seed"]))
    print(f"LUT {model.lut_id}{' (GIẢ, chỉ kiểm mã; S6 dùng số đo gộp phiên)' if fake else ''}, seed dev {a.seeds}")
    for c in codes:
        xs = [r for r in rows if r["code"] == c]
        print(f"{c:4s} {'ĐẠT' if all(r['ok'] for r in xs) else 'KHÔNG ĐẠT':10s} {sum(r['ok'] for r in xs)}/{len(xs)}   ví dụ: {xs[0]['detail'][:150]}")
        for r in xs:
            if not r["ok"]:
                print(f"       {r['scenario']} seed {r['seed']}: {r['detail']}")
    good = all(r["ok"] for r in rows) and {r["code"] for r in rows} == set(codes)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(ev.dump({"schema": "g5-sanity/1", "pass": good, "trial_fake_lut": fake, "lut_id": model.lut_id, "lut_sha256": model.lut_sha256, **ref,
                                  "protocol_sha256": ev.protocol_shas(), "code_sha256": ev.code_sha(), "seeds": a.seeds, "checks": rows}), encoding="utf-8", newline="\n")
        print(f"ghi {a.out}")
    print(f"{'ĐẠT HẾT' if good else 'CÓ PHÉP KIỂM KHÔNG ĐẠT'}, {time.time() - t0:.0f} s")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
