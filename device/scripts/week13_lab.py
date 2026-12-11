#!/usr/bin/env python3
"""Week 13 lab A driver (D4, TC3a/TC4a/TC5): the week 9 lab tools on the package A image.

The week 9 tools (week9_lab.py, check_week9.py, week9_ppk2.py) are hash-locked and read the R3 refs
through week9_common.load_refs. This wrapper runs them unchanged, in this process, with load_refs
replaced by week13_common.load_refs_a (package A refs, generate_week13_refs.py); it adds the week 13
checks around them. D0(a) (week 9 image, same day) uses the week 9 tools directly, no wrapper.

  verify       dev-usb image on laptop USB: week9_lab.py verify (STATUS, VERIFY ALL 550 q/scale vs
               package A refs, TDEV ALL, STACK; check_week9.py verify, its 2 % rule vs week 7 BENCH), then:
               banner build = --image build; per s, mean DWT t_dev (head + quantization) within 2 %
               of the week 9 verify (--week9-verify) -> week13_verify.json                    (TC4a)
  session-dev  dev image on the PPK2 (5 V VBUS): week9_ppk2.py session-dev with the package A refs and
               a week 13 verify for the DWT reference; image, receipt and verify must be week 13
               (package A header) -> the week 9 outputs + week13_session.json                (TC5)
  ppk2 ...     any week9_ppk2.py command on a D4 directory (recheck, note) with the package A refs
  compare      W9-D11 rule, declared 09/11 before any week 13 session: per s, raw E_dev < 10 % AND core
               E_dev <= 2 % (s >= 2) / <= 8 % (s <= 1). (A) D0(a) vs week 9 Table III (other day, same
               image, TC3a); (B) D4 vs D0(a) (same day, new weights, TC5). Core = intercept of
               E = a + b * high fraction over the session's cycles (week9_figures.core_fit, W9-D10).
Each command writes NEW files/directories. Run with device/host/.venv. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week9_common as w9  # noqa: E402
import week13_common as w13  # noqa: E402

w9.load_refs = w13.load_refs_a          # every week 9 tool below reads package A refs (see docstring)

import check_week9 as cw9  # noqa: E402
import week6_common as wc  # noqa: E402
import week9_figures as w9f  # noqa: E402  (core_fit)
import week9_lab as w9lab  # noqa: E402
import week9_ppk2 as w9p  # noqa: E402

ROOT = w13.ROOT
WEEK9_TABLE = ROOT / "results" / "week9" / "device" / "analysis" / "table_iii_e_dev.csv"
TOOLS = ("week13_lab.py", "week13_common.py", "generate_week13_refs.py", "week13_golden.py",
         "check_week13_build.py", "week9_lab.py", "check_week9.py", "week9_ppk2.py", "week9_common.py",
         "week9_figures.py")
RAW_PCT = 10.0                                   # W9-D11
CORE_PCT = {True: 2.0, False: 8.0}               # s >= 2 / s <= 1
TDEV_PCT = 2.0                                   # TC4a


def tool_hashes() -> dict:
    return {n: w13.sha256_file(HERE / n) for n in TOOLS}


def write_new_json(path: Path, data: dict) -> None:
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2) + "\n")


def week13_image(image: Path, variant: str) -> dict:
    """A clean build_week13.ps1 folder of the given variant whose two static checks PASSED."""
    image = Path(image)
    source = json.loads((image / "source.json").read_text(encoding="utf-8-sig"))
    check9 = json.loads((image / "week9_build_check.json").read_text(encoding="utf-8-sig"))
    check13 = json.loads((image / "week13_build_check.json").read_text(encoding="utf-8-sig"))
    problems = []
    if source.get("app") != "week13" or source.get("head_parameters_sha256") != w13.HEADER_SHA256:
        problems.append("not a build_week13.ps1 output with package A's header")
    if source.get("dirty"):
        problems.append("built from a dirty tree")
    if check9.get("status") != "PASS" or check13.get("status") != "PASS":
        problems.append("static checks not both PASS")
    if check9.get("variant") != variant:
        problems.append(f"variant {check9.get('variant')} != {variant}")
    if check13.get("build_id") != check9.get("build_id") or source.get("build_id") != check9.get("build_id"):
        problems.append("build IDs of source/check files differ")
    if problems:
        raise SystemExit(f"{image}: " + "; ".join(problems))
    return {"image": str(image), "build_id": check9["build_id"], "variant": variant,
            "bin_sha256": check9.get("bin_sha256"), "head_parameters_sha256": w13.HEADER_SHA256,
            "headers_used": check13.get("headers_used")}


def checker_in_process(kind: str, out: Path, args, extra: list = ()) -> int:
    """week9_lab.checker, but check_week9.main runs here so it sees the package A refs."""
    argv = ["check_week9.py", kind, "--session", str(out), "--samples", str(args.samples), "--refs", str(args.refs),
            "--output", str(out / f"check_{kind}.json"), *extra]
    print("+ (in process)", " ".join(argv))
    saved, sys.argv = sys.argv, argv
    try:
        return cw9.main()
    finally:
        sys.argv = saved


def tdev_means(cdc_log: Path) -> dict:
    """split -> mean DWT total (head + quantization) ms over the 50 samples of TDEV ALL."""
    sums = {}
    for _, text in wc.read_capture(cdc_log):
        if text.startswith("TD s=") and "total_cyc=" in text:
            r = wc.kv(text)
            sums.setdefault(int(r["s"]), []).append(int(r["total_cyc"]) * 1e3 / w9.CPU_HZ)
    return {s: sum(v) / len(v) for s, v in sorted(sums.items())}


def banner_build(cdc_log: Path) -> str | None:
    for _, text in wc.read_capture(cdc_log):
        if text.startswith("READY WEEK9 "):
            return wc.kv(text).get("build")
    return None


def cmd_verify(args) -> int:
    image = week13_image(args.image, "dev-usb")
    w9lab.checker = checker_in_process
    code = w9lab.cmd_verify(args)
    out = Path(args.out)
    new, old = tdev_means(out / "cdc.log"), tdev_means(Path(args.week9_verify) / "cdc.log")
    rows = [{"split": s, "t_dev_ms_week13": new.get(s), "t_dev_ms_week9": old.get(s),
             "delta_pct": 100.0 * (new[s] - old[s]) / old[s] if s in new and s in old else None}
            for s in range(w9.SPLITS)]
    checks = {
        "week9_verify_checker_pass": code == 0,
        "banner_build_is_image": banner_build(out / "cdc.log") == image["build_id"],
        "tdev_all_splits": len(new) == w9.SPLITS and len(old) == w9.SPLITS,
        f"tdev_within_{TDEV_PCT:g}_pct_of_week9": all(r["delta_pct"] is not None and abs(r["delta_pct"]) <= TDEV_PCT
                                                     for r in rows),
    }
    report = {"schema": "week13-verify/1", "status": "PASS" if all(checks.values()) else "FAIL",
              "created_utc": datetime.now(timezone.utc).isoformat(), "command": sys.argv, "image": image,
              "refs": str(args.refs), "week9_verify": str(args.week9_verify), "checks": checks, "tdev": rows,
              "tool_sha256": tool_hashes()}
    write_new_json(out / "week13_verify.json", report)
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    for r in rows:
        print(f"s={r['split']:2d} t_dev {r['t_dev_ms_week9']:.4f} -> {r['t_dev_ms_week13']:.4f} ms ({r['delta_pct']:+.2f} %)")
    print(f"RESULT: {report['status']} (week 13 verify)")
    return 0 if report["status"] == "PASS" else 1


def cmd_session_dev(args) -> int:
    image = week13_image(args.image, "dev")
    receipt = json.loads(Path(args.receipt).read_text(encoding="utf-8-sig"))
    if (receipt.get("app") != "week13" or receipt.get("build_id") != image["build_id"]
            or receipt.get("exit_code") != 0 or receipt.get("head_parameters_sha256") != w13.HEADER_SHA256):
        raise SystemExit(f"{args.receipt}: not a successful flash_week13.ps1 receipt of {image['build_id']}")
    verify = json.loads((Path(args.dwt_verify) / "week13_verify.json").read_text(encoding="utf-8"))
    if verify.get("status") != "PASS" or verify["image"].get("head_parameters_sha256") != w13.HEADER_SHA256:
        raise SystemExit(f"{args.dwt_verify}: not a PASS week 13 verify (package A)")
    argv = ["session-dev", "--port", args.port, "--out", str(args.out), "--temp-c", str(args.temp_c),
            "--image", str(args.image), "--receipt", str(args.receipt), "--samples", str(args.samples),
            "--refs", str(args.refs), "--dwt-verify", str(args.dwt_verify), "--note", args.note,
            "--seconds", str(args.seconds), "--pre-power-s", str(args.pre_power_s)]
    code = w9p.main(argv)
    out = Path(args.out)
    if out.exists():
        write_new_json(out / "week13_session.json", {
            "schema": "week13-session/1", "created_utc": datetime.now(timezone.utc).isoformat(),
            "command": sys.argv, "week9_ppk2_argv": argv, "week9_ppk2_exit": code, "image": image,
            "receipt": str(args.receipt), "dwt_verify": str(args.dwt_verify), "refs": str(args.refs),
            "package_manifest_sha256": w13.PACKAGE_MANIFEST_SHA256, "tool_sha256": tool_hashes()})
    return code


def session_stats(folder: Path) -> dict:
    """split -> raw mean E_dev, core fit, mean marker t_dev of a session-dev directory (valid cycles)."""
    folder = Path(folder)
    check = json.loads((folder / "check_session.json").read_text(encoding="utf-8"))
    with (folder / "analysis" / "cycles.csv").open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if not r["errors"]]
    out = {}
    for s in range(w9.SPLITS):
        g = [r for r in rows if int(r["split"]) == s]
        fit = w9f.core_fit([float(r["dev_high_fraction"]) for r in g], [float(r["E_dev_uJ"]) for r in g])
        out[s] = {"n": len(g), "raw_uJ": fit["mean"], "core_uJ": fit["core"], "core_r2": fit["r2"],
                  "high_fraction_pct": 100.0 * fit["high_fraction_mean"],
                  "t_dev_ms": sum(float(r["t_dev_ms"]) for r in g) / len(g) if g else None}
    return {"status": check.get("status"), "splits": out}


def pct(new: float, ref: float) -> float:
    return 100.0 * (new - ref) / ref


def compare_rows(new: dict, ref: dict) -> tuple:
    rows = []
    for s in range(w9.SPLITS):
        raw, core = pct(new[s]["raw_uJ"], ref[s]["raw_uJ"]), pct(new[s]["core_uJ"], ref[s]["core_uJ"])
        core_limit = CORE_PCT[s >= 2]
        rows.append({"split": s, "raw_new_uJ": new[s]["raw_uJ"], "raw_ref_uJ": ref[s]["raw_uJ"], "raw_delta_pct": raw,
                     "core_new_uJ": new[s]["core_uJ"], "core_ref_uJ": ref[s]["core_uJ"], "core_delta_pct": core,
                     "core_limit_pct": core_limit, "high_fraction_pct_new": new[s].get("high_fraction_pct"),
                     "high_fraction_pct_ref": ref[s].get("high_fraction_pct"),
                     "pass": abs(raw) < RAW_PCT and abs(core) <= core_limit})
    return rows, all(r["pass"] for r in rows)


def week9_reference(table: Path) -> dict:
    with Path(table).open(encoding="utf-8", newline="") as handle:
        return {int(r["split"]): {"raw_uJ": float(r["E_dev_uJ_mean"]), "core_uJ": float(r["E_dev_core_uJ"]),
                                  "high_fraction_pct": None} for r in csv.DictReader(handle)}


def cmd_compare(args) -> int:
    if Path(args.output).exists():
        raise SystemExit(f"refusing to overwrite {args.output}")
    d0a, d4 = session_stats(args.d0a), session_stats(args.d4)
    week9 = week9_reference(args.week9_table)
    a_rows, a_ok = compare_rows(d0a["splits"], week9)
    b_rows, b_ok = compare_rows(d4["splits"], d0a["splits"])
    head = [r for r in b_rows if r["split"] >= 1]
    sentence = {"max_abs_raw_delta_pct_s1_s10": max(abs(r["raw_delta_pct"]) for r in head),
                "max_abs_core_delta_pct_s1_s10": max(abs(r["core_delta_pct"]) for r in head)}
    checks = {"sessions_pass": d0a["status"] == "PASS" and d4["status"] == "PASS",
              "A_d0a_vs_week9_W9_D11": a_ok, "B_d4_vs_d0a_W9_D11": b_ok}
    report = {"schema": "week13-compare/1", "status": "PASS" if all(checks.values()) else "FAIL",
              "created_utc": datetime.now(timezone.utc).isoformat(), "command": sys.argv,
              "rule": "W9-D11 (declared 09/11): |raw| < 10 % and |core| <= 2 % (s >= 2) / 8 % (s <= 1) per s",
              "d0a": str(args.d0a), "d4": str(args.d4), "week9_table": str(args.week9_table),
              "week9_table_sha256": w13.sha256_file(args.week9_table), "checks": checks,
              "A_d0a_vs_week9": a_rows, "B_d4_vs_d0a": b_rows, "paper_R4": sentence,
              "tool_sha256": tool_hashes()}
    write_new_json(Path(args.output), report)
    for title, rows in (("(A) D0(a) vs week 9", a_rows), ("(B) D4 vs D0(a)", b_rows)):
        print(title)
        for r in rows:
            print(f"  s={r['split']:2d} raw {r['raw_ref_uJ']:9.2f} -> {r['raw_new_uJ']:9.2f} ({r['raw_delta_pct']:+6.2f} %)"
                  f"  core {r['core_ref_uJ']:9.2f} -> {r['core_new_uJ']:9.2f} ({r['core_delta_pct']:+6.2f} %,"
                  f" limit {r['core_limit_pct']:g})  {'PASS' if r['pass'] else 'FAIL'}")
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"[R4] D4 vs D0(a), s1-s10: max |raw| {sentence['max_abs_raw_delta_pct_s1_s10']:.2f} %, "
          f"max |core| {sentence['max_abs_core_delta_pct_s1_s10']:.2f} %")
    print(f"RESULT: {report['status']} -> {args.output}")
    return 0 if report["status"] == "PASS" else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("verify")
    p.add_argument("--out", type=Path, required=True, help="new directory")
    p.add_argument("--port", help="application CDC port (default: VID 2FE3 PID 0004)")
    p.add_argument("--samples", type=Path, required=True, help="W8-D3 set directory")
    p.add_argument("--refs", type=Path, required=True, help="generate_week13_refs.py directory")
    p.add_argument("--image", type=Path, required=True, help="build_week13.ps1 folder (dev-usb) on the dongle")
    p.add_argument("--week9-verify", type=Path, required=True, help="week 9 verify directory (TDEV, 29/10)")
    p.set_defaults(func=cmd_verify)
    p = sub.add_parser("session-dev")
    p.add_argument("--port", required=True, help="PPK2 data port")
    p.add_argument("--out", type=Path, required=True, help="new directory")
    p.add_argument("--temp-c", type=float, required=True, help="room temperature at start")
    p.add_argument("--image", type=Path, required=True, help="build_week13.ps1 folder (dev)")
    p.add_argument("--receipt", type=Path, required=True, help="flash_week13.ps1 receipt JSON")
    p.add_argument("--samples", type=Path, required=True, help="W8-D3 set directory")
    p.add_argument("--refs", type=Path, required=True, help="generate_week13_refs.py directory")
    p.add_argument("--dwt-verify", type=Path, required=True, help="PASS week13_lab.py verify directory")
    p.add_argument("--note", default="")
    p.add_argument("--seconds", type=float, default=750.0)
    p.add_argument("--pre-power-s", type=float, default=0.5)
    p.set_defaults(func=cmd_session_dev)
    p = sub.add_parser("ppk2", help="any week9_ppk2.py command (recheck, note) with the package A refs")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=lambda a: w9p.main(a.rest))
    p = sub.add_parser("compare")
    p.add_argument("--d0a", type=Path, required=True, help="D0(a) session-dev directory (week 9 image)")
    p.add_argument("--d4", type=Path, required=True, help="D4 session-dev directory (week 13 image)")
    p.add_argument("--week9-table", type=Path, default=WEEK9_TABLE)
    p.add_argument("--output", type=Path, required=True, help="new JSON file")
    p.set_defaults(func=cmd_compare)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
