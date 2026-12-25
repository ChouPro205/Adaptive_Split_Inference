"""Chạy nhiều lượt và chọn tham số trên trace dev (protocol §3.1 lọc tiện ích, §7.1 pin, §10.2 baseline, §13 chọn V).

Chính sách được mô tả bằng tuple (picklable) để chạy song song nhiều tiến trình:
    ("static", action, radio, r)        nhịp tại chỗ theo G(r), còn lại `action`, radio cố định (edge-only, static-best)
    ("device",)                         device-only
    ("ns", radio, mode)                 Neurosurgeon (mode "T") hoặc Neurosurgeon-E (mode "E")
    ("heur", action, radio, r_fill)     heuristic chỉnh
    ("gc", radio)                       tham lam có bộ đếm (v2.1 §10.2)
    ("dpp", V, opts)                    DPP; opts là tuple các cặp (tên, giá trị) của DPP.__init__; luật mặc định là v2.1
K5 (Scenario.holter, chạy bằng `holter.HolterSim`):
    ("h-static", action, radio, r, n, off, block)      static-best, edge-only
    ("h-heur", action, radio, r_fill, n, off)          heuristic chỉnh
    ("h-device",)                                      device-only
    ("h-adaptive", opts)                               DPP và mọi phương pháp thích nghi; opts của HolterAdaptive.__init__
"""
from __future__ import annotations

import bisect
import gc
import hashlib
import json
import math
import os
from array import array
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import energy, holter, holter_oracle
from . import lut as lut_mod
from . import policies as P
from . import oracle, sim, tracefiles, traces

DEV_SEEDS = tuple(range(1, 11))          # §13
EVAL_SEEDS = tuple(range(101, 131))      # §14.3
V_EXPONENTS = tuple(x / 2 for x in range(-4, 9))      # V = 10^{−2; −1,5; …; 4}, 13 điểm (§13)
Y_TOL = 0.005                            # §4
LATE_CAP = 0.05                          # §13 bước 1
NOK_TIE = 0.005                          # §13 bước 2: các V cách giá trị lớn nhất ≤ 0,5 %
F1_RATIO = Fraction(19, 20)              # §3.1
ABLATIONS = (("two-cuts", "two_cut"), ("no-Z", "z_zero"), ("no-q", "q_zero"), ("no-channel", "chan_nominal"),
             ("fixed-budget", "fixed_budget"))      # nhãn vai trò (§15), cờ của DPP
CHANNELS = {"ge": traces.gilbert_elliott, "away": traces.walk_away}
Q_BURST = 8                              # K1: đợt ON phải làm q ≥ 8 (§12)
LAW_V2 = (("law", "v2"),)                # luật v2, chạy để báo cả hai kết quả (§18)


@dataclass(frozen=True)
class Scenario:
    name: str = "K1"
    n_beats: int = 4500                   # 0: cả trace nhịp (chỉ khi có bộ trace thật)
    phi: float = 0.2
    channel: str = "static"               # "static", "ge", hoặc "away" (K2, kênh xa dần tới mất kết nối)
    rr_ms: float | None = None            # nhịp cách đều (S9: 800 ms); None: trace nhịp
    p: Fraction = Fraction(1, 4)
    p_ref: Fraction = Fraction(1, 4)      # Ē_ref tính một lần ở p = 0,25 (§7.1)
    D: float = 500.0
    kappa: float = 1.0
    K: int | None = 100
    W: int = 50
    s10: str = "s10-fp32"
    rice: bool = True                     # False: bỏ payload `rice` khỏi M, chỉ báo (§3.1; nhãn cấu hình ở v2.1 §15)
    holter: bool = False                  # K5: D là D_r, có gom nhịp và `off`, trace lặp tới khi hết pin
    traces: str = "synthetic"             # "synthetic", hoặc tên bộ trace thật ("early", "final") mà `Pool` đang mở
    energy: str = "lut"                   # năng lượng thật: "lut" (bằng LUT, chỉ để thử mã), hoặc tên bộ chu kỳ đo mà `Pool` đang mở (v2.4)

    @property
    def s10_config(self) -> str:
        """Nhãn cột s10_config của CSV: `s10-fp32`, hoặc `s10-fp32-norice` khi bỏ Rice."""
        return self.s10 + ("" if self.rice else "-norice")


