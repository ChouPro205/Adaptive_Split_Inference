#!/usr/bin/env python3
"""Host tests of week13_icisn_keepalive.py (no dongle, no PPK2, no KV260).

1. Synthetic inputs, checked by hand: the per-beat model (*) at s0, the H5 ECHO difference added to the week 10
   communication term, the CI95 band, the radio-off head factor and the variants that are listed but not used.
   The script must refuse a what-if tool or summary that differs from the committed one, an H5 file without the
   base ECHO-ACK cell, an s0 frame that is not 436 B, a per-beat table that (*) does not reproduce, and a headline
   state with peripheral latency, an interval not longer than the s0 edge time, or more than one ECHO cell.
2. Committed inputs at HEAD: the locked what-if tool is the committed file, and the numbers planned for Sect. 5 of
   the ICISN draft come out as expected (k100: about 0.49 mJ per beat, head factor about 13.3).
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_icisn_keepalive_host.py
"""
from __future__ import annotations

import copy
import hashlib
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_icisn_keepalive as ka  # noqa: E402
import test_week13_icisn_whatif_host as twi  # noqa: E402  (synthetic inputs of the what-if tests)

wi = ka.wi

PCONN_STATES = {  # state: (P_conn mW, interval ms, latency)
    "base": (1.6, 15.0, 0), "k30": (0.8, 30.0, 0), "k50": (0.5, 50.0, 0), "k100": (0.4, 100.0, 0),
    "L2": (0.64, 15.0, 2), "L4": (0.32, 15.0, 4), "L9": (0.2, 15.0, 9),
}


def echo_row(state, flags, e_marg, ci, b=436, usable="True", t_op=25.0):
    return {"state": state, "B": str(b), "flags": str(flags), "usable": usable, "E_op_marg_uJ_mean": str(e_marg),
            "E_op_marg_uJ_ci95_half": str(ci), "E_op_marg_uJ_range_pct": "1.0", "t_op_ms_mean": str(t_op)}


