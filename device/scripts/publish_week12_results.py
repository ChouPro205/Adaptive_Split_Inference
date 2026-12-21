#!/usr/bin/env python3
"""Copies the checked week 12 evidence (H4 30/11, H5 03/12) into results/week12/device/ (no device I/O).

Sessions (PPK2, image `link` s0/s1 of plan-20261127): the four H5 captures, each with session.json, the check
reports (check_session, check_link of week11_ppk2.py import, check_w12 of week12_h5.py accept), analysis/summary.json,
analysis/ops.csv, ops_valid_w12.csv (accepted sessions), ppk2/capture.json and the imported KV260 files
(edge/summary.json, kv260_echo_raw.jsonl, kv260_link_events.jsonl). raw.bin, btsnoop and btmon stay outside Git and
are listed with SHA-256 in manifest.json. Console runs (H4, PHY tests, preflight verify): session.json + check
reports; cdc.log outside Git with SHA-256. The KV260 bundle of SV2 (H5_KV260_gui_Chau.zip): the small text files of
each capture folder (SHA256SUMS, session/control/phy/service files) + the notes; the zip and the large logs outside
Git. The pooled tables (week12_h5.py summary) go to summary/. DFU receipts to dfu/ (.log -> .log.txt).

SHA-256 in manifest.json is of the LF bytes stored in Git: text files are hashed with CRLF -> LF.
Refuses to overwrite a file.

Run: device/host/.venv/Scripts/python.exe -B device/scripts/publish_week12_results.py --lab D:/HUST/ASI_week12 \
       --kv260 D:/HUST/Trung/0312/h5 --zip D:/HUST/Trung/0312/H5_KV260_gui_Chau.zip \
       --summary summary-h5-20261203 --out results/week12/device
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

H5_SESSIONS = {"s0-1503": "used: no (base refused, PHY 2M not granted in 8 s)",
               "s0-1555": "used: plan session 0",
               "s1-1626": "used: no (tx-8 refused; W12-D7 picks the run with more valid blocks)",
               "s1-1659": "used: plan session 1 (W12-D7)"}
CONSOLE_RUNS = ("h4-1552", "h4-1606", "h4-1608", "h4-1612", "h4-phycheck-1637", "phytest-1540", "phytest-1545",
                "phytest-1547-replug", "preflight-verify-1502")
SESSION_FILES = ("session.json", "check_session.json", "check_link.json", "check_w12.json", "ops_valid_w12.csv",
                 "analysis/summary.json", "analysis/ops.csv", "ppk2/capture.json", "edge/summary.json",
                 "edge/kv260_echo_raw.jsonl", "edge/kv260_link_events.jsonl")
SESSION_RAW = ("ppk2/raw.bin", "edge/link.btsnoop", "edge/btmon.log")
KV260_SMALL = ("SHA256SUMS", "session.txt", "control_status.txt", "control_close.txt", "phy.txt", "service.commit",
               "service.sha256")
TEXT = {".json", ".jsonl", ".csv", ".md", ".py", ".h", ".c", ".txt"}


def sha256_lf(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix.lower() in TEXT or path.name in KV260_SMALL:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def sha256_raw(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def copy(src: Path, dst: Path, sources: dict, out: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        raise SystemExit(f"refusing to overwrite {dst}")
    shutil.copyfile(src, dst)
    sources[dst.relative_to(out).as_posix()] = str(src)


def raw_entry(path: Path, note: str) -> dict:
    return {"path": str(path), "sha256": sha256_raw(path), "bytes": path.stat().st_size, "note": note}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--lab", required=True, type=Path, help="week 12 lab root (D:/HUST/ASI_week12)")
    p.add_argument("--kv260", required=True, type=Path, help="unpacked SV2 bundle (folder holding h5_gui_chau/)")
    p.add_argument("--zip", required=True, type=Path, help="the SV2 zip as received")
    p.add_argument("--summary", required=True, help="week12_h5.py summary folder name inside --lab")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    lab, out = args.lab, args.out
    out.mkdir(parents=True, exist_ok=True)
    if (out / "manifest.json").exists():
        raise SystemExit(f"refusing to overwrite {out / 'manifest.json'}")
    sources, reports, raw = {}, [], []

    for name, note in H5_SESSIONS.items():
        for rel in SESSION_FILES:
            src = lab / name / rel
            if src.exists():
                copy(src, out / "sessions" / name / rel, sources, out)
        for check in ("check_session.json", "check_link.json", "check_w12.json"):
            if (lab / name / check).exists():
                reports.append({"session": name, "file": f"sessions/{name}/{check}",
                                "status": load(lab / name / check).get("status"), "note": note})
        for rel in SESSION_RAW:
            if (lab / name / rel).exists():
                raw.append(raw_entry(lab / name / rel, f"H5 {name}: {rel}"))

    for name in CONSOLE_RUNS:
        folder = lab / name
        for src in sorted(folder.glob("*.json")):
            copy(src, out / "console" / name / src.name, sources, out)
            if src.name.startswith("check_"):
                reports.append({"session": name, "file": f"console/{name}/{src.name}", "status": load(src).get("status"),
                                "note": "console run (no PPK2)"})
        if (folder / "cdc.log").exists():
            raw.append(raw_entry(folder / "cdc.log", f"{name}: USB CDC console log"))

    bundle = args.kv260 / "h5_gui_chau"
    for src in ("ghi_chu_gui_chau.txt", "btmgmt_phy.txt", "service.commit"):
        copy(bundle / src, out / "kv260" / (src if src.endswith(".txt") else src + ".txt"), sources, out)
    for folder in sorted(q for q in bundle.iterdir() if q.is_dir()):
        for name in KV260_SMALL:
            if (folder / name).exists():
                copy(folder / name, out / "kv260" / folder.name / (name if name.endswith(".txt") else name + ".txt"),
                     sources, out)
        for big in sorted(folder.rglob("*")):
            if big.is_file() and big.suffix in (".btsnoop", ".log", ".jsonl"):
                raw.append(raw_entry(big, f"SV2 bundle {folder.name}: {big.relative_to(folder).as_posix()}"))
    raw.append(raw_entry(args.zip, "SV2 bundle as received 03/12 (Zalo)"))

    summary = lab / args.summary
    for src in sorted(summary.iterdir()):
        copy(src, out / "summary" / args.summary / src.name, sources, out)

    for src in sorted((lab / "dfu").glob("dfu-*")):
        copy(src, out / "dfu" / (src.name + (".txt" if src.suffix == ".log" else "")), sources, out)

    files = sorted(q for q in out.rglob("*") if q.is_file() and q.name != "manifest.json")
    manifest = {
        "schema": "week12-results-manifest/1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "plan": {"folder": "results/week11/device/plan", "s0_sha256": "4054816b8bb75268eaf7387eef862e3627947023c8166ad6093b4c12252f79c6",
                 "s1_sha256": "862808fbf8e3a0bbc92075144bcc0aadb0136b1f62d99f0727fb5ef640f4d6b3"},
        "decisions": {"W12-D7": "session 1 re-run at most once; post_radio_off exception (<= 1 burst <= 0.5 ms outside RTC "
                                "marks, post mean < 1 % from idle); the run with more valid blocks is used",
                      "W12-D8": "echo time match one-sided (KV260 t_rx not earlier than D2 end - 30 ms); the upper side "
                                "is the on-air drain after D2 falls and is reported, not gated"},
        "sessions_used": ["s0-1555", "s1-1659"],
        "check_reports": reports,
        "raw_outside_git": raw,
        "eol_note": "files[].sha256/bytes are of the LF bytes stored in Git (text files hashed with CRLF -> LF)",
        "files": [{"path": q.relative_to(out).as_posix(), "sha256": sha256_lf(q),
                   "bytes": len(q.read_bytes().replace(b"\r\n", b"\n")) if (q.suffix.lower() in TEXT) else q.stat().st_size,
                   "source": sources.get(q.relative_to(out).as_posix(), "already in --out")} for q in files],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"published {len(files)} files -> {out}; check reports {len(reports)}; raw outside Git: {len(raw)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
