#!/usr/bin/env python3
"""Week 13 static check added to check_week9_build.py (TC4a): which head_parameters.h was compiled.

Reads the dependencies ninja recorded for every object of the build (`ninja -t deps`, the compiler's
own -MD output) and requires:
  - every head_parameters.h any object depends on is the copy in <report-dir>/generated, and its
    SHA-256 is package A's (--header-sha256);
  - head_fast.c (which includes week4_head.c, the user of the weights) depends on it;
  - no object depends on the R3 header of weeks 4-12 (ml/results/week4-r3/firmware);
  - the compile command of head_fast.c has no include path to the R3 firmware directory;
  - the base check (--base-check: week9_build_check.json of check_week9_build.py for dev images, week10_build_check.json
    of check_week10_build.py for ble images) is PASS.
No device access. Exit 0 = PASS. Writes a JSON report to a new path.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

R3_DIR_MARK = "ml/results/week4-r3/firmware"


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def norm(path: str) -> str:
    return path.strip().replace("\\", "/")


def ninja_deps(build: pathlib.Path) -> dict:
    """object -> list of dependency paths (normalized), from `ninja -t deps`."""
    ninja = shutil.which("ninja")
    if not ninja:
        raise SystemExit("ninja not on PATH (run from build_week13.ps1, which adds the NCS toolchain)")
    text = subprocess.run([ninja, "-C", str(build), "-t", "deps"], capture_output=True, text=True,
                          check=True).stdout
    deps, current = {}, None
    for line in text.splitlines():
        if not line.strip():
            current = None
        elif not line.startswith((" ", "\t")):
            current = norm(line.split(":", 1)[0])
            deps[current] = []
        elif current is not None:
            deps[current].append(norm(line))
    return deps


def head_fast_flags(build: pathlib.Path) -> str:
    for entry in json.loads((build / "compile_commands.json").read_text(encoding="utf-8")):
        if norm(entry["file"]).endswith("week7/head_fast.c"):
            return norm(entry.get("command") or " ".join(entry.get("arguments", [])))
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=pathlib.Path)
    parser.add_argument("--report-dir", required=True, type=pathlib.Path)
    parser.add_argument("--header-sha256", required=True)
    parser.add_argument("--base-check", default="week9_build_check.json",
                        choices=["week9_build_check.json", "week10_build_check.json"])
    parser.add_argument("--output", required=True, type=pathlib.Path)
    args = parser.parse_args()
    if args.output.exists():
        sys.exit(f"refusing to overwrite {args.output}")
    generated = norm(str((args.report_dir / "generated").resolve())).lower()
    deps = ninja_deps(args.build)
    header_users = {obj: [d for d in ds if d.lower().endswith("/head_parameters.h")] for obj, ds in deps.items()}
    header_users = {obj: hs for obj, hs in header_users.items() if hs}
    used = sorted({h for hs in header_users.values() for h in hs})
    head_fast_objs = [obj for obj in header_users if obj.endswith("week7/head_fast.c.obj")]
    flags = head_fast_flags(args.build)
    base_check = json.loads((args.report_dir / args.base_check).read_text(encoding="utf-8"))
    used_hashes = {h: sha256(pathlib.Path(h)) for h in used}
    checks = {
        args.base_check.replace(".json", "_pass"): base_check.get("status") == "PASS",
        "head_fast_depends_on_a_header": len(head_fast_objs) == 1,
        "only_one_header_used": len(used) == 1,
        "header_is_generated_copy": len(used) == 1 and used[0].lower().startswith(generated + "/"),
        "header_sha256_is_package_a": len(used) == 1 and used_hashes[used[0]] == args.header_sha256,
        "r3_header_not_used": not any(R3_DIR_MARK in h for h in used),
        "r3_dir_not_on_head_fast_include_path": bool(flags) and R3_DIR_MARK not in flags,
    }
    report = {
        "schema": "week13-build-check/1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "scope": "STATIC_BUILD_ONLY; numerics on the dongle = week13_lab.py verify (VERIFY ALL vs package A refs)",
        "checks": checks,
        "header_sha256_expected": args.header_sha256,
        "headers_used": used_hashes,
        "objects_using_header": sorted(header_users),
        "build_id": base_check.get("build_id"),
        "bin_sha256": base_check.get("bin_sha256"),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"head_parameters.h used: {used_hashes}")
    print(f"RESULT: {report['status']} (week 13 header)")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
