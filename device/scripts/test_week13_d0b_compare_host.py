#!/usr/bin/env python3
"""Host tests of week13_d0b_compare.py on synthetic session-alls directories (no device, no lab data).

  device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_d0b_compare_host.py
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import week13_d0b_compare as d0b  # noqa: E402


def core(s):
    return 5.0 if s == 0 else 500.0 * s


def make(root: Path, name: str, scale=1.0, high=0.4, status="PASS", image="a" * 64) -> Path:
    """E = scale * core(s) * (1 + 0.5 * f), f around `high`: the exact core is scale * core(s)."""
    folder = root / name
    folder.mkdir()
    (folder / "check_alls.json").write_text(json.dumps({"status": status}))
    (folder / "energy_alls.json").write_text(json.dumps({
        "status": "PASS", "image": {"bin_sha256": image, "plan_sha256": "p", "set_sha256": "s"}, "temp_room_C": 25.0,
        "I_idle_uA": 24.0, "P_conn": {"P_conn_gross_mW": {"mean": 1.58}}}))
    with (folder / "alls_rows.csv").open("w", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["split", "dev_high_fraction", "E_dev_uJ", *d0b.REPORT_KEYS])
        for s in range(11):
            for i in range(10):
                f = high + 0.01 * (i - 4.5)
                e = scale * core(s) * (1 + 0.5 * f)
                w.writerow([s, f, e, e + 100, *(("", "") if s == 10 else (20.0, 80.0)), 10.0, "" if s == 10 else 60.0])
    return folder


class Compare(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.refs = [make(self.root, "B1"), make(self.root, "B2")]

    def tearDown(self):
        self.dir.cleanup()

    def run_main(self, *sessions, out="out"):
        argv = [x for r in self.refs for x in ("--reference", str(r))] + [x for s in sessions for x in ("--session", str(s))]
        with contextlib.redirect_stdout(io.StringIO()):
            code = d0b.main(argv + ["--out", str(self.root / out)])
        return code, json.loads((self.root / out / "d0b_compare.json").read_text(encoding="utf-8"))

    def test_same_sessions_pass(self):
        code, r = self.run_main(make(self.root, "N"))
        self.assertEqual((code, r["status"]), (0, "PASS"))
        self.assertAlmostEqual(r["result"]["N"]["rows"][5]["core_new_uJ"], core(5), places=6)

    def test_core_three_pct_fails_only_from_s2(self):
        code, r = self.run_main(make(self.root, "N", scale=1.03))
        self.assertEqual(code, 1)
        self.assertEqual(r["result"]["N"]["splits_pass"], [0, 1])

    def test_raw_drift_with_equal_core(self):
        _, small = self.run_main(make(self.root, "N1", high=0.5))
        self.assertEqual(small["status"], "PASS")
        _, big = self.run_main(make(self.root, "N2", high=0.9), out="out2")
        self.assertEqual(big["status"], "FAIL")
        self.assertAlmostEqual(big["result"]["N2"]["rows"][3]["core_delta_pct"], 0.0, places=6)

    def test_one_failing_session_fails_all_and_is_reported(self):
        code, r = self.run_main(make(self.root, "N1"), make(self.root, "N2", scale=1.05))
        self.assertEqual(code, 1)
        self.assertEqual([r["result"][n]["W9_D11_pass"] for n in ("N1", "N2")], [True, False])
        self.assertIsNotNone(r["spread_pct_new"])

    def test_s10_has_no_transmission(self):
        _, r = self.run_main(make(self.root, "N"))
        self.assertIsNone(r["result"]["N"]["rows"][10]["E_tx_uJ_delta_pct"])

    def test_refusals(self):
        for bad in (make(self.root, "F", status="FAIL"), make(self.root, "I", image="b" * 64)):
            with self.assertRaises(SystemExit):
                self.run_main(bad)
        self.run_main(make(self.root, "N"))
        with self.assertRaises(SystemExit):
            self.run_main(self.root / "N")


if __name__ == "__main__":
    unittest.main()
