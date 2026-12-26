#!/usr/bin/env python3
"""Acceptance of the C controller on the dongle (controller_spec.md 7.4, item 2): image device/week16/ctrl_test.

  device/host/.venv python -B device/scripts/week16_ctrl_lab.py --port COM7 --report-dir <build> --out <new dir>

Same runs and the same inputs as test_week16_ctrl_host.py (LUT of the image, dev seeds, K1, K2, K3-phi0.35). The C code on this
PC and on the dongle get the same bytes; PASS when every decision, predicted energy (float bits) and controller state is equal.
Also reports the CPU time per beat. USB power: no energy numbers. gcc on PATH or C:/msys64/ucrt64/bin.
"""
from __future__ import annotations

import argparse
import ctypes as ct
import hashlib
import json
import math
import struct
import sys
import tempfile
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_week16_ctrl_host as host  # noqa: E402
import week16_ctrl_table as wct  # noqa: E402

lut, runner, G5 = host.lut, host.runner, host.G5
MAGIC, MAX_BEATS, CPU_MHZ = 0xA5, 64, 64
CFG, OBS = "<ffIIIIqH", "IIfHBB"
BEAT = "<IB" + OBS + "q" + OBS + "qBf"
CHOICE = struct.Struct("<BBBf")
STATE, CYCLES = struct.Struct("<qIIIIffffffBBB"), struct.Struct("<6I")
SETS = ((1000.0, 1.0), (10.0, 0.7))          # V, kappa of the host test


def frame(kind: bytes, payload: bytes = b"") -> bytes:
    body = kind + struct.pack("<H", len(payload)) + payload
    return bytes([MAGIC]) + body + struct.pack("<I", zlib.crc32(body))


def run_on_pc(args) -> dict:
    """One simulated run: configuration, input batches and what the C code on this PC answers to each."""
    lut_path, traces, cycles, dll, table, scn, seed, V, kappa, actions = args
    if runner._MODEL is None:
        runner._init(lut_path, "DS1_val", traces, cycles)
    lib = host.Lib(dll, table)
    battery = kappa * runner.run_one((scn, ("static", "s0-raw", "base", scn.p_ref), seed, math.inf, actions))["energy_uJ"]
    log, H = host.record(scn, seed, V, battery, actions)
    c = lib.start(V, scn.D, scn.p, H, battery)
    f = c.cfg
    config = struct.pack(CFG, f.V, f.D_ms, f.p_num, f.p_den, f.start_ms, f.horizon_ms, f.b0_nJ, f.radio_mask)

    def nJ(b: float) -> int:
        return 0 if math.isinf(b) else round(b * 1000)

    def obs(o) -> tuple:
        return round(o[0]), round(o[1]), o[2], int(o[3]), int(o[4]), lib.radio(o[5])

    batches = []
    for at in range(0, len(log), MAX_BEATS):
        data, answer = [], []
        for tau, o1, b1, relinked, _, o2, b2, _, sent, g, _, _ in log[at:at + MAX_BEATS]:
            tau = round(tau)
            data.append(struct.pack(BEAT, tau, relinked > 0, *obs(o1), nJ(b1), *obs(o2), nJ(b2), sent, g))
            c.b_nJ = nJ(b1)
            want = lib.d.ctrl_epoch(ct.byref(c), ct.byref(host.Obs(tau, *obs(o1), int(relinked > 0))))
            c.b_nJ = nJ(b2)
            act = lib.d.ctrl_select(ct.byref(c), ct.byref(host.Obs(tau, *obs(o2), 0)))
            answer.append(CHOICE.pack(want, act.action, act.sends, act.e_uJ))
            lib.d.ctrl_commit(ct.byref(c), ct.byref(host.Res(sent, g)))
        state = STATE.pack(c.b_nJ, c.n, c.n_local, c.tau0_ms, c.tau_ms, c.z, c.qy, c.eb, c.r, c.dbar, c.e_pick, c.last_conn, c.n_unsent, c.r_expired)
        batches.append((b"".join(data), b"".join(answer), state))
    return {"name": f"{scn.name} seed {seed} V {V:g} kappa {kappa}", "beats": len(log), "config": config, "batches": batches}


class Dongle:
    def __init__(self, port: str):
        import serial
        self.s = serial.Serial(port, 115200, timeout=5)
        self.s.dtr = True
        time.sleep(0.3)
        self.s.reset_input_buffer()

    def ask(self, kind: bytes, payload: bytes = b"") -> bytes:
        self.s.write(frame(kind, payload))
        head = self.s.read(4)
        if len(head) != 4 or head[0] != MAGIC:
            raise SystemExit(f"no answer to {kind}: {head!r}")
        length = head[2] | head[3] << 8
        rest = self.s.read(length + 4)
        if len(rest) != length + 4 or struct.unpack("<I", rest[-4:])[0] != zlib.crc32(head[1:] + rest[:-4]) or head[1:2] != kind:
            raise SystemExit(f"bad answer to {kind}: type {head[1:2]}, {len(rest)} of {length + 4} B")
        return rest[:-4]


