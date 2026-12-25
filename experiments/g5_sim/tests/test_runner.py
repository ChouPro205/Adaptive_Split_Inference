"""Test luật chọn trên dev (protocol §3.1, §7.1, §10.2, §13) của `g5sim.runner`, trên LUT GIẢ.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

from g5sim import lut, runner  # noqa: E402
from g5sim.runner import Agg  # noqa: E402

FAKE = G5 / "fake" / "lut_fake_r0.json"


def agg(spec, n_ok, e, y=True, late=True, n=10):
    return Agg(spec, n_ok * n, n_ok, e, y, late, [{"late_frac": 0.0, "local_frac": 0.3}] * n)


class TestChooseV(unittest.TestCase):
    def test_only_feasible_V(self):
        aggs = {0.1: agg("a", 900, 10.0, late=False), 1.0: agg("b", 800, 10.0), 10.0: agg("c", 700, 5.0, y=False)}
        self.assertEqual(runner.choose_V(aggs)[0], 1.0)

    def test_none_feasible(self):
        aggs = {0.1: agg("a", 900, 10.0, late=False)}
        V, why = runner.choose_V(aggs)
        self.assertIsNone(V)
        self.assertIn("bước 3", why)

    def test_half_percent_band_then_energy_then_smaller_V(self):
        aggs = {0.1: agg("a", 1000, 10.0), 1.0: agg("b", 996, 8.0), 10.0: agg("c", 994, 7.0), 100.0: agg("d", 996, 8.0)}
        self.assertEqual(runner.choose_V(aggs)[0], 1.0)       # 994 < 995 ngoài dải; 1.0 và 100 hòa Ē → V nhỏ hơn

    def test_edge_extension(self):
        exps = list(runner.V_EXPONENTS)
        self.assertEqual(runner.edge_extension(10.0 ** 4, exps), [4.5, 5.0])
        self.assertEqual(runner.edge_extension(0.01, exps), [-2.5, -3.0])
        self.assertEqual(runner.edge_extension(1.0, exps), [])
        self.assertEqual(len(exps), 13)


class TestStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.order = ["base", "k100", "k30", "m1"]

    def test_best_static_ties(self):
        a = agg(("static", "s2-int8", "k30", Fraction(1, 4)), 900, 10.0)
        b = agg(("static", "s0-raw", "k30", Fraction(1, 4)), 900, 10.0)     # hòa N_ok, Ē → s nông hơn
        c = agg(("static", "s9-int8", "base", Fraction(1, 4)), 901, 99.0)   # N_ok lớn hơn thắng
        self.assertEqual(runner.best_static([a, b], self.m, self.order).spec[1], "s0-raw")
        self.assertEqual(runner.best_static([a, b, c], self.m, self.order).spec[1], "s9-int8")
        d = agg(("static", "s0-raw", "base", Fraction(3, 10)), 900, 10.0)
        self.assertEqual(runner.best_static([b, d], self.m, self.order).spec[2], "base")

    def test_action_set_filter(self):
        scn = runner.Scenario()
        acts, rep = runner.action_set(self.m, scn)
        self.assertIn("s0-raw", acts)
        self.assertIn("s10-fp32", acts)
        thr = next(r["threshold"] for r in rep)
        self.assertAlmostEqual(thr, 0.95 * 0.57)
        self.assertIn("s0-s0c", acts)                          # 0,55 ≥ 0,5415

    def test_action_set_drops_failing_action_but_keeps_raw(self):
        doc = json.loads(FAKE.read_text(encoding="utf-8"))
        for r in doc["rows"]:
            if r["metric"] == "macro_F1" and r["action_id"] in ("s0-s0c", "s0-raw"):
                r["value"] = 0.50
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lut.json"
            p.write_text(json.dumps(doc), encoding="utf-8")
            m = lut.load(p, check=False)
        acts, rep = runner.action_set(m, runner.Scenario())
        self.assertNotIn("s0-s0c", acts)
        self.assertIn("s0-raw", acts)                          # §3.1: s0 raw luôn giữ, kèm ghi chú
        self.assertTrue(any(r["action"] == "s0-raw" and r["note"] for r in rep))


class TestSelectDevSmall(unittest.TestCase):
    def test_k1_manifest_records_load_property(self):
        """v2.3 G7: chỉ manifest K1 có `k1_property`, một dòng cho mỗi seed dev; trace quá ngắn thì không đạt."""
        m, pool = lut.load(FAKE), runner.Pool(FAKE, workers=0)
        out = runner.select_dev(pool, m, runner.Scenario(n_beats=60, p=Fraction(3, 4)), seeds=(1, 2), log=lambda s: None)
        self.assertEqual([r["seed"] for r in out["k1_property"]["seeds"]], [1, 2])
        self.assertEqual(out["k1_property"]["ok"], all(r["ok"] for r in out["k1_property"]["seeds"]))

    def test_select_dev_runs_and_is_deterministic(self):
        m = lut.load(FAKE)
        scn = runner.Scenario(n_beats=150, p=Fraction(3, 4))
        pool = runner.Pool(FAKE, workers=0)
        a = runner.select_dev(pool, m, scn, seeds=(1, 2), log=lambda s: None)
        b = runner.select_dev(pool, m, scn, seeds=(1, 2), log=lambda s: None)
        self.assertEqual(json.dumps(a, default=str, sort_keys=True), json.dumps(b, default=str, sort_keys=True))
        self.assertEqual(a["static_best"]["n_candidates"], 12 * 4 * len(runner.P.r_grid(Fraction(3, 4))))
        self.assertEqual(a["neurosurgeon"]["spec"][1], a["static_best"]["spec"][2])
        self.assertEqual(a["greedy_count"]["spec"], ("gc", a["static_best"]["spec"][2]))
        for sel, law in ((a, ()), (a["law_v2"], runner.LAW_V2)):                 # hai luật chọn tham số riêng (v2.1 §18)
            for spec in (sel["dpp"]["spec"], sel["no_radio_action"]["spec"]):
                self.assertEqual(None if spec is None else ("law", "v2") in spec[2], None if spec is None else bool(law))
        for row in a["dpp"]["table"]:                                           # lượt ngắn, pin thiếu: tỉ lệ ≥ ⌊p·N⌋/N > p − 1/N, N ≥ 90
            self.assertGreater(row["local_min"], 0.75 - 1 / 90)
        self.assertEqual(a["heuristic"]["spec"][1], a["edge_only"]["spec"][1])
        self.assertEqual(m.actions[a["edge_only"]["spec"][1]].s, 0)
        self.assertEqual(Fraction(a["edge_only"]["spec"][3]), scn.p)
        self.assertLessEqual(a["edge_only"]["n_ok_mean"], a["static_best"]["n_ok_mean"])    # trường hợp riêng (§10.2)
        self.assertEqual(set(a["ablations"]), {"two-cuts", "no-Z", "no-q", "no-channel", "fixed-budget"})
        for sel in a["ablations"].values():
            self.assertEqual(sel["meets_constraints_on_dev"], any(r["y_ok"] and r["late_ok"] for r in sel["table"]))
        for s, b0 in a["b0_uJ"].items():
            self.assertTrue(math.isfinite(b0) and b0 > 0)


if __name__ == "__main__":
    unittest.main()
