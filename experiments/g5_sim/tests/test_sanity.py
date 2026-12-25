"""Test lệnh kiểm S1–S11 (`check_sanity.py`) và phép phát lại chu kỳ đo S6 (`replay_s6.py`): đạt trên mã đúng, và bắt được lỗi cài sẵn.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import copy
import itertools
import json
import math
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

import check_sanity as cs  # noqa: E402
import make_energy_cycles as mk  # noqa: E402
import replay_s6 as s6  # noqa: E402
from g5sim import energy, lut, runner, sim  # noqa: E402
from g5sim import policies as P  # noqa: E402

FAKE, FAKE_CY = G5 / "fake" / "lut_fake_r0.json", G5 / "fake" / "cycles_fake_r0.json"
K1 = runner.Scenario(n_beats=400, energy="fake-r0")


class TestSanity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.pool = runner.Pool(FAKE, workers=0, cycles=FAKE_CY)
        cls.acts, _ = runner.action_set(cls.m, K1)
        cls.b0 = runner.batteries(cls.pool, K1, [1], cls.acts)[1]

    def ok(self, code, arg=None) -> bool:
        return cs.check((code, K1, 1, self.b0, self.acts, arg))["ok"]

    def test_everything_passes_on_the_mock_lut(self):
        rows = cs.run(self.pool, self.m, [1], replace(K1, n_beats=250), log=lambda *_: None)
        self.assertEqual([r for r in rows if not r["ok"]], [])
        self.assertEqual({r["code"] for r in rows}, {f"S{i}" for i in range(1, 12)} - {"S6"})
        self.assertEqual({r["scenario"] for r in rows if r["code"] == "S7"}, {"K1", "K2", "K5"})

    def test_wrong_decision_rule_is_caught(self):
        good = P.DPP._argmin
        self.assertTrue(self.ok("S1", "base") and self.ok("S2"))
        with mock.patch.object(P.DPP, "_argmin", lambda s, opts, *a: good(s, opts, *a) if len(opts) < 3 else opts[0]):
            self.assertFalse(self.ok("S1", "base"))
        with mock.patch.object(P.DPP, "_argmin", lambda s, opts, *a: max(opts, key=lambda x: x[1])):
            self.assertFalse(self.ok("S2"))

    def test_energy_leak_and_queue_errors_are_caught(self):
        def leak(s, cat, e):
            s.res.ledger[cat] = s.res.ledger.get(cat, 0.0) + e
            s.b -= e * (1.001 if cat == "comm" else 1.0)
        self.assertTrue(self.ok("S3", ("static", "s0-raw", "base", "1/4")) and self.ok("S4", Fraction(1, 4)))
        with mock.patch.object(sim.Sim, "_spend", leak):
            self.assertFalse(self.ok("S3", ("static", "s0-raw", "base", "1/4")))
        good = P.DPP.update
        for name in ("Z", "QY"):
            def drain(s, *a, name=name):
                good(s, *a)
                setattr(s, name, max(getattr(s, name) - 0.01, 0.0))
            with mock.patch.object(P.DPP, "update", drain):
                self.assertFalse(self.ok("S4", Fraction(1, 4)), name)

    def test_nondeterminism_and_float32_errors_are_caught(self):
        tick = itertools.count()
        self.assertTrue(self.ok("S5", ("dpp", 1000.0, ())) and self.ok("S8"))
        good = P.DPP.choose
        with mock.patch.object(P.DPP, "choose", lambda s, ctx: ("s10-fp32", 1.0) if next(tick) % 97 == 0 else good(s, ctx)):
            self.assertFalse(self.ok("S5", ("dpp", 1000.0, ())))
        with mock.patch.object(P.DPP, "choose", lambda s, ctx: ("s10-fp32", 1.0) if s.f is not float and ctx.n % 50 == 0 else good(s, ctx)):
            self.assertFalse(self.ok("S8"))

    def test_beaten_oracle_and_missed_privacy_are_caught(self):
        real = cs.check

        def fake(job):
            r = real(job)
            if job[0] == "S7" and r["label"] == "oracle":
                r["n_ok"] = 1
            if job[0] == "S10" and r["label"] == "static" and r["p"] == "0.5":
                r["local_frac"] = 0.49
            return r
        with mock.patch.object(cs, "check", fake):
            rows = cs.run(self.pool, self.m, [1], replace(K1, n_beats=250), log=lambda *_: None)
        self.assertEqual({r["code"] for r in rows if not r["ok"]}, {"S7", "S10"})


class TestReplay(unittest.TestCase):
    """S6 trên chu kỳ đo thật."""

    @classmethod
    def setUpClass(cls):
        cls.src, cls.cyc = mk.Sources(), energy.Cycles.load(s6.CYCLES)
        cls.logs = s6.read(cls.src)
        cls.model = s6.bench_model(cls.src, cls.cyc, cls.logs)
        cls.report = s6.compute()

    def test_criterion_is_met(self):
        r = self.report
        self.assertTrue(r["pass"])
        self.assertEqual(list(r["criterion"]["cycle_week10"]), [mk.action_id(s) for s in range(11)])
        self.assertEqual({v["n"] for v in r["criterion"]["cycle_all_sessions"].values()}, {250})
        self.assertEqual({k: v["n"] for k, v in r["criterion"]["wait_under_load"].items()}, {0: 103, 15: 163, 30: 96})      # như báo cáo tuần 10
        self.assertLess(r["worst_abs_err_pct"]["cycle_all_sessions"], 0.1)          # LUT là giá trị gộp của chính các chu kỳ này
        self.assertAlmostEqual(r["criterion"]["cycle_week10"]["s0-raw"]["measured_uJ"], 299.5, delta=0.1)
        json.dumps(r)

    def test_estimate_equals_hand_formula(self):
        """Ê = E_ctrl + E_dev + C + P·(thời gian ngoài ctrl và head) + δ_w·t_q, viết lại độc lập với `predict.py` và `sim.py`."""
        m = self.model
        rows = [{**r, "t_q": q, "t_wait": r["t_wait"] + q, "T": r["T"] + q} for r, q in zip(self.logs["B1-20261119"][:22], itertools.cycle((0.0, 37.5)))
                if r["a"] != "s10-fp32"]
        for r, e in zip(rows, s6.replay(m, rows).E_hat):
            want = (m.get("E_ctrl_uJ", None, "base") + m.get("E_dev_uJ", r["a"], "base") + m.get("E_comm_uJ", r["a"], "base")
                    + m.get("P_conn_mW", None, "base") * (r["t_tx"] + r["t_wait"]) + m.get("dP_wait_mW", None, "base") * r["t_q"])
            self.assertAlmostEqual(e, want, delta=1e-6 * want)

    def test_wrong_energy_model_fails(self):
        def scaled(metric, f, add=0.0):
            m = copy.deepcopy(self.model)
            for r in m.rows:
                if r["metric"] == metric:
                    r["value"] = r["value"] * f + add
            return lut.Model(m.lut_id, "", m.actions, m.radios, m.rows)
        worst = lambda m: max(abs(x["err_pct"]) for x in s6.by_split(m, self.logs, self.logs).values())      # noqa: E731
        self.assertGreater(worst(scaled("E_comm_uJ", 1.0, 100.0)), s6.LIMIT)        # đếm hai lần event cuối (~100 µJ) như draft4 (R24)
        self.assertGreater(worst(scaled("E_dev_uJ", 1.07)), s6.LIMIT)
        self.assertGreater(worst(scaled("P_conn_mW", 1.2)), s6.LIMIT)
        data = {k: s6.loaded_rows(self.src, k) for k in s6.LOADED}
        load = s6.under_load(scaled("dP_wait_mW", 3.0), self.logs, data)
        self.assertGreater(max(abs(x["err_pct"]) for x in load.values()), s6.LIMIT)

    def test_replay_refuses_inconsistent_accounting(self):
        rows = self.logs["B1-20261119"][:20]
        with mock.patch.object(s6.Logged, "t_air", lambda s, a, c: s.row["t_wait"] - s.row["t_edge"] + 1.0):
            with self.assertRaisesRegex(ValueError, "khác log"):
                s6.replay(self.model, rows)
        good = sim.Sim._spend
        with mock.patch.object(sim.Sim, "_spend", lambda s, cat, e: good(s, cat, e * (1.01 if cat == "window" else 1.0))):
            with self.assertRaisesRegex(ValueError, "sổ năng lượng"):
                s6.replay(self.model, rows)

    def test_lut_with_both_s10_versions(self):
        """LUT thật có thể chứa cả s10 FP32 và INT8; phát lại chỉ dùng các hành động đã đo."""
        acts = {**self.model.actions, "s10-int8": lut.Action("s10-int8", 10, "none", "int8", False, 0)}
        m = lut.Model("two", "", acts, self.model.radios, self.model.rows)
        rows = self.logs["B2-20261119"][:30]
        self.assertEqual(s6.replay(m, rows).E_hat, s6.replay(self.model, rows).E_hat)

    def test_cross_prediction_is_reported(self):
        q = self.report["report_only"]
        self.assertEqual(set(q["leave_one_session_out"]), set(mk.ON))
        worst = max(abs(x["err_pct"]) for v in q["leave_one_session_out"].values() for x in v.values())
        self.assertTrue(s6.LIMIT < worst < 10.0, worst)                             # lệch giữa các ngày (R4): phải nêu trong báo cáo, không phải tiêu chí
        self.assertTrue(all(math.isfinite(v["delta_w_mW"]) for v in q["delta_w_cross_fit"].values()))


if __name__ == "__main__":
    unittest.main()