# ---------------------------------------------------------------------- lọc tiện ích (§3.1)
def early_path(model: lut_mod.Model, a: str) -> str | None:
    """Đường dự đoán G5-early của hành động (§14.1); None nếu không có dòng macro-F1 nào."""
    act = model.actions[a]
    src = "s0-raw" if act.payload == "rice" else a
    if act.s == 10:
        order = ("INT8_full",) if act.head == "int8" else ("FP32",)
    elif act.payload == "s0c":
        order = ("FP32",)
    elif act.s == 0:
        order = ("DPU", "FP32")
    else:
        order = ("DPU", "INT8_ref")
    for path in order:
        if model.macro_f1(src, path) is not None:
            return path
    return None


def action_set(model: lut_mod.Model, scn: Scenario) -> tuple[tuple[str, ...], list[dict]]:
    """Tập hành động của lượt: một bản s10 (§3.1), hành động gửi qua lọc tiện ích; s0 raw luôn giữ."""
    f1_a = model.macro_f1("s10-fp32", "FP32")
    if f1_a is None:
        raise lut_mod.LutGap("thiếu macro-F1 của checkpoint A (s10-fp32, FP32)")
    thr = F1_RATIO * Fraction(f1_a)
    keep, report = [], []
    for a, act in model.actions.items():
        if (act.s == 10 and a != scn.s10) or (act.payload == "rice" and not scn.rice):
            continue
        path = early_path(model, a)
        f1 = None if path is None else model.macro_f1("s0-raw" if act.payload == "rice" else a, path)
        passed = f1 is not None and Fraction(f1) >= thr
        kept = passed or a == "s0-raw" or (a == scn.s10 and f1 is not None)
        report.append({"action": a, "path": path, "macro_F1": f1, "threshold": float(thr), "pass": passed,
                       "kept": kept, "note": "s0 raw luôn giữ (§3.1)" if (a == "s0-raw" and not passed) else ""})
        if kept:
            keep.append(a)
    if scn.s10 not in keep:
        raise ValueError(f"{scn.s10} không có trong tập hành động")
    return tuple(keep), report


# ---------------------------------------------------------------------- dựng chính sách
def build_policy(spec: tuple, scn: Scenario):
    kind = spec[0]
    if kind == "static":
        return P.StaticMix(spec[1], spec[2], Fraction(spec[3]))
    if kind == "device":
        return P.DeviceOnly()
    if kind == "ns":
        return P.Neurosurgeon(spec[1], scn.p, spec[2])
    if kind == "heur":
        return P.Heuristic(spec[1], spec[2], Fraction(spec[3]))
    if kind == "gc":
        return P.GreedyCount(spec[1], scn.p)
    if kind == "dpp":
        return P.DPP(spec[1], scn.p, **dict(spec[2]))
    if kind == "h-static":
        return holter.HolterStatic(spec[1], spec[2], Fraction(spec[3]), spec[4], spec[5], block=spec[6])
    if kind == "h-heur":
        return holter.HolterStatic(spec[1], spec[2], Fraction(spec[3]), spec[4], spec[5], late_check=True)
    if kind == "h-device":
        return holter.HolterDevice()
    if kind == "h-adaptive":
        return holter.HolterAdaptive(scn.p, **dict(spec[1]))
    raise ValueError(spec)


# ---------------------------------------------------------------------- tiến trình con
_MODEL: lut_mod.Model | None = None
_SET: tracefiles.TraceSet | None = None
_CYCLES: energy.Cycles | None = None


def _init(lut_path: str, dataset: str, trace_set: str | None = None, cycles: str | None = None) -> None:
    global _MODEL, _SET, _CYCLES
    _MODEL = lut_mod.load(lut_path, dataset)
    _SET = tracefiles.TraceSet.load(trace_set) if trace_set else None
    _CYCLES = energy.Cycles.load(cycles) if cycles else None
    _traces.cache_clear()


