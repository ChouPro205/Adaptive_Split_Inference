#!/usr/bin/env python3
"""Host test of week16_labc_ppk2.py on made-up traces: every op of the four plans with known currents, spaced 6 ms apart
instead of 800 ms. The energies must come back, and each kind of damage must be found where it was put. Then a whole bench
session at its real timing goes through the checks of a session.

    device/host/.venv python -B device/scripts/test_week16_labc_ppk2_host.py
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week16_labc_ppk2 as lab  # noqa: E402

ep, plan, CH = lab.ep, lab.plan, lab.CH
IDLE_UA, VOLT = 25.0, 5.0
# phase -> (ms, uA); the head of each action differs, so a swap of two entries shows
CTRL = ("ctrl", 0.2, 3000.0)
HEAD_MS = {a: 2.0 + i for i, a in enumerate(range(len(plan.ACTIONS)))}
HEAD_UA = {a: 3000.0 + 100 * a for a in range(len(plan.ACTIONS))}
ENC, TX, WAIT, LINK = ("link", 0.7, 2900.0), ("tx", 3.0, 5000.0), ("wait", 8.0, 800.0), ("link", 30.0, 900.0)


def phases(e, refused: bool, skipped: bool) -> list:
    """(marker or None, ms, uA) of one entry, without the gap to the next."""
    if e.op == plan.IDLE:
        return [CTRL, (None, 40.0, IDLE_UA)]
    if e.op in (plan.STATE, plan.RADIO, plan.SECURE):
        return [CTRL, LINK] + ([(None, 1.0, 3000.0), ("ctrl", 1.0, 3000.0)] * 5 if refused else [])
    if e.op == plan.ENC:
        return [CTRL, ("link", 0.7 * (1 + e.value // 25), 2900.0)]
    if skipped:
        return [CTRL]
    out = [CTRL, ("dev", HEAD_MS[e.arg], HEAD_UA[e.arg])]
    if e.op == plan.BEAT and e.arg < plan.S10_FP32:
        out += ([ENC] if e.arg == plan.S0_RICE else []) + [TX, WAIT]
    return out


def make(session: str, refuse: int | None = None, status_at: int | None = None, damage=None) -> tuple[ep.Trace, list, list]:
    """Trace, plan and the true energy (uJ) per phase of every entry."""
    entries, truth, current, bits = plan.session(session), [], [], []

    def add(marker, ms, ua) -> float:
        n = round(ms * 100)
        current.append(np.full(n, ua))
        bits.append(np.full(n, 0 if marker is None else 1 << CH[marker], np.uint8))
        return VOLT * n * ua * ep.DT_S

    add(None, 100.0, IDLE_UA)
    for name in ("dev", "link", "tx", "wait", "ctrl"):
        add(name, 200.0, 2500.0)
    selftest_end = sum(x.size for x in current)
    add(None, 50.0, IDLE_UA)
    visit = False
    for e in entries:
        refused = e.op == plan.STATE and e.state == refuse
        visit = refused if e.op in (plan.STATE, plan.RADIO) else visit
        want = dict.fromkeys(CH, 0.0)
        parts = phases(e, refused, visit and e.op == plan.BEAT)
        parts = damage(e, parts) if damage else parts
        for marker, ms, ua in parts[:2] if refused else parts:
            energy = add(marker, ms, ua)
            if marker:
                want[marker] += energy
        for part in parts[2:] if refused else ():
            add(*part)
        if e.op == plan.IDLE and e.index == status_at:
            for _ in range(3):
                add("link", 0.1, 3000.0)
                add(None, 5.0, IDLE_UA)
        truth.append(want)
        add(None, 6.0, IDLE_UA)
    add(None, 100.0, IDLE_UA)
    trace = ep.Trace(np.concatenate(current), np.concatenate(bits), 1000 * VOLT, "made up", None, {})
    return trace, entries, truth + [selftest_end]


def run(session: str, **kwargs) -> tuple[list, int, list]:
    trace, entries, truth = make(session, **kwargs)
    selftest = ep.selftest_check(trace, {"dev": 0, "prot": 1, "tx": 2, "wait": 3, "ctrl": 4})
    assert selftest["pass"] and selftest["end_sample"] == truth[-1], session
    rows, extra = lab.segment(trace, selftest["end_sample"], entries)
    return rows, extra, truth[:-1]


def bench_session(spoil=None) -> dict:
    """analyze() on a bench capture of about 340 s: 15 s off, the plan with its 800 ms slots, 30 s off."""
    pieces = [(None, 500.0, 0.0)] + [(None, 100.0, IDLE_UA)] + [(n, 200.0, 2500.0) for n in ("dev", "link", "tx", "wait", "ctrl")] + [(None, 15000.0, IDLE_UA)]
    for e in plan.session("bench"):
        parts = [CTRL, (None, float(e.value), IDLE_UA)] if e.op == plan.IDLE else phases(e, False, False)
        pieces += parts + ([] if e.op == plan.IDLE else [(None, 800.0 - sum(p[1] for p in parts), IDLE_UA)])
    pieces += [(None, 30000.0, IDLE_UA), (None, 200.0, 0.0)]
    size = [round(ms * 100) for _, ms, _ in pieces]
    current = np.repeat([ua for *_, ua in pieces], size).astype(np.float64)
    bits = np.repeat(np.array([0 if m is None else 1 << CH[m] for m, *_ in pieces], np.uint8), size)
    info = {"counter": {"discontinuities": 0}, "capture": {"dut_on_rate_deviation_pct": 0.0, "reader_error": None}, "dut_power_off_sample": current.size - 20_000}
    trace = ep.Trace(current, bits, 5000.0, "made up", None, info)
    if spoil:
        spoil(trace)
    real, lab.w9p.load_raw_chunked = lab.w9p.load_raw_chunked, lambda _: trace
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            (Path(tmp) / "ppk2").mkdir()
            (Path(tmp) / "ppk2/capture.json").write_text('{"status": "PASS"}', encoding="utf-8")
            lab.analyze(Path(tmp), {"session": "bench", "ac_power": {"ok": True}, "image": {"build_id": "test"}})
            return json.loads((Path(tmp) / "summary.json").read_text(encoding="utf-8"))
    finally:
        lab.w9p.load_raw_chunked = real


def failed(summary: dict) -> list:
    return [k for k, ok in summary["checks"].items() if not ok]


def main() -> int:
    count = 0
    for session, refuse in (("bench", None), ("c1", None), ("c2", None), ("c2", plan.CODED), ("c3", None)):
        idle = next(e.index for e in plan.session(session) if e.op == plan.IDLE)
        rows, extra, truth = run(session, refuse=refuse, status_at=idle)
        assert extra == 0 and not any(r["errors"] for r in rows), (session, next((r for r in rows if r["errors"]), extra))
        for r, e, want in zip(rows, plan.session(session), truth, strict=True):
            skipped = refuse is not None and e.op == plan.BEAT and e.state == refuse
            assert r["result"] == ("REFUSED" if e.op == plan.STATE and e.state == refuse else "SKIPPED" if skipped else "OK"), (session, e)
            assert all(abs(r[f"E_{n}_uJ"] - v) < 1e-6 * max(v, 1) for n, v in want.items() if not (n == "link" and e.op == plan.IDLE)), (session, e, want)
            assert r["status_pulses"] == (3 if e.index == idle else 0), (session, e)
            count += 1
    rows, _, truth = run("bench")
    table = lab.bench_tables(rows, VOLT * IDLE_UA / 1000)
    for a, name in enumerate(plan.ACTIONS):
        if name in table["heads"]:
            h = table["heads"][name]
            assert abs(h["E_dev_gross_uJ"]["mean"] - VOLT * HEAD_UA[a] * HEAD_MS[a] / 1000) < 1e-6 and h["E_dev_gross_uJ"]["n"] == 50, name
            assert abs(h["E_dev_gross_uJ"]["mean"] - h["E_dev_net_uJ"]["mean"] - VOLT * IDLE_UA * HEAD_MS[a] / 1000) < 1e-6, name
    assert set(table["heads"]) == {"s0-raw", "s2-int8", "s10-fp32", "s10-int8"} and set(table["rice_encode_per_beat"]) == {"1", "100"}

    # Damage: one entry each; the segmentation must flag that entry and no earlier one.
    heads = [e.index for e in plan.session("bench") if e.op == plan.HEAD]
    beat = next(e.index for e in plan.session("c2") if e.op == plan.BEAT and e.arg == plan.S0_RICE)
    cases = [("bench", heads[7], lambda p: p[:1], "dev:0"), ("bench", heads[7], lambda p: p + [(None, 0.05, 3000.0), p[1]], "dev:2"),
             ("bench", heads[7], lambda p: p + [("tx", 1.0, 5000.0)], "tx:1"), ("bench", heads[7], lambda p: [p[0], (None, 3.0, 3000.0), p[1]], "gap_over_3pct"),
             ("c2", beat, lambda p: [p[0], p[1], p[3], p[4]], "link:0"), ("c2", beat, lambda p: [p[0], p[1], p[2], p[4], p[3]], "order")]
    for session, index, change, error in cases:
        rows, _, _ = run(session, damage=lambda e, p, i=index, f=change: f(p) if e.index == i else p)
        assert [r["index"] for r in rows if r["errors"]] == [index] and error in rows[index]["errors"], (session, index, error, rows[index]["errors"])
    rows, extra, _ = run("bench", damage=lambda e, p: p + [(None, 1.0, 25.0), ("ctrl", 0.2, 3000.0)] if e.index == heads[7] else p)
    assert extra == 1 and any(r["errors"] for r in rows)                      # a pulse too many
    trace, entries, truth = make("bench")
    rows, extra = lab.segment(ep.Trace(trace.current_ua[:-200_000], trace.bits[:-200_000], 5000.0, "cut"), truth[-1], entries)
    assert rows[-1]["result"] == "MISSING"                                    # the capture stopped early

    good = bench_session()
    assert good["status"] == "PASS" and abs(good["I_idle_uA"] - IDLE_UA) < 1e-6 and good["heads"]["s10-int8"]["E_dev_gross_uJ"]["n"] == 50, failed(good)

    def radio(trace):                                                         # 2 ms at 6 mA in the first off window
        trace.current_ua[500_000:500_200] = 6000.0

    def late_radio(trace):                                                    # and after the plan, twice
        trace.current_ua[-1_000_000:-999_800] = trace.current_ua[-900_000:-899_800] = 6000.0

    def stray(trace):
        trace.bits[700_000:700_010] |= 1 << 6

    for spoil, check in ((radio, "radio_off_windows_quiet"), (late_radio, "off_after_the_plan"), (stray, "unused_channels_low")):
        assert failed(bench_session(spoil)) == [check], check
    print(f"PASS test_week16_labc_ppk2_host: {count} entries of the four plans give back their energies; {len(cases) + 5} kinds of damage found; a bench session passes its checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
