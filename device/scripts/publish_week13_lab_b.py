#!/usr/bin/env python3
"""Copies the checked evidence of lab B (week 13: G2 r3 and D0(b)) into Git (no device I/O).

G2 (--g2, --g2-dry): 100 DS2 beats x s0..s10 over BLE. Only aggregates go to Git: the check reports and the G2 report.
DS2 beats, sample lists, labels, logits and console or KV260 logs stay outside Git and are listed with SHA-256; a G2 file
that names an MIT-BIH beat stops the run. D0(b) (--d0b, repeatable): PPK2 session-alls of the week 10 `ble` image, on the
public week 8 samples; same files as B1/B2 in results/week10/device. Every valid session of the day is published.

SHA-256 in manifest.json is of the LF bytes stored in Git. Refuses to write into an existing directory.

Run: device/host/.venv/Scripts/python.exe -B device/scripts/publish_week13_lab_b.py --lab D:/HUST/ASI_week13/lab-b \
       --date 2026-12-22 --g2 g2-1452 --g2-dry g2-thu-1443 --d0b D0b-1525 --compare d0b-compare-20261222 \
       --kv260 from-trung-g2-1452-20261222 --kv260 from-trung-D0b-1525-20261222 --out results/week13/device/lab-b
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from publish_week12_results import TEXT, copy, load, raw_entry, sha256_lf

G2_FILES = ("session.json", "week13_g2_session.json", "edge/summary.json")
D0B_FILES = ("session.json", "check_session.json", "check_alls.json", "energy_alls.json", "alls_rows.csv",
             "analysis/summary.json", "edge/summary.json", "ppk2/capture.json")
G2_IMAGE = "build-20261220-g2-clean-ble-usb"
G2_BUILD = ("source.json", "week10_build_check.json", "week13_build_check.json")
G2_PRIVATE = ("ds2-samples-20261220/samples.csv", "ds2-samples-20261220/summary.json", "g2-inputs-20261220/manifest.json",
              "g2-inputs-20261220/set.csv", "g2-inputs-20261220/ble_plan.csv", "g2-edge-reference-20261220.jsonl")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lab", required=True, type=Path)
    p.add_argument("--date", required=True, help="lab date, YYYY-MM-DD")
    p.add_argument("--g2", help="G2 main run (folder name in --lab)")
    p.add_argument("--g2-dry", help="G2 dry run")
    p.add_argument("--d0b", action="append", default=[], help="D0(b) session (repeatable)")
    p.add_argument("--compare", help="week13_d0b_compare.py output folder in --lab")
    p.add_argument("--kv260", action="append", default=[], help="KV260 bundle folder: SHA256SUMS copied, logs listed")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    lab, out = args.lab, args.out
    if out.exists():
        raise SystemExit(f"refusing to write into existing {out}")
    if not (args.g2 or args.d0b):
        raise SystemExit("nothing to publish")
    wanted, private = [], []                                            # (source, destination), G2 sources
    for run in filter(None, (args.g2, args.g2_dry)):
        names = [*G2_FILES, *(q.name for q in sorted((lab / run).glob("check_session-*.json")))]
        private += [f"{run}/{n}" for n in names]
        wanted += [(f"{run}/{n}", f"{run}/{n}") for n in names]
    if args.g2:
        wanted.append(("verify-g2-20261220/week13_g2_verify.json",) * 2)
        private.append("verify-g2-20261220/week13_g2_verify.json")
        wanted += [(f"{G2_IMAGE}/{n}", f"builds/g2-clean-ble-usb/{n}") for n in G2_BUILD]     # .gitignore drops build-*/
    for run in args.d0b:
        wanted += [(f"{run}/{n}", f"{run}/{n}") for n in D0B_FILES]
    if args.compare:
        wanted += [(f"{args.compare}/{n}", f"{args.compare}/{n}") for n in ("d0b_compare.json", "d0b_compare.csv")]
    wanted += [(f"{k}/SHA256SUMS", f"kv260/{k}/SHA256SUMS.txt") for k in args.kv260]
    used = {Path(load(lab / r / "session.json")["image"]["receipt"]["path"]).stem for r in args.d0b}
    for src in sorted((lab / "dfu").glob("dfu-*")):
        if src.stem in used or (args.g2 and "week13" in src.name):
            wanted.append((f"dfu/{src.name}", f"dfu/{src.name}{'.txt' if src.suffix == '.log' else ''}"))
    missing = [s for s, _ in wanted if not (lab / s).is_file()]
    if missing:
        raise SystemExit(f"missing in {lab}: {missing}")
    leaks = [s for s in private if b"MIT-BIH" in (lab / s).read_bytes()]
    if leaks:
        raise SystemExit(f"DS2 beat names in {leaks}: not published")
    reports = []
    for s, d in wanted:
        if Path(s).name.startswith("check_") or Path(s).name in ("week13_g2_session.json", "week13_g2_verify.json",
                                                                 "week10_build_check.json", "week13_build_check.json"):
            report = load(lab / s)
            entry = {"file": d, "status": report.get("status")}
            if [k for k, ok in (report.get("checks") or {}).items() if not ok] == ["kv260_log_imported"]:
                entry["note"] = "console check written before the KV260 log was imported; the later report of the run decides"
            reports.append(entry)
    decided = {str(Path(r["file"]).parent) for r in reports if r["status"] == "PASS"}
    bad = [r for r in reports if r["status"] != "PASS" and not ("note" in r and str(Path(r["file"]).parent) in decided)]
    if bad:
        raise SystemExit(f"reports not PASS: {bad}")
    if args.compare:                                                     # an outcome, not a validity check: any status is published
        compare = load(lab / args.compare / "d0b_compare.json")
        absent = {x["name"] for x in compare["sessions"]} ^ set(args.d0b)
        if absent:
            raise SystemExit(f"--compare and --d0b do not hold the same sessions: {sorted(absent)}")
    raw = [raw_entry(lab / r / "ppk2" / "raw.bin", "PPK2 raw capture") for r in args.d0b]
    raw += [raw_entry(lab / r / "cdc.log", "G2 console log") for r in filter(None, (args.g2, args.g2_dry))]
    if args.g2:
        raw += [raw_entry(lab / n, "DS2 beats, labels or logits: never in Git") for n in G2_PRIVATE]
        raw += [raw_entry(z, "DFU package") for z in (lab / G2_IMAGE).glob("*.zip")]
    sources = {}
    for s, d in wanted:
        copy(lab / s, out / d, sources, out)
    files = sorted(q for q in out.rglob("*") if q.is_file())
    for q in files:                                                      # store the LF bytes that Git keeps
        q.write_bytes(q.read_bytes().replace(b"\r\n", b"\n"))
    manifest = {
        "schema": "week13-lab-b-manifest/1", "created_utc": datetime.now(timezone.utc).isoformat(), "lab_date": args.date,
        "g2": args.g2, "g2_dry": args.g2_dry, "d0b_sessions": args.d0b,
        "d0b_W9_D11": {n: v["W9_D11_pass"] for n, v in compare["result"].items()} if args.compare else None,
        "check_reports": reports, "raw_outside_git": raw,
        "eol_note": "files[].sha256/bytes are of the LF bytes stored in Git (text files hashed with CRLF -> LF)",
        "files": [{"path": q.relative_to(out).as_posix(), "sha256": sha256_lf(q),
                   "bytes": len(q.read_bytes().replace(b"\r\n", b"\n")) if q.suffix.lower() in TEXT else q.stat().st_size,
                   "source": sources[q.relative_to(out).as_posix()]} for q in files]}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"published {len(files)} files -> {out}; reports {len(reports)}, PASS {sum(r['status'] == 'PASS' for r in reports)}; raw outside Git {len(raw)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
