#!/usr/bin/env python3
"""D0(b), week 13 TC3b: session-alls runs of the week 10 `ble` image on another day vs B1 and B2 (19/11/2026).

Rule W9-D11 (declared 09/11, limits imported from week13_lab.py, not restated here): per s, raw E_dev < 10 % AND core
E_dev <= 2 % (s >= 2) / <= 8 % (s <= 1), each new session against the mean of the reference sessions. Core = intercept
of E = a + b * high fraction over the 50 cycles of one session (week9_figures.core_fit, W9-D10).
Report only, no gate: whole cycle E_cycle, E_tx, E_wait, t_dev, t_wait, P_conn, I_idle; the spread between the
reference sessions, and between the new ones; |core delta| over its standard error (the two fits taken as independent).

Every session passed with --session is reported; a session is never dropped because of its numbers. A session whose
check_alls.json is not PASS is refused. No device I/O. Refuses to overwrite. Exit 0 = the rule holds in every session.

Run: device/host/.venv/Scripts/python.exe -B device/scripts/week13_d0b_compare.py --session D:/HUST/ASI_week13/lab-b/D0b-1525 \
       --out <new directory>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_lab as lab  # noqa: E402  (W9-D11 limits, compare_rows)

w9f = lab.w9f
SESSIONS = lab.ROOT / "results" / "week10" / "device" / "sessions"
REFERENCES = (SESSIONS / "alls_B1-20261119-1537", SESSIONS / "alls_B2-20261119-1557")
REPORT_KEYS = ("E_cycle_uJ", "E_tx_uJ", "E_wait_uJ", "t_dev_ms", "t_wait_ms")


def mean(values):
    v = [float(x) for x in values if x is not None]
    return sum(v) / len(v) if v else None


def load_session(folder: Path) -> dict:
    """Per split: raw mean, core fit and the report-only means of one session-alls directory."""
    folder = Path(folder)
    check = json.loads((folder / "check_alls.json").read_text(encoding="utf-8"))
    energy = json.loads((folder / "energy_alls.json").read_text(encoding="utf-8"))
    if check.get("status") != "PASS" or energy.get("status") != "PASS":
        raise SystemExit(f"{folder}: not a PASS session")
    with (folder / "alls_rows.csv").open(encoding="utf-8", newline="") as handle:
        rows = [{k: (None if v in ("", "None") else v) for k, v in r.items()} for r in csv.DictReader(handle)]
    splits = {}
    for s in range(lab.w9.SPLITS):
        g = [r for r in rows if int(r["split"]) == s]
        fit = w9f.core_fit([float(r["dev_high_fraction"]) for r in g], [float(r["E_dev_uJ"]) for r in g])
        splits[s] = {"n": len(g), "raw_uJ": fit["mean"], "core_uJ": fit["core"], "core_se_uJ": fit["core_se"],
                     "high_fraction_pct": 100.0 * fit["high_fraction_mean"], **{k: mean(r[k] for r in g) for k in REPORT_KEYS}}
    return {"name": folder.name, "splits": splits, "image_bin_sha256": energy["image"]["bin_sha256"],
            "plan_sha256": energy["image"]["plan_sha256"], "set_sha256": energy["image"]["set_sha256"],
            "temp_room_C": energy.get("temp_room_C"), "I_idle_uA": energy.get("I_idle_uA"),
            "P_conn_gross_mW": energy["P_conn"]["P_conn_gross_mW"]["mean"],
            "rows_sha256": lab.w13.sha256_file(folder / "alls_rows.csv")}


def average(sessions: list) -> dict:
    """Mean of the session means; the standard error of the core combines the sessions' fit errors."""
    out = {}
    for s in range(lab.w9.SPLITS):
        g = [x["splits"][s] for x in sessions]
        keys = ("raw_uJ", "core_uJ", "high_fraction_pct", *REPORT_KEYS)
        out[s] = {k: mean(e[k] for e in g) for k in keys}
        se = [e["core_se_uJ"] for e in g]
        out[s]["core_se_uJ"] = math.sqrt(sum(v * v for v in se)) / len(se) if None not in se else None
    return out


