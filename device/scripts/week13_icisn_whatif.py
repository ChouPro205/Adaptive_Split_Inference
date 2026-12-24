#!/usr/bin/env python3
"""ICISN 2027 paper, Sect. 5 and the numbers of Sects. 4.1/4.3 that were derived by hand (week 13, 08/12/2026).

The script measures nothing. It reads committed files through `git show <ref>:<path>`, records the SHA-256 of each
LF blob, and reruns the locked energy tool `week13_icisn_energy.py` (commit 52217c4) by importing it. Before using
that tool it checks two things: the imported file has the SHA-256 recorded in the committed
`icisn-energy-20261204/summary.json`, and the recomputed per-beat and break-even tables match the committed CSVs to
their printed precision. Neither the locked tool nor its results are edited.

Quantities (gross energy at the 5 V VBUS input, FP32 head, 2M PHY, 15 ms interval, peripheral latency 0):

1. Session agreement (Sect. 4.1). For each split, |E_cyc(B1) - E_cyc(B2)| / mean of the two, where E_cyc(Bk) is the
   session mean in `single_session_table` of the two week 10 radio-on sessions behind Table 1.

2. Break-even per beat (Sect. 4.3, Eq. 2). With dX = X(s) - X(s0):
       keep-alive term  K(s)        = P_conn * (T(s) - T(s0))
       right side       R_beat(s)   = [E_tx(s0) - E_tx(s)] + [E_wait(s0) - E_wait(s)] + K(s)
       left side        L(s)        = E_dev(s) - E_dev(s0)        (radio-on E_dev, as in the locked tool)
   E_cyc in Table 1 also contains a control phase of about 0.25 ms (E_ctrl = E_cyc - E_dev - E_tx - E_wait,
   4.1-6.4 uJ) that Eq. (1) does not name. Hence E_beat(s) - E_beat(s0) = L(s) - R_beat(s) + dE_ctrl(s), and the script
   checks this identity against the locked dE_beat column and reports the largest |dE_ctrl|. It also reports the
   smallest per-beat gap of s1-s8 divided by the largest E_cyc CI95 half-width of Table 1.

3. Free-communication bound (Sect. 5(b)). Suppose a split could send its tensor and receive the label while the
   device drew only the keep-alive power P_conn during the measured transmit and waiting time. Both phases drew
   more than that, so the saving is at most
       C_comm(s) = E_tx(s) + E_wait(s) - P_conn * (t_tx(s) + t_wait(s)),
   and the beat would cost E_free(s) = E_beat(s) - C_comm(s). The script compares E_free(s) with the measured
   E_beat(s0); the difference does not depend on Delta. C_comm(s0) is what raw offloading itself spends on
   transmitting and waiting above keep-alive power.

4. Head cost for local inference (Sect. 5(a), abstract). The s10 head is assumed to become f times cheaper. The
   threshold E* is the largest head energy whose beat still costs less than E_beat(s0), and the factor is
   f = E_head / E*. The rest of the beat is charged at P_rest: P_idle with the radio off, P_conn with the
   connection kept. How long a cheaper head runs is not known, so three cases are given:
       same duration      E* = E_beat(s0) - P_rest * (Delta - t_head)
       same power         E* = (E_beat(s0) - P_rest * Delta) / (1 - P_rest / p_head),   p_head = E_head / t_head
       zero duration      E* = E_beat(s0) - P_rest * Delta
   The same-power case is the main value. It assumes that a cheaper kernel at the same clock mainly shortens
   the run; this was not measured. With the radio off, E_head is the week 9 E_dev(s10) and E_beat(s0) is the
   radio-on value of week 10. The ratio therefore spans two lab days, so the script also reports it with E_head
   changed by +-15 %, the day-to-day spread of raw E_dev (week 10 report, lines 200 and 270). With the connection
   kept, E_beat(s0) - P_conn * Delta does not depend on Delta, and neither does the factor.

5. Keep-alive power over the H5 states (Sect. 5(c), abstract). P_conn(base) / P_conn(state) for the 2M states that
   change only the connection interval or the peripheral latency. E_beat is not recomputed, because the effect of
   these states on the waiting time was not measured.

Run (repo root): device/host/.venv/Scripts/python.exe -B device/scripts/week13_icisn_whatif.py \
    --out results/week13/device/icisn-whatif-20261208
Options: --git-ref <commit> (default HEAD). The output directory must not exist, so results are never overwritten.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_icisn_energy as ie  # noqa: E402  (locked tool, imported, never edited)

REPO = ie.REPO
SCHEMA = "week13-icisn-whatif/1"
LOCKED_DIR = "results/week13/device/icisn-energy-20261204"
INPUTS = {
    **ie.INPUTS,
    "alls_B1": "results/week10/device/sessions/alls_B1-20261119-1537/energy_alls.json",
    "alls_B2": "results/week10/device/sessions/alls_B2-20261119-1557/energy_alls.json",
    "locked_summary": f"{LOCKED_DIR}/summary.json",
    "locked_per_beat": f"{LOCKED_DIR}/per_beat.csv",
    "locked_breakeven": f"{LOCKED_DIR}/breakeven.csv",
}
SESSIONS = ("alls_B1", "alls_B2")
LOCAL_SPLIT = ie.LOCAL_SPLIT
DELTA_MAIN_S = ie.DELTA_MAIN_S
DELTAS_S = ie.DELTAS_S
MID_SPLITS = tuple(range(1, 9))                    # s1-s8, the splits that send a tensor larger than the input
E_DEV_DAY_SPREAD = 0.15                            # R4: raw E_dev, different lab days (week 10 report, lines 200, 270)
H5_BASE = "base"
H5_KEEPALIVE_STATES = ("k30", "k50", "k100", "L2", "L4", "L9")   # 2M, only interval or latency changed
H5_PAPER_STATES = ("k100", "L9")                   # the two states quoted in Sect. 5(c)
# The locked CSVs print 6 significant digits.
LOCKED_REL = 1e-5
LOCKED_ABS = 1e-6
IDENTITY_ABS_UJ = 1e-6


# ---------------------------------------------------------------------------------------------------------------
# input
def load_inputs(ref: str) -> tuple[dict, dict]:
    commit = ie.git_commit(ref)
    raw, meta = {}, {"git_ref": ref, "commit": commit, "files": {}}
    for key, path in INPUTS.items():
        data = ie.git_blob(commit, path)
        meta["files"][key] = {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        raw[key] = ie.read_csv(data) if path.endswith(".csv") else json.loads(data.decode("utf-8"))
    return raw, meta


def check_locked_tool(raw: dict, tool_bytes: bytes) -> str:
    """The imported energy tool must be the file whose SHA-256 the committed summary records."""
    want = raw["locked_summary"]["tool"]["sha256"]
    got = hashlib.sha256(tool_bytes).hexdigest()
    if got != want:
        raise ValueError(f"week13_icisn_energy.py on disk has sha256 {got}, the locked summary records {want} "
                         "(check that the file has LF line endings and is the committed version)")
    return got


# ---------------------------------------------------------------------------------------------------------------
# checks against the locked results
def close(a: float, b: float) -> bool:
    return abs(a - b) <= LOCKED_REL * abs(b) + LOCKED_ABS


def check_locked_rows(new: list[dict], locked: list[dict], keys: tuple[str, ...], name: str) -> int:
    if len(new) != len(locked):
        raise ValueError(f"{name}: {len(new)} recomputed rows, {len(locked)} committed rows")
    checked = 0
    for n, old in zip(new, locked):
        for k, v in n.items():
            if k in keys:
                if str(v) != old[k]:
                    raise ValueError(f"{name}: key {k} differs ({v} vs {old[k]})")
                continue
            ref = old[k]
            if isinstance(v, bool):
                if ref != ("1" if v else "0"):
                    raise ValueError(f"{name}: {k} differs in split {n['split']}")
            elif not close(float(v), float(ref)):
                raise ValueError(f"{name}: {k} of split {n['split']} is {v}, committed {ref}")
            checked += 1
    return checked


def check_locked(raw: dict, energy: dict) -> dict:
    n_beat = check_locked_rows(energy["per_beat"], raw["locked_per_beat"], ("mode", "split", "bytes_payload"),
                               "per_beat.csv")
    n_be = check_locked_rows(energy["breakeven"], raw["locked_breakeven"], ("split", "bytes_payload"),
                             "breakeven.csv")
    return {"per_beat_values": n_beat, "breakeven_values": n_be}


# ---------------------------------------------------------------------------------------------------------------
# 1. session agreement (Sect. 4.1)
def session_agreement(raw: dict) -> dict:
    p_sessions = raw["analysis_w10"]["w10_d4_alls"]["P_conn_gross_mW_sessions"]
    tables, names = [], []
    for key in SESSIONS:
        doc = raw[key]
        name = str(doc["session"]).replace("\\", "/").rsplit("/", 1)[-1]
        if name not in p_sessions:
            raise ValueError(f"{key}: session {name} is not one of the week 10 Table 1 sessions {sorted(p_sessions)}")
        if not math.isclose(float(doc["P_conn"]["P_conn_gross_mW"]["mean"]), float(p_sessions[name]),
                            rel_tol=1e-12):
            raise ValueError(f"{key}: P_conn does not match week10_analysis.json")
        names.append(name)
        tables.append(doc["single_session_table"])
    rows = []
    for s in sorted(int(k) for k in tables[0]):
        a, b = (float(t[str(s)]["E_cycle_uJ"]["mean"]) for t in tables)
        rows.append({"split": s, "E_cycle_B1_uJ": a, "E_cycle_B2_uJ": b,
                     "B1_B2_diff_pct": 100.0 * abs(a - b) / ((a + b) / 2.0)})
    worst = max(rows, key=lambda r: r["B1_B2_diff_pct"])
    return {"sessions": names, "rows": rows,
            "max_diff_pct": worst["B1_B2_diff_pct"], "max_diff_split": worst["split"]}


# ---------------------------------------------------------------------------------------------------------------
# 2. and 3. break-even per beat and free-communication bound
def beat_terms(raw: dict, energy: dict) -> tuple[list[dict], dict]:
    table = {int(r["split"]): r for r in raw["table_w10"]}
    p = energy["pconn"]["main_mW"]
    e_beat = {r["split"]: r["E_beat_uJ"] for r in energy["per_beat"]
              if r["mode"] == "radio_on" and r["delta_s"] == DELTA_MAIN_S}
    e_beat0 = e_beat[0]

    def ctrl_uj(s: int) -> float:
        # E_cycle of Table 1 runs from the rising CTRL edge, so it also holds a 0.25 ms control phase that
        # Eq. (1) does not name: E_ctrl = E_cycle - E_dev - E_tx - E_wait.
        r = table[s]
        return (ie.fnum(r, "E_cycle_uJ_mean") - ie.fnum(r, "E_dev_uJ_mean") - ie.fnum(r, "E_tx_uJ_mean", 0.0)
                - ie.fnum(r, "E_wait_uJ_mean", 0.0))

    def comm_uj(s: int) -> float:
        # transmit and waiting energy above what keep-alive power alone would draw in the same time
        r = table[s]
        e = ie.fnum(r, "E_tx_uJ_mean", 0.0) + ie.fnum(r, "E_wait_uJ_mean", 0.0)
        t = ie.fnum(r, "t_tx_ms_mean", 0.0) + ie.fnum(r, "t_wait_ms_mean", 0.0)
        return e - p * t

    t0, ctrl0, c_comm0 = ie.fnum(table[0], "t_cycle_ms_mean"), ctrl_uj(0), comm_uj(0)
    rows = []
    for be in energy["breakeven"]:
        s = be["split"]
        r = table[s]
        keep = p * (ie.fnum(r, "t_cycle_ms_mean") - t0)
        rhs_beat = be["rhs_uJ"] + keep
        d_ctrl = ctrl_uj(s) - ctrl0
        d_beat = be["lhs_dE_dev_uJ"] - rhs_beat + d_ctrl
        if abs(d_beat - be["dE_beat_uJ_delta_0.8"]) > IDENTITY_ABS_UJ * max(1.0, abs(d_beat)):
            raise ValueError(f"s{s}: L - R_beat + dE_ctrl = {d_beat} differs from the locked dE_beat "
                             f"{be['dE_beat_uJ_delta_0.8']}")
        if abs((be["dE_cycle_uJ"] - be["dE_beat_uJ_delta_0.8"]) - keep) > IDENTITY_ABS_UJ * max(1.0, keep):
            raise ValueError(f"s{s}: dE_cycle - dE_beat differs from P_conn (T(s) - T(s0))")
        e_free = e_beat[s] - comm_uj(s)
        rows.append({"split": s, "bytes_payload": be["bytes_payload"],
                     "lhs_dE_dev_uJ": be["lhs_dE_dev_uJ"], "rhs_cycle_uJ": be["rhs_uJ"],
                     "keepalive_term_uJ": keep, "rhs_beat_uJ": rhs_beat, "E_ctrl_uJ": ctrl_uj(s),
                     "dE_ctrl_uJ": d_ctrl, "dE_beat_uJ": d_beat, "split_pays": d_beat < 0.0,
                     "C_comm_uJ": comm_uj(s), "E_free_comm_beat_uJ": e_free,
                     "free_comm_margin_uJ": e_free - e_beat0, "pays_with_free_comm": e_free < e_beat0})
    mid = [r for r in rows if r["split"] in MID_SPLITS]
    max_ci = max(ie.fnum(r, "E_cycle_uJ_ci95_half") for r in raw["table_w10"])
    max_ci_split = max(raw["table_w10"], key=lambda r: ie.fnum(r, "E_cycle_uJ_ci95_half"))["split"]
    smallest = min(mid, key=lambda r: r["dE_beat_uJ"])
    lhs_min = min(mid, key=lambda r: r["lhs_dE_dev_uJ"])
    neg = [r["split"] for r in mid if r["rhs_beat_uJ"] < 0.0]
    offload = [r for r in rows if r["split"] != LOCAL_SPLIT]
    smallest_free = min(offload, key=lambda r: r["free_comm_margin_uJ"])
    after = [r for r in offload if r["split"] != smallest_free["split"]]
    head = {
        "delta_s": DELTA_MAIN_S, "P_conn_mW": p, "E_beat_s0_uJ": e_beat0,
        "s1_s8_keepalive_term_uJ": [min(r["keepalive_term_uJ"] for r in mid), max(r["keepalive_term_uJ"] for r in mid)],
        "s1_s8_keepalive_term_splits": [min(mid, key=lambda r: r["keepalive_term_uJ"])["split"],
                                        max(mid, key=lambda r: r["keepalive_term_uJ"])["split"]],
        "rhs_beat_negative_splits": neg,
        "rhs_beat_uJ": {str(r["split"]): r["rhs_beat_uJ"] for r in rows},
        "n_split_pays": sum(r["split_pays"] for r in rows),
        "s1_s8_smallest_dE_beat_uJ": smallest["dE_beat_uJ"], "s1_s8_smallest_dE_beat_split": smallest["split"],
        "table1_max_E_cycle_ci95_half_uJ": max_ci, "table1_max_E_cycle_ci95_split": int(max_ci_split),
        "smallest_gap_over_max_ci95": smallest["dE_beat_uJ"] / max_ci,
        "ctrl_phase": {
            "E_ctrl_uJ_range": [min([ctrl0] + [r["E_ctrl_uJ"] for r in rows]),
                                max([ctrl0] + [r["E_ctrl_uJ"] for r in rows])],
            "E_ctrl_s0_uJ": ctrl0,
            "max_abs_dE_ctrl_uJ": max(abs(r["dE_ctrl_uJ"]) for r in rows),
            "note": "Table 1 E_cyc includes the CTRL phase; Eq. (1) names only E_dev + E_tx + E_wait",
        },
        "free_comm": {
            "assumption": "transmission and waiting draw only P_conn for their measured duration; the difference "
                          "to s0 does not depend on Delta",
            "C_comm_s0_uJ": c_comm0,
            "s1_s8_min_lhs_dE_dev_uJ": lhs_min["lhs_dE_dev_uJ"], "s1_s8_min_lhs_split": lhs_min["split"],
            "smallest_margin_uJ": smallest_free["free_comm_margin_uJ"], "smallest_margin_split": smallest_free["split"],
            "next_smallest_margin_uJ": min(r["free_comm_margin_uJ"] for r in after),
            "next_smallest_margin_split": min(after, key=lambda r: r["free_comm_margin_uJ"])["split"],
            "n_split_pays_s1_s9": sum(r["pays_with_free_comm"] for r in offload),
            "s0_E_cycle_ci95_half_uJ": ie.fnum(table[0], "E_cycle_uJ_ci95_half"),
        },
    }
    return rows, head


# ---------------------------------------------------------------------------------------------------------------
# 4. head cost for local inference
def thresholds(target_uj: float, e_head_uj: float, t_head_ms: float, p_rest_mw: float, delta_s: float) -> dict:
    delta_ms = delta_s * 1000.0
    p_head = e_head_uj / t_head_ms                                        # uJ / ms = mW
    if p_head <= p_rest_mw:
        raise ValueError("head power must exceed the rest power")
    e_star = {"same_duration": target_uj - p_rest_mw * (delta_ms - t_head_ms),
              "same_power": (target_uj - p_rest_mw * delta_ms) / (1.0 - p_rest_mw / p_head),
              "zero_duration": target_uj - p_rest_mw * delta_ms}
    out = {"p_head_mW": p_head}
    for case, e in e_star.items():
        out[case] = {"E_star_uJ": e, "factor": e_head_uj / e if e > 0.0 else math.inf}
    return out


def head_factor(raw: dict, energy: dict) -> tuple[list[dict], dict]:
    beats = energy["per_beat"]
    w9 = [r for r in raw["table_w9"] if int(r["split"]) == LOCAL_SPLIT][0]
    w10 = {int(r["split"]): r for r in raw["table_w10"]}
    modes = {
        "radio_off": {"E_head_uJ": ie.fnum(w9, "E_dev_uJ_mean"), "ci_uJ": ie.fnum(w9, "E_dev_uJ_ci95_half"),
                      "t_head_ms": ie.fnum(w9, "t_dev_marker_ms"), "P_rest_mW": energy["pidle"]["P_idle_off_mW"],
                      "source": "week 9 E_dev(s10), radio off, n = 150"},
        "connection_kept": {"E_head_uJ": ie.fnum(w10[LOCAL_SPLIT], "E_cycle_uJ_mean"),
                            "ci_uJ": ie.fnum(w10[LOCAL_SPLIT], "E_cycle_uJ_ci95_half"),
                            "t_head_ms": ie.fnum(w10[LOCAL_SPLIT], "t_cycle_ms_mean"),
                            "P_rest_mW": energy["pconn"]["main_mW"],
                            "source": "week 10 E_cycle(s10) = E_dev(s10), radio on, n = 100"},
    }
    ci0 = ie.fnum(w10[0], "E_cycle_uJ_ci95_half")
    rows, head = [], {}
    for mode, m in modes.items():
        for delta in DELTAS_S:
            target = next(r["E_beat_uJ"] for r in beats
                          if r["mode"] == "radio_on" and r["split"] == 0 and r["delta_s"] == delta)
            th = thresholds(target, m["E_head_uJ"], m["t_head_ms"], m["P_rest_mW"], delta)
            for case in ("same_duration", "same_power", "zero_duration"):
                rows.append({"mode": mode, "delta_s": delta, "case": case, "E_beat_s0_uJ": target,
                             "E_head_uJ": m["E_head_uJ"], "t_head_ms": m["t_head_ms"], "P_rest_mW": m["P_rest_mW"],
                             "E_star_uJ": th[case]["E_star_uJ"], "factor": th[case]["factor"]})
        target = next(r["E_beat_uJ"] for r in beats
                      if r["mode"] == "radio_on" and r["split"] == 0 and r["delta_s"] == DELTA_MAIN_S)
        main = thresholds(target, m["E_head_uJ"], m["t_head_ms"], m["P_rest_mW"], DELTA_MAIN_S)

        def f_main(e_head: float, tgt: float) -> float:
            # same power: the head duration scales with its energy
            return thresholds(tgt, e_head, m["t_head_ms"] * e_head / m["E_head_uJ"], m["P_rest_mW"],
                              DELTA_MAIN_S)["same_power"]["factor"]

        head[mode] = {
            "source": m["source"], "E_head_uJ": m["E_head_uJ"], "t_head_ms": m["t_head_ms"],
            "P_rest_mW": m["P_rest_mW"], "p_head_mW": main["p_head_mW"], "E_beat_s0_uJ": target,
            "factor_same_power": main["same_power"]["factor"],
            "E_star_same_power_uJ": main["same_power"]["E_star_uJ"],
            "factor_range_by_duration": [main["same_duration"]["factor"], main["zero_duration"]["factor"]],
            "factor_by_delta_s_same_power": {str(r["delta_s"]): r["factor"] for r in rows
                                             if r["mode"] == mode and r["case"] == "same_power"},
            "factor_ci95_endpoints_same_power": [f_main(m["E_head_uJ"] - m["ci_uJ"], target + ci0),
                                                 f_main(m["E_head_uJ"] + m["ci_uJ"], target - ci0)],
            "factor_E_dev_pm15pct_same_power": [f_main(m["E_head_uJ"] * (1.0 - E_DEV_DAY_SPREAD), target),
                                                f_main(m["E_head_uJ"] * (1.0 + E_DEV_DAY_SPREAD), target)],
        }
    head["note"] = ("CI95 endpoints combine the CI95 ends of E_head and E_cycle(s0); they are bounds, not a "
                    "confidence interval of the factor. The +-15 % case scales E_head only (raw E_dev, R4).")
    return rows, head


# ---------------------------------------------------------------------------------------------------------------
# 5. keep-alive power over the H5 states
def h5_keepalive(raw: dict) -> dict:
    rows = {r["state"]: r for r in raw["h5_pconn"]}
    base = rows[H5_BASE]
    for st in H5_KEEPALIVE_STATES:
        r = rows[st]
        same = {k: r[k] == base[k] for k in ("phy", "tx_octets", "tx_power_dbm")}
        if not all(same.values()):
            raise ValueError(f"H5 state {st} changes more than the interval or latency: {same}")
    p0 = float(base["P_conn_gross_mW"])
    ratios = {st: p0 / float(rows[st]["P_conn_gross_mW"]) for st in H5_KEEPALIVE_STATES}
    best = max(ratios, key=ratios.get)
    return {"base_mW": p0,
            "states_mW": {st: float(rows[st]["P_conn_gross_mW"]) for st in H5_KEEPALIVE_STATES},
            "ratio_base_over_state": ratios,
            "paper_states_mW": {st: float(rows[st]["P_conn_gross_mW"]) for st in H5_PAPER_STATES},
            "max_ratio": ratios[best], "max_ratio_state": best,
            "note": "E_beat not recomputed: the effect of these states on the waiting time was not measured"}


# ---------------------------------------------------------------------------------------------------------------
def compute(raw: dict) -> dict:
    energy = ie.compute(raw)
    agree = session_agreement(raw)
    be_rows, be_head = beat_terms(raw, energy)
    hf_rows, hf_head = head_factor(raw, energy)
    h5 = h5_keepalive(raw)
    headline = {
        "abstract": {"head_factor_radio_off": hf_head["radio_off"]["factor_same_power"],
                     "keepalive_power_max_ratio": h5["max_ratio"], "keepalive_power_max_ratio_state": h5["max_ratio_state"]},
        "sect_4_1_session_agreement": {"max_diff_pct": agree["max_diff_pct"], "split": agree["max_diff_split"]},
        "sect_4_3_breakeven": be_head,
        "sect_5a_head_factor": hf_head,
        "sect_5c_keepalive": h5,
    }
    return {"energy": energy, "agreement": agree, "beat_terms": be_rows, "head_factor": hf_rows, "h5": h5,
            "headline": headline}


# ---------------------------------------------------------------------------------------------------------------
# output
def fmt(value):
    if value is None:
        return ""
    if isinstance(value, float) and math.isinf(value):
        return "inf"
    return ie.fmt(value)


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
    locked_sha = check_locked_tool(raw, Path(ie.__file__).read_bytes())
    res = compute(raw)
    checked = check_locked(raw, res["energy"])
    out.mkdir(parents=True)
    outputs = {"sessions.csv": write_csv(out / "sessions.csv", res["agreement"]["rows"]),
               "breakeven_beat.csv": write_csv(out / "breakeven_beat.csv", res["beat_terms"]),
               "head_factor.csv": write_csv(out / "head_factor.csv", res["head_factor"])}
    tool = Path(__file__).read_bytes()
    summary = {
        "schema": SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "energy": "gross at the 5 V VBUS input; FP32 head, 2M PHY, 15 ms interval, peripheral latency 0",
        "tool": {"path": "device/scripts/week13_icisn_whatif.py", "sha256": hashlib.sha256(tool).hexdigest()},
        "locked_tool": {"path": "device/scripts/week13_icisn_energy.py", "sha256": locked_sha,
                        "recomputed_values_matching_committed_csv": checked},
        "inputs": meta,
        "constants": {"delta_main_s": DELTA_MAIN_S, "deltas_s": list(DELTAS_S), "E_dev_day_spread": E_DEV_DAY_SPREAD,
                      "h5_keepalive_states": list(H5_KEEPALIVE_STATES)},
        "headline": res["headline"],
        "outputs_sha256": outputs,
    }
    (out / "summary.json").write_bytes((json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps({"commit": meta["commit"], "headline": res["headline"]["abstract"],
                      "sect_4_1": res["headline"]["sect_4_1_session_agreement"],
                      "free_comm": res["headline"]["sect_4_3_breakeven"]["free_comm"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
