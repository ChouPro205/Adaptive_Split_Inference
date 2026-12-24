#!/usr/bin/env python3
"""Host tests of the week 13 D1/D4 tools (no device). Tests that need data outside the repo
(W8-D3 set, week 9 refs and build in D:/HUST, package A in ml/data) skip when it is missing.

  device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_host.py   (gcc on PATH or CC)
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_common as w13  # noqa: E402
import week13_lab as lab  # noqa: E402  (patches week9_common.load_refs)

w9 = w13.w9
SAMPLES = Path(os.environ.get("W8D3_SAMPLES", r"D:\HUST\ASI_week8\samples-20261023-c"))
WEEK9_REFS = Path(os.environ.get("WEEK9_REFS", r"D:\HUST\ASI_week9\refs-20261029"))
WEEK9_BUILD = Path(r"D:\HUST\ASI_week9\build-20261029-clean-dev")
NINJA = Path(r"D:\ncs\toolchains\dcbdc366a1\opt\bin")
TMP = Path(tempfile.mkdtemp(prefix="week13_host_"))
HAVE_GCC = bool(os.environ.get("CC") or shutil.which("gcc"))


def need(*paths):
    for p in paths:
        if not Path(p).exists():
            raise unittest.SkipTest(f"missing {p}")
    if not HAVE_GCC:
        raise unittest.SkipTest("gcc not found (set CC)")


class Refs(unittest.TestCase):
    def test_refs_reproduce_anchor_and_gates(self):
        need(SAMPLES, WEEK9_REFS, w13.PACKAGE_A)
        import generate_week13_refs as g13
        out = TMP / "refs"
        manifest = g13.generate(SAMPLES, WEEK9_REFS, out)
        self.assertEqual(manifest["status"], "PASS", manifest["checks"])
        self.assertEqual(manifest["outputs_sha256"]["refs.csv"], w13.REFS_A_ANCHORS["refs.csv"])
        refs = w13.load_refs_a(out, w9.w8.load_set(SAMPLES))
        self.assertEqual(len(refs), w9.CYCLES)

    def test_week9_refs_refused_as_package_a(self):
        need(SAMPLES, WEEK9_REFS)
        with self.assertRaises(ValueError):
            w13.load_refs_a(WEEK9_REFS, w9.w8.load_set(SAMPLES))

    def test_wrapper_patches_load_refs(self):
        self.assertIs(w9.load_refs, w13.load_refs_a)
        import check_week9
        import week9_ppk2
        self.assertIs(check_week9.w9.load_refs, w13.load_refs_a)
        self.assertIs(week9_ppk2.w9.load_refs, w13.load_refs_a)
        self.assertIsNot(w13.load_refs_week9, w13.load_refs_a)


class Golden(unittest.TestCase):
    def test_golden_pass(self):
        need(w13.PACKAGE_A)
        import week13_golden as g
        report = g.run(w13.PACKAGE_A, TMP / "golden")
        self.assertEqual(report["status"], "PASS", report["checks"])
        self.assertLess(max(report["max_abs_error_by_split_fast"].values()), w13.GOLDEN_TOLERANCE)

    def test_inputs_header_exact(self):
        vals = np.array([[0.0, -0.0, 1.5, np.float32(0.1), -3.25e-8, 7.0]], dtype=np.float32)
        text = w13.golden_inputs_header(["x"], vals)
        floats = [float.fromhex(t.strip().rstrip("f")) for t in text.split("{\n        ")[1].split("\n")[0].split(",") if t.strip()]
        self.assertTrue(np.array_equal(np.array(floats, dtype=np.float32), vals[0]))
        self.assertIn("#define WEEK4_SAMPLE_COUNT 1U", text)


class BuildCheck(unittest.TestCase):
    def test_week9_r3_build_fails_week13_header_check(self):
        """A week 9 build compiled the R3 header: the week 13 header check must say FAIL."""
        need(WEEK9_BUILD / "build" / "build.ninja", NINJA / "ninja.exe")
        import subprocess
        report_dir = TMP / "w9build"
        (report_dir / "generated").mkdir(parents=True)
        shutil.copy(WEEK9_BUILD / "week9_build_check.json", report_dir / "week9_build_check.json")
        env = dict(os.environ, PATH=str(NINJA) + os.pathsep + os.environ["PATH"])
        r = subprocess.run([sys.executable, "-B", str(HERE / "check_week13_build.py"), "--build",
                            str(WEEK9_BUILD / "build"), "--report-dir", str(report_dir), "--header-sha256",
                            w13.HEADER_SHA256, "--output", str(report_dir / "out.json")],
                           env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        report = json.loads((report_dir / "out.json").read_text(encoding="utf-8"))
        self.assertFalse(report["checks"]["r3_header_not_used"])
        self.assertFalse(report["checks"]["header_sha256_is_package_a"])
        self.assertTrue(report["checks"]["head_fast_depends_on_a_header"])


def fake_session(folder: Path, energy, status="PASS"):
    """session-dev directory with cycles.csv: energy(s, fraction) for 50 cycles per split."""
    (folder / "analysis").mkdir(parents=True)
    (folder / "check_session.json").write_text(json.dumps({"status": status}), encoding="utf-8")
    with (folder / "analysis" / "cycles.csv").open("w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["split", "E_dev_uJ", "dev_high_fraction", "t_dev_ms", "errors"])
        for s in range(w9.SPLITS):
            for k in range(50):
                f = 0.2 + 0.4 * (k % 10) / 9
                w.writerow([s, f"{energy(s, f):.6f}", f"{f:.6f}", "1.0", ""])


def week9_table(path: Path, core):
    with path.open("w", encoding="utf-8", newline="") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["split", "E_dev_uJ_mean", "E_dev_core_uJ"])
        for s in range(w9.SPLITS):
            w.writerow([s, core[s] * 1.2, core[s]])


class Compare(unittest.TestCase):
    CORE = [6.0] + [100.0 * s for s in range(1, 11)]

    def run_compare(self, name, d4_factor, d0a_shift=0.0):
        base = TMP / name
        week9_table(base.with_suffix(".csv"), self.CORE)
        # E = core * (1 + f): the fit's intercept is the core; raw mean = core * 1.4
        fake_session(base / "d0a", lambda s, f: self.CORE[s] * (1 + d0a_shift) * (1 + f))
        fake_session(base / "d4", lambda s, f: self.CORE[s] * (1 + d0a_shift) * d4_factor * (1 + f))
        code = lab.main(["compare", "--d0a", str(base / "d0a"), "--d4", str(base / "d4"),
                         "--week9-table", str(base.with_suffix(".csv")), "--output", str(base / "cmp.json")])
        return code, json.loads((base / "cmp.json").read_text(encoding="utf-8"))

    def test_core_and_raw_recovered(self):
        code, r = self.run_compare("same", 1.0)
        self.assertEqual(code, 1)          # raw 1.4 x core vs table 1.2 x core = +16.7 % raw: FAIL in (A)
        row = r["B_d4_vs_d0a"][3]
        self.assertAlmostEqual(row["core_new_uJ"], 300.0, places=3)
        self.assertAlmostEqual(row["raw_delta_pct"], 0.0, places=6)
        self.assertTrue(r["checks"]["B_d4_vs_d0a_W9_D11"])
        self.assertFalse(r["checks"]["A_d0a_vs_week9_W9_D11"])

    def test_thresholds(self):
        _, r = self.run_compare("core3", 1.03)          # +3 % core: fails 2 % at s >= 2, passes 8 % at s <= 1
        rows = r["B_d4_vs_d0a"]
        self.assertTrue(rows[0]["pass"] and rows[1]["pass"])
        self.assertFalse(any(x["pass"] for x in rows[2:]))
        self.assertAlmostEqual(r["paper_R4"]["max_abs_core_delta_pct_s1_s10"], 3.0, places=4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