def synthetic():
    raw = twi.synthetic()
    for r in raw["table_w10"]:
        r["channels"], r["length"], r["t_edge_ms_mean"] = "1", "360", "57"
    for r in raw["h5_pconn"]:
        p, interval, latency = PCONN_STATES.get(r["state"], (float(r["P_conn_gross_mW"]), 15.0, 0))
        r["P_conn_gross_mW"], r["interval_ms"], r["latency"] = str(p), str(interval), str(latency)
    raw["h5_echo"] = [
        echo_row("base", 1, 100.0, 3.0), echo_row("base", 0, 500.0, 3.0, usable="False"),
        echo_row("base", 1, 999.0, 3.0, b=64),
        echo_row("k30", 1, 104.0, 2.0), echo_row("k50", 1, 106.0, 2.0),
        echo_row("k100", 1, 110.0, 4.0, t_op=150.0),
        echo_row("L9", 1, 130.0, 6.0), echo_row("L9", 3, 140.0, 6.0),
        echo_row("k100", 1, 777.0, 1.0, usable="False"),
    ]
    raw["whatif_summary"] = {"headline": copy.deepcopy(wi.compute(raw)["headline"])}
    return raw


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.raw = synthetic()
        self.res = ka.compute(self.raw)
        self.rows = {(r["state"], r["flags"], r["delta_s"]): r for r in self.res["rows"]}

    def test_s0_terms_by_hand(self):
        t = self.res["terms"]
        self.assertEqual(t["frame_B"], 436)
        self.assertAlmostEqual(t["E_ctrl_uJ"], 5.0)
        self.assertAlmostEqual(t["t_ctrl_ms"], 0.25)
        self.assertAlmostEqual(t["C_comm_uJ"], 700.0 - 1.6 * 99.0)
        self.assertAlmostEqual(t["E_beat_uJ_by_delta_s"]["0.8"], 715.0 + 1.6 * (800.0 - 100.25))

    def test_state_rows_by_hand(self):
        c0 = 700.0 - 1.6 * 99.0
        k = self.rows[("k100", 1, 0.8)]
        self.assertAlmostEqual(k["dC_comm_vs_base_uJ"], 10.0)
        self.assertAlmostEqual(k["dC_comm_ci95_half_uJ"], 5.0)
        e = 15.0 + c0 + 10.0 + 0.4 * (800.0 - 1.25)
        self.assertAlmostEqual(k["E_beat_s0_uJ"], e)
        self.assertAlmostEqual(k["E_beat_s0_low_uJ"], e - 5.0)
        self.assertAlmostEqual(k["E_beat_s0_high_uJ"], e + 5.0)
        self.assertAlmostEqual(k["E_beat_s0_direct_uJ"], 15.0 + 110.0 + 0.4 * 798.75)
        self.assertAlmostEqual(k["keepalive_share_pct"], 100.0 * 0.4 * 798.75 / e)
        # radio-off head of the what-if synthetic inputs: 4000 uJ in 400 ms (10 mW), rest 20 uA * 5 V = 0.1 mW
        self.assertAlmostEqual(k["factor_same_power"], 4000.0 * 0.99 / (e - 0.1 * 800.0))
        self.assertAlmostEqual(k["factor_E_head_minus15pct"], 0.85 * 4000.0 * 0.99 / (e - 80.0))
        self.assertAlmostEqual(k["factor_E_head_plus15pct"], 1.15 * 4000.0 * 0.99 / (e - 80.0))
        base = self.rows[("base", 1, 0.8)]
        self.assertEqual(base["dC_comm_ci95_half_uJ"], 0.0)
        self.assertAlmostEqual(base["E_beat_s0_uJ"], 715.0 + 1.6 * (800.0 - 100.25))
        self.assertIn(("L9", 3, 0.8), self.rows)
        self.assertEqual(self.rows[("L9", 3, 0.8)]["variant"], "echo_ack_latency_off_in_wait")
        self.assertEqual(len(self.res["rows"]), 6 * len(wi.DELTAS_S))      # base, k30, k50, k100, L9 x 2 variants

    def test_headline_k100_only(self):
        h = self.res["headline"]
        self.assertEqual(list(h["paper_states"]), ["k100"])
        k = h["paper_states"]["k100"]
        self.assertEqual(k["variant_used"], "echo_ack")
        self.assertEqual(k["same_events_check"], {"interval_ms": 100.0, "latency": 0, "t_edge_s0_ms": 57.0})
        lo, hi = k["factor_range_by_dC_ci95"]
        self.assertLess(lo, k["factor_same_power"])
        self.assertLess(k["factor_same_power"], hi)
        self.assertEqual(h["not_used"]["states"], ["L9", "k30", "k50"])
        self.assertAlmostEqual(h["echo_base_vs_inference"]["gap_uJ"], 700.0 - 1.6 * 99.0 - 100.0)

    def test_whatif_tool_sha_refused(self):
        raw = {"whatif_summary": {"tool": {"sha256": hashlib.sha256(b"locked").hexdigest()}}}
        self.assertEqual(ka.check_whatif_tool(raw, b"locked"), hashlib.sha256(b"locked").hexdigest())
        with self.assertRaises(ValueError):
            ka.check_whatif_tool(raw, b"other bytes")

    def test_whatif_summary_mismatch_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["whatif_summary"]["headline"]["sect_4_3_breakeven"]["E_beat_s0_uJ"] += 0.01
        with self.assertRaises(ValueError):
            ka.compute(raw)

    def test_missing_base_cell_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["h5_echo"] = [r for r in raw["h5_echo"] if not (r["state"] == "base" and r["flags"] == "1")]
        with self.assertRaises(ValueError):
            ka.compute(raw)

    def test_frame_not_436_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["table_w10"][0]["length"] = "180"
        raw["table_w10"][0]["channels"] = "2"                                # 68 + 16 + 360 = 444 B
        with self.assertRaises(ValueError):
            ka.compute(raw)

    def test_identity_refused(self):
        wres = wi.compute(self.raw)
        energy = copy.deepcopy(wres["energy"])
        for r in energy["per_beat"]:
            if r["mode"] == "radio_on" and r["split"] == 0:
                r["E_beat_uJ"] += 1.0
        with self.assertRaises(ValueError):
            ka.s0_terms(self.raw, energy)

    def test_latency_state_refused(self):
        raw = copy.deepcopy(self.raw)
        for r in raw["h5_pconn"]:
            if r["state"] == "k100":
                r["latency"] = "1"
        with self.assertRaises(ValueError):
            ka.compute(raw)

    def test_edge_time_longer_than_interval_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["table_w10"][0]["t_edge_ms_mean"] = "100"
        with self.assertRaises(ValueError):
            ka.compute(raw)

    def test_two_cells_refused(self):
        raw = copy.deepcopy(self.raw)
        raw["h5_echo"].append(echo_row("k100", 3, 120.0, 4.0))
        with self.assertRaises(ValueError):
            ka.compute(raw)


class CommittedInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.meta = ka.load_inputs("HEAD")
        cls.res = ka.compute(cls.raw)
        cls.h = cls.res["headline"]
        cls.k = cls.h["paper_states"]["k100"]

    def test_inputs_pinned(self):
        self.assertEqual(set(self.meta["files"]), set(ka.INPUTS))
        for f in self.meta["files"].values():
            self.assertEqual(len(f["sha256"]), 64)

    def test_locked_tools(self):
        ka.check_whatif_tool(self.raw, Path(wi.__file__).read_bytes())
        wi.check_locked_tool(self.raw, Path(wi.ie.__file__).read_bytes())
        n = wi.check_locked(self.raw, self.res["whatif"]["energy"])
        self.assertEqual(n, {"per_beat_values": 432, "breakeven_values": 100})

    def test_s0_terms(self):
        t = self.res["terms"]
        self.assertEqual(t["frame_B"], 436)
        self.assertAlmostEqual(t["C_comm_uJ"], 154.34, delta=0.005)
        self.assertAlmostEqual(t["E_beat_uJ_by_delta_s"]["0.8"], 1430.0, delta=0.05)
        gap = self.h["echo_base_vs_inference"]
        self.assertAlmostEqual(gap["E_op_marg_base_uJ"], 149.96, delta=0.005)
        self.assertAlmostEqual(gap["gap_uJ"], 4.38, delta=0.005)

    def test_base_row_close_to_locked(self):
        base = [r for r in self.res["rows"] if r["state"] == "base" and r["delta_s"] == 0.8]
        self.assertEqual(len(base), 1)
        self.assertLess(abs(base[0]["E_beat_s0_uJ"] - 1430.0), 2.0)       # H5 base vs B1/B2 keep-alive power

    def test_k100(self):
        k = self.k
        self.assertEqual(k["same_events_check"]["interval_ms"], 100.0)
        self.assertEqual(k["same_events_check"]["latency"], 0)
        self.assertAlmostEqual(k["same_events_check"]["t_edge_s0_ms"], 57.37, delta=0.005)
        self.assertAlmostEqual(k["P_conn_mW"], 0.385, delta=0.0005)
        self.assertAlmostEqual(k["dC_comm_vs_base_uJ"], 11.58, delta=0.005)
        self.assertAlmostEqual(k["E_beat_s0_uJ"], 488.6, delta=0.05)
        lo, hi = k["E_beat_s0_range_uJ"]
        self.assertAlmostEqual(lo, 472.4, delta=0.05)
        self.assertAlmostEqual(hi, 504.9, delta=0.05)
        self.assertAlmostEqual(k["E_beat_ratio_15ms_over_state"], 2.93, delta=0.005)
        self.assertAlmostEqual(k["keepalive_share_pct"], 62.9, delta=0.05)
        self.assertAlmostEqual(k["factor_same_power"], 13.34, delta=0.005)
        self.assertAlmostEqual(k["factor_range_by_duration"][0], 12.01, delta=0.005)
        self.assertAlmostEqual(k["factor_range_by_duration"][1], 13.46, delta=0.005)
        self.assertAlmostEqual(k["factor_E_head_pm15pct"][0], 11.34, delta=0.005)
        self.assertAlmostEqual(k["factor_E_head_pm15pct"][1], 15.34, delta=0.005)
        self.assertAlmostEqual(k["factor_range_by_dC_ci95"][0], 12.80, delta=0.005)
        self.assertAlmostEqual(k["factor_range_by_dC_ci95"][1], 13.92, delta=0.005)
        self.assertTrue(math.isclose(k["E_beat_s0_direct_uJ"], 484.26, abs_tol=0.005))

    def test_not_used(self):
        self.assertEqual(self.h["not_used"]["states"], ["L2", "L4", "L9", "k30", "k50"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
