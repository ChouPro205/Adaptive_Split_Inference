#!/usr/bin/env python3
"""Host tests of week13_icisn_energy.py (no dongle, no PPK2, no KV260).

1. Synthetic inputs: E_beat = E_cycle + P_conn (Delta - T), keep share, P_avg and battery days by hand; s10 has
   E_tx = E_wait = 0; the break-even right side is the same in marker and burst accounting; a split that saves more
   than its head costs is marked as paying; a cycle longer than Delta is refused; a TC5 marker E_tx that does not
   match the week 10 table is refused.
2. Committed inputs at HEAD: the numbers quoted in the ICISN draft (s0 1.43 mJ per beat, 79 % keep-alive, s10 with the
   connection kept 7.20 mJ, s0 about 8.6 days, s10 about 1.7 days, transmit term -1360..-380 uJ, largest waiting
   saving 63 uJ at s8, no split paying off) are reproduced.
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_icisn_energy_host.py
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_icisn_energy as ie  # noqa: E402


def row10(split, b, e_dev, e_tx, e_wait, t):
    local = split == 10
    return {"split": str(split), "bytes_payload": str(b), "E_dev_uJ_mean": str(e_dev),
            "E_tx_uJ_mean": "" if local else str(e_tx), "E_wait_uJ_mean": "" if local else str(e_wait),
            "E_cycle_uJ_mean": str(e_dev + (0 if local else e_tx + e_wait)), "E_cycle_uJ_ci95_half": "5",
            "t_cycle_ms_mean": str(t)}


def synthetic():
    # s0 raw, s1 sends fewer bytes and saves 300 uJ for a 100 uJ head (pays), s2 sends more (does not), s10 local
    table = [row10(0, 362, 10.0, 400.0, 300.0, 100.0), row10(1, 96, 110.0, 150.0, 250.0, 120.0),
             row10(2, 2912, 700.0, 700.0, 280.0, 160.0), row10(10, 15, 5000.0, 0.0, 0.0, 380.0)]
    tc5 = {"per_split": {"0": {"bytes": 362, "E_tx_marker_uJ_mean": 400.0, "E_after_marker_uJ_mean": 100.0,
                               "E_burst_uJ_mean": 500.0},
                         "1": {"bytes": 96, "E_tx_marker_uJ_mean": 150.0, "E_after_marker_uJ_mean": 90.0,
                               "E_burst_uJ_mean": 240.0},
                         "2": {"bytes": 2912, "E_tx_marker_uJ_mean": 700.0, "E_after_marker_uJ_mean": 100.0,
                               "E_burst_uJ_mean": 800.0}},
           "fits": {"means_Eburst_vs_B": {"n": 2, "r2": 0.99, "coef": {"const": {"value": 113.0},
                                                                      "B": {"value": 0.236}}},
                    "means_Etx_marker_vs_B": {"n": 2, "r2": 0.99, "coef": {"const": {"value": 4.4},
                                                                          "B": {"value": 0.24}}}}}
    return {
        "table_w10": table,
        "analysis_w10": {"w10_d4_alls": {"P_conn_gross_mW_sessions": {"B1": 1.5, "B2": 1.7}}},
        "table_w9": [{"split": "10", "E_dev_uJ_mean": "5200", "E_dev_uJ_ci95_half": "20",
                      "t_dev_marker_ms": "400"}],
        "analysis_w9": {"e_dev": {"sessions": {"B4-1": {"I_idle_uA": 24.0}, "B4-2": {"I_idle_uA": 26.0}}}},
        "tc5": tc5,
        "h5_pconn": [{"state": "base", "P_conn_gross_mW": "1.55"}, {"state": "k30", "P_conn_gross_mW": "0.85"}],
    }


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.res = ie.compute(synthetic())

    def beat(self, mode, s, delta=0.8):
        return next(r for r in self.res["per_beat"]
                    if r["mode"] == mode and r["split"] == s and r["delta_s"] == delta)

    def test_per_beat_by_hand(self):
        r = self.beat("radio_on", 0)
        keep = 1.6 * (800.0 - 100.0)
        self.assertAlmostEqual(r["E_keep_uJ"], keep)
        self.assertAlmostEqual(r["E_beat_uJ"], 710.0 + keep)
        self.assertAlmostEqual(r["keep_share_pct"], 100.0 * keep / (710.0 + keep))
        p_avg = (710.0 + keep) / 800.0
        self.assertAlmostEqual(r["P_avg_mW"], p_avg)
        self.assertAlmostEqual(r["battery_days"], 1332.0 / (p_avg * 1e-3) / 86400.0)
        self.assertAlmostEqual(r["E_beat_uJ_pconn_low"], 710.0 + 1.5 * 700.0)
        self.assertAlmostEqual(r["E_beat_uJ_pconn_high"], 710.0 + 1.7 * 700.0)

    def test_radio_off_uses_idle_power(self):
        r = self.beat("radio_off", 10)
        self.assertAlmostEqual(r["P_rest_mW"], 25.0 * 5.0 / 1000.0)
        self.assertAlmostEqual(r["E_beat_uJ"], 5200.0 + 0.125 * 400.0)

    def test_breakeven(self):
        be = {r["split"]: r for r in self.res["breakeven"]}
        s1 = be[1]
        self.assertAlmostEqual(s1["lhs_dE_dev_uJ"], 100.0)
        self.assertAlmostEqual(s1["tx_term_marker_uJ"], 250.0)
        self.assertAlmostEqual(s1["wait_term_marker_uJ"], 50.0)
        self.assertAlmostEqual(s1["tx_term_burst_uJ"], 500.0 - 240.0)
        self.assertAlmostEqual(s1["tx_term_burst_uJ"] + s1["wait_term_burst_uJ"], s1["rhs_uJ"])
        self.assertTrue(s1["split_pays"])
        s10 = be[10]
        self.assertAlmostEqual(s10["tx_term_marker_uJ"], 400.0)       # E_tx(s10) = 0
        self.assertAlmostEqual(s10["rhs_uJ"], 700.0)
        self.assertFalse(s10["split_pays"])
        self.assertEqual(self.res["headline"]["breakeven"]["n_split_pays"], 1)

    def test_cycle_longer_than_beat_refused(self):
        raw = synthetic()
        raw["table_w10"][3]["t_cycle_ms_mean"] = "700"              # does not fit Delta = 0.6 s
        with self.assertRaises(ValueError):
            ie.compute(raw)

    def test_tc5_mismatch_refused(self):
        raw = copy.deepcopy(synthetic())
        raw["tc5"]["per_split"]["1"]["E_tx_marker_uJ_mean"] = 160.0
        with self.assertRaises(ValueError):
            ie.compute(raw)


class CommittedInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, cls.meta = ie.load_inputs("HEAD")
        cls.h = ie.compute(raw)["headline"]

    def test_inputs_pinned(self):
        self.assertEqual(set(self.meta["files"]), set(ie.INPUTS))
        for f in self.meta["files"].values():
            self.assertEqual(len(f["sha256"]), 64)

    def test_draft_numbers(self):
        pb, bat, be = self.h["per_beat_mJ"], self.h["battery_illustration"], self.h["breakeven"]
        self.assertAlmostEqual(pb["s0"], 1.43, delta=0.005)
        self.assertAlmostEqual(pb["s0_keep_share_pct"], 79.0, delta=0.5)
        self.assertAlmostEqual(pb["s2"], 2.71, delta=0.005)
        self.assertAlmostEqual(pb["s10_connection_kept"], 7.20, delta=0.005)
        self.assertAlmostEqual(bat["s0"]["P_avg_mW"], 1.79, delta=0.005)
        self.assertAlmostEqual(bat["s0"]["days"], 8.6, delta=0.05)
        self.assertAlmostEqual(bat["s10_connection_kept"]["P_avg_mW"], 9.0, delta=0.01)
        self.assertAlmostEqual(bat["s10_connection_kept"]["days"], 1.7, delta=0.05)
        lo, hi = be["s1_s8_tx_term_marker_uJ"]
        self.assertAlmostEqual(lo, -1360.0, delta=1.0)
        self.assertAlmostEqual(hi, -380.0, delta=1.0)
        self.assertAlmostEqual(be["s1_s8_max_wait_saving_uJ"], 63.0, delta=0.5)
        self.assertEqual(be["s1_s8_max_wait_saving_split"], 8)
        self.assertEqual(be["n_split_pays"], 0)

    def test_tc5_line_residual(self):
        t = self.h["tc5_transmit_models"]
        self.assertEqual(t["fit_range_B"], [96, 5824])
        self.assertAlmostEqual(t["s0_line_minus_measured_uJ"], 65.0, delta=1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
