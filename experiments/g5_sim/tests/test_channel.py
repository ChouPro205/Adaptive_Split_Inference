"""Test kịch bản K2 (kênh mất, protocol v2.3) và ô không tắc nghẽn S9, trên LUT GIẢ.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import json
import math
import sys
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from g5sim import lut, oracle, runner, sim, traces  # noqa: E402
from g5sim import policies as P  # noqa: E402

FAKE = HERE.parent / "fake" / "lut_fake_r0.json"
EMPTY = traces.LoadTrace([], [])


def channel(*parts) -> traces.ChannelTrace:
    """(g, số giây) nối tiếp nhau, ô 100 ms."""
    return traces.ChannelTrace(100.0, [g for g, s in parts for _ in range(round(10 * s))], "test")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        runner._init(str(FAKE), "DS1_val")
        cls.pool = runner.Pool(FAKE, workers=0)
        cls.k2 = runner.Scenario(name="K2", channel="away", n_beats=1500)

    def one(self, t_ms, chan, radio="base", action="s0-raw"):
        """Một nhịp gửi đi ở lúc t_ms, edge rỗng."""
        cfg = sim.Config(seed=1, p=Fraction(0), keep_beats=True)
        return sim.Sim(self.m, traces.BeatTrace([t_ms]), EMPTY, chan, cfg, P.StaticMix(action, radio, Fraction(0))).run()

    def even(self, n, chan, pol, load=EMPTY):
        """n nhịp cách đều 0,8 s, chỉ có s0 thô và s10."""
        cfg = sim.Config(seed=1, p=Fraction(0), keep_beats=True, actions=("s0-raw", "s10-fp32"))
        s = sim.Sim(self.m, traces.even_beats(n, 800.0), load, chan, cfg, pol)
        return s, s.run()


class TestTrace(Base):
    def test_up_and_losses(self):
        c = channel((1.0, 1), (0.0, 3.9), (0.5, 1), (0.0, 4), (1.0, 1), (0.0, 1))
        self.assertEqual(c.up(500.0), 500.0)
        self.assertEqual(c.up(1000.0), 4900.0)
        self.assertEqual(c.up(7234.5), 9900.0)
        self.assertEqual(c.losses, [(9900.0, 9900.0), (14_900.0, math.inf)])     # đúng 4 s thì mất rồi có lại ngay; 3,9 s thì không mất
        self.assertEqual(c.up(11_000.0), math.inf)                       # hết trace mà vẫn mất thì không trở lại
        self.assertEqual(c.up(1e9), math.inf)
        self.assertRaises(ValueError, traces.ChannelTrace, 100.0, [0.5, -0.1])

    def test_walk_away_reaches_loss_and_returns(self):
        for seed in range(1, 11):
            c = traces.walk_away(seed, 3_600_000.0)
            self.assertEqual(c.g, traces.walk_away(seed, 3_600_000.0).g)
            self.assertGreaterEqual(len(c.losses), 1)
            self.assertTrue(all(0.0 <= x <= 1.0 for x in c.g))
            self.assertGreater(sum(x == 1.0 for x in c.g) / len(c.g), 0.5)

    def test_all_ones_equals_static(self):
        """S19: kênh có g = 1 ở mọi ô trùng từng số với C-static."""
        beats, load, _ = runner._traces(replace(self.k2, n_beats=600), 3)
        for mk in (lambda: P.DPP(100.0, Fraction(1, 4)), lambda: P.Neurosurgeon("k30", Fraction(1, 4), "E")):
            out = [json.dumps(runner.summarize(sim.Sim(self.m, beats, load, c, sim.Config(seed=3, battery_uJ=2.5e6), mk()).run()), sort_keys=True)
                   for c in (traces.static_channel(), channel((1.0, 600)))]
            self.assertEqual(*out)


class TestFrame(Base):
    """S20: thời gian và năng lượng của một khung so với số tính tay."""

    def setUp(self):
        m = self.m
        self.t1 = 1000.0 + m.t_ctrl() + m.t_dev("s0-raw")
        self.back = m.t_switch() + m.t_edge("s0-raw") + m.t_air("s0-raw", "base")
        self.tx = m.t_tx("s0-raw", "base")

    def test_waits_for_channel_then_sends_from_start(self):
        r = self.one(1000.0, channel((1.0, 1), (0.0, 2), (0.5, 5)))
        B = self.m.actions["s0-raw"].frame_B / 0.5
        self.assertAlmostEqual(r.t_end_ms, 3000.0 + self.m.t_tx("s0-raw", "base", B) + self.back, places=6)
        self.assertAlmostEqual(r.ledger["comm"], self.m.C("s0-raw", "base", B), places=9)
        self.assertAlmostEqual(r.ledger["wait_q"], self.m.delta_w() * (3000.0 - self.t1 + self.m.t_switch()), places=9)
        self.assertEqual((r.n_late, r.n_timeout, r.n_send_fail), (1, 0, 0))

    def test_no_channel_for_5_s_is_an_error(self):
        r = self.one(1000.0, channel((1.0, 1), (0.0, 60), (1.0, 5)))
        self.assertAlmostEqual(r.t_end_ms, self.t1 + 5000.0, places=6)
        self.assertEqual((r.ledger["comm"], r.n_late, r.n_timeout, r.n_send_fail, r.n_link_loss), (0.0, 1, 1, 1, 1))
        self.assertAlmostEqual(r.ledger["wait_q"], self.m.delta_w() * 5000.0, places=9)

    def test_slow_frame_pays_for_the_part_on_air(self):
        g = 0.001
        B = self.m.actions["s0-raw"].frame_B / g
        self.assertGreater(self.m.t_tx("s0-raw", "base", B), 5000.0)
        r = self.one(1000.0, channel((g, 60)))
        part = 5000.0 / self.m.t_tx("s0-raw", "base", B)
        self.assertAlmostEqual(r.t_end_ms, self.t1 + 5000.0, places=6)
        self.assertAlmostEqual(r.ledger["comm"], part * self.m.C("s0-raw", "base", B), places=6)
        self.assertEqual((r.n_send_fail, r.n_timeout), (1, 1))

    def test_result_waits_for_channel(self):
        t_res = self.t1 + self.tx + self.m.t_switch() + self.m.t_edge("s0-raw")
        chan = traces.ChannelTrace(10.0, [1.0 if 10.0 * i < self.t1 + 1.0 else 0.0 for i in range(300)] + [1.0] * 300)      # ô 10 ms cho dễ đặt
        self.assertEqual((chan.at(self.t1), chan.at(t_res)), (1.0, 0.0))    # khung bắt đầu khi còn kênh, kết quả xong khi đã mất
        r = self.one(1000.0, chan)
        self.assertAlmostEqual(r.t_end_ms, 3000.0 + self.m.t_air("s0-raw", "base"), places=6)
        self.assertAlmostEqual(r.ledger["wait_q"], self.m.delta_w() * (self.m.t_switch() + 3000.0 - t_res), places=6)
        self.assertEqual((r.n_late, r.n_timeout), (1, 0))


class TestLoss(Base):
    def test_only_local_while_disconnected(self):
        """S21: mất kênh từ 20 s tới 50 s, tức mất kết nối 24–50 s. Bản radio cố định k100 tự về k100."""
        chan = channel((1.0, 20), (0.0, 30), (1.0, 60))
        t_sw = self.m.t_sw("k100")
        for pol, sw in ((P.StaticMix("s0-raw", "base", Fraction(0)), 0.0), (P.StaticMix("s0-raw", "k100", Fraction(0)), t_sw),
                        (P.DPP(1.0, Fraction(0), fixed_radio="k100"), t_sw), (P.Heuristic("s0-raw", "base", Fraction(0)), 0.0),
                        (P.GreedyCount("base", Fraction(0)), 0.0), (P.Neurosurgeon("base", Fraction(0), "T"), 0.0)):
            _, r = self.even(130, chan, pol)
            self.assertEqual((r.n_link_loss, r.n_radio_changes), (1, 0))
            self.assertAlmostEqual(r.time_ledger["link"], 26_000.0, places=6)
            self.assertAlmostEqual(r.ledger["base:link"], 26_000.0 * self.m.E_link() / self.m.t_link(), places=3)
            self.assertAlmostEqual(sum(v for k, v in r.time_ledger.items() if k.startswith("sw:")), sw, places=6)
            self.assertAlmostEqual(sum(r.time_ledger.values()), r.t_end_ms, places=5)
            for n, a, radio, _ in r.beats:
                if 24_000.0 + 5000.0 <= 800.0 * (n + 1) < 50_000.0:
                    self.assertEqual((radio, a), ("connecting", "s10-fp32"), pol.name)
                if 800.0 * (n + 1) > 52_000.0 + sw:
                    self.assertEqual(radio, pol.start_radio)
            self.assertEqual({b[1] for b in r.beats[-20:]}, {"s0-raw"}, pol.name)

    def test_radio_off_does_not_notice(self):
        _, r = self.even(130, channel((1.0, 20), (0.0, 30), (1.0, 60)), P.DeviceOnly())
        _, q = self.even(130, traces.static_channel(), P.DeviceOnly())
        self.assertEqual((r.n_link_loss, r.energy_uJ), (0, q.energy_uJ))

    def test_active_reconnect_waits_for_channel(self):
        class Wake(P.StaticMix):
            adaptive_radio = True

            def epoch(self, ctx):
                return "off" if ctx.n == 0 else "base"

            def early_exit(self, ctx):
                return None
        _, r = self.even(130, channel((1.0, 20), (0.0, 40), (1.0, 60)), Wake("s0-raw", "base", Fraction(0)))
        start = 800.0 * 51                                                 # epoch thứ hai: nhịp 50, trong lúc kênh mất
        self.assertAlmostEqual(r.time_ledger["link"], 60_000.0 - start, places=6)
        self.assertEqual((r.n_link_loss, r.n_radio_changes), (0, 2))

    def test_status_packets_stop(self):
        load = traces.lburst_load(1, 120_000.0, 40.0)
        s, _ = self.even(130, channel((1.0, 20), (0.0, 3), (1.0, 60)), P.DeviceOnly(), load=load)
        s.conn_hist, s.res_status, s.inf_req, s.inf_res = [[0.0, None, "base"]], None, [], []
        age = [s._edge_view(t).age_ms for t in (19_900.0, 22_900.0, 23_900.0)]
        self.assertLess(age[0], 600.0)
        self.assertGreater(age[1], 2800.0)
        self.assertLess(age[2], 1000.0)

    def test_estimate_recovers_without_loss(self):
        """S22: kênh rất xấu 2 phút (không mất kết nối) rồi tốt lại; phương pháp dùng r̂ không bị kẹt ở s10."""
        chan = channel((1.0, 60), (0.01, 120), (1.0, 200))
        for pol in (P.Neurosurgeon("base", Fraction(0), "E"), P.GreedyCount("base", Fraction(0)), P.Heuristic("s0-raw", "base", Fraction(0)),
                    P.DPP(1.0, Fraction(0), fixed_radio="base")):
            _, r = self.even(450, chan, pol)
            self.assertEqual(r.n_link_loss, 0)
            bad = [a for n, a, _, _ in r.beats if 80_000.0 < 800.0 * (n + 1) < 180_000.0]
            self.assertGreater(bad.count("s10-fp32") / len(bad), 0.9, pol.name)
            after = [a for n, a, _, _ in r.beats if 180_000.0 + 2 * 50 * 800.0 < 800.0 * (n + 1)]
            self.assertGreater(sum(a != "s10-fp32" for a in after) / len(after), 0.9, pol.name)


class TestScenario(Base):
    SPECS = (("device",), ("static", "s0-raw", "k30", Fraction(1, 4)), ("ns", "k30", "T"), ("ns", "k100", "E"), ("heur", "s0-raw", "k30", Fraction(1, 4)),
             ("gc", "k100"), ("dpp", 100.0, (("fixed_radio", "k100"),)), ("dpp", 100.0, (("chan_nominal", True),)), ("dpp", 100.0, runner.LAW_V2),
             ("dpp", 1.0, ()), ("dpp", 1e4, ()))

    def test_conservation_determinism_and_oracle(self):
        """S3, S5, S7 ở K2."""
        for p in (Fraction(1, 4), Fraction(1, 2)):
            scn = replace(self.k2, p=p)
            acts, _ = runner.action_set(self.m, scn)
            b0 = runner.batteries(self.pool, scn, [2], acts)[2]
            top = runner.run_one((scn, ("oracle",), 2, b0, acts))
            self.assertGreaterEqual(top["local_frac"], float(p) - runner.Y_TOL)
            lost = 0
            for sp in self.SPECS:
                r = runner.run_one((scn, sp, 2, b0, acts))
                self.assertEqual(json.dumps(r, sort_keys=True, default=str), json.dumps(runner.run_one((scn, sp, 2, b0, acts)), sort_keys=True, default=str))
                lost += r["n_link_loss"]
                if r["local_frac"] >= float(p) - runner.Y_TOL:
                    self.assertGreaterEqual(top["n_ok"], r["n_ok"], sp)
            self.assertGreater(lost, 0)
        beats, load, chan = runner._traces(self.k2, 2)
        s = sim.Sim(self.m, beats, load, chan, sim.Config(seed=2, battery_uJ=b0), P.DPP(100.0, Fraction(1, 4)))
        r = s.run()
        self.assertLessEqual(abs((b0 - s.b) - r.energy_uJ) / r.energy_uJ, 1e-9)
        self.assertLessEqual(abs(sum(r.time_ledger.values()) - r.t_end_ms) / r.t_end_ms, 1e-9)

    def test_oracle_table_matches_simulation(self):
        """Bảng của Oracle khớp bộ mô phỏng cả khi mất kết nối: cùng số nhịp đúng hạn, năng lượng lệch ≤ 2 %."""
        scn = replace(self.k2, phi=0.0)
        acts, _ = runner.action_set(self.m, scn)
        tr = runner._traces(scn, 2)
        cfg = sim.Config(seed=2, p=scn.p, battery_uJ=1e12, actions=acts)
        tab = oracle.Table(self.m, *tr, cfg)
        self.assertGreater(len(tr[2].losses), 0)
        for mu in (0.0, 0.1, 10.0):
            pl = max((q for q in [tab.solve(oracle.np.full(len(tab.first), mu), 0.25, 1e12)]), key=oracle.rank)
            r = sim.Sim(self.m, *tr, cfg, oracle.OraclePolicy(pl, tab.t_min)).run()
            self.assertLessEqual(abs(pl.cum_E[-1] - r.energy_uJ) / r.energy_uJ, 0.02, mu)
            self.assertLessEqual(abs(pl.n_ok - r.n_ok), 5, mu)

    def test_k1_property(self):
        acts, _ = runner.action_set(self.m, runner.Scenario())
        good = runner.load_property((runner.Scenario(n_beats=1500), 1, acts))
        self.assertTrue(good["ok"] and good["q_max"] >= 8 and good["n_s0_late"] >= 1, good)
        self.assertFalse(runner.load_property((runner.Scenario(n_beats=1500, phi=0.0), 1, acts))["ok"])


if __name__ == "__main__":
    unittest.main()