@lru_cache(maxsize=16)                       # một trace thật cỡ 10 MB, mỗi tiến trình giữ riêng
def _traces(scn: Scenario, seed: int):
    """(nhịp, tải, kênh) của một seed. Phần nào bộ trace thật chưa có (tải, kênh) thì dùng bộ sinh; tên trong digest ghi rõ nguồn."""
    if scn.traces == "synthetic":
        real, n = None, scn.n_beats
        tracefiles.need(n > 0, "trace tổng hợp cần số nhịp > 0")
    else:
        tracefiles.need(_SET is not None and _SET.name == scn.traces, f"kịch bản cần bộ trace {scn.traces!r} nhưng chưa mở")
        real, H = _SET, _SET.length_ms(seed)
        n = scn.n_beats or int(H // (scn.rr_ms or H))
    if scn.rr_ms is not None:
        beats = traces.even_beats(n, scn.rr_ms)
    else:
        beats = real.beats(seed, scn.n_beats) if real else traces.synthetic_beats(seed, n)
    horizon = (H if real and not scn.n_beats else beats.t_ms[-1]) + tracefiles.TAIL_MS
    if real and real.doc["load"]:
        load = real.load_trace(seed, scn.phi, None if scn.holter else horizon)
    else:
        load = traces.lburst_load(seed, horizon, _MODEL.t_svc_nominal(), phi=scn.phi)
        load.arrival_ms, load.service_ms = array("d", load.arrival_ms), array("d", load.service_ms)      # gọn bộ nhớ, cùng giá trị
    if scn.channel == "away" and real and real.doc["channel"]:
        chan = real.channel(seed, horizon)
    else:
        chan = traces.static_channel() if scn.channel == "static" else CHANNELS[scn.channel](seed, horizon)
    return beats, load, chan


def summarize(r: sim.Result) -> dict:
    return {"policy": r.policy, "seed": r.seed, "n_arr": r.n_arr, "n_srv": r.n_srv, "n_ok": r.n_ok,
            "late_frac": r.late_frac, "local_frac": r.local_frac, "e_per_beat": r.e_per_beat,
            "energy_uJ": r.energy_uJ, "energy_hat_uJ": r.energy_hat_uJ, "died_at_ms": r.died_at_ms,
            "n_f_empty": r.n_f_empty, "n_y_guard": r.n_y_guard, "q_y_end": float(r.q_y_end), "n_radio_changes": r.n_radio_changes,
            "n_phy_fail": r.n_phy_fail, "action_counts": r.action_counts, "radio_beats": r.radio_beats,
            "n_late": r.n_late, "n_local": r.n_local, "n_timeout": r.n_timeout, "n_phy_requests": r.n_phy_requests,
            "n_frames_extrapolated": r.n_frames_extrapolated, "n_send_fail": r.n_send_fail, "n_link_loss": r.n_link_loss, "t_end_ms": r.t_end_ms, "batch_counts": r.batch_counts,
            "T_mean_ms": math.fsum(r.T_ms) / len(r.T_ms) if r.T_ms else math.nan,
            "T_p95_ms": float(np.percentile(r.T_ms, 95)) if r.T_ms else math.nan,
            "T_p99_ms": float(np.percentile(r.T_ms, 99)) if r.T_ms else math.nan}


def _cycles(scn: Scenario) -> energy.Cycles | None:
    if scn.energy == "lut":
        return None
    energy.need(_CYCLES is not None and _CYCLES.name == scn.energy, f"kịch bản cần bộ chu kỳ {scn.energy!r} nhưng chưa mở")
    return _CYCLES


def run_one(job: tuple) -> dict:
    scn, spec, seed, battery, actions = job
    beats, load, chan = _traces(scn, seed)
    cyc = _cycles(scn)
    cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=actions)
    if spec[0] != "oracle" and scn.holter != spec[0].startswith("h-") and math.isfinite(battery):      # Ē_ref (§7.1) chạy bằng `Sim`, pin vô hạn
        raise ValueError(f"chính sách {spec[0]} không dùng cho kịch bản {scn.name}")
    if spec[0] == "oracle":
        res, info = (holter_oracle if scn.holter else oracle).solve(_MODEL, beats, load, chan, cfg, cycles=cyc)
        out = {**summarize(res), "oracle": info}
    elif spec[0].startswith("h-"):
        out = summarize(holter.HolterSim(_MODEL, beats, load, chan, cfg, build_policy(spec, scn), cyc).run())
    else:
        out = summarize(sim.Sim(_MODEL, beats, load, chan, cfg, build_policy(spec, scn), cyc).run())
    out["spec"] = spec
    gc.collect()                             # `Sim` và chính sách trỏ vòng vào nhau: trả bộ nhớ của lượt này trước lượt sau
    return out


