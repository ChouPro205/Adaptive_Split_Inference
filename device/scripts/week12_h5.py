#!/usr/bin/env python3
"""Week 12 H5 (03/12/2026): acceptance of the two PPK2 link sessions and the W11-D9..D13 tables over them.

The week 11 tools (week11_ppk2.py, week11_analysis.py) stay as locked before the lab. Two rules of week 12 are
applied here on top of their output, never by editing them:

W12-D7 (chot 03/12 before session 1 was re-run): session 1 of the plan may be used although `post_radio_off` FAILs,
  when the only events outside the RTC-overflow marks are at most one burst <= 0.5 ms and the post-session mean is
  within 1 % of idle. The post-session window is after the last plan entry, outside every measured block.
W12-D8 (03/12, after the KV260 import): the echo time match of week11_analysis.check_echo_records compares the
  KV260 t_rx_ms (full request reassembled) with the end of marker D2 (last packet handed to the controller) and
  allows +-30 ms around the median. That limit came from week 7 (laptop clock ticks, one 15 ms interval). In the
  slow states (k50, k100, Coded, len27) the queued packets still drain over the air for up to ~150 ms after D2
  falls, so the KV260 time is LATER by the on-air drain and the two-sided check fails although every record is
  matched (count, length sequence, mode sequence, consecutive request_id, connection count, granted parameters).
  The rule is made one-sided: no KV260 t_rx earlier than D2 end - 30 ms (median-centred). The upper side is
  reported (per state) and compared with week11_analysis.transfer_ms, not used as a gate.

accept   one session: reads check_link.json (week11_ppk2.py import), re-evaluates the echo match (W12-D8) and the
         post-session rule (W12-D7), writes check_w12.json + ops_valid_w12.csv (new files)
summary  >= 2 accepted sessions (plan sessions 0 and 1) -> new directory with summary.json, p_conn.csv,
         echo_cells.csv, etx_fits.csv (same layout as week11_ppk2.py summary) + air_rt.csv (protocol G5 v2 section
         5.1: t_air,rt = t_D3 - (t_result - t_req_done), ECHO ack, KV260 durations only, no clock sync) +
         echo_offsets.csv (W12-D8 report)
Run: device/host/.venv/Scripts/python.exe -B device/scripts/week12_h5.py accept --session D:/HUST/ASI_week12/s0-1555
     device/host/.venv/Scripts/python.exe -B device/scripts/week12_h5.py summary \
         --session D:/HUST/ASI_week12/s0-1555 --session D:/HUST/ASI_week12/s1-1659 --out <new dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week11_analysis as an  # noqa: E402
import week11_common as w11  # noqa: E402
import week11_ppk2 as p11  # noqa: E402
import week7_ppk2 as w7p  # noqa: E402

LOWER_LIMIT_MS = 30.0          # W12-D8: KV260 t_rx not earlier than D2 end - 30 ms (week 7 INTERVAL_MATCH_MS)
POST_EXTRA_MAX = 1             # W12-D7: at most one burst outside the RTC marks
POST_EXTRA_MAX_MS = 0.5
POST_DEVIATION_MAX_PCT = 1.0
W12_TOOLS = ("week12_h5.py",)


def echo_records_raw(path: Path) -> list:
    """Echo lines of the imported KV260 log in file order, every field kept (t_result_ms, t_tx_start_ms)."""
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            if e.get("ev", e.get("event")) in ("echo", "echo_rx", "echo_frame"):
                out.append(e)
    return out


def echo_match_w12d8(records: list, seg_rows: list) -> dict:
    """check_echo_records with the one-sided time rule (W12-D8). Also returns the centred offsets per row."""
    base = an.check_echo_records(records, seg_rows)
    echo = [r for r in seg_rows if r["op"] == "ECHO"]
    if "reason" in base:
        return {**base, "rule": "W12-D8"}
    off = np.array([x["t_rx_ms"] - (r["active_end_sample"] * an.DT_MS - r["t_wait_ms"]) for r, x in zip(echo, records)],
                   float)
    centred = off - np.median(off)
    lower_ok = bool(off.size == len(echo) and centred.min() > -LOWER_LIMIT_MS)
    ok = bool(base["lengths_equal_plan"] and base["modes_equal_plan"] and base["request_ids_consecutive"] and lower_ok)
    return {"pass": ok, "lengths_equal_plan": base["lengths_equal_plan"], "modes_equal_plan": base["modes_equal_plan"],
            "request_ids_consecutive": base["request_ids_consecutive"], "time_lower_ok": lower_ok,
            "min_centred_ms": float(centred.min()), "max_centred_ms": float(centred.max()),
            "two_sided_week11": {"pass": base["time_match"], "max_abs_offset_ms": base["max_abs_offset_ms"]},
            "limit_ms": LOWER_LIMIT_MS, "rule": "W12-D8", "_centred": centred.tolist()}


def post_rule_w12d7(post: dict, on_s: float) -> dict:
    """W12-D7 on the post-session details of check_link.json (radio_rule_w10 already split the events at the RTC
    marks; on_s = DUT power-on in trace seconds, the origin of that split)."""
    rule = post.get("radio_rule_w10") or {}
    if rule.get("pass"):
        return {"pass": True, "applied": False}
    extra = rule.get("events_elsewhere_s_from_on") or []
    outside = {round(float(t), 4) for t in extra}
    durations = [float(e["duration_ms"]) for e in post.get("events_above_3mA") or []
                 if round(float(e["t_s"]) - on_s, 4) in outside]
    ok = (bool(post.get("found")) and len(extra) <= POST_EXTRA_MAX and len(durations) == len(extra)
          and all(d <= POST_EXTRA_MAX_MS for d in durations)
          and abs(post.get("deviation_from_idle_pct", float("inf"))) < POST_DEVIATION_MAX_PCT)
    return {"pass": bool(ok), "applied": True, "events_outside_rtc_marks_s_from_on": extra,
            "outside_durations_ms": durations, "deviation_from_idle_pct": post.get("deviation_from_idle_pct"),
            "rule": f"W12-D7: <= {POST_EXTRA_MAX} burst <= {POST_EXTRA_MAX_MS} ms outside the RTC marks and post mean "
                    f"within {POST_DEVIATION_MAX_PCT} % of idle"}


def cmd_accept(args) -> int:
    out = Path(args.session)
    check = w7p.load_json(out / "check_link.json")
    rows = p11.rows_from_csv(out / "analysis" / "ops.csv")
    blocks = an.block_table(rows)
    raw = echo_records_raw(out / "edge" / "kv260_echo_raw.jsonl")
    records = an.normalize_echo_records((out / "edge" / "kv260_echo.jsonl").read_text(encoding="utf-8").splitlines())
    echo = echo_match_w12d8(records, rows)
    centred = echo.pop("_centred", [])
    trace_info = w7p.load_json(out / "analysis" / "summary.json")["trace"]
    post = post_rule_w12d7(check.get("post_session") or {}, trace_info.get("dut_power_on_sample", 0) / an.FS)
    checks = dict(check["checks"])
    replaced = {}
    if not checks.get("kv260_one_echo_record_per_entry"):
        replaced["kv260_one_echo_record_per_entry"] = "W12-D8"
    checks["kv260_one_echo_record_per_entry"] = echo["pass"]
    if not checks.get("post_radio_off"):
        replaced["post_radio_off"] = "W12-D7"
        checks["post_radio_off"] = post["pass"]
    status = "PASS" if all(checks.values()) else "FAIL"
    # t_edge, t_result, t_tx_start per echo row (same order as the KV260 log, W12-D8 matched)
    echo_rows = [r for r in rows if r["op"] == "ECHO"]
    for r, x, c in zip(echo_rows, raw, centred):
        r["t_edge_ms"] = x["t_tx_done_ms"] - x["t_rx_ms"]
        r["t_kv_result_ms"] = x.get("t_result_ms", float("nan")) - x["t_rx_ms"] if x.get("t_result_ms") else None
        r["t_kv_tx_start_ms"] = x.get("t_tx_start_ms", float("nan")) - x["t_rx_ms"] if x.get("t_tx_start_ms") else None
        r["request_id"] = x["request_id"]
        r["echo_offset_centred_ms"] = c
    w7p.write_new_json(out / "check_w12.json", {
        "schema": "week12-h5-accept/1", "status": status, "checks": checks, "replaced_checks": replaced,
        "source_check": "check_link.json", "source_check_sha256": w7p.sha256(out / "check_link.json"),
        "echo_match_w12d8": echo, "post_w12d7": post,
        "tool_sha256": {n: w7p.sha256(HERE / n) for n in W12_TOOLS},
        "created_utc": datetime.now(timezone.utc).isoformat()})
    if echo["pass"]:
        cols = p11.VALID_COLUMNS + ["request_id", "t_kv_result_ms", "t_kv_tx_start_ms", "echo_offset_centred_ms"]
        with open(out / "ops_valid_w12.csv", "x", encoding="utf-8", newline="") as handle:
            w = csv.DictWriter(handle, cols, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(an.valid_rows(rows, blocks))
    for k, v in checks.items():
        print(f"{'PASS' if v else 'FAIL'} {k}{'  (' + replaced[k] + ')' if k in replaced else ''}")
    print(f"RESULT w12: {status} -> {out}")
    return 0 if status == "PASS" else 1


def _num(v):
    if v in ("", None):
        return None
    try:
        return float(v)
    except ValueError:
        return v


def valid_from_csv(path: Path) -> list:
    rows = []
    with Path(path).open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            row = {k: _num(v) for k, v in r.items()}
            for k in ("op", "state_name", "burst_error"):
                row[k] = r[k] or None
            for k in ("index", "block", "state", "a", "b", "n_ev_tx", "request_id"):
                if row.get(k) is not None:
                    row[k] = int(row[k])
            rows.append(row)
    return rows


def air_rt_table(rows_by: dict) -> dict:
    """t_air,rt = t_D3 - (t_result - t_req_done)_KV260 for ECHO ack rows (protocol G5 v2 section 5.1); t_D3 = the
    WAIT window of the trace (D2 end -> reply parsed). Grouped by state, latency flag and size."""
    out = {}
    for st in w11.STATES:
        for flags in (w11.ECHO_ACK, w11.ECHO_ACK | w11.ECHO_LATENCY_OFF):
            rs = [r for v in rows_by.values() for r in v if r["op"] == "ECHO" and r["state"] == st.index
                  and r["b"] == flags and r.get("t_kv_result_ms") is not None]
            if not rs:
                continue
            per_b = {}
            for size in sorted({r["a"] for r in rs}):
                x = [r["t_wait_ms"] - r["t_kv_result_ms"] for r in rs if r["a"] == size]
                per_b[size] = x
            allx = [r["t_wait_ms"] - r["t_kv_result_ms"] for r in rs]
            small = [r["t_wait_ms"] - r["t_kv_result_ms"] for r in rs if r["a"] <= 256]
            out[f"{st.name}|{'L_off' if flags & w11.ECHO_LATENCY_OFF else 'L_on'}"] = {
                "state": st.name, "latency_flag": "off" if flags & w11.ECHO_LATENCY_OFF else "on",
                "interval_ms": st.interval_ms, "latency": st.latency, "phy": w11.PHY_NAMES[st.phy],
                "all": _desc(allx), "le_256B": _desc(small),
                "kv_result_minus_rx_ms": _desc([r["t_kv_result_ms"] for r in rs]),
                "per_B": {str(k): _desc(v) for k, v in per_b.items()}}
    return out


def _desc(x) -> dict:
    a = np.asarray(list(x), float)
    if a.size == 0:
        return {"n": 0}
    return {"n": int(a.size), "mean": float(a.mean()), "median": float(np.median(a)), "p95": float(np.percentile(a, 95)),
            "min": float(a.min()), "max": float(a.max())}


def offsets_table(rows_by: dict) -> list:
    out = []
    for s, rs in rows_by.items():
        for st in w11.STATES:
            g = [r for r in rs if r["op"] == "ECHO" and r["state"] == st.index and r.get("echo_offset_centred_ms") is not None]
            if not g:
                continue
            c = np.array([r["echo_offset_centred_ms"] for r in g])
            est = np.array([an.transfer_ms(st, int(r["a"]), 1) for r in g])
            out.append({"session": s, "state": st.name, "n": len(g), "min_ms": float(c.min()),
                        "median_ms": float(np.median(c)), "max_ms": float(c.max()),
                        "max_minus_transfer_slow_ms": float((c - est).max())})
    return out


def cmd_summary(args) -> int:
    if len(args.session) < 2:
        raise SystemExit("summary needs >= 2 accepted sessions")
    rows_by, blocks_by, used = {}, {}, {}
    for path in map(Path, args.session):
        acc = w7p.load_json(path / "check_w12.json")
        if acc.get("status") != "PASS":
            raise SystemExit(f"{path}: check_w12.json is not PASS")
        record = w7p.load_json(path / "session.json")
        key = f"s{record['plan_session']}-{path.name}"
        rows_by[key] = valid_from_csv(path / "ops_valid_w12.csv")
        blocks_by[key] = an.block_table(p11.rows_from_csv(path / "analysis" / "ops.csv"))
        used[key] = {"dir": str(path), "result": str(path / "check_w12.json"), "plan_session": record["plan_session"],
                     "replaced_checks": acc.get("replaced_checks")}
    if len({v["plan_session"] for v in used.values()}) < 2:
        raise SystemExit("summary needs both plan sessions (0 and 1)")
    out = w7p.new_out(args.out)
    result = an.summary(rows_by, blocks_by)
    air = air_rt_table(rows_by)
    offs = offsets_table(rows_by)
    tools = {n: w7p.sha256(HERE / n) for n in p11.TOOLS + W12_TOOLS if (HERE / n).exists()}
    w7p.write_new_json(out / "summary.json", {"schema": "week12-h5-summary/1", "decisions": ["W12-D7", "W12-D8"],
                                              "sessions": used, "tool_sha256": tools, **result, "air_rt": air,
                                              "echo_offsets_w12d8": offs})
    with open(out / "p_conn.csv", "x", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["state", "phy", "interval_ms", "latency", "tx_octets", "tx_power_dbm", "n", "P_conn_gross_mW",
                    "ci95_half_mW", "session_range_pct", "P_conn_net_mW"])
        for name, v in result["P_conn"].items():
            g = v["P_conn_gross_mW"]
            w.writerow([name, v["phy"], v["interval_ms"], v["latency"], v["tx_octets"], v["tx_power_dbm"], g.get("n"),
                        g.get("mean"), g.get("ci95_half"), g.get("session_range_pct"), v["P_conn_net_mW"]])
    with open(out / "echo_cells.csv", "x", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        keys = ("E_burst_uJ", "t_burst_ms", "E_burst_marg_uJ", "n_ev_tx", "E_op_uJ", "t_op_ms", "E_op_marg_uJ",
                "E_tx_uJ", "t_tx_ms", "E_wait_uJ", "t_wait_ms", "E_echo_uJ", "E_tx_marg_uJ", "E_wait_marg_uJ",
                "E_after_tx_uJ")
        w.writerow(["state", "B", "flags", "usable", "burst_errors"] +
                   [f"{k}_{s}" for k in keys for s in ("mean", "ci95_half", "range_pct")])
        for c in result["echo_cells"].values():
            w.writerow([c["state_name"], c["B"], c["flags"], c["usable"], c["burst_errors"]] +
                       [x for k in keys for x in (c[k].get("mean"), c[k].get("ci95_half"), c[k].get("session_range_pct"))])
    with open(out / "etx_fits.csv", "x", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["state", "alpha_full_uJ", "beta_full_uJ_per_B", "r2_teacher7_full", "teacher_r2_pass",
                    "beta_full_all_ops", "r2_full_all_ops", "alpha_op_marg_uJ", "beta_prime_uJ_per_B",
                    "r2_op_marg_teacher7", "beta_prime_all_ops", "n_ev_per_B", "burst_errors",
                    "alpha_marker_uJ", "beta_marker_uJ_per_B", "r2_marker_teacher7", "marker_teacher_r2_pass",
                    "E_wait_slope_uJ_per_B"])
        for v in result["E_tx_fits"].values():
            t, o, b, ba, k = (v["teacher_fit"], v["all_ops_fit"], v["breakeven_beta_teacher_fit"],
                              v["breakeven_beta_all_ops_fit"], v["marker_teacher_fit"])
            w.writerow([v["state_name"], t.get("intercept"), t.get("slope"), t.get("r2"), v["teacher_r2_pass"],
                        o.get("slope"), o.get("r2"), b.get("intercept"), b.get("slope"), b.get("r2"), ba.get("slope"),
                        v["n_ev_vs_B"].get("slope"), v["burst_errors"], k.get("intercept"), k.get("slope"), k.get("r2"),
                        v["marker_teacher_r2_pass"], v["E_wait_vs_B_ack"].get("slope")])
    with open(out / "air_rt.csv", "x", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["state", "phy", "interval_ms", "latency", "latency_flag", "n", "t_air_rt_mean_ms",
                    "t_air_rt_median_ms", "t_air_rt_p95_ms", "n_le_256B", "t_air_rt_le_256B_median_ms",
                    "kv_result_minus_rx_median_ms"])
        for v in air.values():
            a, s = v["all"], v["le_256B"]
            w.writerow([v["state"], v["phy"], v["interval_ms"], v["latency"], v["latency_flag"], a["n"], a["mean"],
                        a["median"], a["p95"], s.get("n"), s.get("median"), v["kv_result_minus_rx_ms"].get("median")])
    with open(out / "echo_offsets.csv", "x", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, list(offs[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(offs)
    print(f"summary -> {out}; states missing: {result['states_missing']}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("accept")
    a.add_argument("--session", required=True)
    a.set_defaults(func=cmd_accept)
    s = sub.add_parser("summary")
    s.add_argument("--session", action="append", default=[])
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_summary)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
