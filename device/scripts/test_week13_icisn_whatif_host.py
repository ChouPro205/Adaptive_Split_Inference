#!/usr/bin/env python3
"""Host tests of week13_icisn_whatif.py (no dongle, no PPK2, no KV260).

1. Synthetic inputs, checked by hand: the three head thresholds and their factors; the break-even terms per beat,
   including the control phase, against E_beat from the locked energy tool; the free-communication bound; the H5
   ratios; the session spread. The script must refuse an H5 state that changes more than the interval or latency,
   a session outside the week 10 Table 1 sessions, an energy tool whose SHA-256 differs from the locked one, and
   recomputed rows that differ from the committed CSV.
2. Committed inputs at HEAD: the locked tool is reproduced value by value, and the numbers planned for the ICISN
   draft come out as expected (head factor 3.9, keep-alive power cut 5.2 times at latency 9, B1/B2 within 4.1 %,
   keep-alive term 127-566 uJ, right side 249 and 630 uJ at s8 and s9, free-communication margin 12 uJ at s1).
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_icisn_whatif_host.py
"""
from __future__ import annotations

import copy
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_icisn_whatif as wi  # noqa: E402


def row10(split, b, e_dev, e_tx, e_wait, e_ctrl, t_dev, t_tx, t_wait, t_ctrl=0.25):
    local = split == 10
    return {"split": str(split), "bytes_payload": str(b), "E_dev_uJ_mean": str(e_dev),
            "E_tx_uJ_mean": "" if local else str(e_tx), "E_wait_uJ_mean": "" if local else str(e_wait),
            "E_cycle_uJ_mean": str(e_dev + e_tx + e_wait + e_ctrl), "E_cycle_uJ_ci95_half": "5",
            "t_dev_ms_mean": str(t_dev), "t_tx_ms_mean": "" if local else str(t_tx),
            "t_wait_ms_mean": "" if local else str(t_wait), "t_cycle_ms_mean": str(t_dev + t_tx + t_wait + t_ctrl)}


def session(name, p_conn, cycles):
    return {"session": f"D:\\HUST\\ASI_week10\\{name}", "P_conn": {"P_conn_gross_mW": {"mean": p_conn}},
            "single_session_table": {str(s): {"E_cycle_uJ": {"mean": e}} for s, e in cycles.items()}}


def h5_row(state, p, phy="2M", octets="251", power="0"):
    return {"state": state, "phy": phy, "tx_octets": octets, "tx_power_dbm": power, "P_conn_gross_mW": str(p)}


def synthetic():
    # s0: 10 + 400 + 300 + 5 uJ in 1 + 2 + 97 + 0.25 ms; s1 pays (saves 300 uJ for a 100 uJ head); s10 local
    table = [row10(0, 362, 10.0, 400.0, 300.0, 5.0, 1.0, 2.0, 97.0),
             row10(1, 96, 110.0, 150.0, 250.0, 6.0, 10.0, 1.0, 109.0),
             row10(2, 2912, 700.0, 700.0, 280.0, 6.0, 40.0, 3.0, 117.0),
             row10(10, 0, 5000.0, 0.0, 0.0, 4.0, 379.75, 0.0, 0.0)]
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
    h5 = [h5_row("base", 1.6)] + [h5_row(st, p) for st, p in
                                  (("k30", 0.8), ("k50", 0.5), ("k100", 0.4), ("L2", 0.64), ("L4", 0.32), ("L9", 0.2))]
    h5.append(h5_row("1M", 1.9, phy="1M"))
    return {
        "table_w10": table,
        "analysis_w10": {"w10_d4_alls": {"P_conn_gross_mW_sessions": {"B1-x": 1.5, "B2-y": 1.7}}},
        "table_w9": [{"split": "10", "E_dev_uJ_mean": "4000", "E_dev_uJ_ci95_half": "20", "t_dev_marker_ms": "400"}],
        "analysis_w9": {"e_dev": {"sessions": {"B4-1": {"I_idle_uA": 24.0}, "B4-2": {"I_idle_uA": 16.0}}}},
        "tc5": tc5,
        "h5_pconn": h5,
        "alls_B1": session("B1-x", 1.5, {0: 700.0, 1: 520.0, 10: 5000.0}),
        "alls_B2": session("B2-y", 1.7, {0: 730.0, 1: 512.0, 10: 5008.0}),
    }