def trace_digest(job: tuple) -> dict:
    """SHA-256 của ba trace của một seed (manifest trace, §18); số thực ghi bằng repr nên đúng từng bit."""
    scn, seed = job
    beats, load, chan = _traces(scn, seed)
    loop = [beats.period_ms, load.period_ms] if scn.holter else []
    text = json.dumps([beats.t_ms, beats.label, list(load.arrival_ms), list(load.service_ms), chan.slot_ms, chan.g, *loop])
    return {"seed": seed, "n_beats": len(beats.t_ms), "n_jobs": len(load.arrival_ms), "beats": beats.name,
            "load": load.name, "channel": chan.name, "sha256": hashlib.sha256(text.encode()).hexdigest()}


def load_property(job: tuple) -> dict:
    """Tính chất của tải K1 (§12) trên một seed dev: q lớn nhất của job nền, và số nhịp s0 trễ hạn của chính sách tham chiếu (§7.1)."""
    scn, seed, actions = job
    _, load, _ = _traces(scn, seed)
    q, free, starts = 0, 0.0, []
    for i, (t, v) in enumerate(zip(load.arrival_ms, load.service_ms)):
        starts.append(max(free, t))
        free = starts[-1] + v
        q = max(q, i + 1 - bisect.bisect_right(starts, t))           # job đang chờ ngay sau khi job i đến
    late = run_one((scn, ("static", "s0-raw", "base", scn.p_ref), seed, math.inf, actions))["n_late"]
    return {"seed": seed, "q_max": q, "n_s0_late": late, "ok": q >= Q_BURST and late >= 1}


