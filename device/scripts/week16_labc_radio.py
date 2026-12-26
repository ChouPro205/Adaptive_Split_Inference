#!/usr/bin/env python3
"""Week 16, CH8: tables of the radio sessions of lab C (c1, c2, c3), from the rows of week16_labc_ppk2.segment().

Definitions of protocol G5 v2, section 5: E_dev = the head window, gross, keeping the connection included;
C = E_tx,D2 + E_wait,D3 - P_conn (t_tx + t_wait), P_conn of the same session, radio state and encryption;
E_beat = one 800 ms slot, from one CTRL to the next, moved to exactly 800 ms with P_conn.
P_conn comes from the quiet part between two entries, cut to a whole number of effective intervals k (1 + L): every window then
holds the same number of connection events per second, wherever it starts after the last exchange.

    device/host/.venv python -B device/scripts/week16_labc_radio.py s12 --sessions <c2 dir> [...] --out <new csv>
compares the measured c2 cells with experiments/labc/s12_predictions.csv (protocol section 16, S12).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import energy_phases as ep  # noqa: E402
import week9_figures as w9f  # noqa: E402
import week11_analysis as w11a  # noqa: E402
import week16_labc_plan as plan  # noqa: E402

FS, MS = ep.SAMPLE_RATE_HZ, 1000.0 / ep.SAMPLE_RATE_HZ
GUARD, STATUS_EDGE, STATUS_BREAK, STATUS_PERIOD = FS // 100, FS, 2 * FS, FS // 2      # 10 ms (as weeks 9 to 12), 1 s, 2 s, 0.5 s
CELL_MIN = 40                                                      # README section 3: valid cycles a cell needs
OFF = "off"


def annotate(rows: list) -> None:
    """in_state: radio state in force during the entry (`off`, a state, or None when a refusal or a lost link leaves it unsure);
    secure; visit; unsure: the encryption may be gone since a refusal or a lost link (the firmware checks it for the beats)."""
    state, secure, visit, unsure = OFF, 0, 0, False
    for r in rows:
        ok = r["result"] == "OK"
        if r["op"] == "RADIO":
            state, secure, visit, unsure = ("base" if r["arg"] else OFF) if ok else None, 0, visit + 1, False
        elif r["op"] == "SECURE":
            state, secure, visit, unsure = state if ok else None, 1, visit + 1, not ok
        elif r["op"] == "STATE":
            state, visit = r["radio_id"] if ok else None, visit + 1
        elif r["result"] in ("LOST", "SKIPPED"):
            state = None
        unsure = unsure or (bool(secure) and not ok)
        r.update(in_state=state, secure=secure, visit=visit, unsure=unsure)


def power(trace: ep.Trace, lo: int, hi: int) -> float:
    return trace.v_supply_mv / 1e6 * float(trace.current_ua[lo:hi].mean())


def quiet_windows(rows: list) -> list:
    """(row, start, stop) after the entries that leave the connection idle, a whole number of effective intervals long.
    A visit with EDGE_STATUS packets is left to status_blocks(); after the last entry the firmware disconnects."""
    out, status = [], {r["visit"] for r in rows if r["op"] == "IDLE" and r["status_pulses"]}
    for r in rows[:-1]:
        if r["in_state"] in (None, OFF) or r["unsure"] or r["op"] not in ("IDLE", "BEAT", "HEAD") or r["visit"] in status or "stop_sample" not in r:
            continue
        lo, hi = r["active_end_sample"] + GUARD, r["stop_sample"] - GUARD
        step = plan.k_eff(plan.STATE_IDS.index(r["in_state"])) * FS // 10_000
        if hi - lo >= step:
            out.append((r, lo, lo + (hi - lo) // step * step))
    return out


def status_blocks(trace: ep.Trace, rows: list, pulses: np.ndarray) -> dict:
    """C2b: idle time with the EDGE_STATUS packets on and off. On = from halfway between the first two packets of a run, a whole
    number of both packet periods and connection intervals; off = 1 s away from any packet, a whole number of intervals."""
    out = {}
    for visit in sorted({r["visit"] for r in rows if r["op"] == "IDLE" and r["status_pulses"]}):
        group = [r for r in rows if r["visit"] == visit and r["op"] == "IDLE" and "stop_sample" in r]
        lo, hi = group[0]["ctrl_end_sample"] + GUARD, group[-1]["stop_sample"] - GUARD
        t = pulses[(pulses >= lo) & (pulses < hi)]
        runs = np.split(t, np.flatnonzero(np.diff(t) > STATUS_BREAK) + 1)
        k = plan.k_eff(plan.STATE_IDS.index(group[0]["in_state"])) * FS // 10_000
        whole = lambda a, b, step: (a, a + (b - a) // step * step)                            # noqa: E731
        on = [whole(int(x[0] + x[1]) // 2, int(x[-1]) + STATUS_PERIOD // 2, math.lcm(k, STATUS_PERIOD)) for x in runs if x.size > 10]
        edges = [lo - STATUS_EDGE] + [int(v) for x in runs for v in (x[0], x[-1])] + [hi + STATUS_EDGE]
        off = [whole(a + STATUS_EDGE, b - STATUS_EDGE, k) for a, b in zip(edges[::2], edges[1::2]) if b - a > 7 * FS]
        if not on or not off:
            continue
        p_on, p_off = ([power(trace, a, b) for a, b in w] for w in (on, off))
        period = float(np.concatenate([np.diff(x) for x in runs if x.size > 10]).mean()) / FS
        delta = welch(p_on, p_off)
        out[group[0]["in_state"]] = {"P_on_mW": ep.describe(p_on), "P_off_mW": ep.describe(p_off), "packets": int(t.size), "period_s": period,
                                     "dP_status_mW": delta, "E_per_packet_uJ": 1000 * delta["mean"] * period, "off_windows": off}
    return out


def welch(a, b) -> dict:
    """Mean of a minus mean of b, with the Welch CI95 half-width."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    out = {"mean": float(a.mean() - b.mean()), "n": [int(a.size), int(b.size)]}
    if min(a.size, b.size) > 1:
        va, vb = a.var(ddof=1) / a.size, b.var(ddof=1) / b.size
        if va + vb > 0:
            dof = (va + vb) ** 2 / (va ** 2 / (a.size - 1) + vb ** 2 / (b.size - 1))
            out["ci95_half"] = ep.student_t_quantile(0.975, max(1, math.floor(dof))) * math.sqrt(va + vb)
    return out


