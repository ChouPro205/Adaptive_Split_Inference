#!/usr/bin/env python3
"""ICISN 2027 paper, Sect. 5: raw offloading per beat at the low-power H5 connection states (week 13, 14/12/2026).

The script measures nothing. It reads committed files through `git show <ref>:<path>`, records the SHA-256 of each
LF blob, and imports the locked what-if tool `week13_icisn_whatif.py` (commit 7911227), which itself imports the
locked energy tool `week13_icisn_energy.py` (commit 52217c4). Before using them it checks that both files have the
SHA-256 recorded in their committed summaries and that the locked per-beat and break-even tables are reproduced.
Neither tool nor any committed result is edited.

Question. Sect. 5 of the draft reports that a 100 ms connection interval or peripheral latency 9 cut the keep-alive
power P_conn four- to five-fold (H5, 03/12), but did not recompute the energy per beat, because the inference cycle
was not measured in those states. H5 did measure, in every state, an ECHO of a frame of the same length as the s0
inference frame (436 B = 68 + 8C + CL with C = 1, L = 360) and the device's energy above keep-alive power during
that exchange (E_op_marg = E_op - P_conn * t_op, CTRL to end of WAIT, KV260 answering with a 72-byte ECHO-ACK).

Model (gross energy at the 5 V VBUS input, FP32 head, 2M PHY, s0, beat period Delta):

    E_beat(s0) = E_ctrl + E_dev + C_comm + P_conn * (Delta - t_ctrl - t_dev)                          (*)

with C_comm = E_tx + E_wait - P_conn * (t_tx + t_wait), the transmit and waiting energy above keep-alive power (the
free-communication quantity of the locked what-if tool). At the measured state (15 ms, latency 0, week 10) (*)
reproduces the locked E_beat(s0) exactly. For an H5 state X the script keeps E_ctrl, E_dev, t_ctrl and t_dev of
week 10 and replaces

    P_conn  -> P_conn(X)                                         (H5 p_conn.csv, gross)
    C_comm  -> C_comm(week 10) + [E_op_marg(X) - E_op_marg(base)]  (H5 echo_cells.csv, B = 436, ECHO-ACK)

that is, the H5 ECHO supplies only the change between states, and the absolute level stays that of the real
inference cycle. This follows the rule of protocol draft 4, section 5.2 (risk R19: an H5 ECHO frames its data in the
CTRL window, so its absolute E_tx differs from the inference cycle; use H5 for differences between states). As a
sensitivity the script also reports the variant C_comm(X) = E_op_marg(X) (H5 level used directly) and the gap
between C_comm(week 10) and E_op_marg(base).

Assumptions (stated in the output, not measured):
  - E_ctrl and E_dev at s0 (0.8 ms of 800 ms) do not change with the connection state.
  - Same connection events. The estimate is used only for a state without peripheral latency whose interval is
    longer than the mean edge time at s0 (Table 1 t_edge, 57.4 ms): the frame leaves at the first event after CTRL
    and the logits come back at the next event, as the ECHO-ACK does (H5 t_op at k100 = 150 ms, half an interval
    of waiting for the first event plus one interval). The script refuses a headline state that breaks this. At
    15 ms the inference waits about four more events than the ECHO; that extra waiting is inside C_comm(week 10)
    and is carried to the state, which can only raise E_beat(s0) (smaller, more conservative head factor).
  - States with peripheral latency (L2, L4, L9) are listed in states.csv for both ECHO variants (latency kept
    during WAIT, flags 1; latency off during WAIT, flags 3) but are not used: with latency the device's wake-up
    pattern while it waits about 57 ms for the logits differs from the ECHO's (about 24-35 ms), so the ECHO
    difference does not carry over.

Head factor for local inference with the radio off (as in the locked what-if tool, same functions): the s10 head of
week 9 (E_dev 5238.4 uJ, 377.7 ms, radio off) must fall to E* so that E_head* + P_idle * (Delta - t_head*) stays
below E_beat(s0, X); main case same power, range over run-time cases, and E_head +-15 % (raw day-to-day spread, R4).
The connection-kept factor is not recomputed: the head energy with the radio on was measured only at 15 ms.

Run (repo root): device/host/.venv/Scripts/python.exe -B device/scripts/week13_icisn_keepalive.py \
    --out results/week13/device/icisn-keepalive-20261214
Options: --git-ref <commit> (default HEAD). The output directory must not exist, so results are never overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_icisn_whatif as wi  # noqa: E402  (locked tool, imported, never edited)

ie = wi.ie
REPO = wi.REPO
SCHEMA = "week13-icisn-keepalive/1"
WHATIF_DIR = "results/week13/device/icisn-whatif-20261208"
INPUTS = {
    **wi.INPUTS,
    "h5_echo": "results/week12/device/summary/summary-h5-20261203/echo_cells.csv",
    "whatif_summary": f"{WHATIF_DIR}/summary.json",
}
H5_BASE = wi.H5_BASE
H5_STATES = wi.H5_KEEPALIVE_STATES          # 2M, only the interval or the peripheral latency changed
H5_PAPER_STATES = wi.H5_PAPER_STATES        # k100, L9 (keep-alive power quoted in Sect. 5)
ESTIMATE_STATES = ("k100",)                 # per-beat estimate: no peripheral latency, interval > t_edge(s0)
ECHO_ACK = 0x01                             # week11_common.ECHO_ACK: KV260 answers with a 72-byte ECHO-ACK
ECHO_LATENCY_OFF = 0x02                     # week11_common.ECHO_LATENCY_OFF: latency switched off during WAIT
FLAG_VARIANTS = {ECHO_ACK: "echo_ack", ECHO_ACK | ECHO_LATENCY_OFF: "echo_ack_latency_off_in_wait"}
I1_HEADER_CRC_B = 68                        # contracts/i1_device_edge_packet_v2.md: total_length = 68 + 8C + CL
I1_PER_CHANNEL_B = 8
IDENTITY_REL = 1e-9
WHATIF_REL = 1e-9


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


def check_whatif_tool(raw: dict, tool_bytes: bytes) -> str:
    """The imported what-if tool must be the file whose SHA-256 its committed summary records."""
    want = raw["whatif_summary"]["tool"]["sha256"]
    got = hashlib.sha256(tool_bytes).hexdigest()
    if got != want:
        raise ValueError(f"week13_icisn_whatif.py on disk has sha256 {got}, the committed what-if summary records "
                         f"{want} (check LF line endings and that the file is the committed version)")
    return got


def check_whatif_headline(raw: dict, wres: dict) -> dict:
    """The recomputed what-if values used here must equal the committed what-if summary."""
    old = raw["whatif_summary"]["headline"]
    new = wres["headline"]
    pairs = {
        "C_comm_s0_uJ": (new["sect_4_3_breakeven"]["free_comm"]["C_comm_s0_uJ"],
                         old["sect_4_3_breakeven"]["free_comm"]["C_comm_s0_uJ"]),
        "E_beat_s0_uJ": (new["sect_4_3_breakeven"]["E_beat_s0_uJ"], old["sect_4_3_breakeven"]["E_beat_s0_uJ"]),
        "head_factor_radio_off": (new["sect_5a_head_factor"]["radio_off"]["factor_same_power"],
                                  old["sect_5a_head_factor"]["radio_off"]["factor_same_power"]),
        "P_conn_main_mW": (new["sect_4_3_breakeven"]["P_conn_mW"], old["sect_4_3_breakeven"]["P_conn_mW"]),
    }
    for k, (a, b) in pairs.items():
        if not math.isclose(a, b, rel_tol=WHATIF_REL, abs_tol=1e-12):
            raise ValueError(f"what-if value {k} recomputed as {a}, committed {b}")
    return {k: v[0] for k, v in pairs.items()}


# ---------------------------------------------------------------------------------------------------------------
# model
def s0_terms(raw: dict, energy: dict) -> dict:
    """Week 10 terms of (*) at s0, and the check that (*) reproduces the locked E_beat(s0) at every Delta."""
    r = {int(x["split"]): x for x in raw["table_w10"]}[0]
    p = energy["pconn"]["main_mW"]
    e_dev, e_tx, e_wait = (ie.fnum(r, k) for k in ("E_dev_uJ_mean", "E_tx_uJ_mean", "E_wait_uJ_mean"))
    t_dev, t_tx, t_wait = (ie.fnum(r, k) for k in ("t_dev_ms_mean", "t_tx_ms_mean", "t_wait_ms_mean"))
    e_ctrl = ie.fnum(r, "E_cycle_uJ_mean") - e_dev - e_tx - e_wait
    t_ctrl = ie.fnum(r, "t_cycle_ms_mean") - t_dev - t_tx - t_wait
    c_comm = e_tx + e_wait - p * (t_tx + t_wait)
    channels, length = int(r["channels"]), int(r["length"])
    terms = {"E_ctrl_uJ": e_ctrl, "E_dev_uJ": e_dev, "t_ctrl_ms": t_ctrl, "t_dev_ms": t_dev, "C_comm_uJ": c_comm,
             "P_conn_mW": p, "frame_B": I1_HEADER_CRC_B + I1_PER_CHANNEL_B * channels + channels * length}
    locked = {r2["delta_s"]: r2["E_beat_uJ"] for r2 in energy["per_beat"]
              if r2["mode"] == "radio_on" and r2["split"] == 0}
    for delta, want in locked.items():
        got = e_beat_s0(terms, c_comm, p, delta)
        if not math.isclose(got, want, rel_tol=IDENTITY_REL):
            raise ValueError(f"(*) gives E_beat(s0) = {got} uJ at Delta {delta} s, the locked tool {want} uJ")
    terms["E_beat_uJ_by_delta_s"] = {str(d): v for d, v in sorted(locked.items(), reverse=True)}
    return terms


def e_beat_s0(terms: dict, c_comm_uj: float, p_conn_mw: float, delta_s: float) -> float:
    return (terms["E_ctrl_uJ"] + terms["E_dev_uJ"] + c_comm_uj
            + p_conn_mw * (delta_s * 1000.0 - terms["t_ctrl_ms"] - terms["t_dev_ms"]))


def echo_cells(raw: dict, frame_b: int) -> dict:
    """E_op_marg of the H5 ECHO with a frame of the s0 length, per (state, flags); usable cells only."""
    out = {}
    for r in raw["h5_echo"]:
        if int(r["B"]) != frame_b or r["usable"] != "True":
            continue
        flags = int(r["flags"])
        if flags not in FLAG_VARIANTS:
            continue
        out[(r["state"], flags)] = {"E_op_marg_uJ": float(r["E_op_marg_uJ_mean"]),
                                    "ci95_half_uJ": float(r["E_op_marg_uJ_ci95_half"]),
                                    "session_range_pct": float(r["E_op_marg_uJ_range_pct"]),
                                    "t_op_ms": float(r["t_op_ms_mean"])}
    if (H5_BASE, ECHO_ACK) not in out:
        raise ValueError(f"H5 echo_cells.csv has no usable base ECHO-ACK cell at B = {frame_b}")
    return out


def state_rows(raw: dict, energy: dict, terms: dict, wres: dict) -> list[dict]:
    pconn = {r["state"]: float(r["P_conn_gross_mW"]) for r in raw["h5_pconn"]}
    cells = echo_cells(raw, terms["frame_B"])
    base = cells[(H5_BASE, ECHO_ACK)]
    radio_off = wres["headline"]["sect_5a_head_factor"]["radio_off"]
    e_head, t_head, p_idle = radio_off["E_head_uJ"], radio_off["t_head_ms"], radio_off["P_rest_mW"]
    rows = []
    for st in (H5_BASE,) + H5_STATES:
        for flags, variant in FLAG_VARIANTS.items():
            cell = cells.get((st, flags))
            if cell is None:
                continue
            d_comm = cell["E_op_marg_uJ"] - base["E_op_marg_uJ"]
            d_comm_ci = math.hypot(cell["ci95_half_uJ"], base["ci95_half_uJ"]) if st != H5_BASE else 0.0
            c_comm = terms["C_comm_uJ"] + d_comm
            for delta in ie.DELTAS_S:
                e_beat = e_beat_s0(terms, c_comm, pconn[st], delta)
                e_beat_direct = e_beat_s0(terms, cell["E_op_marg_uJ"], pconn[st], delta)
                th = wi.thresholds(e_beat, e_head, t_head, p_idle, delta)

                def f_same_power(e_h: float, target: float) -> float:
                    return wi.thresholds(target, e_h, t_head * e_h / e_head, p_idle, delta)["same_power"]["factor"]

                rows.append({
                    "state": st, "flags": flags, "variant": variant, "delta_s": delta,
                    "P_conn_mW": pconn[st], "E_op_marg_uJ": cell["E_op_marg_uJ"],
                    "E_op_marg_ci95_half_uJ": cell["ci95_half_uJ"], "t_op_ms": cell["t_op_ms"],
                    "dC_comm_vs_base_uJ": d_comm, "dC_comm_ci95_half_uJ": d_comm_ci, "C_comm_uJ": c_comm,
                    "E_beat_s0_uJ": e_beat,
                    "E_beat_s0_low_uJ": e_beat_s0(terms, c_comm - d_comm_ci, pconn[st], delta),
                    "E_beat_s0_high_uJ": e_beat_s0(terms, c_comm + d_comm_ci, pconn[st], delta),
                    "E_beat_s0_direct_uJ": e_beat_direct,
                    "keepalive_share_pct": 100.0 * pconn[st] * (delta * 1000.0 - terms["t_ctrl_ms"]
                                                                - terms["t_dev_ms"]) / e_beat,
                    "E_star_same_power_uJ": th["same_power"]["E_star_uJ"],
                    "factor_same_power": th["same_power"]["factor"],
                    "factor_same_duration": th["same_duration"]["factor"],
                    "factor_zero_duration": th["zero_duration"]["factor"],
                    "factor_direct_same_power": wi.thresholds(e_beat_direct, e_head, t_head, p_idle,
                                                              delta)["same_power"]["factor"],
                    "factor_E_head_minus15pct": f_same_power(e_head * (1.0 - wi.E_DEV_DAY_SPREAD), e_beat),
                    "factor_E_head_plus15pct": f_same_power(e_head * (1.0 + wi.E_DEV_DAY_SPREAD), e_beat),
                })
    return rows


def check_same_events(raw: dict, state: str) -> dict:
    """A headline state must have no peripheral latency and an interval longer than the mean s0 edge time."""
    st = {r["state"]: r for r in raw["h5_pconn"]}[state]
    s0 = {int(x["split"]): x for x in raw["table_w10"]}[0]
    interval, latency, t_edge = float(st["interval_ms"]), int(st["latency"]), ie.fnum(s0, "t_edge_ms_mean")
    if latency != 0 or not t_edge < interval:
        raise ValueError(f"state {state}: latency {latency}, interval {interval} ms, s0 edge time {t_edge} ms; "
                         "the ECHO difference carries over only with latency 0 and interval > edge time")
    return {"interval_ms": interval, "latency": latency, "t_edge_s0_ms": t_edge}


def headline(rows: list[dict], terms: dict, base_gap: float, wvals: dict, raw: dict, radio_off: dict) -> dict:
    main = [r for r in rows if r["delta_s"] == ie.DELTA_MAIN_S]
    out = {"delta_s": ie.DELTA_MAIN_S,
           "s0_week10": {"E_beat_s0_uJ": terms["E_beat_uJ_by_delta_s"][str(ie.DELTA_MAIN_S)],
                         "C_comm_uJ": terms["C_comm_uJ"], "head_factor_radio_off": wvals["head_factor_radio_off"]},
           "echo_base_vs_inference": {"E_op_marg_base_uJ": terms["C_comm_uJ"] - base_gap,
                                      "C_comm_week10_uJ": terms["C_comm_uJ"], "gap_uJ": base_gap,
                                      "gap_pct": 100.0 * base_gap / terms["C_comm_uJ"]},
           "paper_states": {}}
    for st in ESTIMATE_STATES:
        if st not in H5_PAPER_STATES:
            raise ValueError(f"estimate state {st} is not one of the states quoted in Sect. 5")
        events = check_same_events(raw, st)
        cand = [r for r in main if r["state"] == st]
        if len(cand) != 1:
            raise ValueError(f"state {st}: expected one usable ECHO-ACK cell, found {len(cand)}")
        cons = cand[0]
        lo, hi = cons["E_beat_s0_low_uJ"], cons["E_beat_s0_high_uJ"]
        f_ci = [wi.thresholds(e, radio_off["E_head_uJ"], radio_off["t_head_ms"], radio_off["P_rest_mW"],
                              ie.DELTA_MAIN_S)["same_power"]["factor"] for e in (hi, lo)]
        out["paper_states"][st] = {
            "same_events_check": events,
            "variant_used": cons["variant"], "P_conn_mW": cons["P_conn_mW"],
            "dC_comm_vs_base_uJ": cons["dC_comm_vs_base_uJ"], "dC_comm_ci95_half_uJ": cons["dC_comm_ci95_half_uJ"],
            "E_beat_s0_uJ": cons["E_beat_s0_uJ"],
            "E_beat_s0_range_uJ": [cons["E_beat_s0_low_uJ"], cons["E_beat_s0_high_uJ"]],
            "E_beat_s0_direct_uJ": cons["E_beat_s0_direct_uJ"],
            "E_beat_ratio_15ms_over_state": terms["E_beat_uJ_by_delta_s"][str(ie.DELTA_MAIN_S)] / cons["E_beat_s0_uJ"],
            "keepalive_share_pct": cons["keepalive_share_pct"],
            "factor_same_power": cons["factor_same_power"],
            "factor_range_by_duration": [cons["factor_same_duration"], cons["factor_zero_duration"]],
            "factor_E_head_pm15pct": [cons["factor_E_head_minus15pct"], cons["factor_E_head_plus15pct"]],
            "factor_range_by_dC_ci95": f_ci,
            "factor_direct_same_power": cons["factor_direct_same_power"],
        }
    out["not_used"] = {
        "states": sorted({r["state"] for r in main if r["state"] not in ESTIMATE_STATES and r["state"] != H5_BASE}),
        "reason": "peripheral latency (wake-up pattern while waiting for the logits differs from the ECHO) or an "
                  "interval not longer than the s0 edge time; rows kept in states.csv for reference only",
    }
    return out


def compute(raw: dict) -> dict:
    wres = wi.compute(raw)
    wvals = check_whatif_headline(raw, wres)
    energy = wres["energy"]
    terms = s0_terms(raw, energy)
    if terms["frame_B"] != 436:
        raise ValueError(f"s0 frame length {terms['frame_B']} B, expected 436 B")
    rows = state_rows(raw, energy, terms, wres)
    base_cell = echo_cells(raw, terms["frame_B"])[(H5_BASE, ECHO_ACK)]
    base_gap = terms["C_comm_uJ"] - base_cell["E_op_marg_uJ"]
    h5 = wi.h5_keepalive(raw)                    # refuses a state that changes more than interval or latency
    return {"whatif": wres, "terms": terms, "rows": rows, "h5_keepalive": h5,
            "headline": headline(rows, terms, base_gap, wvals, raw,
                                 wres["headline"]["sect_5a_head_factor"]["radio_off"])}


# ---------------------------------------------------------------------------------------------------------------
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
    energy_sha = wi.check_locked_tool(raw, Path(ie.__file__).read_bytes())
    whatif_sha = check_whatif_tool(raw, Path(wi.__file__).read_bytes())
    res = compute(raw)
    checked = wi.check_locked(raw, res["whatif"]["energy"])
    out.mkdir(parents=True)
    outputs = {"states.csv": wi.write_csv(out / "states.csv", res["rows"])}
    tool = Path(__file__).read_bytes()
    terms = {k: v for k, v in res["terms"].items()}
    summary = {
        "schema": SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "energy": "gross at the 5 V VBUS input; FP32 head, 2M PHY, s0 (raw offloading); estimate, not a measurement "
                  "of the inference cycle in the H5 states",
        "tool": {"path": "device/scripts/week13_icisn_keepalive.py", "sha256": hashlib.sha256(tool).hexdigest()},
        "locked_tools": {
            "week13_icisn_energy.py": {"sha256": energy_sha, "recomputed_values_matching_committed_csv": checked},
            "week13_icisn_whatif.py": {"sha256": whatif_sha},
        },
        "inputs": meta,
        "model": {
            "E_beat_s0": "E_ctrl + E_dev + C_comm + P_conn * (Delta - t_ctrl - t_dev)",
            "C_comm_state": "C_comm(week 10) + [E_op_marg(state) - E_op_marg(base)], H5 ECHO-ACK, B = 436",
            "assumptions": [
                "E_ctrl, E_dev, t_ctrl, t_dev of s0 unchanged by the connection state",
                "the longer edge time of inference (about 57 ms vs 2 ms for ECHO) adds little energy above P_conn",
                "same connection events as the ECHO: headline only for k100 (latency 0, interval 100 ms > "
                "t_edge(s0) 57.4 ms); latency states listed, not used",
                "radio-off head factor as in week13_icisn_whatif.py (same power main case)",
            ],
        },
        "s0_terms_week10": terms,
        "headline": res["headline"],
        "outputs_sha256": outputs,
    }
    (out / "summary.json").write_bytes((json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps({"commit": meta["commit"], "headline": res["headline"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
