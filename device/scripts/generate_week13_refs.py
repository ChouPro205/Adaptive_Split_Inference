#!/usr/bin/env python3
"""Week 13 host references (TC4a): q/scale of the 50 W8-D3 samples (set_index 0..49) at every s with
package A's head_parameters.h (W13-D2), for VERIFY ALL of the week 13 dev-usb image.

Same path and output format as generate_week9_refs.py (hash-locked, R3 weights): dev_shim.c +
week7/head_fast.c + week5/quantization.c, gcc, -ffp-contract=off -fno-fast-math. Only the include
directory of head_parameters.h differs (week13_common.build_dev_shim). Gates:
  - package A manifest f005b3ea..., header 552bc7eb..., graph header = week 4/5 anchor;
  - shapes and payload bytes of every s = results/week5/device/tensor_sizes.csv;
  - s = 0 (no head: the input quantized): every row equals the week 9 refs (--week9-refs);
  - s >= 1: no row equals week 9 (the weights changed; a match would mean the R3 header was used).
Writes a NEW --output directory: refs.csv (550 rows, week 9 columns), manifest.json.
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\generate_week13_refs.py ^
       --samples D:\\HUST\\ASI_week8\\samples-20261023-c --week9-refs D:\\HUST\\ASI_week9\\refs-20261029 ^
       --output <new dir>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_week9_refs as g9  # noqa: E402  (head_quant only)
import week13_common as w13  # noqa: E402

w9, w8 = w13.w9, w13.w8
ROOT = w13.ROOT


def git_state() -> dict:
    def run(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    sources = [p.relative_to(ROOT).as_posix() for p in (Path(__file__).resolve(), HERE / "week13_common.py", w13.DEV_SHIM)]
    return {"head": run("rev-parse", "HEAD"), "status_of_generator_sources": run("status", "--short", "--", *sources)}


def generate(samples: Path, week9_refs: Path, output: Path, package: Path = w13.PACKAGE_A) -> dict:
    if output.exists():
        raise SystemExit("Use a new output directory")
    w13.load_package(package)
    sample_set = w8.load_set(samples)                  # authenticates the W8-D3 set
    old = w13.load_refs_week9(week9_refs, sample_set)  # authenticates the week 9 refs (R3)
    sizes = w9.tensor_sizes()
    lib = w13.build_dev_shim(Path(tempfile.mkdtemp(prefix="week13_refs_")), samples, package)
    rows, size_ok, s0_same, later_differ = [], [], [], []
    for n in range(w9.ROUNDS):
        sample = sample_set.samples[n]
        for s in range(w9.SPLITS):
            c, length, q, scale = g9.head_quant(lib, n, s)
            row = {"set_index": n, "sample_id": sample.sample_id, "split": s, "channels": c, "length": length,
                   "bytes_q": len(q), "bytes_scale": len(scale), "bytes_payload": len(q) + len(scale),
                   "q_sha256": w9.sha256_hex(q), "scale_sha256": w9.sha256_hex(scale)}
            size_ok.append((c, length, len(q) + len(scale)) == sizes[s])
            same = (row["q_sha256"], row["scale_sha256"]) == (old[(n, s)].q_sha256, old[(n, s)].scale_sha256)
            (s0_same if s == 0 else later_differ).append(same if s == 0 else not same)
            rows.append(row)
    checks = {
        "shim_ids_equal_set": all(lib.shim_sample_id(n).decode() == sample_set.samples[n].sample_id
                                  for n in range(w9.ROUNDS)),
        "shim_set_sha256": lib.shim_set_sha256().decode() == sample_set.set_sha256,
        "rows_550": len(rows) == w9.CYCLES,
        "shape_bytes_equal_tensor_sizes": len(size_ok) == w9.CYCLES and all(size_ok),
        "s0_equal_week9_refs": len(s0_same) == w9.ROUNDS and all(s0_same),
        "s1_s10_differ_from_week9_refs": len(later_differ) == w9.CYCLES - w9.ROUNDS and all(later_differ),
    }
    output.mkdir(parents=True)
    w13.write_refs_csv(output / "refs.csv", rows)
    sources = [w13.DEV_SHIM, w13.WEEK7 / "head_fast.c", ROOT / "device" / "src" / "week4_head.c",
               ROOT / "device" / "week5" / "quantization.c", w13.GRAPH, w9.TENSOR_SIZES]
    manifest = {
        "schema": "week13-refs/1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "HOST_C_ONLY: what the week 13 dev image computes; MCU evidence = VERIFY ALL on the dongle",
        "package_a": str(package), "package_manifest_sha256": w13.PACKAGE_MANIFEST_SHA256,
        "head_parameters_sha256": w13.HEADER_SHA256,
        "samples": str(samples), "set_sha256": sample_set.set_sha256,
        "week9_refs": str(week9_refs),
        "checks": checks,
        "outputs_sha256": {"refs.csv": w13.sha256_file(output / "refs.csv")},
        "sources_sha256": {p.relative_to(ROOT).as_posix(): w13.sha256_file(p) for p in sources},
        "tool_sha256": {n: w13.sha256_file(HERE / n) for n in ("generate_week13_refs.py", "week13_common.py")},
        "compiler": w13.cc(), "cflags": w13.CFLAGS,
        "git": git_state(),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--samples", type=Path, required=True, help="W8-D3 set directory")
    parser.add_argument("--week9-refs", type=Path, required=True, help="week 9 refs directory (R3)")
    parser.add_argument("--package", type=Path, default=w13.PACKAGE_A, help="package A directory")
    parser.add_argument("--output", type=Path, required=True, help="new directory")
    args = parser.parse_args()
    manifest = generate(args.samples, args.week9_refs, args.output, args.package)
    for name, ok in manifest["checks"].items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"outputs_sha256={json.dumps(manifest['outputs_sha256'])}")
    print(f"RESULT: {manifest['status']}")
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