class Pool:
    """Chạy song song; workers = 0 chạy tuần tự trong tiến trình hiện tại (dùng cho test)."""

    def __init__(self, lut_path: str | Path, dataset: str = "DS1_val", workers: int = 0, trace_set: str | Path | None = None,
                 cycles: str | Path | None = None):
        self.lut_path, self.dataset, self.workers = str(lut_path), dataset, workers
        self.trace_set = tracefiles.TraceSet.load(trace_set) if trace_set else None
        self.cycles = energy.Cycles.load(cycles) if cycles else None
        args = (self.lut_path, dataset, str(trace_set) if trace_set else None, str(cycles) if cycles else None)
        self._ex = None
        if workers > 0:
            pkg_root = str(Path(__file__).resolve().parents[1])
            os.environ["PYTHONPATH"] = pkg_root + os.pathsep + os.environ.get("PYTHONPATH", "")
            self._ex = ProcessPoolExecutor(workers, initializer=_init, initargs=args)
        else:
            _init(*args)

    def map(self, jobs: list[tuple], fn=run_one) -> list:
        if self._ex is None:
            return [fn(j) for j in jobs]
        return list(self._ex.map(fn, jobs, chunksize=max(1, len(jobs) // (self.workers * 8))))

    def close(self) -> None:
        if self._ex is not None:
            self._ex.shutdown()


# ---------------------------------------------------------------------- pin (§7.1)
def batteries(pool: Pool, scn: Scenario, seeds, actions) -> dict[int, float]:
    """b(0) = κ·N_arr·Ē_ref; Ē_ref của chính sách tham chiếu "s0 raw ở base, s10 theo G(0,25)", pin không giới hạn."""
    ref = ("static", "s0-raw", "base", scn.p_ref)
    out = pool.map([(scn, ref, s, math.inf, actions) for s in seeds])
    return {r["seed"]: scn.kappa * r["n_arr"] * (r["energy_uJ"] / r["n_arr"]) for r in out}


# ---------------------------------------------------------------------- luật chọn (hàm thuần, có test)
@dataclass
class Agg:
    spec: tuple
    n_ok_sum: int
    n_ok_mean: float
    e_mean: float
    y_ok: bool
    late_ok: bool
    runs: list = field(repr=False, default_factory=list)


def aggregate(runs: list[dict], p: Fraction) -> dict[tuple, Agg]:
    by: dict[tuple, list[dict]] = {}
    for r in runs:
        by.setdefault(r["spec"], []).append(r)
    out = {}
    for spec, rs in by.items():
        n = len(rs)
        out[spec] = Agg(spec, sum(r["n_ok"] for r in rs), sum(r["n_ok"] for r in rs) / n,
                        sum(r["e_per_beat"] for r in rs) / n,
                        all(r["local_frac"] >= float(p) - Y_TOL for r in rs),
                        all(r["late_frac"] <= LATE_CAP for r in rs), rs)
    return out


def best_static(aggs: list[Agg], model: lut_mod.Model, radio_order: list[str]) -> Agg:
    """N_ok lớn nhất, hòa thì Ē nhỏ hơn, rồi s nông hơn (§10.2); còn hòa: khung nhỏ hơn, thứ tự radio, r nhỏ hơn (K5: rồi n, `off`, khối)."""
    def key(g: Agg):
        _, a, c, r, *batch = g.spec
        act = model.actions[a]
        return (-g.n_ok_sum, g.e_mean, act.s, act.frame_B, radio_order.index(c), Fraction(r), batch)
    return min(aggs, key=key)


def choose_V(aggs: dict[float, Agg]) -> tuple[float | None, str]:
    """Luật §13 bước 1–3 trên các V đã chạy. Trả (V, lý do) hoặc (None, lý do) nếu không V nào qua bước 1."""
    ok = {V: g for V, g in aggs.items() if g.y_ok and g.late_ok}
    if not ok:
        return None, "không V nào thỏa Y và trễ hạn ≤ 5 % trên cả 10 seed dev (§13 bước 3)"
    top = max(g.n_ok_mean for g in ok.values())
    near = [V for V, g in ok.items() if g.n_ok_mean >= top * (1 - NOK_TIE)]
    V = min(near, key=lambda v: (ok[v].e_mean, v))
    return V, f"{len(ok)}/{len(aggs)} V qua bước 1; {len(near)} V cách N_ok lớn nhất ≤ 0,5 %"


def edge_extension(V: float, exps: list[float]) -> list[float]:
    """§13 bước 4: V ở mép lưới thì thêm 2 điểm (bước 0,5 theo log10) phía đó."""
    e = math.log10(V)
    if abs(e - min(exps)) < 1e-9:
        return [min(exps) - 0.5, min(exps) - 1.0]
    if abs(e - max(exps)) < 1e-9:
        return [max(exps) + 0.5, max(exps) + 1.0]
    return []


# ---------------------------------------------------------------------- chọn trên dev
def trace_set_ref(pool: Pool) -> dict | None:
    """Tên và SHA-256 của bộ trace thật đang dùng, ghi vào manifest và kế hoạch."""
    return pool.trace_set and {"name": pool.trace_set.name, "sha256": pool.trace_set.sha256}


def cycles_ref(pool: Pool) -> dict | None:
    """Tên và SHA-256 của bộ chu kỳ đo đang dùng làm năng lượng thật."""
    return pool.cycles and {"name": pool.cycles.name, "sha256": pool.cycles.sha256}


def check_cycles(pool: Pool, model: lut_mod.Model, scn: Scenario, actions) -> None:
    """Bộ chu kỳ phải là bộ đã dựng LUT và đủ mọi cấu hình dùng được, kiểm trước khi chạy."""
    if scn.energy != "lut":
        energy.need(pool.cycles is not None and pool.cycles.name == scn.energy, f"kịch bản cần bộ chu kỳ {scn.energy!r}")
        pool.cycles.check(model, actions)


def _runs(pool, scn, specs, seeds, bat, actions):
    return pool.map([(scn, sp, s, bat[s], actions) for sp in specs for s in seeds])


def select_V(pool, scn, seeds, bat, actions, make_spec, label: str) -> dict:
    exps = list(V_EXPONENTS)
    aggs: dict[float, Agg] = {}

    def run_exps(es):
        specs = {10.0 ** e: make_spec(10.0 ** e) for e in es}
        for g in aggregate(_runs(pool, scn, list(specs.values()), seeds, bat, actions), scn.p).values():
            V = next(v for v, sp in specs.items() if sp == g.spec)
            aggs[V] = g

    run_exps(exps)
    V, why = choose_V(aggs)
    extended = []
    if V is not None:
        extended = edge_extension(V, exps)
        if extended:
            run_exps(extended)
            V, why = choose_V(aggs)
            why += f"; mở thêm {['%g' % (10 ** e) for e in extended]} ở mép lưới (§13 bước 4)"
    table = [{"V": v, "n_ok_mean": g.n_ok_mean, "e_mean": g.e_mean, "y_ok": g.y_ok, "late_ok": g.late_ok,
              "late_max": max(r["late_frac"] for r in g.runs), "local_min": min(r["local_frac"] for r in g.runs)}
             for v, g in sorted(aggs.items())]
    return {"label": label, "V": V, "reason": why, "extended_exponents": extended, "table": table,
            "spec": None if V is None else aggs[V].spec}


def select_no_radio(pool, scn, seeds, bat, actions, radios, order, opts: tuple = ()) -> dict:
    """(c, V) của biến thể "không hành động radio", chọn bằng cùng luật §13 cho chính biến thể (§10.3)."""
    per_c = {c: select_V(pool, scn, seeds, bat, actions, lambda V, c=c: ("dpp", V, (("fixed_radio", c), *opts)),
                         f"no-radio[{c}]") for c in radios}
    feasible = {c: r for c, r in per_c.items() if r["V"] is not None}
    if not feasible:
        return {"radio": None, "V": None, "spec": None, "per_radio": per_c, "reason": "không (c, V) nào qua bước 1 của §13"}

    def row(c):
        return next(t for t in feasible[c]["table"] if t["V"] == feasible[c]["V"])
    top = max(row(c)["n_ok_mean"] for c in feasible)
    near = [c for c in feasible if row(c)["n_ok_mean"] >= top * (1 - NOK_TIE)]
    c_best = min(near, key=lambda c: (row(c)["e_mean"], feasible[c]["V"], order.index(c)))
    return {"radio": c_best, "V": feasible[c_best]["V"], "spec": feasible[c_best]["spec"], "per_radio": per_c}


def select_dev_k5(pool: Pool, model: lut_mod.Model, scn: Scenario, seeds=DEV_SEEDS, log=print) -> dict:
    """§13 cho K5 (v2.2). Trả manifest cùng dạng `select_dev`."""
    actions, f1_report = action_set(model, scn)
    connected = sorted(r for r, rad in model.radios.items() if rad.connected)
    send = [a for a in actions if model.actions[a].sends_data]
    s0 = [a for a in send if model.actions[a].s == 0]
    bat = batteries(pool, scn, seeds, actions)
    p, blocks = scn.p, [b for b in holter.BLOCKS if b and 0 < scn.p < 1]
    out: dict = {"scenario": {k: (str(v) if isinstance(v, Fraction) else v) for k, v in asdict(scn).items()},
                 "lut_id": model.lut_id, "lut_sha256": model.lut_sha256, "trace_set": trace_set_ref(pool), "energy_cycles": cycles_ref(pool), "dev_seeds": list(seeds),
                 "actions": list(actions), "utility_filter": f1_report, "b0_uJ": bat}

    def run(specs) -> list[Agg]:
        return list(aggregate(_runs(pool, scn, specs, seeds, bat, actions), p).values())

    def brief(g: Agg) -> dict:
        return {"spec": g.spec, "n_ok_mean": g.n_ok_mean, "e_mean": g.e_mean, "y_ok": g.y_ok, "late_ok": g.late_ok}

    # static-best: vét (s, m, c, n, giữ/`off`) ở r = p; rồi vét r và độ dài khối quanh tổ hợp tốt nhất
    grid = [("h-static", a, c, p, n, off, 0) for a in s0 for c in connected if model.usable(a, c) for n in holter.N_GRID for off in (False, True)]
    grid += [("h-static", a, c, p, 1, False, 0) for a in send if a not in s0 for c in connected if model.usable(a, c)]
    log(f"static-best K5: {len(grid)} tổ hợp × {len(seeds)} seed")
    aggs = run(grid)
    eo = best_static([g for g in aggs if model.actions[g.spec[1]].s == 0], model, connected)
    top = best_static(aggs, model, connected).spec
    more = [(*top[:3], r, *top[4:]) for r in P.r_grid(p) if r != p]
    more += [(*eo.spec[:3], r, eo.spec[4], False, b) for b in blocks for r in P.r_grid(p) if r < 1]
    aggs += run(more)
    sb = best_static(aggs, model, connected)
    _, _, c, _, n, off, _ = sb.spec
    out["static_best"] = {**brief(sb), "n_candidates": len(aggs), "top20": [brief(g) for g in sorted(aggs, key=lambda g: (-g.n_ok_sum, g.e_mean))[:20]]}
    out["edge_only"] = {**brief(eo), "n_candidates": len(grid)}
    base = (("radio", c), ("name", "neurosurgeon"), ("count", False))
    out["neurosurgeon"] = {"spec": ("h-adaptive", (*base, ("objective", "T")))}
    out["neurosurgeon_e"] = {"spec": ("h-adaptive", (("radio", c), ("name", "neurosurgeon-e"), ("count", False)))}
    out["greedy_count"] = {"spec": ("h-adaptive", (("radio", c), ("name", "greedy-count")))}
    h = min(run([("h-heur", eo.spec[1], c, r, n, off) for r in P.r_grid(p)]), key=lambda g: (-g.n_ok_sum, g.e_mean, Fraction(g.spec[3])))
    out["heuristic"] = brief(h)

    def pick(specs, tie, what: str) -> dict:
        """Bước 1–2 của §13: trong các ứng viên thỏa Y và trễ hạn trên mọi seed dev, N_ok trung bình lớn nhất, hòa thì `tie`."""
        gs = run(specs)
        ok = [g for g in gs if g.y_ok and g.late_ok]
        best = min(ok, key=lambda g: (-g.n_ok_sum, g.e_mean, tie(g.spec))) if ok else None
        return {"V": None, "spec": best and best.spec, "table": [brief(g) for g in sorted(gs, key=lambda g: -g.n_ok_sum)[:20]],
                "reason": f"{len(ok)}/{len(gs)} {what} thỏa Y và trễ hạn ≤ 5 % trên mọi seed dev"}

    log("DPP K5: chọn độ dài khối")
    out["dpp"] = pick([("h-adaptive", (("block", b),)) for b in (0, *blocks)], lambda sp: dict(sp[1])["block"], "độ dài khối")
    block = dict(out["dpp"]["spec"][1])["block"] if out["dpp"]["spec"] else 0
    out["dpp"]["block"] = block
    out["ablations"] = {}
    flags = {"two-cuts": ("two_cut", True), "no-q": ("q_zero", True), "no-channel": ("chan_nominal", True)}
    for role, _ in ABLATIONS:
        if role == "no-Z":
            backup = ("h-adaptive", (("block", block), ("objective", "VQ"), ("V", 1.0), ("name", role)))
            sel = select_V(pool, scn, seeds, bat, actions, lambda V: ("h-adaptive", (*backup[1][:2], ("V", V), backup[1][3])), role)
        else:                                               # fixed-budget: E_b = b(0)/N_rem = 0 như DPP nên trùng DPP (v2.2)
            backup = ("h-adaptive", (("block", block), *([flags[role]] if role in flags else []), ("name", role)))
            sel = pick([backup], str, "ứng viên")
        sel["meets_constraints_on_dev"] = sel["spec"] is not None
        if sel["spec"] is None:                             # §10.3: vẫn chạy với tham số của DPP (V = 1 cho no-Z) và đánh dấu
            sel["spec"] = backup
        out["ablations"][role] = sel
    log("không hành động radio K5: chọn (c, n, giữ/off)")
    fixed = [("h-adaptive", (("radio", c), ("fixed", (n, off)), ("name", "no-radio"))) for c in connected
             if any(model.usable(a, c) for a in s0) for n in range(1, holter.N_MAX + 1) for off in (False, True)]
    out["no_radio_action"] = pick(fixed, lambda sp: (connected.index(dict(sp[1])["radio"]), dict(sp[1])["fixed"]), "(c, n, giữ/off)")
    out["no_radio_action"]["radio"] = out["no_radio_action"]["spec"] and dict(out["no_radio_action"]["spec"][1])["radio"]
    none = {"V": None, "radio": None, "spec": None, "reason": "luật v2 không định nghĩa đủ K5 để chạy (v2.2)"}
    out["law_v2"] = {"dpp": none, "no_radio_action": none}
    return out


def select_dev(pool: Pool, model: lut_mod.Model, scn: Scenario, seeds=DEV_SEEDS, log=print) -> dict:
    check_cycles(pool, model, scn, action_set(model, scn)[0])
    if scn.holter:
        return select_dev_k5(pool, model, scn, seeds, log)
    actions, f1_report = action_set(model, scn)
    connected = sorted(r for r, rad in model.radios.items() if rad.connected)
    send = [a for a in actions if model.actions[a].sends_data]
    radios = [c for c in connected if model.usable("s0-raw", c)]
    bat = batteries(pool, scn, seeds, actions)
    out: dict = {"scenario": {k: (str(v) if isinstance(v, Fraction) else v) for k, v in asdict(scn).items()},
                 "lut_id": model.lut_id, "lut_sha256": model.lut_sha256, "trace_set": trace_set_ref(pool), "energy_cycles": cycles_ref(pool), "dev_seeds": list(seeds),
                 "actions": list(actions), "utility_filter": f1_report, "b0_uJ": bat}

    if scn.name == "K1":                                     # kiểm trên seed dev, không dùng để lọc seed eval (§12)
        rows = pool.map([(scn, s, actions) for s in seeds], load_property)
        out["k1_property"] = {"ok": all(r["ok"] for r in rows), "q_burst": Q_BURST, "seeds": rows}
        log(f"tính chất K1: {sum(r['ok'] for r in rows)}/{len(rows)} seed dev đạt")

    # static-best: vét (s, m) × c × r trên dev (§10.2)
    grid = P.r_grid(scn.p)
    specs = [("static", a, c, r) for a in send for c in radios if model.usable(a, c) for r in grid]
    log(f"static-best: {len(specs)} tổ hợp × {len(seeds)} seed")
    sb_aggs = aggregate(_runs(pool, scn, specs, seeds, bat, actions), scn.p)
    sb = best_static(list(sb_aggs.values()), model, connected)
    ranked = sorted(sb_aggs.values(), key=lambda g: (-g.n_ok_sum, g.e_mean))[:20]
    out["static_best"] = {"spec": sb.spec, "n_ok_mean": sb.n_ok_mean, "e_mean": sb.e_mean, "n_candidates": len(specs),
                          "top20": [{"spec": g.spec, "n_ok_mean": g.n_ok_mean, "e_mean": g.e_mean} for g in ranked]}
    sb_radio = sb.spec[2]

    # edge-only: s0, r = p; payload và trạng thái radio chọn cùng lúc bằng tiêu chí của static-best (§10.2)
    eo_cand = [g for g in sb_aggs.values() if model.actions[g.spec[1]].s == 0 and Fraction(g.spec[3]) == scn.p]
    eo_best = best_static(eo_cand, model, connected)
    out["edge_only"] = {"spec": eo_best.spec, "n_ok_mean": eo_best.n_ok_mean, "e_mean": eo_best.e_mean,
                        "n_candidates": len(eo_cand)}
    eo_action = eo_best.spec[1]

    # Neurosurgeon, Neurosurgeon-E, tham lam có bộ đếm: trạng thái radio của static-best
    out["neurosurgeon"] = {"spec": ("ns", sb_radio, "T")}
    out["neurosurgeon_e"] = {"spec": ("ns", sb_radio, "E")}
    out["greedy_count"] = {"spec": ("gc", sb_radio)}

    # heuristic: r_fill ∈ R_p chọn trên dev; payload của edge-only; radio của static-best
    h_specs = [("heur", eo_action, sb_radio, r) for r in grid]
    h_aggs = aggregate(_runs(pool, scn, h_specs, seeds, bat, actions), scn.p)
    h = min(h_aggs.values(), key=lambda g: (-g.n_ok_sum, g.e_mean, Fraction(g.spec[3])))
    out["heuristic"] = {"spec": h.spec, "n_ok_mean": h.n_ok_mean, "e_mean": h.e_mean}

    # DPP: chọn V (§13)
    log("DPP: chọn V")
    out["dpp"] = select_V(pool, scn, seeds, bat, actions, lambda V: ("dpp", V, ()), "dpp")

    # ablation: mỗi biến thể tự chọn V bằng luật §13; không V nào qua bước 1 thì dùng V của DPP và đánh dấu (§10.3)
    out["ablations"] = {}
    for role, flag in ABLATIONS:
        log(f"{role}: chọn V")
        sel = select_V(pool, scn, seeds, bat, actions, lambda V, f=flag: ("dpp", V, ((f, True),)), role)
        sel["meets_constraints_on_dev"] = sel["V"] is not None
        if sel["V"] is None and out["dpp"]["V"] is not None:
            sel["V"], sel["spec"] = out["dpp"]["V"], ("dpp", out["dpp"]["V"], ((flag, True),))
            sel["reason"] += "; dùng V của DPP, đánh dấu không đạt ràng buộc trên dev"
        out["ablations"][role] = sel

    log("không hành động radio: chọn (c, V)")
    out["no_radio_action"] = select_no_radio(pool, scn, seeds, bat, actions, radios, connected)

    # luật v2 (trước khi sửa): chọn lại tham số bằng cùng luật §13, chỉ để báo cả hai kết quả (§18)
    log("luật v2: chọn V và (c, V)")
    out["law_v2"] = {"dpp": select_V(pool, scn, seeds, bat, actions, lambda V: ("dpp", V, LAW_V2), "dpp-law-v2"),
                     "no_radio_action": select_no_radio(pool, scn, seeds, bat, actions, radios, connected, LAW_V2)}
    return out