def delta(new, ref):
    return lab.pct(new, ref) if new is not None and ref else None


def compare(session: dict, ref: dict) -> tuple:
    rows, ok = lab.compare_rows(session["splits"], ref)
    for r in rows:
        n, b = session["splits"][r["split"]], ref[r["split"]]
        if n["core_se_uJ"] is not None and b["core_se_uJ"] is not None:
            se = math.hypot(n["core_se_uJ"], b["core_se_uJ"])
            r["core_delta_over_se"] = (n["core_uJ"] - b["core_uJ"]) / se if se else None
        for k in REPORT_KEYS:
            r[f"{k}_new"], r[f"{k}_ref"], r[f"{k}_delta_pct"] = n[k], b[k], delta(n[k], b[k])
    return rows, ok


def spread(sessions: list) -> dict:
    """Per split, (max - min) / mean in % over the sessions, raw and core."""
    return {s: {k: w9f.spread_pct([x["splits"][s][k] for x in sessions]) for k in ("raw_uJ", "core_uJ", "E_cycle_uJ")}
            for s in range(lab.w9.SPLITS)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--session", type=Path, action="append", required=True, help="new session-alls directory (repeatable)")
    p.add_argument("--reference", type=Path, action="append", help="default: B1 and B2 of week 10 in results/")
    p.add_argument("--out", type=Path, required=True, help="new directory")
    args = p.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"refusing to overwrite {args.out}")
    refs = [load_session(f) for f in (args.reference or REFERENCES)]
    new = [load_session(f) for f in args.session]
    for key in ("image_bin_sha256", "plan_sha256", "set_sha256"):
        if len({x[key] for x in refs + new}) != 1:
            raise SystemExit(f"sessions differ in {key}")
    base = average(refs)
    result, table = {}, []
    for x in new:
        rows, ok = compare(x, base)
        result[x["name"]] = {"W9_D11_pass": ok, "splits_pass": [r["split"] for r in rows if r["pass"]], "rows": rows}
        table += [{"session": x["name"], **r} for r in rows]
    status = "PASS" if all(v["W9_D11_pass"] for v in result.values()) else "FAIL"
    keep = ("name", "temp_room_C", "I_idle_uA", "P_conn_gross_mW", "rows_sha256")
    report = {"schema": "week13-d0b-compare/1", "status": status, "created_utc": datetime.now(timezone.utc).isoformat(),
              "rule": "W9-D11 (declared 09/11): |raw| < 10 % and |core| <= 2 % (s >= 2) / 8 % (s <= 1) per s, "
                      "each session vs the mean of the references",
              "references": [{k: x[k] for k in keep} for x in refs], "sessions": [{k: x[k] for k in keep} for x in new],
              "spread_pct_references": spread(refs), "spread_pct_new": spread(new) if len(new) > 1 else None,
              "result": result,
              "tool_sha256": {n: lab.w13.sha256_file(HERE / n) for n in ("week13_d0b_compare.py", "week13_lab.py", "week9_figures.py")}}
    args.out.mkdir(parents=True)
    lab.write_new_json(args.out / "d0b_compare.json", report)
    with (args.out / "d0b_compare.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    for name, v in result.items():
        print(f"{name}: W9-D11 {'PASS' if v['W9_D11_pass'] else 'FAIL'}, splits inside {v['splits_pass']}")
        for r in v["rows"]:
            print(f"  s={r['split']:2d} raw {r['raw_ref_uJ']:8.1f} -> {r['raw_new_uJ']:8.1f} ({r['raw_delta_pct']:+6.2f} %)  core "
                  f"{r['core_ref_uJ']:8.1f} -> {r['core_new_uJ']:8.1f} ({r['core_delta_pct']:+6.2f} %, {r['core_delta_over_se']:+5.1f} SE)"
                  f"  cycle {r['E_cycle_uJ_delta_pct']:+5.2f} %  t_dev {r['t_dev_ms_delta_pct']:+5.2f} %  {'PASS' if r['pass'] else 'FAIL'}")
    print(f"RESULT: {status} -> {args.out}")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
