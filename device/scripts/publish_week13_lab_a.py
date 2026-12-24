#!/usr/bin/env python3
"""Copies the checked evidence of lab A (11/12/2026, week 13 D0(a) + D4, W13-D2) into Git (no device I/O).

Lab A: one day, PPK2 only, VBUS 5 V. VERIFY ALL of the week 13 dev-usb image (package A head), then three PPK2
sessions of the dev cycle with the radio off: D0a-1444 (week 9 image), D4-1500 (week 13 image, package A),
D0a2-1522 (week 9 image again). Copied: session/check/energy JSON, analysis (cycles.csv, summary.json), capture.json,
the two comparison reports, DFU receipts, static build checks, host golden and package A references.
Outside Git, listed with SHA-256: raw.bin, cdc.log, firmware packages, the generated golden input header.

SHA-256 in manifest.json is of the LF bytes stored in Git. Refuses to overwrite a file.

Run: device/host/.venv/Scripts/python.exe -B device/scripts/publish_week13_lab_a.py \
       --lab D:/HUST/ASI_week13/lab-a --out results/week13/device/lab-a
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from publish_week12_results import TEXT, copy, load, raw_entry, sha256_lf

SESSIONS = {"D0a-1444": "D0(a): week 9 dev image, first run", "D4-1500": "D4: week 13 dev image, package A head",
            "D0a2-1522": "D0(a) repeated: week 9 dev image, same day"}
SESSION_FILES = ("session.json", "check_session.json", "energy_dev.json", "week13_session.json",
                 "analysis/summary.json", "analysis/cycles.csv", "ppk2/capture.json")
BUILDS = ("build-20261211-clean-dev", "build-20261211-clean-dev-usb")
BUILD_FILES = ("source.json", "week9_build_check.json", "week13_build_check.json")
OTHER = ("compare-20261211.json", "compare-D4-vs-D0a2-20261211.json", "verify-a-1431/session.json",
         "verify-a-1431/check_verify.json", "verify-a-1431/week13_verify.json", "golden-a-20261211/golden.csv",
         "golden-a-20261211/golden.json", "refs-a-20261211/manifest.json", "refs-a-20261211/refs.csv")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lab", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    lab, out = args.lab, args.out
    if out.exists():
        raise SystemExit(f"refusing to write into existing {out}")
    sources, reports, raw = {}, [], []
    wanted = [f"{s}/{f}" for s in SESSIONS for f in SESSION_FILES if f != "week13_session.json" or s == "D4-1500"]
    wanted += [f"{b}/{f}" for b in BUILDS for f in BUILD_FILES] + list(OTHER)
    missing = [rel for rel in wanted if not (lab / rel).is_file()]
    if missing:
        raise SystemExit(f"missing in {lab}: {missing}")
    for rel in wanted:
        dst = rel.replace("build-20261211-clean-", "builds/clean-")      # .gitignore drops build-*/
        copy(lab / rel, out / dst, sources, out)
        name = Path(rel).name
        if name.startswith(("check_", "compare-", "week13_verify", "week9_build", "week13_build")):
            reports.append({"file": dst, "status": load(lab / rel).get("status")})
    for src in sorted((lab / "dfu").glob("dfu-*")):
        copy(src, out / "dfu" / (src.name + (".txt" if src.suffix == ".log" else "")), sources, out)
    bad = [r for r in reports if r["status"] != "PASS"]
    if bad:
        raise SystemExit(f"reports not PASS: {bad}")
    for name, note in SESSIONS.items():
        raw.append(raw_entry(lab / name / "ppk2" / "raw.bin", note))
    raw.append(raw_entry(lab / "verify-a-1431" / "cdc.log", "VERIFY ALL console log"))
    raw.append(raw_entry(lab / "golden-a-20261211" / "week4_inputs.h", "generated golden input header"))
    for build in BUILDS:
        for z in (lab / build).glob("*.zip"):
            raw.append(raw_entry(z, "DFU package"))
    files = sorted(q for q in out.rglob("*") if q.is_file())
    for q in files:                                                      # store the LF bytes that Git keeps
        q.write_bytes(q.read_bytes().replace(b"\r\n", b"\n"))
    manifest = {
        "schema": "week13-lab-a-manifest/1", "created_utc": datetime.now(timezone.utc).isoformat(),
        "lab_date": "2026-12-11", "sessions": SESSIONS, "check_reports": reports, "raw_outside_git": raw,
        "eol_note": "files[].sha256/bytes are of the LF bytes stored in Git (text files hashed with CRLF -> LF)",
        "files": [{"path": q.relative_to(out).as_posix(), "sha256": sha256_lf(q),
                   "bytes": len(q.read_bytes().replace(b"\r\n", b"\n")) if q.suffix.lower() in TEXT else q.stat().st_size,
                   "source": sources[q.relative_to(out).as_posix()]} for q in files]}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"published {len(files)} files -> {out}; reports PASS {len(reports)}; raw outside Git {len(raw)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
