#!/usr/bin/env python3
"""Acceptance of the C controller on the PC (controller_spec.md 7.4, items 1, 3 and 4; the dongle is item 2).

    python -B device/scripts/test_week16_ctrl_host.py [--lut <lut.json>] [--seeds 1 2] [--n-beats 0] [--workers 8]

The simulator runs the float32 controller on dev traces and records what the controller saw and decided at every beat; the C
code, compiled with gcc, gets the same inputs with times rounded to whole milliseconds, as on the dongle, and keeps its own
state. PASS: at least 99.9 % of the beats have the same action and radio request in every run, the virtual queues stay within 1 %,
the count guard holds at every beat, a 32-bit clock wrap changes nothing, and the edge cases behave as specified.
"""
from __future__ import annotations

import argparse
import ctypes as ct
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
G5 = REPO / "experiments/g5_sim"
SRC = REPO / "device/week16/ctrl"
sys.path[:0] = [str(G5), str(Path(__file__).resolve().parent)]

import week16_ctrl_table as wct  # noqa: E402
from g5sim import lut, policies, runner, sim  # noqa: E402

LIMIT = 0.999
QUEUE_LIMIT = 0.01                      # both virtual queues, relative (absolute below 1): a wrong budget shows here before it changes a decision
CFLAGS = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-ffp-contract=off"]      # as in the firmware
OFF, LINKING, KEEP = 0xFE, 0xFD, 0xFF


class Cfg(ct.Structure):
    _fields_ = [("V", ct.c_float), ("D_ms", ct.c_float), ("p_num", ct.c_uint32), ("p_den", ct.c_uint32), ("start_ms", ct.c_uint32), ("horizon_ms", ct.c_uint32),
                ("b0_nJ", ct.c_int64), ("radio_mask", ct.c_uint16)]


class Obs(ct.Structure):
    _fields_ = [("tau_ms", ct.c_uint32), ("start_ms", ct.c_uint32), ("age_ms", ct.c_uint32), ("t_svc_ms", ct.c_float), ("q", ct.c_uint16), ("busy", ct.c_uint8),
                ("radio", ct.c_uint8), ("relinked", ct.c_uint8)]


class Res(ct.Structure):
    _fields_ = [("sent", ct.c_bool), ("goodput", ct.c_float)]


class Act(ct.Structure):
    _fields_ = [("action", ct.c_uint8), ("sends", ct.c_bool), ("e_uJ", ct.c_float)]


class Ctrl(ct.Structure):
    _fields_ = [("lut", ct.c_void_p), ("cfg", Cfg), ("b_nJ", ct.c_int64), ("n", ct.c_uint32), ("n_local", ct.c_uint32), ("tau0_ms", ct.c_uint32), ("tau_ms", ct.c_uint32),
                ("z", ct.c_float), ("qy", ct.c_float), ("eb", ct.c_float), ("r", ct.c_float), ("dbar", ct.c_float), ("e_pick", ct.c_float),
                ("last_conn", ct.c_uint8), ("n_unsent", ct.c_uint8), ("r_expired", ct.c_bool)]


def compile_dll(folder: Path, table: dict) -> Path:
    (folder / "ctrl_table.h").write_text(wct.text(table), encoding="utf-8", newline="\n")
    (folder / "shim.c").write_text('#include "ctrl_table.h"\n#define EXPORT __declspec(dllexport)\n'
                                   "EXPORT const ctrl_lut_t *shim_lut(void) { return &ctrl_lut; }\n"
                                   "EXPORT const char *shim_action(int i) { return ctrl_action_names[i]; }\n"
                                   "EXPORT const char *shim_radio(int i) { return ctrl_radio_names[i]; }\n"
                                   "EXPORT unsigned shim_size(void) { return sizeof(ctrl_t); }\n", encoding="utf-8", newline="\n")
    dll = folder / "ctrl.dll"
    gcc = shutil.which("gcc") or "C:/msys64/ucrt64/bin/gcc.exe"
    env = {**os.environ, "PATH": str(Path(gcc).parent) + os.pathsep + os.environ["PATH"]}
    subprocess.run([gcc, *CFLAGS, "-shared", "-Wl,--export-all-symbols", "-static-libgcc", f"-I{SRC}", f"-I{folder}", str(SRC / "ctrl.c"), str(folder / "shim.c"), "-o", str(dll), "-lm"],
                   check=True, env=env)
    return dll


