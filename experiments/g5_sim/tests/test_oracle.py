"""Test Oracle (`g5sim.oracle`, §10.2, S7) trên LUT GIẢ.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import itertools
import math
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from g5sim import lut, oracle, runner, sim, traces  # noqa: E402
from g5sim import policies as P  # noqa: E402

FAKE = HERE.parent / "fake" / "lut_fake_r0.json"


class Spy(P.StaticMix):
    """Mọi hành động được phép, xoay vòng; trước mỗi nhịp hỏi `peek` để so với kết quả thật."""
    def bind(self, s):
        super().bind(s)
        self.seen = []

    def choose(self, ctx):
        a = ctx.allowed[ctx.n % len(ctx.allowed)]
        before = (self.sim.edge.next_bg, self.sim.edge.free_at, self.sim.edge.last_xmodel)
        for x in ctx.allowed:
            self.sim.peek(x, ctx.now, ctx.n)
        assert before == (self.sim.edge.next_bg, self.sim.edge.free_at, self.sim.edge.last_xmodel)
        t_done, e = self.sim.peek(a, ctx.now, ctx.n)
        self.seen.append((t_done - ctx.tau, e))
        return a, 0.0


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        runner._init(str(FAKE), "DS1_val")
        cls.pool = runner.Pool(FAKE, workers=0)

    def job(self, scn, seed, battery=math.inf, **kw):
        acts, _ = runner.action_set(self.m, scn)
        tr = runner._traces(scn, seed)
        return tr, sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=tuple(acts), **kw)


class TestPeek(Base):
    def test_peek_equals_execution(self):
        for scn in (runner.Scenario(n_beats=400), runner.Scenario(n_beats=400, channel="ge", phi=0.6), runner.Scenario(name="K2", n_beats=1500, channel="away")):
            tr, cfg = self.job(scn, 5)
            for radio in ("base", "k100", "off"):
                pol = Spy("s0-raw", radio, Fraction(0)) if radio != "off" else Spy("s0-raw", "base", Fraction(0))
                pol.start_radio, pol.adaptive_radio = radio, False
                r = sim.Sim(self.m, *tr, cfg, pol).run()
                self.assertEqual([t for t, _ in pol.seen], r.T_ms)
                spent = sum(r.ledger.get(k, 0.0) for k in ("window", "comm", "wait_q"))
                self.assertAlmostEqual(math.fsum(e for _, e in pol.seen), spent, delta=1e-6 * abs(spent) + 1e-6)


class TestPath(Base):
    def brute(self, tab, mu, best, only_local, start, n_ep):
        """Duyệt hết mọi chuỗi trạng thái xin, tính chi phí từng bước theo đúng luật của `Sim._change_radio`."""
        W, off = tab.W, len(tab.radios) - 1
        top = math.inf
        for seq in itertools.product(range(len(tab.radios)), repeat=n_ep):
            cur, j, cost = start, 0, 0.0
            for e, w in enumerate(seq):
                idx = range(e * W, min((e + 1) * W, tab.N))
                link = 0.0
                if w != cur:
                    fail = False
                    if tab.asks[cur, w]:
                        j += 1
                        fail = bool(tab.risky[cur, w] and tab.fail[min(j, len(tab.fail) - 1)])
                    cost += mu * (tab.dE_fail if fail else tab.dE)[cur, w]
                    if cur == off:
                        link = tab.link_ms[w]
                    else:
                        cost += oracle.M * tab.dbad[e, w]
                    cur = cur if fail else w
                t0 = tab.tau[e * W]
                cost += sum(only_local[n, off] if tab.tau[n] - t0 < link else best[n, cur] for n in idx)
            top = min(top, cost)
        return top

    def test_dynamic_program_equals_enumeration(self):
        scn = runner.Scenario(n_beats=60, W=20)
        for seed, p_fail, layers in ((1, 0.0, 1), (2, 0.5, oracle.PHY_LAYERS), (3, 1.0, oracle.PHY_LAYERS)):
            tr, cfg = self.job(scn, seed, p_fail=p_fail)
            tab = oracle.Table(self.m, *tr, cfg)
            tab.layers = layers
            # xáo chi phí để đường tối ưu phải đổi trạng thái, có cả 1M → 2M
            rng = np.random.default_rng(seed)
            c_l, c_s, _ = tab.costs(np.full(3, 0.5))
            c_l = c_l + rng.uniform(0, 400, c_l.shape)
            bias = np.repeat(rng.uniform(0, 3000, (3, c_s.shape[1])), 20, axis=0)
            c_l, c_s = c_l + bias, c_s + bias
            for start in range(len(tab.radios)):
                if tab.radios[start] == "off":
                    continue
                path, want = (x[1] for x in tab.path(np.full(3, 0.5), c_l, c_s, [0.0, 50.0, 1e4], 60, start))
                best = np.minimum(c_l, c_s + 50.0)
                got = self.cost_of(tab, 0.5, best, c_l, start, want, path)
                self.assertAlmostEqual(got, self.brute(tab, 0.5, best, c_l, start, 3), places=5)

    def cost_of(self, tab, mu, best, only_local, start, want, path):
        off, cur, cost, W, j = len(tab.radios) - 1, start, 0.0, tab.W, 0
        for e, w in enumerate(want):
            fail = False
            if tab.asks[cur, w]:
                j += 1
                fail = bool(tab.risky[cur, w] and tab.fail[j])
            self.assertEqual(path[e], cur if fail else w)
            link = tab.link_ms[w] if cur == off and w != off else 0.0
            if w != cur:
                cost += mu * (tab.dE_fail if fail else tab.dE)[cur, w] + (0.0 if cur == off else oracle.M * tab.dbad[e, w])
            t0 = tab.tau[e * W]
            cost += sum(only_local[n, off] if tab.tau[n] - t0 < link else best[n, path[e]] for n in range(e * W, min((e + 1) * W, tab.N)))
            cur = path[e]
        return cost


class TestOracle(Base):
    def test_constraints_battery_determinism(self):
        for p in ("0", "1/4", "3/4"):
            scn = runner.Scenario(n_beats=400, phi=0.35, p=Fraction(p))
            acts, _ = runner.action_set(self.m, scn)
            b0 = runner.batteries(self.pool, scn, [3], acts)[3] * 0.8
            tr, cfg = self.job(scn, 3, b0)
            r, info = oracle.solve(self.m, *tr, cfg)
            r2, info2 = oracle.solve(self.m, *tr, cfg)
            self.assertEqual((r.T_ms, r.energy_uJ, info), (r2.T_ms, r2.energy_uJ, info2))
            self.assertGreaterEqual(r.local_frac, float(scn.p) - runner.Y_TOL)
            self.assertEqual(r.n_ok + r.n_late, r.n_srv)
            if r.died_at_ms is None:
                self.assertLessEqual(r.energy_uJ, b0)

    def test_y_counts_only_served_beats(self):
        """Pin chỉ đủ nửa lượt: tỉ lệ tại chỗ phải đạt trên các nhịp được phục vụ, không phải trên cả kế hoạch."""
        scn = runner.Scenario(n_beats=1000)
        acts, _ = runner.action_set(self.m, scn)
        for seed in (1, 4):
            r = runner.run_one((scn, ("oracle",), seed, runner.batteries(self.pool, scn, [seed], acts)[seed] / 2, acts))
            self.assertIsNotNone(r["died_at_ms"])
            self.assertGreaterEqual(r["local_frac"], 0.25 - runner.Y_TOL)

    def test_budget_is_calibrated_on_real_runs(self):
        """Seed 1, φ = 0,35: có kế hoạch phục vụ đủ mọi nhịp, nhưng bảng tính thiếu năng lượng sát mép pin. `solve` bỏ cả vòng hiệu chỉnh
        lẫn kế hoạch ít tốn năng lượng nhất thì chỉ được 4402."""
        scn = runner.Scenario(phi=0.35)
        acts, _ = runner.action_set(self.m, scn)
        r = runner.run_one((scn, ("oracle",), 1, runner.batteries(self.pool, scn, [1], acts)[1], acts))
        self.assertEqual((r["n_ok"], r["died_at_ms"]), (4500, None))

    def test_foreseen_phy_failures_match_simulator(self):
        """Đường đi của quy hoạch động khi mọi lần 1M → 2M hỏng phải trùng trạng thái thật trong bộ mô phỏng."""
        scn = runner.Scenario(n_beats=200)
        tr, cfg = self.job(scn, 7, p_fail=1.0)
        tab = oracle.Table(self.m, *tr, cfg)
        tab.layers = oracle.PHY_LAYERS
        seq = ["m1", "base", "k30", "off"]
        c_l, c_s = np.zeros((200, len(tab.radios))), np.full((200, len(tab.radios)), 1e9)
        mu = np.zeros(4)
        real, want = tab.path(mu, c_l + 1e9 * np.array([[tab.radios[k] != seq[n // 50] for k in range(len(tab.radios))] for n in range(200)]),
                              c_s + 1e9, [0.0], 200, tab.radios.index("base"))
        self.assertTrue(tab.fail[1:-1].all())
        pl = oracle.Plan([tab.radios[k] for k in want[0]], np.ones(200, dtype=bool), mu, 0.0)
        r = sim.Sim(self.m, *tr, replace(cfg, keep_beats=True), oracle.OraclePolicy(pl, tab.t_min)).run()
        self.assertEqual([b[2] for b in r.beats[49::50]], [tab.radios[k] for k in real[0]])

    def test_s7_against_other_methods(self):
        base = runner.Scenario(n_beats=400)
        specs = [("device",), ("static", "s0-raw", "k30", Fraction(1, 4)), ("static", "s0-raw", "base", Fraction(1, 4)),
                 ("ns", "k30", "T"), ("ns", "k30", "E"), ("heur", "s0-raw", "k30", Fraction(1, 4)),
                 ("gc", "k100"), ("dpp", 100.0, (("fixed_radio", "k100"),)), ("dpp", 100.0, runner.LAW_V2),
                 *(("dpp", V, ()) for V in (1.0, 100.0, 1e4))]
        for scn in (base, replace(base, phi=0.35), replace(base, channel="ge"), replace(base, p=Fraction(1, 2), p_ref=Fraction(1, 2))):
            acts, _ = runner.action_set(self.m, scn)
            for seed in (1, 2):
                b0 = runner.batteries(self.pool, scn, [seed], acts)[seed]
                top = runner.run_one((scn, ("oracle",), seed, b0, acts))
                for sp in specs:
                    r = runner.run_one((scn, sp, seed, b0, acts))
                    if r["local_frac"] >= float(scn.p) - runner.Y_TOL:
                        self.assertGreaterEqual(top["n_ok"], r["n_ok"], (scn.name, scn.phi, scn.channel, seed, sp))


if __name__ == "__main__":
    unittest.main()