def replay(dongle: Dongle, run: dict) -> dict:
    dongle.ask(b"I", run["config"])
    out = {"name": run["name"], "beats": run["beats"], "different_choices": 0, "different_states": 0, "first_difference": None}
    total = [0] * 6
    for k, (data, want, state) in enumerate(run["batches"]):
        got = dongle.ask(b"B", data)
        choice, got_state, spent = got[:len(want)], got[len(want):len(want) + STATE.size], CYCLES.unpack(got[len(want) + STATE.size:])
        wrong = [i for i in range(0, len(want), CHOICE.size) if choice[i:i + CHOICE.size] != want[i:i + CHOICE.size]]
        out["different_choices"] += len(wrong)
        out["different_states"] += got_state != state
        if (wrong or got_state != state) and out["first_difference"] is None:
            i = wrong[0] if wrong else 0
            out["first_difference"] = {"beat": k * MAX_BEATS + i // CHOICE.size, "dongle": CHOICE.unpack(choice[i:i + CHOICE.size]),
                                       "pc": CHOICE.unpack(want[i:i + CHOICE.size]), "state_dongle": got_state.hex(), "state_pc": state.hex()}
        total = [max(a, b) if j in (2, 5) else a + b for j, (a, b) in enumerate(zip(total, spent))]
    out["cycles"] = dict(zip(("beat_n", "beat_sum", "beat_max", "epoch_n", "epoch_sum", "epoch_max"), total))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", required=True)
    ap.add_argument("--report-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--trace-set", default=str(G5 / "traces/early-r0.json"))
    ap.add_argument("--energy-cycles", default=str(G5 / "cycles/early-r0.json"))
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2], choices=runner.DEV_SEEDS)
    ap.add_argument("--n-beats", type=int, default=0, help="0: the whole trace")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    started, t0 = datetime.now(timezone.utc).isoformat(), time.time()
    source = json.loads((a.report_dir / "source.json").read_text(encoding="utf-8-sig"))
    check = json.loads((a.report_dir / "week16_build_check.json").read_text(encoding="utf-8"))
    if check["status"] != "PASS" or check["build_id"] != source["build_id"]:
        raise SystemExit("the image has no PASS build check")
    if a.out.exists():
        raise SystemExit(f"{a.out} exists: use a new directory")
    lut_path = source["lut"]
    runner._init(lut_path, "DS1_val", a.trace_set, a.energy_cycles)
    model = runner._MODEL
    k1 = runner.Scenario(name="K1", traces=runner._SET.name, energy=runner._CYCLES.name, n_beats=a.n_beats)
    scenarios = [k1, replace(k1, name="K2", channel="away"), replace(k1, name="K3-phi0.35", phi=0.35)]
    actions = runner.action_set(model, k1)[0]
    table = wct.build(model, actions)
    table_sha = hashlib.sha256(wct.text(table).encode("utf-8")).hexdigest()
    if table_sha != source["table_sha256"]:
        raise SystemExit("the table of the image is not the one of this LUT and code")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        dll = host.compile_dll(Path(folder), table)
        jobs = [(lut_path, a.trace_set, a.energy_cycles, dll, table, x, s, V, kappa, actions) for x in scenarios for s in a.seeds for V, kappa in SETS]
        with ProcessPoolExecutor(a.workers) as pool:
            runs = list(pool.map(run_on_pc, jobs))
    print(f"inputs of {len(runs)} runs ready, {sum(r['beats'] for r in runs)} beats, {time.time() - t0:.0f} s", flush=True)
    dongle, t1 = Dongle(a.port), time.time()
    identity = dongle.ask(b"Q").decode("ascii")
    rows = [replay(dongle, r) for r in runs]
    cycles = {k: (max if k.endswith("max") else sum)(r["cycles"][k] for r in rows) for k in rows[0]["cycles"]}
    beats = cycles["beat_n"] + cycles["epoch_n"]
    checks = {
        "image_is_the_checked_build": identity == f"WEEK16_BUILD_ID={source['build_id']} table_sha256={table_sha} lut={table['lut_id']}",
        "every_beat_replayed": beats == sum(r["beats"] for r in runs) > 0,
        "decisions_and_energies_equal": all(r["different_choices"] == 0 for r in rows),
        "states_equal": all(r["different_states"] == 0 for r in rows),
    }
    us = {"beat_mean": cycles["beat_sum"] / max(cycles["beat_n"], 1) / CPU_MHZ, "beat_max": cycles["beat_max"] / CPU_MHZ,
          "epoch_mean": cycles["epoch_sum"] / max(cycles["epoch_n"], 1) / CPU_MHZ, "epoch_max": cycles["epoch_max"] / CPU_MHZ,
          "mean_over_all_beats": (cycles["beat_sum"] + cycles["epoch_sum"]) / max(beats, 1) / CPU_MHZ}
    report = {"schema": "week16-ctrl-replay/1", "status": "PASS" if all(checks.values()) else "FAIL", "scope": "laptop USB power: no energy numbers",
              "started_utc": started, "command": sys.argv, "build_id": source["build_id"], "lut_sha256": source["lut_sha256"], "table_sha256": table_sha,
              "trace_set_sha256": hashlib.sha256(Path(a.trace_set).read_bytes()).hexdigest(), "checks": checks, "beats": beats, "cpu_us": us,
              "cycles": cycles, "replay_s": time.time() - t1, "runs": rows,
              "input_sha256": {r["name"]: hashlib.sha256(r["config"] + b"".join(b[0] for b in r["batches"])).hexdigest() for r in runs}}
    a.out.mkdir(parents=True)
    (a.out / "check_ctrl.json").write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    for r in rows:
        if r["first_difference"]:
            print(f"{r['name']}: {r['different_choices']} choices and {r['different_states']} batch states differ, first {r['first_difference']}")
    print(f"CPU per beat: {us['beat_mean']:.1f} us (max {us['beat_max']:.1f}); on a radio epoch beat {us['epoch_mean']:.1f} us (max {us['epoch_max']:.1f}); "
          f"mean {us['mean_over_all_beats']:.1f} us")
    print(f"RESULT: {report['status']} {beats} beats in {report['replay_s']:.0f} s -> {a.out}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
