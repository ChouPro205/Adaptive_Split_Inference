#!/usr/bin/env python3
"""Host test of week16_labc_radio.py: parts of the plans c1, c2, c3 at their real timing, on a made-up connection whose events
come every k (1 + L) and never stop. The tables must give back the currents put in: P_conn, C, the 800 ms slot, a status
packet, encryption, the cost of a change of state.

    device/host/.venv python -B device/scripts/test_week16_labc_radio_host.py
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
import week16_labc_radio as radio  # noqa: E402

ep, plan, CH = lab.ep, lab.plan, lab.CH
V, OFF_UA, IDLE_UA, EVENT_UA, EVENT_MS = 5.0, 25.0, 30.0, 5000.0, 1.0
ENC_EVENT_UA = 6000.0                                              # an encrypted event costs more
HEAD = {plan.S0_RAW: (0.6, 3000.0), plan.S0_RICE: (0.6, 3000.0), plan.S2: (37.0, 3100.0), plan.S10_FP32: (378.0, 3300.0), plan.S10_INT8: (225.0, 3400.0)}
TX, WAIT, ENC = (2.0, 4000.0), (60.0, 100.0), (0.7, 2900.0)
SWITCH = {0: (50.0, 900.0), 1: (400.0, 700.0), 2: (300.0, 800.0), 3: (500.0, 1000.0)}
STATUS_UA, STATUS_MS = 3000.0, 0.2


def make(entries: list, refuse=(), status=(), boot_s: float = 1.0, post_s: float = 1.0, lose: int | None = None) -> tuple[ep.Trace, int]:
    """Currents above the connection per phase, on top of a connection of the state in force. status = (first s, last s) after
    the start of an IDLE row with a value of 60 s: one packet every 500 ms. The connection ends 0.5 s after the last entry.
    refuse: indexes of STATE or SECURE entries; lose: the connection (and its encryption) ends right after this BEAT."""
    pieces, t = [], 0.0                                            # (start ms, ms, marker, uA)
    spans = [(0.0, plan.BASE, False, False)]                       # (from ms, state, connected, encrypted)

    def add(marker, ms, ua):
        nonlocal t
        pieces.append((t, ms, marker, ua))
        t += ms

    add(None, 100.0, 0.0)
    for n in ("dev", "link", "tx", "wait", "ctrl"):
        add(n, 200.0, 2500.0)
    selftest_end = t
    add(None, 1000.0 * boot_s, 0.0)
    slot, visit, connected, secure, state = None, False, False, False, plan.BASE
    wanted = False                                                 # encryption asked for by the plan
    for e in entries:
        if e.op in (plan.BEAT, plan.HEAD):
            slot = t if slot is None else slot
            while slot < t:
                slot += plan.SLOT_MS
            t = slot + (e.value / 10 if e.op == plan.BEAT else 0)
            slot += plan.SLOT_MS
        else:
            slot = None
            add(None, 0.1, 3000.0)                                 # k_busy_wait() of the firmware
        add("ctrl", 0.2, 3000.0)
        if e.op == plan.IDLE:
            for lo, hi in status if e.value == 60000 else ():
                for i in range(int(2 * (hi - lo))):
                    pieces.append((t + 1000 * lo + 500 * i, STATUS_MS, "link", STATUS_UA))
            t += e.value
        elif e.op in (plan.STATE, plan.RADIO, plan.SECURE):
            refused = e.index in refuse
            visit = refused if e.op != plan.SECURE else visit
            wanted = e.op == plan.SECURE or (wanted and e.op == plan.STATE)
            add("link", *SWITCH[e.state])
            if refused:
                for _ in range(5):
                    add(None, 1.0, 3000.0)
                    add("ctrl", 1.0, 3000.0)
            else:
                connected = bool(e.arg) if e.op == plan.RADIO else connected
                secure = e.op == plan.SECURE or (secure and e.op == plan.STATE)
                state = e.state
            spans.append((t, state, connected, secure))
            t += 2000.0 if e.op != plan.RADIO or e.arg else 0.0
        elif not (e.op == plan.BEAT and (visit or (wanted and not secure))):
            add("dev", *HEAD[e.arg])
            if e.op == plan.BEAT and e.arg < plan.S10_FP32:
                if e.arg == plan.S0_RICE:
                    add("link", *ENC)
                add("tx", *TX)
                add("wait", *WAIT)
            if e.index == lose:
                visit, secure = True, False
                spans.append((t, state, True, False))
    spans.append((t + 500.0, plan.BASE, False, False))
    t += 1000.0 * post_s
    n = round(100 * t)
    current, bits = np.zeros(n, np.float32), np.zeros(n, np.uint8)
    for (a, s, on, enc), b in zip(spans, [x[0] for x in spans[1:]] + [t]):
        lo, hi = round(100 * a), round(100 * b)
        current[lo:hi] = IDLE_UA if on else OFF_UA
        if on:
            k = plan.k_eff(s) * 10
            phase = np.arange(lo, hi) % k
            current[lo:hi][phase < 100 * EVENT_MS] += ENC_EVENT_UA if enc else EVENT_UA
    for a, ms, marker, ua in pieces:
        lo, hi = round(100 * a), round(100 * (a + ms))
        current[lo:hi] += ua
        if marker:
            bits[lo:hi] |= 1 << CH[marker]
    info = {"counter": {"discontinuities": 0}, "capture": {"dut_on_rate_deviation_pct": 0.0, "reader_error": None}, "dut_power_off_sample": n}
    return ep.Trace(current, bits, 1000 * V, "made up", None, info), round(100 * selftest_end)


def run(entries: list, **kwargs) -> tuple[dict, list]:
    trace, after = make(entries, **kwargs)
    rows, extra = lab.segment(trace, after, entries)
    assert extra == 0 and not any(r["errors"] for r in rows), next((r for r in rows if r["errors"]), extra)
    return radio.tables(trace, rows), rows


def whole_session(session: str) -> dict:
    """analyze() on a whole capture of a session."""
    trace, _ = make(plan.session(session), status=((5, 20), (35, 50)) if session == "c1" else (), boot_s=15, post_s=30)
    real, lab.w9p.load_raw_chunked = lab.w9p.load_raw_chunked, lambda _: trace
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            (Path(tmp) / "ppk2").mkdir()
            (Path(tmp) / "ppk2/capture.json").write_text('{"status": "PASS"}', encoding="utf-8")
            lab.analyze(Path(tmp), {"session": session, "ac_power": {"ok": True}, "image": {"build_id": "test"}})
            return json.loads((Path(tmp) / "summary.json").read_text(encoding="utf-8"))
    finally:
        lab.w9p.load_raw_chunked = real


def p_conn(state: int, event_ua: float = EVENT_UA) -> float:
    return V * (IDLE_UA + event_ua * EVENT_MS / (plan.k_eff(state) / 10)) / 1000


def near(got: float, want: float, rel: float, what) -> None:
    assert abs(got - want) <= rel * abs(want), (what, got, want)


def main() -> int:
    c2 = plan.session("c2")
    cut = [i for i, e in enumerate(c2) if e.op == plan.STATE][12]            # three rounds of the four states
    out, _ = run(c2[:cut])
    extra = {a: V * (HEAD[a][0] * HEAD[a][1] + 0.2 * 3000) / 1000 for a in HEAD}
    c_true = V * (TX[0] * TX[1] + WAIT[0] * WAIT[1]) / 1000
    for s, state in enumerate(plan.STATE_IDS):
        conn = out["P_conn"][state]
        assert conn["interval_ok"], (state, conn)
        near(conn["P_conn_gross_mW"], p_conn(s), 0.005, ("P_conn", state))
        for a, name in enumerate(plan.ACTIONS):
            cell = out["cells"].get(f"{state}/{name}")
            assert (cell is None) == (a == plan.S2), (state, name)
            if cell is None:
                continue
            assert cell["n"] == 15 and not cell["enough"]
            sends = a < plan.S10_FP32
            beat = extra[a] + (c_true if sends else 0) + (V * ENC[0] * ENC[1] / 1000 if a == plan.S0_RICE else 0) + p_conn(s) * plan.SLOT_MS
            near(cell["E_beat_uJ"]["mean"], beat, 0.02, ("E_beat", state, name))
            assert cell["E_beat_uJ"]["n"] in range(9, 16)
            if sends:                                              # the phase of the events in 62 ms averages out only slowly: the plan spreads it
                assert abs(cell["C_uJ"]["mean"] - c_true) < 0.5 * V * EVENT_UA * EVENT_MS / 1000, (state, name, cell["C_uJ"]["mean"], c_true)
                near(cell["t_tx_ms"]["mean"], TX[0], 1e-3, "t_tx")
        sw = out["procedures"][f"STATE {state}"]
        assert sw["granted"] == 3 and sw["refused"] == 0 and abs(sw["t_ms"]["mean"] - SWITCH[s][0]) < 0.02, sw
    assert out["procedures"]["RADIO on"]["granted"] == 1 and out["procedures"]["STATE base"]["each"][0]["from"] == "base"

    coded = [e.index for e in c2[:cut] if e.op == plan.STATE and e.state == plan.CODED]
    refused, rows = run(c2[:cut], refuse=coded)
    assert refused["procedures"]["STATE coded-k30"]["refused"] == 3 and not any(k.startswith("coded") for k in refused["cells"])
    assert "coded-k30" not in refused["P_conn"] and refused["cells"]["base/s0-raw"]["n"] == 15

    c1 = plan.session("c1")
    first = next(e.index for e in c1 if e.op == plan.IDLE and e.value == 60000)
    idle = [e for e in c1 if e.index in (first - 1, first, first + 1)]        # STATE base, two minutes idle
    heads = [e for e in c1[1:12] if e.op == plan.HEAD]
    start = [next(e for e in c1 if e.op == plan.RADIO and e.arg)]
    out, _ = run(heads + start + idle, status=((5, 20), (35, 50)))
    st = out["edge_status"]["base"]
    near(st["E_per_packet_uJ"], V * STATUS_MS * STATUS_UA / 1000, 0.02, "status packet")
    assert abs(st["period_s"] - 0.5) < 1e-6 and st["P_on_mW"]["n"] == 4 and st["packets"] == 120, st
    near(out["P_conn"]["base"]["P_conn_gross_mW"], p_conn(plan.BASE), 0.005, "P_conn without packets")
    assert {k.split("/")[0] for k in out["cells"]} == {"off"} and "C_uJ" not in out["cells"]["off/s2-int8"]

    c3 = plan.session("c3")
    out, _ = run(c3[:76])                                         # a plain and an encrypted connection
    for s, state in ((plan.BASE, "base"), (plan.K100, "k100")):
        near(out["encryption"]["dP_conn_mW"][state], p_conn(s, ENC_EVENT_UA) - p_conn(s), 0.02, ("dP", state))
        d = out["encryption"]["dC_uJ"][f"{state}/s0-raw"]
        assert d["n"] == [8, 8] and abs(d["mean"]) < 4 * V, d
    assert set(out["cells"]) == {f"{s}{e}/{a}" for s in ("base", "k100") for e in ("", "+enc") for a in ("s0-raw", "s2-int8")}

    # Encryption refused, then lost in the middle of the second visit of another connection: no beat of an unencrypted link may
    # enter a "+enc" cell, nor its quiet time a "+enc" P_conn.
    secure = [e.index for e in c3 if e.op == plan.SECURE][:2]
    refused, rows = run(c3[:76], refuse=secure[:1])
    assert not any("+enc" in k for k in (*refused["cells"], *refused["P_conn"])) and refused["procedures"]["SECURE"]["refused"] == 1
    assert sum(r["result"] == "SKIPPED" for r in rows) == 32 and refused["cells"]["base/s0-raw"]["n"] == 8
    beats = [e.index for e in c3[secure[0]:76] if e.op == plan.BEAT]
    lost, rows = run(c3[:76], lose=beats[5])
    assert [r["index"] for r in rows if r["result"] == "LOST"] == [beats[5]] and sum(r["result"] == "SKIPPED" for r in rows) == 26
    assert sum(c["n"] for k, c in lost["cells"].items() if "+enc" in k) == 5
    near(lost["P_conn"]["base+enc"]["P_conn_gross_mW"], p_conn(plan.BASE, ENC_EVENT_UA), 0.005, "P_conn while encrypted")
    assert "k100+enc" not in lost["P_conn"]

    # S12: a table that is 5 % low everywhere, and one cell without a prediction error to report.
    session = {"cells": {"base/s0-raw": {"enough": True, "E_active_uJ": {"mean": 100.0}, "t_active_ms": {"mean": 80.0}, "E_dev_uJ": {"mean": 8.0}, "C_uJ": {"mean": 150.0}}}}
    guess = {"radio_id": "base", "action": "s0-raw", "E_cycle_uJ": "95", "T_ms": "80", "E_beat_uJ": "1400", "E_dev_uJ": "7", "C_uJ": "150"}
    row, other = radio.compare([guess, guess | {"radio_id": "k100"}], [session])
    assert round(row["E_cycle_uJ_error_pct"], 6) == -5 and row["over_10pct"] and row["E_beat_uJ_measured"] is None and other["sessions"] == 0 and not other["over_10pct"]
    for session, cells in (("c1", 8), ("c2", 16), ("c3", 8)):
        whole = whole_session(session)
        assert whole["status"] == "PASS" and len(whole["cells"]) == cells and all(c["enough"] for c in whole["cells"].values()), (
            session, [k for k, ok in whole["checks"].items() if not ok], whole["cells"].keys())
    print("PASS test_week16_labc_radio_host: c2 (three rounds, one refused state), c1 status packets, c3 encryption (also refused and lost), S12 comparison, three whole sessions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
