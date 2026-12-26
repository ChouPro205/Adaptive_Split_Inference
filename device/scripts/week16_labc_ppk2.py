#!/usr/bin/env python3
"""Week 16, CH8: PPK2 sessions of lab C (plans in experiments/labc, validity rules of its README section 3).

  session  --port COMx --session bench --image <build dir, mode auto> --receipt <dfu json> --temp-c 25 --out <new dir>
           [--voltage-mv 3700]    capture, segmentation, checks, tables
  recheck  --out <session dir>    segmentation, checks and tables again from the raw capture (new files)

Power: PPK2 Source Meter through the VBUS breakout. Laptop on AC, Best performance, not used during the capture. Close the
Power Profiler first. Every entry of the plan starts with a rising edge of D4; each 10 us sample belongs to the phase whose
marker is the only one set. Energies are gross at the supply input; `net` takes off the idle power with the radio off, `core`
is the intercept of E = a + b x (share of 1 ms blocks above 3.6 mA), as in weeks 9 to 13. Exit 0 = PASS.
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
import energy_phases as ep  # noqa: E402
import measure_energy as me  # noqa: E402
import week7_ppk2 as w7p  # noqa: E402
import week9_figures as w9f  # noqa: E402
import week9_ppk2 as w9p  # noqa: E402
import week10_ble as w10b  # noqa: E402
import week10_ppk2 as w10p  # noqa: E402
import week16_labc_plan as plan  # noqa: E402
import week16_labc_radio as radio  # noqa: E402

FS, MS = ep.SAMPLE_RATE_HZ, 1000.0 / ep.SAMPLE_RATE_HZ
CH = {"dev": 0, "link": 1, "tx": 2, "wait": 3, "ctrl": 4}          # link: also the Rice encoder and EDGE_STATUS pulses
MASK = sum(1 << c for c in CH.values())
PLANS = plan.ROOT / "experiments/labc"
REFUSED_PULSES, REFUSED_MS, REFUSED_WINDOW_MS = 5, 1.0, 15.0
BOOT_IDLE_S, POST_S, SPARE_S = 15.0, 25.0, 15.0
IDLE_TOLERANCE_PCT = 10.0
TOOLS = ("week16_labc_ppk2.py", "week16_labc_radio.py", "week16_labc_plan.py", "week11_analysis.py", "week10_ppk2.py", "week10_ble.py", "week9_ppk2.py", "week9_figures.py", "week7_ppk2.py",
         "measure_energy.py", "energy_phases.py")
COLUMNS = ["index", "block", "op", "radio_id", "arg", "beat", "value", "result", "errors", "start_sample", "ctrl_end_sample", "active_end_sample",
           "stop_sample", "t_ctrl_ms", "t_dev_ms", "t_link_ms", "t_tx_ms", "t_wait_ms", "t_gap_ms", "t_active_ms", "E_ctrl_uJ", "E_dev_uJ",
           "E_link_uJ", "E_tx_uJ", "E_wait_uJ", "E_gap_uJ", "E_active_uJ", "E_window_uJ", "t_window_ms", "dev_high_fraction", "status_pulses",
           "in_state", "secure", "C_uJ", "E_beat_uJ"]


# ----------------------------------------------------------------------------- segmentation

def expected_phases(e) -> tuple:
    if e.op == plan.IDLE:
        return ("ctrl",)
    if e.op in (plan.STATE, plan.RADIO, plan.SECURE, plan.ENC):
        return ("ctrl", "link")
    if e.op == plan.HEAD or e.arg >= plan.S10_FP32:
        return ("ctrl", "dev")
    return ("ctrl", "dev", "link", "tx", "wait") if e.arg == plan.S0_RICE else ("ctrl", "dev", "tx", "wait")


def segment(trace: ep.Trace, after: int, entries: list) -> tuple[list, int]:
    """One row per plan entry, in order, and the number of D4 pulses left over after the plan."""
    runs = {n: ep.channel_runs(trace.bits, c) for n, c in CH.items()}
    starts, ends = (x[runs["ctrl"][0] > after] for x in runs["ctrl"])
    volt, off = trace.v_supply_mv / 1000.0, int(trace.info.get("dut_power_off_sample", trace.n))
    rows, j, explained = [], 0, False
    for e in entries:
        row = {"index": e.index, "block": e.block, "op": plan.OPS[e.op], "radio_id": plan.STATE_IDS[e.state],
               "arg": plan.ACTIONS[e.arg] if e.op in (plan.BEAT, plan.HEAD, plan.ENC) else e.arg, "beat": e.sample, "value": e.value,
               "result": "OK", "errors": []}
        rows.append(row)
        if j >= starts.size:
            row["result"] = "MISSING"
            continue
        start, ctrl_end = int(starts[j]), int(ends[j])
        j += 1
        if e.op in (plan.STATE, plan.RADIO, plan.SECURE):              # refused: 5 pulses of 1 ms right after the fall of D1
            s, f = runs["link"]
            k = int(np.searchsorted(s, start))
            pulses = []
            # By width: after RADIO off the next entry follows at once, and its own D4 pulse is 0.2 ms.
            while k < s.size and j < starts.size and (starts[j] - f[k]) * MS <= REFUSED_WINDOW_MS and abs((ends[j] - starts[j]) * MS - REFUSED_MS) < 0.2:
                pulses.append(j)
                j += 1
            if pulses:
                row["result"] = "REFUSED" if len(pulses) == REFUSED_PULSES else "BAD_SIGNATURE"
            explained = bool(pulses)
        stop = int(starts[j]) if j < starts.size else (min(off, ctrl_end + round(e.value / MS)) if e.op == plan.IDLE else off)
        inside = {n: list(zip(*(x[np.searchsorted(s, start):np.searchsorted(s, stop)].tolist() for x in (s, f)))) for n, (s, f) in runs.items()}
        need = expected_phases(e)
        if e.op == plan.BEAT and not any(inside[n] for n in ("dev", "link", "tx", "wait")):
            # The firmware skips a beat only without the link, the state or the encryption that the plan asked for. With no
            # refusal before it, the connection was lost during or after the last beat that ran: that one does not count.
            row["result"], need = "SKIPPED", ("ctrl",)
            before = rows[-2] if len(rows) > 1 else {}
            if not explained and before.get("op") == "BEAT" and before["result"] == "OK":
                before["result"] = "LOST"
        for n in CH:
            count = len(inside[n])
            if n == "ctrl" or (n == "link" and e.op == plan.IDLE):
                continue
            if count != (n in need):
                row["errors"].append(f"{n}:{count}")
        order = [inside[n][0][0] for n in need if inside[n]]
        if order != sorted(order):
            row["errors"].append("order")
        active_end = max((inside[n][-1][1] for n in need[1:] if inside[n]), default=ctrl_end)
        bits, current = trace.bits[start:active_end] & MASK, trace.current_ua[start:active_end]
        for n, c in CH.items():
            only = bits == 1 << c
            row[f"t_{n}_ms"], row[f"E_{n}_uJ"] = float(np.count_nonzero(only)) * MS, volt * float(current[only].sum()) * ep.DT_S
            if n == "dev" and only.any():
                row["dev_high_fraction"] = w10b.head_high_fraction(current[only])
        gap = bits == 0
        if np.any(bits & (bits - 1).astype(bits.dtype) & np.where(gap, 0, 255).astype(bits.dtype)):
            row["errors"].append("overlap")
        row.update(start_sample=start, ctrl_end_sample=ctrl_end, active_end_sample=active_end, stop_sample=stop,
                   t_gap_ms=float(np.count_nonzero(gap)) * MS, E_gap_uJ=volt * float(current[gap].sum()) * ep.DT_S,
                   t_active_ms=(active_end - start) * MS, E_active_uJ=volt * float(current.sum()) * ep.DT_S, t_window_ms=(stop - start) * MS,
                   E_window_uJ=volt * float(trace.current_ua[start:stop].sum()) * ep.DT_S, status_pulses=len(inside["link"]) if e.op == plan.IDLE else 0)
        if row["op"] != "IDLE" and row["E_gap_uJ"] >= 0.03 * row["E_active_uJ"]:
            row["errors"].append("gap_over_3pct")
    return rows, int(starts.size - j)


def plan_refused(trace: ep.Trace) -> bool:
    """Ten 5 ms D4 pulses: the image found a plan that differs from its digest."""
    s, e = ep.channel_runs(trace.bits, CH["ctrl"])
    return int(np.count_nonzero(np.abs((e - s) * MS - 5.0) < 0.5)) >= 10


# ----------------------------------------------------------------------------- tables

def off_windows(trace: ep.Trace, rows: list, session: str, selftest_end: int) -> list:
    """(name, start, stop) with the radio off and nothing running: after the self-test and, in bench, every IDLE."""
    margin = FS // 2
    out = [("boot", selftest_end + margin, selftest_end + int((BOOT_IDLE_S - 0.5) * FS))]
    if session == "bench":
        out += [(f"idle-{r['index']}", r["ctrl_end_sample"] + margin, r["stop_sample"] - margin) for r in rows if r["op"] == "IDLE" and "stop_sample" in r]
    return [(n, a, b) for n, a, b in out if FS < b - a and b <= trace.n]


def idle_table(trace: ep.Trace, windows: list) -> dict:
    volt, out = trace.v_supply_mv / 1000.0, {}
    for name, a, b in windows:
        events = w9p.gap_events(trace, [(a, b)])
        out[name] = {"seconds": (b - a) / FS, "I_uA": float(trace.current_ua[a:b].mean()), "events_above_3mA": len(events),
                     "longest_event_ms": max((x["duration_ms"] for x in events), default=0.0)}
        out[name]["P_mW"] = volt * out[name]["I_uA"] / 1000.0
    return out


def off_blocks_quiet(trace: ep.Trace, rows: list) -> dict:
    """c1: spikes above 3 mA between the heads of the blocks with the radio off."""
    out = {}
    for block in sorted({r["block"] for r in rows if r["op"] == "HEAD" and r["in_state"] == radio.OFF}):
        gaps = [(r["active_end_sample"] + radio.GUARD, r["stop_sample"] - radio.GUARD) for r in rows if r["block"] == block and r["op"] == "HEAD" and "stop_sample" in r]
        events = w9p.gap_events(trace, gaps)
        out[str(block)] = {"events_above_3mA": len(events), "longest_event_ms": max((x["duration_ms"] for x in events), default=0.0)}
    return out


def bench_tables(rows: list, p_idle_mw: float) -> dict:
    """E_dev of each head and E_enc of the Rice encoder, both passes and together."""
    heads, blocks = {}, sorted({r["block"] for r in rows if r["op"] == "HEAD"})
    good = [r for r in rows if r["result"] == "OK" and not r["errors"]]
    for a in plan.ACTIONS:
        group = [r for r in good if r["op"] == "HEAD" and r["arg"] == a]
        if not group:
            continue
        e, t = np.array([r["E_dev_uJ"] for r in group]), np.array([r["t_dev_ms"] for r in group])
        fit = w9f.core_fit([r["dev_high_fraction"] for r in group], e.tolist())
        heads[a] = {"E_dev_gross_uJ": ep.describe(e), "E_dev_net_uJ": ep.describe(e - p_idle_mw * t), "E_dev_core_uJ": fit["core"], "t_dev_ms": ep.describe(t),
                    "P_head_gross_mW": float(e.sum() / t.sum()), "high_fraction": float(np.mean([r["dev_high_fraction"] for r in group])),
                    "E_dev_gross_uJ_by_pass": {str(b): float(np.mean([r["E_dev_uJ"] for r in group if r["block"] == b])) for b in blocks}}
    enc = {}
    for k in plan.ENC_REPEATS:
        group = [r for r in good if r["op"] == "ENC" and r["value"] == k]
        if group:
            e, t = np.array([r["E_link_uJ"] for r in group]) / k, np.array([r["t_link_ms"] for r in group]) / k
            enc[str(k)] = {"E_enc_gross_uJ": ep.describe(e), "E_enc_net_uJ": ep.describe(e - p_idle_mw * t), "t_enc_ms": ep.describe(t), "P_enc_gross_mW": float(e.sum() / t.sum())}
    return {"heads": heads, "rice_encode_per_beat": enc}


# ----------------------------------------------------------------------------- session

def analyze(out: Path, record: dict, suffix: str = "") -> int:
    trace, entries, session = w9p.load_raw_chunked(out / "ppk2"), plan.session(record["session"]), record["session"]
    meta = json.loads((out / "ppk2/capture.json").read_text(encoding="utf-8"))
    selftest = ep.selftest_check(trace, {"dev": 0, "prot": 1, "tx": 2, "wait": 3, "ctrl": 4})
    rows, extra = segment(trace, selftest["end_sample"], entries) if selftest["found"] else ([], 0)
    windows = off_windows(trace, rows, session, selftest["end_sample"]) if selftest["found"] else []
    idle = idle_table(trace, windows)
    p_idle = float(np.average([v["P_mW"] for v in idle.values()], weights=[v["seconds"] for v in idle.values()])) if idle else float("nan")
    i_idle = p_idle * 1000.0 / (trace.v_supply_mv / 1000.0)
    last = max((r["stop_sample"] if r["op"] == "IDLE" else r["active_end_sample"] for r in rows if "stop_sample" in r), default=0)
    post = w9p.post_session_events(trace, [{"end_sample": last}], i_idle) if rows else {"found": False}
    five_volts = abs(trace.v_supply_mv - 5000.0) < 1
    results = {k: sum(r["result"] == k for r in rows) for k in ("OK", "REFUSED", "SKIPPED", "LOST", "MISSING", "BAD_SIGNATURE")}
    refused_ok = session != "bench"
    link = radio.tables(trace, rows) if refused_ok and rows else {}
    quiet = off_blocks_quiet(trace, rows) if session == "c1" and rows else {}
    checks = {
        "lab_on_ac_power": bool(record["ac_power"]["ok"]),
        "capture_pass": meta["status"] == "PASS",
        **ep.data_loss_checks(trace, record.get("ignore_counter", False)),
        "selftest_D0_D4": bool(selftest["pass"]),
        "plan_not_refused": not plan_refused(trace),
        "every_entry_in_order": bool(rows) and extra == 0 and results["MISSING"] == results["BAD_SIGNATURE"] == 0 and (refused_ok or results["OK"] == len(rows)),
        "phases_as_planned": bool(rows) and not any(r["errors"] for r in rows),
        "unused_channels_low": not np.any(trace.bits[:int(trace.info.get("dut_power_off_sample", trace.n))] & (0xFF ^ MASK)),
        "radio_off_windows_quiet": bool(idle) and all(v["events_above_3mA"] <= 1 and v["longest_event_ms"] <= 0.5 for v in idle.values()),
        "idle_within_10pct_of_week2": bool(idle) and (not five_volts or abs(i_idle / w9p.WEEK2_IDLE_UA - 1) * 100 <= IDLE_TOLERANCE_PCT),
        **({"interval_as_planned": bool(link) and all(v["interval_ok"] for v in link["P_conn"].values()) and len(link["P_conn"]) > 0} if refused_ok else {}),
        **({"radio_off_blocks_quiet": len(quiet) == 2 and all(v["events_above_3mA"] <= 2 and v["longest_event_ms"] <= 0.5 for v in quiet.values()),
            "edge_status_seen": set(link.get("edge_status", {})) == {"base", "k100"}} if session == "c1" else {}),
        "off_after_the_plan": bool(post.get("found")) and post["radio_off"] and post["duration_s"] >= 15,
    }
    summary = {"schema": "week16-labc-ppk2/1", "status": "PASS" if all(checks.values()) else "FAIL", "session": session, "v_supply_mV": trace.v_supply_mv,
               "build_id": record["image"]["build_id"], "checks": checks, "results": results, "extra_ctrl_pulses": extra,
               "idle_within_10pct_applies": five_volts, "I_idle_uA": i_idle, "P_idle_mW": p_idle, "idle_windows": idle, "selftest": selftest, "after_plan": post,
               "entries_with_errors": [{"index": r["index"], "errors": r["errors"]} for r in rows if r["errors"]][:20]}
    if rows:
        summary |= link if refused_ok else bench_tables(rows, p_idle)
    with open(out / f"entries{suffix}.csv", "x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: (";".join(v) if k == "errors" else round(v, 5) if isinstance(v, float) else v) for k, v in r.items()} for r in rows)
    with open(out / f"summary{suffix}.json", "x", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(summary, indent=2, default=float) + "\n")
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"idle, radio off: {i_idle:.2f} uA, {p_idle * 1000:.1f} uW")
    for a, h in summary.get("heads", {}).items():
        print(f"head {a:9s} E_dev {h['E_dev_gross_uJ']['mean']:9.2f} uJ (core {h['E_dev_core_uJ']:.2f}), t {h['t_dev_ms']['mean']:8.3f} ms, {h['P_head_gross_mW']:.2f} mW")
    for k, v in summary.get("rice_encode_per_beat", {}).items():
        print(f"Rice, {k:>3s} per entry: {v['E_enc_gross_uJ']['mean']:.2f} uJ, {v['t_enc_ms']['mean'] * 1000:.0f} us per beat")
    for k, v in summary.get("P_conn", {}).items():
        print(f"P_conn {k:14s} {v['P_conn_gross_mW']:.4f} mW ({v['seconds']:.0f} s, an event every {v['event_spacing_ms']} ms)")
    for k, v in summary.get("cells", {}).items():
        more = [f"{f} {v[f]['mean']:.1f}" for f in ("E_active_uJ", "E_beat_uJ", "E_dev_uJ", "C_uJ") if f in v]
        print(f"{k:22s} n {v['n']:3d}{'' if v['enough'] else ' (too few)'}  " + "  ".join(more))
    for k, v in summary.get("procedures", {}).items():
        print(f"{k:16s} granted {v['granted']}, refused {v['refused']}" + (f", {v['E_uJ']['mean'] / 1000:.2f} mJ, {v['t_ms']['mean']:.0f} ms" if v["granted"] else ""))
    for k, v in summary.get("edge_status", {}).items():
        print(f"EDGE_STATUS at {k}: {v['packets']} packets, {v['E_per_packet_uJ']:.1f} uJ each")
    print(f"RESULT: {summary['status']} ({session}, {trace.v_supply_mv:.0f} mV) -> {out}")
    return 0 if summary["status"] == "PASS" else 1


def image_info(image: Path, receipt: Path, session: str) -> dict:
    check, source, dfu = (json.loads(p.read_text(encoding="utf-8-sig")) for p in (image / "week16_build_check.json", image / "source.json", receipt))
    want = json.loads((PLANS / "manifest.json").read_text(encoding="utf-8"))["sessions"][session]["plan_sha256"]
    if check["status"] != "PASS" or check["mode"] != "auto" or source["dirty"] or check["session"] != session or check["plan_sha256"] != want:
        raise SystemExit(f"{image} is not a clean, checked PPK2 image of session {session} with the committed plan")
    if dfu["exit_code"] != 0 or dfu["build_id"] != check["build_id"]:
        raise SystemExit(f"{receipt} is not the flash receipt of this image")
    return {k: check[k] for k in ("build_id", "bin_sha256", "plan_sha256", "int8_params")} | {"receipt": str(receipt), "path": str(image)}


def cmd_session(args) -> int:
    image, power = image_info(args.image, args.receipt, args.session), w10p.ac_power()
    if not power["ok"]:
        raise SystemExit(f"laptop not on AC ({power}): plug the charger")
    seconds = args.seconds or 1.0 + BOOT_IDLE_S + plan.duration_s(plan.session(args.session)) * 1.02 + POST_S + SPARE_S + (60 if args.session != "bench" else 0)
    out = w7p.new_out(args.out)
    record = {"schema": "week16-labc-ppk2-session/1", "command": sys.argv, "started_utc": datetime.now(timezone.utc).isoformat(), "session": args.session,
              "image": image, "ac_power": power, "temp_room_C": args.temp_c, "v_supply_mV": args.voltage_mv, "seconds": seconds, "note": args.note,
              "ignore_counter": False, "tool_sha256": {n: ep.sha256_file(HERE / n) for n in TOOLS}}
    (out / "session.json").write_bytes((json.dumps(record, indent=2) + "\n").encode("utf-8"))
    print(f"capture {seconds:.0f} s at {args.voltage_mv} mV: do not touch the bench or the laptop", flush=True)
    me.capture(args.port, args.voltage_mv, seconds, out / "ppk2", f"W16-labc-{args.session}", args.temp_c, args.note)
    return analyze(out, record)


def cmd_recheck(args) -> int:
    record = json.loads((args.out / "session.json").read_text(encoding="utf-8"))
    return analyze(args.out, record, f"_recheck-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("session")
    p.add_argument("--port", required=True)
    p.add_argument("--session", choices=plan.SESSIONS, required=True)
    p.add_argument("--image", type=Path, required=True)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--temp-c", type=float, required=True)
    p.add_argument("--voltage-mv", type=int, default=5000)
    p.add_argument("--seconds", type=float)
    p.add_argument("--note", default="")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("recheck")
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    return {"session": cmd_session, "recheck": cmd_recheck}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