def tables(trace: ep.Trace, rows: list) -> dict:
    """Everything the LUT takes from one session. Keys of P_conn and cells: state, or state+enc on an encrypted connection."""
    annotate(rows)
    name = lambda r: r["in_state"] + ("+enc" if r["secure"] else "")                          # noqa: E731
    status = status_blocks(trace, rows, ep.channel_runs(trace.bits, 1)[0])
    windows: dict = {}
    for r, a, b in quiet_windows(rows):
        windows.setdefault(name(r), {}).setdefault(r["visit"], []).append((a, b))
    for state, s in status.items():
        windows.setdefault(state, {})["status off"] = s.pop("off_windows")
    conn, volt = {}, trace.v_supply_mv / 1e6
    for key, visits in windows.items():
        k_ms = plan.k_eff(plan.STATE_IDS.index(key.removesuffix("+enc"))) / 10
        spacing = np.concatenate([np.diff(w11a.radio_events(trace.current_ua[a:b])) for w in visits.values() for a, b in w]) * MS
        each = [volt * sum(float(trace.current_ua[a:b].sum()) for a, b in w) / sum(b - a for a, b in w) for w in visits.values()]
        length = sum(b - a for w in visits.values() for a, b in w)
        total = volt * sum(float(trace.current_ua[a:b].sum()) for w in visits.values() for a, b in w) / length
        median = float(np.median(spacing)) if spacing.size else None
        conn[key] = {"P_conn_gross_mW": total, "seconds": length / FS, "by_visit_mW": ep.describe(each), "event_spacing_ms": median, "k_eff_ms": k_ms,
                     "interval_ok": median is not None and abs(median - k_ms) <= max(w11a.INTERVAL_TOL_MS, w11a.INTERVAL_TOL_PCT / 100 * k_ms)}
    cells: dict = {}
    for r, after in zip(rows, rows[1:] + [None]):
        if r["op"] not in ("BEAT", "HEAD") or r["result"] != "OK" or r["errors"] or r["in_state"] is None:
            continue
        p = conn.get(name(r), {}).get("P_conn_gross_mW")
        if r["in_state"] != OFF and p is not None:
            if r["t_tx_ms"]:
                r["C_uJ"] = r["E_tx_uJ"] + r["E_wait_uJ"] - p * (r["t_tx_ms"] + r["t_wait_ms"])
            if after is not None and after["op"] == r["op"]:
                r["E_beat_uJ"] = r["E_window_uJ"] + p * (plan.SLOT_MS - r["t_window_ms"])
        cells.setdefault(f"{name(r)}/{r['arg']}", []).append(r)
    table = {}
    for key, group in cells.items():
        fit = w9f.core_fit([r["dev_high_fraction"] for r in group], [r["E_dev_uJ"] for r in group])
        table[key] = {"n": len(group), "enough": len(group) >= CELL_MIN, "E_dev_core_uJ": fit["core"]}
        for f in ("E_active_uJ", "t_active_ms", "E_beat_uJ", "E_ctrl_uJ", "E_dev_uJ", "t_dev_ms", "E_link_uJ", "t_link_ms", "E_tx_uJ", "t_tx_ms", "E_wait_uJ", "t_wait_ms", "C_uJ"):
            values = [r[f] for r in group if f in r]
            if any(values):
                table[key][f] = ep.describe(values)
    out = {"P_conn": conn, "cells": table, "procedures": procedures(rows)}
    if status:
        out["edge_status"] = status
    if any(r["secure"] for r in rows):
        by = lambda key, f: [r[f] for r in cells.get(key, []) if f in r]                      # noqa: E731
        out["encryption"] = {
            "dC_uJ": {key: welch(by(key.replace("/", "+enc/"), "C_uJ"), by(key, "C_uJ")) for key in cells
                      if "+enc" not in key and by(key, "C_uJ") and by(key.replace("/", "+enc/"), "C_uJ")},
            "dP_conn_mW": {s: conn[s + "+enc"]["P_conn_gross_mW"] - conn[s]["P_conn_gross_mW"] for s in conn if s + "+enc" in conn}}
    return out


