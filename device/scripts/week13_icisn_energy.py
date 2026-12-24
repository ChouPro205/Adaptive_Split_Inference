#!/usr/bin/env python3
"""ICISN 2027 paper numbers (week 13, 04/12/2026): energy per beat, break-even terms, illustrative battery life.

Every input is a file already committed (weeks 9-11 + H5), read through `git show <ref>:<path>` so the numbers are
pinned to a commit and each input is recorded with the SHA-256 of its LF blob. Nothing is measured here and no
earlier tool is edited.

Rules (W13-D13, chot 04/12):
- Phase split of Table 1 / Fig. 2 = marker accounting of week 10 (E_dev, E_tx, E_wait between markers D0-D3).
  The burst accounting of TC5 (week 11: last data event lies after marker D2, inside WAIT) is reported next to it.
  The sum E_tx + E_wait per split is the same in both, so the break-even right side does not depend on the choice.
- Per-beat energy, break-even and battery use the MEASURED per-split values, never the fitted line
  113 + 0.236 B (that line is only described in Sect. 4.2, with its fit range and its residual at s0).

Definitions (gross at the 5 V VBUS input):
- E_beat(s) = E_cycle(s) + P_conn * (Delta - T(s))                          [radio on, connection kept]
- E_beat(s10, radio off) = E_dev,off(s10) + P_idle,off * (Delta - t_dev(s10)) [week 9 radio-off session; no result
  is sent, reference only]
- Break-even (Eq. 3): E_dev(s) - E_dev(s0) < [E_tx(s0) - E_tx(s)] + [E_wait(s0) - E_wait(s)], all terms from the
  same radio-on cycles of week 10 (B1/B2), E_tx = E_wait = 0 at s10.
- P_conn = mean of the B1/B2 session means (same sessions as Table 1); sensitivity over {B1, B2, H5 base}.
- P_idle,off = mean idle current of the week 9 sessions B4-1..3 x 5 V.
- Battery (illustration only): 100 mAh Li-Po at 3.7 V = 1332 J, P_avg = E_beat / Delta, gross 5 V numbers.
- Delta = 0.8 s (75 beats/min) main; 1.0 s and 0.6 s (60, 100 beats/min) as sensitivity.

Run (repo root): device/host/.venv/Scripts/python.exe -B device/scripts/week13_icisn_energy.py \
    --out results/week13/device/icisn-energy-20261204
Options: --git-ref <commit> (default HEAD). The output directory must not exist (results are never overwritten).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCHEMA = "week13-icisn-energy/1"
INPUTS = {
    "table_w10": "results/week10/device/analysis/table_iii_week10.csv",
    "analysis_w10": "results/week10/device/analysis/week10_analysis.json",
    "table_w9": "results/week9/device/analysis/table_iii_e_dev.csv",
    "analysis_w9": "results/week9/device/analysis/week9_analysis.json",
    "tc5": "results/week11/device/tc5_etx-20261127/summary.json",
    "h5_pconn": "results/week12/device/summary/summary-h5-20261203/p_conn.csv",
}
V_SUPPLY_V = 5.0
BATTERY_MAH = 100.0
BATTERY_V = 3.7
BATTERY_J = BATTERY_MAH * 3.6 * BATTERY_V          # 1332 J
DELTA_MAIN_S = 0.8
DELTAS_S = (1.0, 0.8, 0.6)                         # 60, 75, 100 beats per minute
LOCAL_SPLIT = 10
# TC5 marker E_tx must match the week 10 table (same B1/B2 cycles). The table is rounded to 6 significant digits
# and TC5 drops 4 of 1000 cycles without a data event (s7-s9), so means differ by up to ~0.13 uJ.
MATCH_REL = 0.002
MATCH_ABS_UJ = 0.01


# ---------------------------------------------------------------------------------------------------------------
# input
def git_commit(ref: str) -> str:
    out = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--verify", f"{ref}^{{commit}}"],
                         check=True, capture_output=True, text=True)
    return out.stdout.strip()


def git_blob(commit: str, path: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), "show", f"{commit}:{path}"], check=True,
                          capture_output=True).stdout


def read_csv(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


def load_inputs(ref: str) -> tuple[dict, dict]:
    commit = git_commit(ref)
    raw, meta = {}, {"git_ref": ref, "commit": commit, "files": {}}
    for key, path in INPUTS.items():
        data = git_blob(commit, path)
        meta["files"][key] = {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        raw[key] = read_csv(data) if path.endswith(".csv") else json.loads(data.decode("utf-8"))
    return raw, meta


def fnum(row: dict, key: str, default: float | None = None) -> float:
    value = row.get(key, "")
    if value in ("", None):
        if default is None:
            raise ValueError(f"missing {key} in split {row.get('split')}")
        return default
    return float(value)


# ---------------------------------------------------------------------------------------------------------------
# derived constants
def p_conn_values(raw: dict) -> dict:
    sessions = raw["analysis_w10"]["w10_d4_alls"]["P_conn_gross_mW_sessions"]
    base = [r for r in raw["h5_pconn"] if r["state"] == "base"]
    if len(sessions) < 2 or len(base) != 1:
        raise ValueError("need two week 10 B sessions and one H5 base row")
    values = {f"w10_{k}": float(v) for k, v in sessions.items()}
    values["h5_base"] = float(base[0]["P_conn_gross_mW"])
    main = statistics.fmean(float(v) for v in sessions.values())
    return {"main_mW": main, "sensitivity_mW": values,
            "low_mW": min(values.values()), "high_mW": max(values.values())}


def p_idle_off_mW(raw: dict) -> dict:
    sessions = raw["analysis_w9"]["e_dev"]["sessions"]
    currents = {k: float(v["I_idle_uA"]) for k, v in sessions.items() if k.startswith("B4-")}
    if len(currents) < 2:
        raise ValueError("need the week 9 B4 sessions")
    mean_ua = statistics.fmean(currents.values())
    return {"I_idle_uA_sessions": currents, "I_idle_uA": mean_ua, "P_idle_off_mW": mean_ua * V_SUPPLY_V / 1000.0}


# ---------------------------------------------------------------------------------------------------------------
# computation (pure: raw dict in, rows + headline out)
def beat(e_cycle_uj: float, t_ms: float, p_mw: float, delta_s: float) -> dict:
    rest_ms = delta_s * 1000.0 - t_ms
    if rest_ms <= 0.0:
        raise ValueError(f"cycle {t_ms} ms does not fit a beat period of {delta_s} s")
    keep = p_mw * rest_ms                                       # mW x ms = uJ
    e_beat = e_cycle_uj + keep
    p_avg = e_beat / (delta_s * 1000.0)                         # uJ / ms = mW
    days = BATTERY_J / (p_avg * 1e-3) / 86400.0
    return {"E_keep_uJ": keep, "E_beat_uJ": e_beat, "keep_share_pct": 100.0 * keep / e_beat,
            "P_avg_mW": p_avg, "battery_days": days}


def per_beat_rows(raw: dict, pconn: dict, pidle: dict) -> list[dict]:
    rows = []
    for r in raw["table_w10"]:
        s = int(r["split"])
        e_cyc, ci, t_ms = fnum(r, "E_cycle_uJ_mean"), fnum(r, "E_cycle_uJ_ci95_half"), fnum(r, "t_cycle_ms_mean")
        for delta in DELTAS_S:
            b = beat(e_cyc, t_ms, pconn["main_mW"], delta)
            lo = beat(e_cyc, t_ms, pconn["low_mW"], delta)["E_beat_uJ"]
            hi = beat(e_cyc, t_ms, pconn["high_mW"], delta)["E_beat_uJ"]
            rows.append({"mode": "radio_on", "split": s,
                         "bytes_payload": 0 if s == LOCAL_SPLIT else int(r["bytes_payload"]),
                         "delta_s": delta, "E_cycle_uJ": e_cyc, "E_cycle_ci95_half_uJ": ci, "T_ms": t_ms,
                         "P_rest_mW": pconn["main_mW"], **b,
                         "E_beat_uJ_pconn_low": lo, "E_beat_uJ_pconn_high": hi})
    off = [r for r in raw["table_w9"] if int(r["split"]) == LOCAL_SPLIT]
    if len(off) != 1:
        raise ValueError("week 9 table needs one s10 row")
    r = off[0]
    e_dev, ci, t_ms = fnum(r, "E_dev_uJ_mean"), fnum(r, "E_dev_uJ_ci95_half"), fnum(r, "t_dev_marker_ms")
    for delta in DELTAS_S:
        b = beat(e_dev, t_ms, pidle["P_idle_off_mW"], delta)
        rows.append({"mode": "radio_off", "split": LOCAL_SPLIT, "bytes_payload": 0, "delta_s": delta,
                     "E_cycle_uJ": e_dev, "E_cycle_ci95_half_uJ": ci, "T_ms": t_ms,
                     "P_rest_mW": pidle["P_idle_off_mW"], **b,
                     "E_beat_uJ_pconn_low": b["E_beat_uJ"], "E_beat_uJ_pconn_high": b["E_beat_uJ"]})
    return rows


def breakeven_rows(raw: dict, beats: list[dict]) -> list[dict]:
    table = {int(r["split"]): r for r in raw["table_w10"]}
    tc5 = raw["tc5"]["per_split"]
    main_beat = {r["split"]: r["E_beat_uJ"] for r in beats
                 if r["mode"] == "radio_on" and r["delta_s"] == DELTA_MAIN_S}

    def phases(s: int) -> dict:
        r = table[s]
        if s == LOCAL_SPLIT:
            return {"E_dev": fnum(r, "E_dev_uJ_mean"), "E_tx": 0.0, "E_wait": 0.0, "E_burst": 0.0,
                    "E_cycle": fnum(r, "E_cycle_uJ_mean")}
        e_tx = fnum(r, "E_tx_uJ_mean")
        t = tc5[str(s)]
        if abs(float(t["E_tx_marker_uJ_mean"]) - e_tx) > MATCH_REL * abs(e_tx) + MATCH_ABS_UJ:
            raise ValueError(f"TC5 marker E_tx of s{s} does not match the week 10 table")
        # burst = marker E_tx of the table + the energy after marker D2 that TC5 moves out of WAIT
        return {"E_dev": fnum(r, "E_dev_uJ_mean"), "E_tx": e_tx, "E_wait": fnum(r, "E_wait_uJ_mean"),
                "E_burst": e_tx + float(t["E_after_marker_uJ_mean"]), "E_cycle": fnum(r, "E_cycle_uJ_mean")}

    p0 = phases(0)
    rows = []
    for s in sorted(table):
        if s == 0:
            continue
        p = phases(s)
        d_dev = p["E_dev"] - p0["E_dev"]
        tx = p0["E_tx"] - p["E_tx"]
        wait = p0["E_wait"] - p["E_wait"]
        tx_b = p0["E_burst"] - p["E_burst"]
        rhs = tx + wait
        rows.append({"split": s, "bytes_payload": 0 if s == LOCAL_SPLIT else int(table[s]["bytes_payload"]),
                     "lhs_dE_dev_uJ": d_dev, "tx_term_marker_uJ": tx, "wait_term_marker_uJ": wait,
                     "tx_term_burst_uJ": tx_b, "wait_term_burst_uJ": rhs - tx_b, "rhs_uJ": rhs,
                     "margin_uJ": rhs - d_dev, "split_pays": rhs - d_dev > 0.0,
                     "dE_cycle_uJ": p["E_cycle"] - p0["E_cycle"],
                     "dE_beat_uJ_delta_0.8": main_beat[s] - main_beat[0]})
    return rows


def headline(raw: dict, beats: list[dict], be: list[dict], pconn: dict, pidle: dict) -> dict:
    def pick(mode: str, s: int, delta: float = DELTA_MAIN_S) -> dict:
        return next(r for r in beats if r["mode"] == mode and r["split"] == s and r["delta_s"] == delta)

    mid = [r for r in be if 1 <= r["split"] <= 8]
    best_wait = max(mid, key=lambda r: r["wait_term_marker_uJ"])
    fits = raw["tc5"]["fits"]
    burst, marker = fits["means_Eburst_vs_B"], fits["means_Etx_marker_vs_B"]
    sizes = sorted(int(v["bytes"]) for v in raw["tc5"]["per_split"].values())
    s0_bytes = int(raw["tc5"]["per_split"]["0"]["bytes"])
    line_s0 = burst["coef"]["const"]["value"] + burst["coef"]["B"]["value"] * s0_bytes
    meas_s0 = float(raw["tc5"]["per_split"]["0"]["E_burst_uJ_mean"])
    s9 = next((r for r in be if r["split"] == 9), None)
    out = {
        "delta_main_s": DELTA_MAIN_S,
        "P_conn_main_mW": pconn["main_mW"],
        "P_idle_off_mW": pidle["P_idle_off_mW"],
        "per_beat_mJ": {
            "s0": pick("radio_on", 0)["E_beat_uJ"] / 1000.0,
            "s0_keep_share_pct": pick("radio_on", 0)["keep_share_pct"],
            "s0_keep_mJ": pick("radio_on", 0)["E_keep_uJ"] / 1000.0,
            "s2": pick("radio_on", 2)["E_beat_uJ"] / 1000.0,
            "s10_connection_kept": pick("radio_on", LOCAL_SPLIT)["E_beat_uJ"] / 1000.0,
            "s10_radio_off": pick("radio_off", LOCAL_SPLIT)["E_beat_uJ"] / 1000.0,
        },
        "battery_illustration": {
            "battery_J": BATTERY_J,
            "s0": {"P_avg_mW": pick("radio_on", 0)["P_avg_mW"], "days": pick("radio_on", 0)["battery_days"]},
            "s10_connection_kept": {"P_avg_mW": pick("radio_on", LOCAL_SPLIT)["P_avg_mW"],
                                    "days": pick("radio_on", LOCAL_SPLIT)["battery_days"]},
            "s10_radio_off": {"P_avg_mW": pick("radio_off", LOCAL_SPLIT)["P_avg_mW"],
                              "days": pick("radio_off", LOCAL_SPLIT)["battery_days"]},
            "s0_days_by_delta_s": {str(d): pick("radio_on", 0, d)["battery_days"] for d in DELTAS_S},
        },
        "breakeven": {
            "n_split_pays": sum(r["split_pays"] for r in be),
            "s1_s8_tx_term_marker_uJ": [min(r["tx_term_marker_uJ"] for r in mid),
                                        max(r["tx_term_marker_uJ"] for r in mid)],
            "s1_s8_max_wait_saving_uJ": best_wait["wait_term_marker_uJ"],
            "s1_s8_max_wait_saving_split": best_wait["split"],
            "s1_s8_rhs_max_uJ": max(r["rhs_uJ"] for r in mid),
            "s1_s8_lhs_min_uJ": min(r["lhs_dE_dev_uJ"] for r in mid),
            "s9": None if s9 is None else {k: s9[k] for k in ("lhs_dE_dev_uJ", "tx_term_marker_uJ",
                                                              "wait_term_marker_uJ", "rhs_uJ")},
        },
        "tc5_transmit_models": {
            "burst_line": {"alpha_uJ": burst["coef"]["const"]["value"], "beta_uJ_per_B": burst["coef"]["B"]["value"],
                           "r2": burst["r2"], "n_points": burst["n"]},
            "marker_line": {"alpha_uJ": marker["coef"]["const"]["value"],
                            "beta_uJ_per_B": marker["coef"]["B"]["value"], "r2": marker["r2"]},
            "fit_range_B": [sizes[0], sizes[-1]],
            "s0_burst_line_uJ": line_s0,
            "s0_burst_measured_uJ": meas_s0,
            "s0_line_minus_measured_uJ": line_s0 - meas_s0,
        },
    }
    return out


def compute(raw: dict) -> dict:
    pconn, pidle = p_conn_values(raw), p_idle_off_mW(raw)
    beats = per_beat_rows(raw, pconn, pidle)
    be = breakeven_rows(raw, beats)
    return {"pconn": pconn, "pidle": pidle, "per_beat": beats, "breakeven": be,
            "headline": headline(raw, beats, be, pconn, pidle)}


# ---------------------------------------------------------------------------------------------------------------
# output
def fmt(value):
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def write_csv(path: Path, rows: list[dict]) -> str:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: fmt(v) for k, v in r.items()})
    data = buf.getvalue().encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--git-ref", default="HEAD")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    out = args.out if args.out.is_absolute() else REPO / args.out
    if out.exists():
        print(f"refuse: {out} exists (results are never overwritten)", file=sys.stderr)
        return 2
    raw, meta = load_inputs(args.git_ref)
    res = compute(raw)
    out.mkdir(parents=True)
    outputs = {"per_beat.csv": write_csv(out / "per_beat.csv", res["per_beat"]),
               "breakeven.csv": write_csv(out / "breakeven.csv", res["breakeven"])}
    tool = Path(__file__).read_bytes()
    summary = {
        "schema": SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "energy": "gross at the 5 V VBUS input; battery life is an illustration only",
        "rules": "W13-D13: marker phases in Table 1, burst accounting reported; per-beat/break-even/battery from "
                 "measured per-split values, never from the fitted transmit line",
        "tool": {"path": "device/scripts/week13_icisn_energy.py", "sha256": hashlib.sha256(tool).hexdigest()},
        "inputs": meta,
        "constants": {"V_supply_V": V_SUPPLY_V, "battery_mAh": BATTERY_MAH, "battery_V": BATTERY_V,
                      "battery_J": BATTERY_J, "deltas_s": list(DELTAS_S), "delta_main_s": DELTA_MAIN_S},
        "P_conn": res["pconn"],
        "P_idle_off": res["pidle"],
        "headline": res["headline"],
        "outputs_sha256": outputs,
    }
    (out / "summary.json").write_bytes((json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    h = res["headline"]
    print(json.dumps({"commit": meta["commit"], "per_beat_mJ": h["per_beat_mJ"],
                      "battery": h["battery_illustration"], "breakeven": h["breakeven"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