class Lib:
    def __init__(self, dll: Path, table: dict):
        self.d, self.t = ct.CDLL(str(dll)), table
        self.d.shim_lut.restype, self.d.shim_size.restype = ct.c_void_p, ct.c_uint
        self.d.ctrl_select.restype, self.d.ctrl_epoch.restype = Act, ct.c_uint8
        self.d.ctrl_init.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p]
        self.d.ctrl_charge.argtypes = [ct.c_void_p, ct.c_float]
        self.states = [r[0] for r in table["radios"]]
        if self.d.shim_size() != ct.sizeof(Ctrl):
            raise SystemExit(f"ctrl_t is {self.d.shim_size()} B in C, {ct.sizeof(Ctrl)} B here")

    def start(self, V: float, D: float, p: Fraction, H: float, b0_uJ: float, t0: int = 0, mask: int = 0xFFFF) -> Ctrl:
        c = Ctrl()
        cfg = Cfg(V, D, p.numerator, p.denominator, t0, round(H), 0 if math.isinf(b0_uJ) else round(b0_uJ * 1000), mask)
        self.d.ctrl_init(ct.byref(c), self.d.shim_lut(), ct.byref(cfg))
        return c

    def radio(self, name: str) -> int:
        return {"off": OFF, "connecting": LINKING}.get(name) or self.states.index(name)


class Recorder(policies.DPP):
    """The float32 controller; keeps per beat the observation before the epoch decision, the one before the action, and both decisions."""

    def bind(self, s):
        super().bind(s)
        self.log, self.relinks, self.seen = [], 0, 0
        inner = s._set_connected

        def set_connected(radio, t):
            self.relinks += s.radio == "connecting"
            inner(radio, t)
        s._set_connected = set_connected

    def _obs(self, ctx):
        ev = ctx.ev
        return ctx.now, ev.age_ms, ev.t_svc, ev.q, ev.busy, ctx.radio

    def _open(self, ctx, target):
        self.pending = (self._obs(ctx), self.sim.b, self.relinks - self.seen, None if target == ctx.radio else target)
        self.seen = self.relinks

    def epoch(self, ctx):
        target = super().epoch(ctx)
        self._open(ctx, target)
        return target

    def early_exit(self, ctx):
        target = super().early_exit(ctx)
        self._open(ctx, target)
        return target

    def choose(self, ctx):
        if getattr(self, "pending", None) is None:
            self._open(ctx, None)
        self.cur = (ctx.tau, *self.pending, self._obs(ctx), self.sim.b)
        self.pending = None
        return super().choose(ctx)

    def update(self, ctx, a, sent, e_hat):
        rad = "off" if ctx.radio in ("off", "connecting") else ctx.radio
        g = self.sim.channel.at(ctx.now + self.sim._win_terms(a, rad)[0]) if sent else 1.0
        self.log.append((*self.cur, a, sent, g, float(self.Z), float(self.QY)))
        super().update(ctx, a, sent, e_hat)


def record(scn, seed: int, V: float, battery: float, actions):
    beats, load, chan = runner._traces(scn, seed)
    cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=actions)
    pol = Recorder(V, scn.p, float32=True)
    sim.Sim(runner._MODEL, beats, load, chan, cfg, pol, runner._cycles(scn)).run()
    t = beats.t_ms
    return pol.log, beats.period_ms or t[-1] + cfg.delta0_ms


def replay(lib: Lib, log: list, H: float, scn, V: float, battery: float, t0: int = 0) -> tuple[list, dict]:
    """Decisions of the C controller on recorded inputs. t0 shifts the clock (32-bit wrap)."""
    c = lib.start(V, scn.D, scn.p, H, battery, t0)
    ref, out, guard, worst = ct.byref(c), [], 0, 0.0
    d, ms = lib.d, lambda x: (round(x) + t0) & 0xFFFFFFFF      # noqa: E731
    nJ = lambda b: 0 if math.isinf(b) else round(b * 1000)      # noqa: E731
    for tau, o1, b, relinked, _, o2, b2, _, sent, g, z, qy in log:
        c.b_nJ = nJ(b)
        mk = lambda o, rl: Obs(ms(tau), ms(o[0]), round(o[1]), o[2], int(o[3]), int(o[4]), lib.radio(o[5]), rl)      # noqa: B023, E731
        want = d.ctrl_epoch(ref, ct.byref(mk(o1, int(relinked > 0))))
        worst = max(worst, abs(c.z - z) / max(1.0, z), abs(c.qy - qy) / max(1.0, qy))
        c.b_nJ = nJ(b2)                                                    # after a radio change
        act = d.ctrl_select(ref, ct.byref(mk(o2, 0)))
        out.append((want, act.action))
        d.ctrl_commit(ref, ct.byref(Res(sent, g)))
        guard += c.n_local < c.n * scn.p.numerator // scn.p.denominator
    return out, {"guard": guard, "worst_queue": worst}