class Thresholds(unittest.TestCase):
    def test_by_hand(self):
        # target 1000 uJ, head 4000 uJ in 400 ms (10 mW), rest 0.1 mW, Delta 0.8 s
        th = wi.thresholds(1000.0, 4000.0, 400.0, 0.1, 0.8)
        self.assertAlmostEqual(th["same_duration"]["E_star_uJ"], 1000.0 - 0.1 * 400.0)
        self.assertAlmostEqual(th["zero_duration"]["E_star_uJ"], 1000.0 - 0.1 * 800.0)
        self.assertAlmostEqual(th["same_power"]["E_star_uJ"], 920.0 / 0.99)
        self.assertAlmostEqual(th["same_power"]["factor"], 4000.0 * 0.99 / 920.0)
        # same power lies between the two duration extremes
        self.assertLess(th["same_duration"]["factor"], th["same_power"]["factor"])
        self.assertLess(th["same_power"]["factor"], th["zero_duration"]["factor"])

    def test_unreachable(self):
        th = wi.thresholds(50.0, 4000.0, 400.0, 0.1, 0.8)            # keep-alive alone exceeds the target
        self.assertTrue(math.isinf(th["zero_duration"]["factor"]))
        with self.assertRaises(ValueError):
            wi.thresholds(1000.0, 10.0, 400.0, 0.1, 0.8)              # head power below rest power


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.raw = synthetic()
        self.res = wi.compute(self.raw)
        self.be = {r["split"]: r for r in self.res["beat_terms"]}

    def test_beat_terms_by_hand(self):
        p = 1.6
        s1 = self.be[1]
        self.assertAlmostEqual(s1["keepalive_term_uJ"], p * (120.25 - 100.25))
        self.assertAlmostEqual(s1["rhs_cycle_uJ"], 250.0 + 50.0)
        self.assertAlmostEqual(s1["rhs_beat_uJ"], 300.0 + 32.0)
        self.assertAlmostEqual(s1["E_ctrl_uJ"], 6.0)
        self.assertAlmostEqual(s1["dE_ctrl_uJ"], 1.0)
        self.assertAlmostEqual(s1["dE_beat_uJ"], 100.0 - 332.0 + 1.0)
        self.assertTrue(s1["split_pays"])
        e_beat0 = 715.0 + p * (800.0 - 100.25)
        e_beat1 = 516.0 + p * (800.0 - 120.25)
        self.assertAlmostEqual(s1["dE_beat_uJ"], e_beat1 - e_beat0)
        s10 = self.be[10]
        self.assertAlmostEqual(s10["dE_beat_uJ"], 5004.0 + p * (800.0 - 380.0) - e_beat0)
        self.assertAlmostEqual(s10["dE_ctrl_uJ"], -1.0)

    def test_free_comm_by_hand(self):
        p = 1.6
        fc = self.res["headline"]["sect_4_3_breakeven"]["free_comm"]
        self.assertAlmostEqual(fc["C_comm_s0_uJ"], 700.0 - p * 99.0)
        s1 = self.be[1]
        self.assertAlmostEqual(s1["C_comm_uJ"], 400.0 - p * 110.0)
        e_beat0 = 715.0 + p * (800.0 - 100.25)
        e_beat1 = 516.0 + p * (800.0 - 120.25)
        self.assertAlmostEqual(s1["free_comm_margin_uJ"], e_beat1 - (400.0 - p * 110.0) - e_beat0)
        self.assertEqual(self.be[10]["C_comm_uJ"], 0.0)

    def test_head_factor_radio_off(self):
        hf = self.res["headline"]["sect_5a_head_factor"]["radio_off"]
        p_idle = 20.0 * 5.0 / 1000.0
        target = 715.0 + 1.6 * (800.0 - 100.25)
        self.assertAlmostEqual(hf["P_rest_mW"], p_idle)
        self.assertAlmostEqual(hf["E_beat_s0_uJ"], target)
        self.assertAlmostEqual(hf["factor_same_power"], 4000.0 * (1.0 - p_idle / 10.0) / (target - p_idle * 800.0))
        lo, hi = hf["factor_E_dev_pm15pct_same_power"]
        self.assertAlmostEqual(lo, 0.85 * 4000.0 * (1.0 - p_idle / 10.0) / (target - p_idle * 800.0))
        self.assertAlmostEqual(hi, 1.15 * 4000.0 * (1.0 - p_idle / 10.0) / (target - p_idle * 800.0))

    def test_connection_kept_factor_independent_of_delta(self):
        f = self.res["headline"]["sect_5a_head_factor"]["connection_kept"]["factor_by_delta_s_same_power"]
        self.assertAlmostEqual(f["1.0"], f["0.6"])

    def test_h5_and_sessions(self):
        h5 = self.res["h5"]
        self.assertEqual(h5["max_ratio_state"], "L9")
        self.assertAlmostEqual(h5["max_ratio"], 8.0)
        self.assertNotIn("1M", h5["ratio_base_over_state"])
        ag = self.res["agreement"]
        self.assertEqual(ag["max_diff_split"], 0)
        self.assertAlmostEqual(ag["max_diff_pct"], 100.0 * 30.0 / 715.0)

    def test_h5_state_changing_phy_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["h5_pconn"][3]["phy"] = "1M"                               # k100 at 1M
        with self.assertRaises(ValueError):
            wi.compute(raw)

    def test_unknown_session_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["alls_B2"]["session"] = "D:\\HUST\\ASI_week10\\B9-z"
        with self.assertRaises(ValueError):
            wi.compute(raw)

    def test_locked_tool_sha_refused(self):
        raw = {"locked_summary": {"tool": {"sha256": "0" * 64}}}
        with self.assertRaises(ValueError):
            wi.check_locked_tool(raw, b"other bytes")

    def test_locked_rows_mismatch_refused(self):
        rows = [{"split": 1, "x_uJ": 10.0, "pays": True}]
        wi.check_locked_rows(rows, [{"split": "1", "x_uJ": "10", "pays": "1"}], ("split",), "t")
        with self.assertRaises(ValueError):
            wi.check_locked_rows(rows, [{"split": "1", "x_uJ": "10.01", "pays": "1"}], ("split",), "t")
        with self.assertRaises(ValueError):
            wi.check_locked_rows(rows, [{"split": "1", "x_uJ": "10", "pays": "0"}], ("split",), "t")


class CommittedInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.meta = wi.load_inputs("HEAD")
        cls.res = wi.compute(cls.raw)
        cls.h = cls.res["headline"]

    def test_inputs_pinned(self):
        self.assertEqual(set(self.meta["files"]), set(wi.INPUTS))
        for f in self.meta["files"].values():
            self.assertEqual(len(f["sha256"]), 64)

    def test_locked_tool_reproduced(self):
        wi.check_locked_tool(self.raw, Path(wi.ie.__file__).read_bytes())
        n = wi.check_locked(self.raw, self.res["energy"])
        self.assertEqual(n, {"per_beat_values": 432, "breakeven_values": 100})

    def test_head_factor(self):
        hf = self.h["sect_5a_head_factor"]["radio_off"]
        self.assertAlmostEqual(hf["factor_same_power"], 3.90, delta=0.005)
        lo, hi = hf["factor_range_by_duration"]
        self.assertAlmostEqual(lo, 3.80, delta=0.005)
        self.assertAlmostEqual(hi, 3.94, delta=0.005)
        by_delta = hf["factor_by_delta_s_same_power"]
        self.assertAlmostEqual(by_delta["1.0"], 3.20, delta=0.005)
        self.assertAlmostEqual(by_delta["0.6"], 4.99, delta=0.005)
        lo, hi = hf["factor_E_dev_pm15pct_same_power"]
        self.assertAlmostEqual(lo, 3.32, delta=0.005)
        self.assertAlmostEqual(hi, 4.49, delta=0.005)

    def test_keepalive_and_sessions(self):
        self.assertEqual(self.h["abstract"]["keepalive_power_max_ratio_state"], "L9")
        self.assertAlmostEqual(self.h["abstract"]["keepalive_power_max_ratio"], 5.17, delta=0.005)
        self.assertAlmostEqual(self.h["sect_5c_keepalive"]["paper_states_mW"]["k100"], 0.385, delta=0.0005)
        self.assertAlmostEqual(self.h["sect_5c_keepalive"]["paper_states_mW"]["L9"], 0.304, delta=0.0005)
        ag = self.h["sect_4_1_session_agreement"]
        self.assertAlmostEqual(ag["max_diff_pct"], 4.07, delta=0.005)
        self.assertEqual(ag["split"], 10)

    def test_breakeven_per_beat(self):
        be = self.h["sect_4_3_breakeven"]
        lo, hi = be["s1_s8_keepalive_term_uJ"]
        self.assertAlmostEqual(lo, 126.9, delta=0.05)
        self.assertAlmostEqual(hi, 565.6, delta=0.05)
        self.assertEqual(be["s1_s8_keepalive_term_splits"], [2, 8])
        self.assertEqual(be["rhs_beat_negative_splits"], [1, 2, 3, 4, 5, 6, 7])
        self.assertAlmostEqual(be["rhs_beat_uJ"]["8"], 249.4, delta=0.05)
        self.assertAlmostEqual(be["rhs_beat_uJ"]["9"], 629.8, delta=0.05)
        self.assertEqual(be["n_split_pays"], 0)
        self.assertAlmostEqual(be["smallest_gap_over_max_ci95"], 19.07, delta=0.005)
        self.assertEqual(be["table1_max_E_cycle_ci95_split"], 9)
        ctrl = be["ctrl_phase"]
        self.assertAlmostEqual(ctrl["E_ctrl_uJ_range"][0], 4.12, delta=0.005)
        self.assertAlmostEqual(ctrl["E_ctrl_uJ_range"][1], 6.44, delta=0.005)
        self.assertLess(ctrl["max_abs_dE_ctrl_uJ"], 1.6)

    def test_free_comm(self):
        fc = self.h["sect_4_3_breakeven"]["free_comm"]
        self.assertAlmostEqual(fc["C_comm_s0_uJ"], 154.3, delta=0.05)
        self.assertAlmostEqual(fc["s1_s8_min_lhs_dE_dev_uJ"], 184.4, delta=0.05)
        self.assertEqual(fc["s1_s8_min_lhs_split"], 1)
        self.assertEqual(fc["smallest_margin_split"], 1)
        self.assertAlmostEqual(fc["smallest_margin_uJ"], 12.3, delta=0.05)
        self.assertEqual(fc["next_smallest_margin_split"], 2)
        self.assertAlmostEqual(fc["next_smallest_margin_uJ"], 496.5, delta=0.05)
        self.assertEqual(fc["n_split_pays_s1_s9"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
