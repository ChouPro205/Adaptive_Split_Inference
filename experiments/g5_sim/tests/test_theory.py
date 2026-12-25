"""Test đặc tả controller: N_rem nhân quả (v2.5, S27), các mệnh đề và định lý (S28), và phép kiểm bắt được lỗi cài sẵn.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import math
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

import check_theory as ct  # noqa: E402
from g5sim import lut, runner, sim, traces  # noqa: E402
from g5sim import policies as P  # noqa: E402

FAKE, FAKE_CY = G5 / "fake" / "lut_fake_r0.json", G5 / "fake" / "cycles_fake_r0.json"
K1 = runner.Scenario(n_beats=400, energy="fake-r0")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.pool = runner.Pool(FAKE, workers=0, cycles=FAKE_CY)
        cls.acts, _ = runner.action_set(cls.m, K1)
        cls.b0 = runner.batteries(cls.pool, K1, [1], cls.acts)[1]

    def bad(self, scn=K1, V=100.0, radio=None, battery=1.0) -> dict:
        return {k for k, v in ct.one((scn, 1, battery * self.b0, self.acts, V, radio))["bad"].items() if v}


class TestTheory(Base):
    def test_all_statements_hold(self):
        rows = ct.run(self.pool, self.m, [1], K1)
        self.assertEqual([(r["scenario"], r["V"], r["bad"]) for r in rows if any(r["bad"].values())], [])
        self.assertTrue(any("lost" in r for r in rows))                                    # có lượt hết pin để kiểm D3
        self.assertTrue(all(r["m4_checked"] > 0 for r in rows))

    def test_wrong_rules_are_caught(self):
        self.assertEqual(self.bad(battery=0.8), set())
        good = P.DPP._argmin
        with mock.patch.object(P.DPP, "_argmin", lambda s, opts, *a: good(s, opts, *a) if len(opts) < 3 else opts[-1]):
            self.assertLessEqual({"M3", "D1"}, self.bad(battery=0.8))
        with mock.patch.object(P, "must_stay_local", lambda *a: False):
            self.assertIn("M1", self.bad(replace(K1, p=Fraction(3, 4)), battery=0.8))
        update = P.DPP.update

        def forgetful(s, ctx, a, sent, e_hat):
            update(s, ctx, a, sent, 0.5 * e_hat)
        with mock.patch.object(P.DPP, "update", forgetful):
            self.assertIn("D3", self.bad(battery=0.8, radio="base"))

    def test_pruning_keeps_every_useful_action(self):
        """Bỏ nhầm s10-ngoài-bảng hoặc một hành động có ích thì M2 phải báo; và `prune` giữ đúng các hành động không bị áp đảo."""
        with mock.patch.object(ct, "prune", lambda m, acts, c: ["s0-raw", "s10-fp32"] if c != "off" else ["s10-fp32"]):
            self.assertIn("M2", self.bad())
        pred = sim.Predictor(self.m)
        for c in ("base", "k100"):
            left = ct.prune(self.m, self.acts, c)
            self.assertIn("s10-fp32", left)
            for a in set(self.acts) - set(left):                                           # có hành động còn lại không kém a ở mọi điểm thử
                self.assertTrue(any(all(u <= v for r in (0.01, 0.37, 1.0) for d in (0.0, 600.0, 5000.0) for q in (0.0, 9.0) for u, v in zip(
                    pred.T_E(x, c, 0.0, ct.replace(P.EdgeView(), q=q, t_svc=40.0), d, r), pred.T_E(a, c, 0.0, ct.replace(P.EdgeView(), q=q, t_svc=40.0), d, r)))
                    for x in left), a)

    def test_frame_benchmark_against_exhaustive_search(self):
        """Cận dưới và độ dư của một khung ngắn so với vét hết mọi dãy lựa chọn."""
        rng, p, T = np.random.default_rng(5), 0.25, 6
        for _ in range(20):
            t = np.full((T, 3, 3), np.nan)
            for n in range(T):
                t[n, 0] = rng.uniform(0.1, 0.9), rng.uniform(0.3, 0.9), 1.0
                t[n, 1] = rng.uniform(0.5, 1.0), rng.uniform(1.2, 3.0), 0.0
                if rng.random() < 0.5:
                    t[n, 2] = rng.uniform(0.1, 0.9), rng.uniform(0.3, 2.0), 1.0
            seqs = [()]
            for n in range(T):
                seqs = [s + (k,) for s in seqs for k in range(3) if not np.isnan(t[n, k, 0])]
            tot = np.array([[sum(t[n, k, i] for n, k in enumerate(s)) for i in range(3)] for s in seqs])
            slack = np.minimum(1 - tot[:, 1] / T, (1 - p) - tot[:, 2] / T).max()
            self.assertAlmostEqual(ct.frame_slack(t, p), slack, places=9)
            ok = (tot[:, 1] <= T) & (tot[:, 2] <= (1 - p) * T)
            if ok.any():
                self.assertLessEqual(ct.frame_bound(t, p), tot[ok, 0].min() + 1e-9)
                self.assertGreaterEqual(ct.frame_bound(t, p), t[..., 0][~np.isnan(t[..., 0])].min())


class TestCausalBudget(Base):
    """S27: controller không được dùng số nhịp tương lai."""

    def run_two_futures(self, law):
        """Hai trace giống nhau 300 nhịp đầu, cùng H, sau đó một trace nhịp nhanh, một trace nhịp chậm."""
        beats, load, chan = runner._traces(K1, 1)
        head, H = beats.t_ms[:300], beats.t_ms[299] + 150_000.0
        out = []
        for rr in (500.0, 1100.0):
            tail = [head[-1] + rr * (i + 1) for i in range(int(150_000 // rr) - 1)]
            cfg = sim.Config(seed=1, p=K1.p, battery_uJ=0.6 * self.b0, actions=self.acts, keep_beats=True)
            pol = P.DPP(30.0, K1.p, law=law)
            budgets = []
            refresh = pol._refresh_budget

            def spy(ctx, refresh=refresh, budgets=budgets, pol=pol):
                refresh(ctx)
                budgets.append((ctx.n, pol.Eb))
            pol._refresh_budget = spy
            r = sim.Sim(self.m, traces.BeatTrace(head + tail, None, "x", H), load, chan, cfg, pol).run()
            out.append((r.beats[:300], [b for b in budgets if b[0] < 300]))
        return out

    def test_decisions_do_not_depend_on_the_future(self):
        a, b = self.run_two_futures("v2.5")
        self.assertEqual(a, b)
        a, b = self.run_two_futures("v2.1")                                                # phép kiểm có tác dụng: luật cũ biết trước
        self.assertNotEqual(a[1], b[1])

    def test_estimate(self):
        for rr, n in ((800.0, 500), (1000.0, 2000)):
            beats = traces.even_beats(n, rr)
            pol = P.DPP(1.0, K1.p)
            s = sim.Sim(self.m, beats, traces.LoadTrace([], []), traces.static_channel(), sim.Config(seed=1, battery_uJ=math.inf, actions=self.acts), pol)
            s._start()
            for i in (0, n // 2, n - 1):
                ctx = sim.Ctx(i, 0.0, beats.t_ms[i], 0.0, "base", [], P.EdgeView(), rr, 1.0, 1.0, 1.0, n - i, 500.0)
                want = (beats.period_ms - beats.t_ms[i]) / ((100 * 800.0 + i * rr) / (100 + i))
                self.assertAlmostEqual(pol._n_rem(ctx), max(want, 1.0))
                if rr == 800.0:
                    self.assertAlmostEqual(pol._n_rem(ctx), n - i)                         # nhịp đều đúng Δ̄₀: bằng số nhịp còn lại
                pol2 = P.DPP(1.0, K1.p, law="v2")
                pol2.bind(s)
                self.assertEqual(pol2._n_rem(ctx), n - i)

    def test_fixed_budget_uses_the_time_estimate(self):
        beats, load, chan = runner._traces(K1, 1)
        pol = P.DPP(1.0, K1.p, fixed_budget=True)
        sim.Sim(self.m, beats, load, chan, sim.Config(seed=1, p=K1.p, battery_uJ=self.b0, actions=self.acts), pol).run()
        self.assertAlmostEqual(pol.Eb, self.b0 * 800.0 / (beats.period_ms - beats.t_ms[0]))


if __name__ == "__main__":
    unittest.main()