def job(args) -> dict:
    lut_path, traces, cycles, dll, table, scn, seed, V, kappa, actions = args
    if runner._MODEL is None:
        runner._init(lut_path, "DS1_val", traces, cycles)
    lib = Lib(dll, table)
    beats, load, chan = runner._traces(scn, seed)
    ref = runner.run_one((scn, ("static", "s0-raw", "base", scn.p_ref), seed, math.inf, actions))
    battery = kappa * ref["energy_uJ"]
    log, H = record(scn, seed, V, battery, actions)
    got, info = replay(lib, log, H, scn, V, battery)
    wrapped, _ = replay(lib, log, H, scn, V, battery, 0xFFFFFFFF - round(log[len(log) // 2][0]))
    want = [(KEEP if r[4] is None else lib.radio(r[4]), lib.t["names"].index(r[7])) for r in log]
    diff = [i for i, (x, y) in enumerate(zip(got, want)) if x != y]
    return {"scenario": scn.name, "seed": seed, "V": V, "kappa": kappa, "n": len(log), "same": 1 - len(diff) / len(log), "epoch_diff": sum(got[i][0] != want[i][0] for i in diff),
            "radio_changes": sum(w[0] != KEEP for w in want), "off_beats": sum(r[5][5] in ("off", "connecting") for r in log), "wrap_same": wrapped == got, **info}


def edge_cases(lib: Lib) -> list[tuple[str, bool]]:
    d, base = lib.d, lib.states.index("base")
    names, p = lib.t["names"], Fraction(1, 4)
    local = next(i for i, a in enumerate(names) if a.startswith("s10"))

    def beat(c, tau, radio=base, q=0, svc=50.0, age=0, wait=0, sent=None, g=1.0, relinked=0):
        o = Obs(tau, tau + wait, age, svc, q, 0, radio, relinked)
        want = d.ctrl_epoch(ct.byref(c), ct.byref(o))
        act = d.ctrl_select(ct.byref(c), ct.byref(o))
        d.ctrl_commit(ct.byref(c), ct.byref(Res(act.sends if sent is None else sent, g)))
        return want, act

    def fresh(b0=7e7, p=p, V=1000.0):
        return lib.start(V, 500.0, p, 4.0e7, b0)
    out = []
    a, b = fresh(), fresh()
    same = all(beat(a, 800 * i, svc=0.0)[1].action == beat(b, 800 * i, svc=lib.t["scalars"]["t_svc_ms"])[1].action for i in range(200))
    out.append(("no edge status yet: nominal service time", same and a.z == b.z))
    c = fresh()
    beat(c, 0, sent=True, g=0.2)
    out.append(("r after one bad transmission: 0.7 + 0.3 x 0.2", abs(c.r - 0.76) < 1e-6))
    for i in range(1, 51):
        beat(c, 800 * i, sent=False)
    ok = c.r == 1.0 and c.r_expired
    beat(c, 41600, sent=True, g=0.3)
    out.append(("r expires after 50 unsent beats and the next sample replaces it", ok and abs(c.r - 0.3) < 1e-6))
    beat(c, 42400, relinked=1, sent=False)
    out.append(("r is 1 again after a reconnection", c.r == 1.0 and c.r_expired))
    c = fresh()
    c.b_nJ = 0
    beat(c, 0)
    out.append(("battery reads 0: half a step of 1 % of b(0)", abs(c.eb / (0.005 * 7e7 / (4.0e7 / 800)) - 1) < 1e-5))
    c = fresh()
    d.ctrl_epoch(ct.byref(c), ct.byref(Obs(0, 0, 0, 50.0, 0, 0, base, 0)))
    full = c.eb
    d.ctrl_charge(ct.byref(c), 100.0)
    d.ctrl_select(ct.byref(c), ct.byref(Obs(0, 0, 0, 50.0, 0, 0, base, 0)))
    out.append(("a radio change paid at the start of a block counts in its budget", abs(c.eb / full - 0.99) < 1e-6))
    c = fresh()
    _, act = beat(c, 0, q=1000)
    out.append(("long edge queue: local", act.action == local))
    _, act = beat(c, 800, wait=3000)
    fast = min((r[1] + (lib.t["t_curve"][base][7] if r[5] else 0), r[4]) for r in lib.t["rows"][lib.t["radios"][base][5]:][:lib.t["radios"][base][6]])
    out.append(("nothing meets the deadline: the fastest action", names[act.action].startswith("s0") and fast[0] < 384))
    for radio, name in ((LINKING, "reconnecting"), (OFF, "off")):
        c = fresh()
        out.append((f"{name}: local", all(beat(c, 800 * i, radio=radio)[1].action == local for i in range(5))))
    c = fresh()
    wants = [beat(c, 800 * i)[0] for i in range(101)]                       # the PHY change is never granted: the state stays base
    out.append(("refused change: asked again at the next epoch, never in between", wants[0] != KEEP and wants[50] == wants[0] and all(w == KEEP for i, w in enumerate(wants) if i % 50)))
    c = fresh()
    c.n, c.qy, c.last_conn, c.tau_ms = 7, 0.0, base, 5600 - 800
    out.append(("off, no backlog and a status older than 50 beats: reconnect", d.ctrl_epoch(ct.byref(c), ct.byref(Obs(5600, 5600, 60000, 50.0, 0, 0, OFF, 0))) == base))
    c = fresh(p=Fraction(1))
    out.append(("p = 1: every beat local", all(beat(c, 800 * i)[1].action == local for i in range(100))))
    c = fresh(b0=math.inf)
    beat(c, 0)
    out.append(("no battery limit: Z stays 0", c.z == 0.0 and math.isinf(c.eb)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lut", default=str(G5 / "luts/g5-early-r0/lut.json"))
    ap.add_argument("--trace-set", default=str(G5 / "traces/early-r0.json"))
    ap.add_argument("--energy-cycles", default=str(G5 / "cycles/early-r0.json"))
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2], choices=runner.DEV_SEEDS)
    ap.add_argument("--n-beats", type=int, default=0, help="0: the whole trace")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    t0 = time.time()
    runner._init(a.lut, "DS1_val", a.trace_set, a.energy_cycles)
    model = runner._MODEL
    k1 = runner.Scenario(name="K1", traces=runner._SET.name, energy=runner._CYCLES.name, n_beats=a.n_beats)
    from dataclasses import replace
    scns = [k1, replace(k1, name="K2", channel="away"), replace(k1, name="K3-phi0.35", phi=0.35)]
    actions = runner.action_set(model, k1)[0]
    table = wct.build(model, actions)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        dll = compile_dll(Path(folder), table)
        lib = Lib(dll, table)
        jobs = [(a.lut, a.trace_set, a.energy_cycles, dll, table, x, s, V, kappa, actions) for x in scns for s in a.seeds for V, kappa in ((1000.0, 1.0), (10.0, 0.7))]
        with ProcessPoolExecutor(a.workers) as pool:
            rows = list(pool.map(job, jobs))
        cases = edge_cases(lib)
    for r in rows:
        print(f"{r['scenario']:11s} seed {r['seed']} V {r['V']:g} kappa {r['kappa']}: {r['n']} beats, {100 * r['same']:.3f} % same, {r['epoch_diff']} different radio requests of {r['radio_changes']}, "
              f"queues within {r['worst_queue']:.1e}, {r['off_beats']} beats off or reconnecting, clock wrap {'same' if r['wrap_same'] else 'DIFFERENT'}, guard violations {r['guard']}")
    for name, ok in cases:
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    code = sum(1 for x in (SRC / "ctrl.c").read_text(encoding="utf-8").splitlines() if x.strip() and not x.strip().startswith(("/*", "*", "//")))
    ok = all(r["same"] >= LIMIT and r["worst_queue"] <= QUEUE_LIMIT and r["wrap_same"] and r["guard"] == 0 for r in rows) and all(x for _, x in cases) and code < 300 and ct.sizeof(Ctrl) < 512
    print(f"ctrl.c {code} code lines (< 300), ctrl_t {ct.sizeof(Ctrl)} B (< 512), table about {wct.flash_bytes(table)} B (< 4096); {time.time() - t0:.0f} s")
    print(f"{'PASS' if ok else 'FAIL'} test_week16_ctrl_host: {sum(r['n'] for r in rows)} beats, worst run {100 * min(r['same'] for r in rows):.3f} %")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
