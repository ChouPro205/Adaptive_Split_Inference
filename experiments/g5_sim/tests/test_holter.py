"""Test kịch bản K5 (`g5sim.holter`, `g5sim.holter_oracle`; protocol v2 §12, v2.2) trên LUT GIẢ: S3, S5, S7, S13 và các luật riêng của K5.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

from g5sim import evaluate as ev  # noqa: E402
from g5sim import holter, holter_oracle, lut, runner, sim, traces  # noqa: E402
from g5sim import policies as P  # noqa: E402
from g5sim.edge import Edge  # noqa: E402
from g5sim.holter import HolterAdaptive, HolterDevice, HolterSim, HolterStatic  # noqa: E402

FAKE = G5 / "fake" / "lut_fake_r0.json"
Q = Fraction(1, 4)
K5 = runner.Scenario(name="K5", n_beats=900, holter=True, D=10_000.0)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.pool = runner.Pool(FAKE, workers=0)
        cls.acts, _ = runner.action_set(cls.m, K5)
        cls.b0 = {}

    def go(self, pol, seed=1, scn=K5, battery=None, D=None, cls_=HolterSim):
        if battery is None:
            key = (scn, seed)
            if key not in self.b0:
                self.b0[key] = runner.batteries(self.pool, scn, [seed], self.acts)[seed]
            battery = self.b0[key]
        cfg = sim.Config(seed=seed, D=D or scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=self.acts)
        s = cls_(self.m, *runner._traces(scn, seed), cfg, pol)
        return s, s.run()


def policies(p=Q):
    """Mỗi loại chính sách K5 một đại diện, gồm cả lịch khối và mọi biến thể."""
    return {"dpp": lambda: HolterAdaptive(p, block=250), "dpp-deu": lambda: HolterAdaptive(p),
            "no-radio": lambda: HolterAdaptive(p, radio="k100", fixed=(8, False)), "no-radio-off": lambda: HolterAdaptive(p, radio="base", fixed=(16, True)),
            "greedy": lambda: HolterAdaptive(p, radio="k100"), "ns": lambda: HolterAdaptive(p, radio="k30", objective="T", count=False),
            "no-Z": lambda: HolterAdaptive(p, objective="VQ", V=1.0), "no-q": lambda: HolterAdaptive(p, q_zero=True, block=100),
            "static": lambda: HolterStatic("s0-raw", "k100", p, 4), "static-off": lambda: HolterStatic("s0-rice", "base", p, 12, True),
            "static-khoi": lambda: HolterStatic("s0-raw", "k30", p, 8, False, block=100),
            "heur": lambda: HolterStatic("s0-raw", "k100", p, 8, late_check=True), "s2": lambda: HolterStatic("s2", "base", p),
            "device": HolterDevice}


class TestCore(Base):
    def test_equals_sim_when_not_batching(self):
        """Gửi lẻ, giữ kết nối, đúng một vòng trace: trùng `Sim` của K1–K3 từng nhịp."""
        for phi in (0.0, 0.35):
            scn = replace(K5, phi=phi)
            for a, c in (("s0-raw", "base"), ("s0-rice", "k100"), ("s2", "k30")):
                _, new = self.go(HolterStatic(a, c, Q, 1), scn=scn, battery=math.inf, D=500.0)
                _, old = self.go(P.StaticMix(a, c, Q), scn=scn, battery=math.inf, D=500.0, cls_=sim.Sim)
                self.assertEqual((new.n_arr, new.n_ok, new.n_srv, new.n_local, new.n_timeout), (old.n_arr, old.n_ok, old.n_srv, old.n_local, old.n_timeout))
                self.assertTrue(math.isclose(new.energy_uJ, old.energy_uJ, rel_tol=1e-12))
                self.assertLess(max(abs(x - y) for x, y in zip(new.T_ms, old.T_ms)), 1e-6)

    def test_S3_energy_and_time_conservation(self):
        for phi in (0.0, 0.35):
            for name, mk in policies().items():
                s, r = self.go(mk(), scn=replace(K5, phi=phi))
                self.assertLess(abs(sum(r.ledger.values()) - (s.b0 - s.b)) / s.b0, 1e-9, name)
                self.assertLess(abs(math.fsum(r.time_ledger.values()) - r.t_end_ms) / r.t_end_ms, 1e-9, name)
                self.assertIsNotNone(r.died_at_ms, name)                # H = ∞: luôn chạy tới khi hết pin
                self.assertLess(r.energy_uJ - s.b0, 0.01 * s.b0, name)
                self.assertGreaterEqual(r.n_arr, r.n_srv, name)
                self.assertEqual(r.n_ok + r.n_late, r.n_srv, name)

    def test_S5_deterministic(self):
        for name, mk in policies().items():
            a, b = (json.dumps(runner.summarize(self.go(mk(), 2)[1]), sort_keys=True) for _ in range(2))
            self.assertEqual(a, b, name)

    def test_traces_loop_with_their_own_period(self):
        """Tải lặp theo chu kỳ của nó, cho cùng kết quả như một trace dài đã trải sẵn."""
        load = traces.lburst_load(3, 60_000.0, 50.0, phi=0.5)
        reps = 5
        tiled = traces.LoadTrace([k * load.period_ms + t for k in range(reps) for t in load.arrival_ms], load.service_ms * reps, "trai", None)
        a, b = holter.LoopEdge(load, 50.0), Edge(tiled, 50.0)
        t = 0.0
        while t < 4.5 * load.period_ms:
            self.assertEqual(a.peek(t, "0", 5.0, 1.0), b.peek(t, "0", 5.0, 1.0))
            self.assertEqual(a.submit(t, "0", 5.0, 1.0), b.submit(t, "0", 5.0, 1.0))
            t += 731.0
        beats, _, _ = runner._traces(K5, 1)
        s, r = self.go(HolterStatic("s0-raw", "k100", Q, 4))
        got = [x for _, x in zip(range(2000), s._arrivals())]
        self.assertGreater(r.n_arr, len(beats.t_ms))                    # trace nhịp đã lặp
        self.assertEqual(got[900], beats.period_ms + beats.t_ms[0])
        self.assertTrue(all(x < y for x, y in zip(got, got[1:])))

    def test_needs_period(self):
        beats, load, chan = runner._traces(K5, 1)
        cfg = sim.Config(battery_uJ=1e6, actions=self.acts)
        for b, l in ((replace(beats, period_ms=None), load), (beats, replace(load, period_ms=None))):
            with self.assertRaises(ValueError):
                HolterSim(self.m, b, l, chan, cfg, HolterDevice())


class TestBatch(Base):
    def test_frame_follows_i1v2_r1(self):
        s, _ = self.go(HolterDevice())
        self.assertEqual(s.frame("s0-raw", 1), 436.0)
        for k in range(2, holter.N_MAX + 1):
            self.assertEqual(s.frame("s0-raw", k), 68 + 8 * k + 360 * k)

    def test_sizes_and_deadline_without_congestion(self):
        """Edge gần rảnh (φ = 0 vẫn có job nền thưa): cỡ đích đặt quá lớn cũng không gây trễ hạn, vì hẹn giờ cắt lượt; cỡ không quá 16."""
        scn = replace(K5, phi=0.0)
        for D in (5_000.0, 10_000.0, 30_000.0):
            for c, n, off in (("k100", 16, False), ("base", 16, True), ("k30", 4, False), ("k30", 1, False)):
                if off and D < 6_500.0:
                    continue                                            # nối lại mất ~6 s nên `off` không kịp hạn 5 s
                _, r = self.go(HolterStatic("s0-raw", c, Q, n, off), scn=scn, D=D)
                self.assertLess(r.late_frac, 0.002, (D, c, n, off))
                self.assertLessEqual(max(r.batch_counts), n if not off else holter.N_MAX)
                self.assertLessEqual(sum(k * v for k, v in r.batch_counts.items()), r.n_srv - r.n_local)
        self.assertEqual(max(self.go(HolterStatic("s0-raw", "k100", Q, 16), scn=scn, D=30_000.0)[1].batch_counts), 16)
        self.assertLess(max(self.go(HolterStatic("s0-raw", "k100", Q, 16), scn=scn, D=5_000.0)[1].batch_counts), 8)

    def test_forecast_matches_ledger(self):
        """Edge rảnh: Ē dự báo của chu kỳ gom khớp năng lượng thật mỗi nhịp, cả khi giữ kết nối lẫn khi tắt giữa các lượt."""
        scn = replace(K5, phi=0.0)
        for c, n, off in (("k100", 8, False), ("k30", 4, False), ("base", 3, True)):     # cỡ còn kịp hạn: hẹn giờ không cắt lượt
            seen = []

            class Spy(HolterStatic):
                def cycle(self, a, c, n, off, share, ctx):
                    v = super().cycle(a, c, n, off, share, ctx)
                    n == self.n and seen.append(v[3])
                    return v
            _, r = self.go(Spy("s0-raw", c, Q, n, off), scn=scn)
            self.assertLess(abs(sum(seen) / len(seen) / r.e_per_beat - 1.0), 0.02, (c, n, off))


class TestRules(Base):
    def test_S13_count_holds_after_every_beat(self):
        for p in (Fraction(1, 10), Q, Fraction(1, 2), Fraction(3, 4)):
            for mk in (lambda: HolterAdaptive(p, block=100), lambda: HolterAdaptive(p, radio="k100", fixed=(8, False)), lambda: HolterAdaptive(p, radio="k100")):
                worst = []

                class Spy(HolterSim):
                    def _served(self, a, T, timeout=False):
                        super()._served(a, T, timeout)
                        worst.append(self.res.n_local - math.floor(p * self.res.n_srv))
                self.go(mk(), scn=replace(K5, phi=0.5, p=p), cls_=Spy)
                self.assertGreaterEqual(min(worst), 0, p)

    def test_p_zero_sends_everything_when_edge_is_idle(self):
        _, r = self.go(HolterAdaptive(Fraction(0), block=250), scn=replace(K5, phi=0.0, p=Fraction(0)))
        self.assertEqual((r.n_local, r.n_y_guard), (0, 0))

    def test_static_block_schedule(self):
        for r in (Fraction(1, 10), Q, Fraction(3, 10), Fraction(1, 2), Fraction(9, 10)):
            pol, loc, runs, cur = HolterStatic("s0-raw", "k100", r, 4, block=100), 0, [], 0
            for n in range(5000):
                x = pol.is_local(n)
                loc += x
                cur = cur + 1 if x else (runs.append(cur) or 0) if cur else 0
                self.assertGreaterEqual(loc, math.floor(r * (n + 1)))
            self.assertLess(loc / 5000, float(r) + 0.02)
            self.assertTrue(all(x % 100 == 0 for x in runs))

    def test_block_keeps_radio_off_then_reconnects(self):
        seen = []

        class Spy(HolterAdaptive):
            def choose(self, ctx):
                seen.append((ctx.n < self.block_end, ctx.radio, self.block_end))
                return super().choose(ctx)
        scn = replace(K5, phi=0.0)
        _, r = self.go(Spy(Q, block=100), scn=scn)
        inside = [x for i, x in enumerate(seen) if x[0] and seen[i - holter.N_MAX][2] == x[2]]     # bỏ các nhịp đầu khối: lượt đang đệm gửi nốt đã
        self.assertGreater(len(inside), 100)
        self.assertEqual({x[1] for x in inside}, {"off"})
        self.assertLess(r.late_frac, 0.002)
        first_after = next(i for i, x in enumerate(seen) if i and seen[i - 1][0] and not x[0])
        self.assertEqual(seen[first_after][1], "connecting")
        self.assertGreater(r.n_ok, self.go(HolterAdaptive(Q), scn=scn)[1].n_ok)

    def test_block_needs_two_full_cycles_of_battery(self):
        """Pin không đủ hai chu kỳ: không mở khối, quyết định trùng bản rải đều."""
        scn = replace(K5, phi=0.0)
        a, b = (runner.summarize(self.go(HolterAdaptive(Q, block=k), scn=scn)[1]) for k in (0, 1000))
        self.assertEqual(a, b)

    def test_no_radio_variant_never_changes_radio(self):
        _, r = self.go(HolterAdaptive(Q, radio="k100", fixed=(8, False)), scn=replace(K5, phi=0.35))
        self.assertEqual((r.n_radio_changes, set(r.radio_beats)), (0, {"k100"}))

    def test_device_only(self):
        _, r = self.go(HolterDevice())
        self.assertEqual((r.n_local, r.n_radio_changes, set(r.radio_beats)), (r.n_srv, 0, {"off"}))


class TestOracleK5(Base):
    def test_S7_constraints_and_battery(self):
        for seed, phi in ((1, 0.2), (2, 0.35), (3, 0.0)):
            scn = replace(K5, phi=phi)
            tr = runner._traces(scn, seed)
            self.go(HolterDevice(), seed, scn)
            cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, battery_uJ=self.b0[(scn, seed)], actions=self.acts)
            top, info = holter_oracle.solve(self.m, *tr, cfg)
            self.assertGreaterEqual(top.n_local, math.floor(Q * top.n_srv))
            self.assertLess(top.local_frac, 0.26)                       # không làm dư nhịp tại chỗ
            self.assertLess(top.energy_uJ - cfg.battery_uJ, 0.01 * cfg.battery_uJ)
            self.assertGreater(info["n_executed"], 0)
            for name, mk in policies().items():
                self.assertGreaterEqual(top.n_ok, self.go(mk(), seed, scn)[1].n_ok, (seed, phi, name))

    def test_plan_meets_count_exactly(self):
        """Nối hai lời giải kề nhau: số nhịp tại chỗ của kế hoạch chỉ dư vài nhịp so với mức cần."""
        scn = replace(K5, n_beats=2000)
        cfg = sim.Config(seed=4, D=scn.D, p=scn.p, battery_uJ=1.0, actions=self.acts)
        for y in (0.1, 0.25, 0.5):
            t = holter_oracle.Tables(self.m, *runner._traces(scn, 4), cfg, 2500, 1500.0)
            plan, nu = t.best_plan(y)
            need = math.ceil(y * 2500)
            self.assertTrue(need <= plan[1].sum() <= need + 8, (y, plan[1].sum()))
            again, _ = t.best_plan(y, nu)
            self.assertTrue(need <= again[1].sum() <= need + 8)

    def test_refuses_channel_and_infinite_battery(self):
        tr = runner._traces(K5, 1)
        with self.assertRaises(ValueError):
            holter_oracle.solve(self.m, *tr, sim.Config(actions=self.acts))
        bad = (tr[0], tr[1], traces.gilbert_elliott(1, 1e6))
        with self.assertRaises(ValueError):
            holter_oracle.solve(self.m, *bad, sim.Config(D=1e4, battery_uJ=1e6, actions=self.acts))


class TestEvalK5(Base):
    def test_select_plan_run(self):
        """Chọn trên dev → kế hoạch → chạy → kiểm dòng, đúng đường của `select_dev.py` và `run_eval.py`."""
        scn = replace(K5, n_beats=150)
        sel = runner.select_dev(self.pool, self.m, scn, seeds=(1, 2), log=lambda s: None)
        self.assertEqual(sel["no_radio_action"]["spec"][1][0][0], "radio")
        self.assertEqual(sel["edge_only"]["spec"][3], Q)
        self.assertLessEqual(sel["edge_only"]["n_ok_mean"], sel["static_best"]["n_ok_mean"])
        self.assertIn(sel["dpp"]["block"], holter.BLOCKS)
        self.assertEqual(dict(sel["greedy_count"]["spec"][1])["radio"], sel["static_best"]["spec"][2])
        for role in ("two-cuts", "no-Z", "no-q", "no-channel", "fixed-budget"):
            self.assertIsNotNone(sel["ablations"][role]["spec"])         # §10.3: không đạt trên dev vẫn chạy và đánh dấu
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sel.json"
            path.write_text(ev.dump({**sel, "code_commit": "0" * 40}), encoding="utf-8")
            plan = json.loads(ev.dump(ev.make_plan([path], FAKE, "x", self.pool, seeds=(201, 202))))
        rows = ev.run_plan(plan, self.pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual({r["method"] for r in rows}, set(ev.ROLES))
        self.assertTrue(all(r["died"] for r in rows))
        self.assertEqual(ev.run_law_v2(plan, self.pool, rows), [])       # luật v2 không chạy ở K5 (v2.2)
        self.assertEqual(ev.check_rows([], plan, law_v2=True), [])
        self.assertIn("batch[1]", ev.to_csv(rows).splitlines()[0])
        by = {(r["method"], r["seed"]): r for r in rows}
        same = [k for k in by[("DPP", 201)] if k not in ("method",)]
        self.assertEqual([by[("DPP", 201)][k] for k in same], [by[("fixed-budget", 201)][k] for k in same])

    def test_policies_do_not_cross_scenarios(self):
        for scn, spec in ((K5, ("device",)), (runner.Scenario(n_beats=100), ("h-device",))):
            with self.assertRaises(ValueError):
                runner.run_one((scn, spec, 1, 1e6, self.acts))


if __name__ == "__main__":
    unittest.main()
