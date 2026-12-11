#!/usr/bin/env python3
"""Week 13 golden check on the host (TC4a): package A's 20 golden beats through the firmware's C head.

Inputs: package A golden/z_s0.npy (20 normalized train DS1 beats) and samples.csv; expected outputs:
golden/z_s1..z_s10.npy (PyTorch FP32, C-order) and reference_logits.npy, all authenticated by the
package manifest. The C path is the one the dongle runs: week7/head_fast.c (+ week4_head.c, both
kernels) through week7/host_test/head_shim.c, unchanged, compiled by gcc with the firmware's numerics
flags and package A's head_parameters.h; the inputs are written as week4_inputs.h (hex floats, exact).
Gates, as weeks 4-5: for both kernels, every (beat, s) has the golden shape and max |C - golden| < 1e-3
(220 cases per kernel); the two kernels agree bit for bit (week 7 TC7); argmax of the s = 10 output
equals argmax of reference_logits for 20/20 beats.
The dongle side is VERIFY ALL of the week 13 dev-usb image (week13_lab.py verify): the dongle's q/scale
equal this C path's bit for bit on the 50 W8-D3 beats at every s, which ties the image to this check.
Writes a NEW --output directory: golden.csv (one row per kernel, beat, s), week4_inputs.h, golden.json.
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\week13_golden.py --output <new dir>
"""
from __future__ import annotations

import argparse
import csv
import ctypes as ct
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_common as w13  # noqa: E402

SPLITS = 11
CAPACITY = 8192


def run(package: Path, output: Path) -> dict:
    if output.exists():
        raise SystemExit("Use a new output directory")
    entries = w13.load_package(package)
    names = ["samples.csv", "golden/reference_logits.npy"] + [f"golden/z_s{s}.npy" for s in range(SPLITS)]
    w13.check_files(package, entries, names)
    with (package / "samples.csv").open(encoding="utf-8", newline="") as handle:
        ids = [r["sample_id"] for r in sorted(csv.DictReader(handle), key=lambda r: int(r["sample_index"]))]
    golden = {s: np.load(package / "golden" / f"z_s{s}.npy") for s in range(SPLITS)}
    logits = np.load(package / "golden" / "reference_logits.npy")
    inputs = golden[0].reshape(golden[0].shape[0], -1)
    if len(ids) != w13.GOLDEN_COUNT or inputs.shape != (w13.GOLDEN_COUNT, 360):
        raise SystemExit("package A golden set is not 20 beats of 360 samples")
    output.mkdir(parents=True)
    (output / "week4_inputs.h").write_text(w13.golden_inputs_header(ids, inputs), encoding="utf-8", newline="\n")
    lib = w13.build_head_shim(Path(tempfile.mkdtemp(prefix="week13_golden_")), output, package)
    buf = (ct.c_uint32 * CAPACITY)()
    rows, outputs = [], {}
    for kernel, name in ((0, "week4"), (1, "fast")):
        for n in range(w13.GOLDEN_COUNT):
            for s in range(SPLITS):
                count = lib.shim_run(kernel, n, s, buf, CAPACITY)
                expected = golden[s][n].astype(np.float32).ravel()
                got = np.frombuffer(bytes(buf)[:4 * max(count, 0)], dtype="<f4").copy()
                ok_shape = count == expected.size
                error = float(np.max(np.abs(got.astype(np.float64) - expected.astype(np.float64)))) if ok_shape else float("inf")
                outputs[(name, n, s)] = got.tobytes()
                rows.append({"kernel": name, "beat": n, "sample_id": ids[n], "split": s, "count": count,
                             "max_abs_error": error, "finite": bool(np.all(np.isfinite(got))),
                             "pass": ok_shape and bool(np.all(np.isfinite(got))) and error < w13.GOLDEN_TOLERANCE})
    argmax_c = [int(np.argmax(np.frombuffer(outputs[("fast", n, 10)], dtype="<f4"))) for n in range(w13.GOLDEN_COUNT)]
    argmax_ref = [int(np.argmax(logits[n])) for n in range(w13.GOLDEN_COUNT)]
    checks = {
        "all_440_cases_shape_finite_below_1e-3": len(rows) == 440 and all(r["pass"] for r in rows),
        "fast_equals_week4_bitwise_220": all(outputs[("fast", n, s)] == outputs[("week4", n, s)]
                                             for n in range(w13.GOLDEN_COUNT) for s in range(SPLITS)),
        "s10_argmax_equals_reference_20": argmax_c == argmax_ref,
        "z_s10_equals_reference_logits_file": bool(np.array_equal(golden[10], logits)),
    }
    with (output / "golden.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    max_by_split = {s: max(r["max_abs_error"] for r in rows if r["split"] == s and r["kernel"] == "fast")
                    for s in range(SPLITS)}
    report = {
        "schema": "week13-golden/1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "HOST_C_ONLY; the dongle is tied to this C path by VERIFY ALL (week13_lab.py verify)",
        "package_a": str(package), "package_manifest_sha256": w13.PACKAGE_MANIFEST_SHA256,
        "head_parameters_sha256": w13.HEADER_SHA256, "tolerance": w13.GOLDEN_TOLERANCE,
        "checks": checks, "max_abs_error_by_split_fast": max_by_split,
        "argmax_c": argmax_c, "argmax_reference": argmax_ref,
        "outputs_sha256": {n: w13.sha256_file(output / n) for n in ("golden.csv", "week4_inputs.h")},
        "sources_sha256": {p.relative_to(w13.ROOT).as_posix(): w13.sha256_file(p) for p in (
            w13.HEAD_SHIM, w13.WEEK7 / "head_fast.c", w13.ROOT / "device" / "src" / "week4_head.c", w13.GRAPH)},
        "tool_sha256": {n: w13.sha256_file(HERE / n) for n in ("week13_golden.py", "week13_common.py")},
        "compiler": w13.cc(), "cflags": w13.CFLAGS,
    }
    (output / "golden.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", type=Path, default=w13.PACKAGE_A, help="package A directory")
    parser.add_argument("--output", type=Path, required=True, help="new directory")
    args = parser.parse_args()
    report = run(args.package, args.output)
    for name, ok in report["checks"].items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    for s, e in report["max_abs_error_by_split_fast"].items():
        print(f"s={s}: max_abs_error={e:.3g}")
    print(f"RESULT: {report['status']}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