def procedures(rows: list) -> dict:
    """E and t of the D1 window of STATE (by target state; the state it came from is kept), RADIO on and off, SECURE."""
    out: dict = {}
    before = None
    for r in rows:
        if r["op"] in ("STATE", "RADIO", "SECURE") and "t_link_ms" in r:
            key = f"STATE {r['radio_id']}" if r["op"] == "STATE" else f"RADIO {'on' if r['arg'] else 'off'}" if r["op"] == "RADIO" else "SECURE"
            out.setdefault(key, []).append((r["E_link_uJ"], r["t_link_ms"], r["result"], before))
        before = r["in_state"]
    return {k: {"granted": sum(x[2] == "OK" for x in v), "refused": sum(x[2] != "OK" for x in v), "E_uJ": ep.describe([x[0] for x in v if x[2] == "OK"]),
                "t_ms": ep.describe([x[1] for x in v if x[2] == "OK"]), "each": [{"from": x[3], "E_uJ": x[0], "t_ms": x[1], "result": x[2]} for x in v]} for k, v in out.items()}


# ----------------------------------------------------------------------------- S12

def compare(predicted: list, summaries: list) -> list:
    """Error of each predicted cell: whole cycle, T, slot, and apart E_dev and C, against the mean of the session means."""
    def measured(key: str, field: str) -> float | None:
        v = [s["cells"][key][field]["mean"] for s in summaries if key in s["cells"] and s["cells"][key]["enough"] and field in s["cells"][key]]
        return float(np.mean(v)) if v else None

    pairs = (("E_cycle_uJ", "E_active_uJ"), ("T_ms", "t_active_ms"), ("E_beat_uJ", "E_beat_uJ"), ("E_dev_uJ", "E_dev_uJ"), ("C_uJ", "C_uJ"))
    out = []
    for p in predicted:
        key = f"{p['radio_id']}/{p['action']}"
        row = {"radio_id": p["radio_id"], "action": p["action"], "sessions": sum(key in s["cells"] and s["cells"][key]["enough"] for s in summaries)}
        for theirs, ours in pairs:
            guess, seen = float(p[theirs]), measured(key, ours)
            if guess:
                row |= {f"{theirs}_predicted": guess, f"{theirs}_measured": seen, f"{theirs}_error_pct": None if seen is None else 100 * (guess - seen) / seen}
        row["over_10pct"] = any(abs(row.get(f"{f}_error_pct") or 0) > 10 for f in ("E_cycle_uJ", "E_dev_uJ"))
        out.append(row)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("s12")
    p.add_argument("--sessions", type=Path, nargs="+", required=True)
    p.add_argument("--predictions", type=Path, default=plan.ROOT / "experiments/labc/s12_predictions.csv")
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    summaries = [json.loads((s / "summary.json").read_text(encoding="utf-8")) for s in args.sessions]
    if any(s["status"] != "PASS" or s["session"] != "c2" for s in summaries):
        raise SystemExit("S12 takes valid c2 sessions only")
    with args.predictions.open(encoding="utf-8", newline="") as handle:
        rows = compare(list(csv.DictReader(handle)), summaries)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with args.out.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()} for r in rows)
    for r in rows:
        e = r["E_cycle_uJ_error_pct"]
        print(f"{r['radio_id']:10s} {r['action']:9s} E_cycle error {'n/a' if e is None else f'{e:+6.1f} %'}{'  > 10 %' if r['over_10pct'] else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
