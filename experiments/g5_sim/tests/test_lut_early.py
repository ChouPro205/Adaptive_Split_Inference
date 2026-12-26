"""Test LUT thật của G5-early (`luts/g5-early-r0`): dựng lại trùng từng byte, khớp bộ chu kỳ đo, và mô phỏng đọc được đủ dòng nó cần.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

import make_lut_early as mle  # noqa: E402
import replay_s6  # noqa: E402
from g5sim import energy, lut, runner  # noqa: E402

LUT = G5 / "luts" / "g5-early-r0" / "lut.json"
GAPS = LUT.with_name("gaps.json")


class TestLutEarly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(LUT)
        cls.cy = energy.Cycles.load(G5 / "cycles" / "early-r0.json")

    def test_reproducible_byte_for_byte(self):
        doc, gaps = mle.build()
        self.assertEqual(mle.i3.canonical_bytes(doc), LUT.read_bytes().replace(b"\r\n", b"\n"))
        self.assertEqual(gaps, json.loads(GAPS.read_text(encoding="utf-8")))

    def test_built_from_the_measured_cycles(self):
        self.cy.check(self.m)
        self.assertTrue(replay_s6.compute(LUT)["pass"])

    def test_every_state_is_usable_except_unmeasured_actions(self):
        send = [a for a, x in self.m.actions.items() if x.sends_data]
        self.assertEqual(len(self.m.radios), 14)
        for c in self.m.radios:
            for a in send:
                self.assertEqual(self.m.usable(a, c), c != "off", (a, c))
            self.assertTrue(self.m.usable("s10-fp32", c))
            self.assertFalse(self.m.usable("s10-int8", c))                      # chưa đo E_dev
        self.assertNotIn("s0-rice", self.m.actions)                              # thiếu E_enc thì không được có mặt: thiếu dòng bị hiểu là 0

    def test_utility_filter_reads_sv3_rows(self):
        """Dòng macro-F1 của SV3 ghi stat `estimate`; ngưỡng 19/20 × 11488986689/20219195700 (§3.1)."""
        acts, rep = runner.action_set(self.m, runner.Scenario())
        self.assertEqual(self.m.macro_f1("s10-fp32", "FP32"), float(Fraction(11488986689, 20219195700)))
        self.assertAlmostEqual(rep[0]["threshold"], 0.539811, places=6)
        self.assertEqual({r["action"]: r["path"] for r in rep}["s2-int8"], "INT8_ref")
        self.assertEqual(len(acts), 12)                                          # s0 raw, s0c, s1…s9, s10-fp32: mọi hành động qua lọc trên DS1 val

    def test_values_known_from_the_reports(self):
        m = self.m
        for got, want, tol in ((m.delta_w(), 0.125, 0.001), (m.P_base("k100"), 0.385, 0.001), (m.E_link(), 6517, 1), (m.t_switch(), 0.3546, 1e-3),
                               (m.t_edge("s0-s0c"), 82.74, 0.01), (m.E_enc("s0-s0c"), 5.53, 0.01), (m.t_air("s0-raw", "l9"), 26.81 + 135, 0.01),
                               (m.t_air("s0-raw", "k100"), 140.0, 0.01), (m.E_ctrl(), 5.9, 0.5)):
            self.assertAlmostEqual(got, want, delta=tol)
        self.assertGreater(m.E_dev("s10-fp32", "coded-k30"), m.E_dev("s10-fp32", "k100"))

    def test_s29_send_time_is_physical_out_of_range(self):
        """v2.6 U1: khung B/g ngoài dải đã đo vẫn gửi trong thời gian dương và không nhanh lên khi dài thêm (k100 có đoạn cuối dốc xuống)."""
        m, top = self.m, 4096
        for c in (c for c in m.radios if c != "off"):
            for a, act in m.actions.items():
                if act.sends_data:
                    T = [(act.frame_B * 100 / g, m.t_tx(a, c, act.frame_B * 100 / g)) for g in range(100, 0, -1)]
                    self.assertGreater(min(t for _, t in T), 0.0, (a, c))
                    out = [t for B, t in T if B >= top]
                    self.assertEqual(out, sorted(out), (a, c))
        self.assertAlmostEqual(lut.air_ms_per_B("2M", 251), 0.0057, places=4)
        slope = (m.t_tx("s0-raw", "k100", 8192) - m.t_tx("s0-raw", "k100", 4096)) / 4096
        self.assertAlmostEqual(slope, lut.air_ms_per_B("2M", 251), places=9)


if __name__ == "__main__":
    unittest.main()
