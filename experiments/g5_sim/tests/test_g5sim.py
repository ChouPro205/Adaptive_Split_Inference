"""Test của bộ mô phỏng G5 trên LUT GIẢ (protocol §16: S1–S5, S8, S10, S11 và kiểm phụ trợ).

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import sys
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
REPO = G5.parents[1]
sys.path.insert(0, str(G5))

from g5sim import lut, policies as P, rng, sim, traces  # noqa: E402
from g5sim.edge import Edge  # noqa: E402
from g5sim.predict import EdgeView  # noqa: E402

FAKE = G5 / "fake" / "lut_fake_r0.json"


def _w9():
    spec = importlib.util.spec_from_file_location("week9_common", REPO / "device" / "scripts" / "week9_common.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["week9_common"] = mod                     # dataclass cần module đã đăng ký
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.N = 1500
        cls.beats = traces.synthetic_beats(7, cls.N)
        H = cls.beats.t_ms[-1] + 10_000
        cls.load = traces.lburst_load(7, H, cls.m.t_svc_nominal())
        cls.chan = traces.static_channel()
        cls.p = Fraction(1, 4)
        ref = cls.simulate(P.StaticMix("s0-raw", "base", cls.p, "ref"))
        cls.b0 = 1.0 * ref.energy_uJ                          # κ = 1 (§7.1)

    @classmethod
    def simulate(cls, pol, battery=math.inf, p=None, seed=7, chan=None, keep=False):
        cfg = sim.Config(seed=seed, p=cls.p if p is None else p, battery_uJ=battery, keep_beats=keep)
        return sim.Sim(cls.m, cls.beats, cls.load, chan or cls.chan, cfg, pol).run()


class TestRng(unittest.TestCase):
    def test_splitmix_matches_week9_common(self):
        w9 = _w9()
        s1 = s2 = 20261103
        for _ in range(100):
            s1, x1 = rng.splitmix64(s1)
            s2, x2 = w9._splitmix64(s2)
            self.assertEqual(x1, x2)

    def test_shuffle_is_permutation_and_deterministic(self):
        a = rng.Stream(5, "x").shuffle(list(range(50)))
        b = rng.Stream(5, "x").shuffle(list(range(50)))
        self.assertEqual(a, b)
        self.assertEqual(sorted(a), list(range(50)))
        self.assertNotEqual(a, rng.Stream(6, "x").shuffle(list(range(50))))


class TestLut(unittest.TestCase):
    def test_fake_lut_passes_i3_checker(self):
        m = lut.load(FAKE)                                    # load() chạy bộ kiểm I3
        self.assertEqual(m.lut_id, "fake-dev-r0")

    def test_frame_curve_interpolates_and_extrapolates(self):
        m = lut.load(FAKE)
        lo, hi = m.M(436, "base"), m.M(1024, "base")
        self.assertLess(lo, m.M(700, "base"))
        self.assertLess(m.M(700, "base"), hi)
        self.assertGreater(m.M(5824 + 68 + 192, "base"), m.M(4096, "base"))   # kéo dài đoạn cuối

    def test_C_direct_equals_lut_at_nominal_frame(self):
        m = lut.load(FAKE)
        self.assertAlmostEqual(m.C("s2-int8", "base"), m.get("E_comm_uJ", "s2-int8", "base"))

    def test_C_method2_uses_eps_a(self):
        m = lut.load(FAKE)
        a = "s2-int8"
        eps = m.get("E_comm_uJ", a, "base") - m.M(m.actions[a].frame_B, "base")
        self.assertAlmostEqual(m.C(a, "k100"), m.M(m.actions[a].frame_B, "k100") + eps)

    def test_E_dev_interpolates_between_off_and_base(self):
        m = lut.load(FAKE)
        a = "s10-fp32"
        e_off, e_on = m.E_dev(a, "off"), m.E_dev(a, "base")
        self.assertTrue(e_off < m.E_dev(a, "k30") < e_on)


class TestEdge(unittest.TestCase):
    def test_fifo_against_brute_force(self):
        load = traces.lburst_load(3, 60_000, 40.0, phi=0.5)
        e = Edge(load, 40.0)
        reqs = [(5_000.0 + 2_000.0 * i, f"s{i % 3}") for i in range(20)]
        got = [e.submit(t, x, 30.0, 6.0) for t, x in reqs]
        jobs = sorted([(a, s, "bg") for a, s in zip(load.arrival_ms, load.service_ms) if a <= reqs[-1][0]]
                      + [(t, None, x) for t, x in reqs])
        free, last, want = 0.0, "bg", []
        for a, svc, x in jobs:
            st = max(free, a)
            if x == "bg":
                free, last = st + svc, "bg"
            else:
                sw = 6.0 if last != x else 0.0
                free, last = st + sw + 30.0, x
                want.append((st, sw, free))
        for g, w in zip(got, want):
            for u, v in zip(g, w):
                self.assertAlmostEqual(u, v, places=9)

    def test_snapshot_counts_waiting_jobs(self):
        load = traces.LoadTrace([0.0, 1.0, 2.0, 3.0], [100.0] * 4)
        e = Edge(load, 100.0)
        q, busy, _ = e.snapshot(50.0)
        self.assertEqual((q, busy), (3, True))                # 1 job đang chạy, 3 job chờ
        q, busy, _ = e.snapshot(450.0)
        self.assertEqual((q, busy), (0, False))


class TestS(Base):
    def test_S1_zero_queues_is_argmin_T_on_F(self):
        p0 = Fraction(0)
        a = self.simulate(P.DPP(1.0, p0, fixed_radio="base", z_zero=True), p=p0, keep=True)
        b = self.simulate(P.Neurosurgeon("base", p0, "T"), p=p0, keep=True)
        self.assertEqual([x[1] for x in a.beats], [x[1] for x in b.beats])

    def test_S2_tiny_V_is_argmin_E_on_F(self):
        pol = P.DPP(1e-9, self.p, fixed_radio="base")
        s = sim.Sim(self.m, self.beats, self.load, self.chan, sim.Config(seed=7, p=self.p), pol)
        s.run()
        pol.Eb = 1000.0
        ctx = sim.Ctx(0, 0.0, 0.0, 0.0, "base", s._usable["base"], EdgeView(2.0, True, 40.0, 0.0), 800.0, 1.0,
                      1e6, 1e6, 100, 500.0)
        f_empty, opts = pol._options(ctx.allowed, "base", ctx, 0.0)
        a = pol._argmin(opts, 5.0, 0.0, pol._inv_budget())[0]
        te = {x: s.pred.T_E(x, "base", 0.0, ctx.ev, 800.0, 1.0) for x in ctx.allowed}
        want = min((x for x in ctx.allowed if te[x][0] <= 500.0), key=lambda x: te[x][1])
        self.assertFalse(f_empty)
        self.assertEqual(a, want)

    def test_S3_energy_and_time_conservation(self):
        for pol in (P.DPP(1.0, self.p), P.DeviceOnly(), P.Neurosurgeon("k30", self.p, "E")):
            s = sim.Sim(self.m, self.beats, self.load, self.chan, sim.Config(seed=7, p=self.p, battery_uJ=self.b0), pol)
            r = s.run()
            self.assertLessEqual(abs((self.b0 - s.b) - r.energy_uJ) / r.energy_uJ, 1e-9)
            self.assertLessEqual(abs(sum(r.time_ledger.values()) - r.t_end_ms) / r.t_end_ms, 1e-9, pol.name)

    def test_S3_matches_protocol_formula_without_overlap(self):
        """Một nhịp s0 ở base, edge rỗng: năng lượng cả nhịp = E_ctrl + E_dev + C + P_conn·(thời gian ngoài cửa sổ)."""
        beats = traces.BeatTrace([1000.0])
        load = traces.LoadTrace([], [])
        r = sim.Sim(self.m, beats, load, self.chan, sim.Config(seed=1, p=Fraction(0)),
                    P.StaticMix("s0-raw", "base", Fraction(0))).run()
        m = self.m
        t_win = m.t_ctrl() + m.t_dev("s0-raw")
        T = m.t_tx("s0-raw", "base") + m.t_edge("s0-raw") + m.t_switch() + m.t_air("s0-raw", "base")
        want = (m.E_ctrl() + m.E_dev("s0-raw", "base") + m.C("s0-raw", "base") + m.delta_w() * m.t_switch()
                + m.P_base("base") * (r.t_end_ms - t_win))
        self.assertAlmostEqual(r.t_end_ms, 1000.0 + t_win + T, places=6)
        self.assertAlmostEqual(r.energy_uJ, want, places=6)

    def test_S4_virtual_queue_bound(self):
        pol = P.DPP(1.0, self.p)
        r = self.simulate(pol, battery=self.b0)
        sends = r.n_srv - r.n_local
        self.assertLessEqual(sends / r.n_srv - (1 - float(self.p)), r.q_y_end / r.n_srv + 1e-12)

    def test_S5_deterministic(self):
        def digest(r):
            d = json.dumps([r.n_ok, r.energy_uJ, r.action_counts, r.radio_beats, r.beats], sort_keys=True)
            return hashlib.sha256(d.encode()).hexdigest()
        a = self.simulate(P.DPP(1.0, self.p), battery=self.b0, keep=True)
        b = self.simulate(P.DPP(1.0, self.p), battery=self.b0, keep=True)
        self.assertEqual(digest(a), digest(b))

    def test_S8_float32_matches_float64(self):
        a = self.simulate(P.DPP(1.0, self.p), battery=self.b0, keep=True)
        b = self.simulate(P.DPP(1.0, self.p, float32=True), battery=self.b0, keep=True)
        same = sum(x[1] == y[1] for x, y in zip(a.beats, b.beats))
        self.assertGreaterEqual(same / max(len(a.beats), 1), 0.999)

    def test_S10_local_fraction(self):
        for pol in (P.DPP(1.0, self.p), P.DeviceOnly(), P.StaticMix("s0-raw", "base", self.p),
                    P.Neurosurgeon("base", self.p, "E"), P.Heuristic("s0-raw", "base", self.p)):
            r = self.simulate(pol)
            self.assertGreaterEqual(r.local_frac, float(self.p) - 0.005, pol.name)

    def test_S11_generator_exact(self):
        for r in (Fraction(0), Fraction(1, 10), Fraction(1, 4), Fraction(1, 3), Fraction(7, 20), Fraction(1)):
            g = P.LocalGen(r)
            k = 0
            for n in range(1, 2001):
                k += g.is_local(n - 1)
                self.assertEqual(k, math.floor(n * r))

    def test_r_grid(self):
        self.assertEqual(P.r_grid(Fraction(1, 4))[:2], [Fraction(1, 4), Fraction(3, 10)])
        self.assertEqual(P.r_grid(Fraction(1, 4))[-1], 1)
        self.assertEqual(P.r_grid(Fraction(3, 10))[-1], 1)


class TestBehaviour(Base):
    def test_battery_death_stops_service(self):
        r = self.simulate(P.DeviceOnly(), battery=self.b0 * 0.2)
        self.assertIsNotNone(r.died_at_ms)
        self.assertLess(r.n_srv, self.N)

    def test_bad_channel_costs_more(self):
        ge = traces.gilbert_elliott(7, self.beats.t_ms[-1] + 10_000)
        a = self.simulate(P.StaticMix("s0-raw", "base", self.p))
        b = self.simulate(P.StaticMix("s0-raw", "base", self.p), chan=ge)
        self.assertGreater(b.energy_uJ, a.energy_uJ)

    def test_phy_failure_counted(self):
        pol = P.DPP(1.0, self.p)
        s = sim.Sim(self.m, self.beats, self.load, self.chan, sim.Config(seed=7, p=self.p, p_fail=1.0), pol)
        s.run()
        s.radio = "m1"
        s.conn_hist = [[0.0, None, "m1"]]
        s._change_radio("base", s.t_acc)
        self.assertEqual(s.radio, "m1")                       # giữ nguyên cả trạng thái cũ
        self.assertGreaterEqual(s.res.n_phy_fail, 1)
        self.assertEqual([k for _, k in s.trans], ["m1"])      # trả E_sw rồi về P_conn của trạng thái cũ
        self.assertEqual(s.pkey, "sw:base")

    def _idle_sim(self, radio="base"):
        s = sim.Sim(self.m, traces.BeatTrace([]), traces.LoadTrace([], []), self.chan, sim.Config(seed=3, p=self.p),
                    P.StaticMix("s0-raw", radio, self.p))
        s.run()
        return s

    def _epoch_at(self, cur, delta_bar, all_local=True, W=50, law="v2"):
        """Gọi DPP.epoch ở trạng thái `cur` với dự báo ấn định trước: k100 rẻ nhất, toàn s10 hay không."""
        pol = P.DPP(1.0, self.p, law=law)
        s = sim.Sim(self.m, traces.BeatTrace([]), traces.LoadTrace([], []), self.chan,
                    sim.Config(seed=3, p=self.p, W=W), pol)
        s.run()
        pol._forecast = lambda c, ctx: (1000.0 if c == "k100" else 9000.0, 0.0, all_local)
        ctx = sim.Ctx(W, 0.0, 0.0, 0.0, cur, s._usable[cur], EdgeView(), delta_bar, 1.0, math.inf, math.inf, 100, 500.0)
        return pol.epoch(ctx)

    def test_off_is_kept_when_next_epoch_is_all_local(self):
        gap = self.m.P_base("k100") - self.m.P_base("off")
        thr = self.m.E_link() / (50 * gap)                      # Δ̄ hòa vốn của luật VÀO `off`
        self.assertEqual(self._epoch_at("k100", 1.01 * thr), "off")
        self.assertEqual(self._epoch_at("k100", 0.99 * thr), "k100")
        for d in (0.5 * thr, 0.99 * thr, 1.01 * thr):           # đang `off` thì ở lại, không xét lại ngưỡng (§8.3)
            self.assertEqual(self._epoch_at("off", d), "off")
            self.assertEqual(self._epoch_at("off", d, all_local=False), "k100")

    def test_v21_off_threshold_counts_forced_local_beats(self):
        """v2.1 §8.3: vế phải = E_link + E_sw(off) + E_sw(c') + n_link·(Ê(s10) − Ê rẻ nhất), viết lại độc lập với `_off_cost`."""
        m, tr = self.m, self._idle_sim().pred
        gap = m.P_base("k100") - m.P_base("off")

        def gain_minus_cost(d, W):
            free = EdgeView(0.0, False, m.t_svc_nominal(), 0.0)
            e = {a: tr.T_E(a, "k100", 0.0, free, d) for a in m.actions if m.usable(a, "k100")}
            extra = e["s10-fp32"][1] - min(x[1] for x in e.values() if x[0] <= 500.0)
            n = math.ceil((m.t_link() + m.t_sw("k100")) / d)
            return W * d * gap - (m.E_link() + m.E_sw("off") + m.E_sw("k100") + n * extra)
        seen = set()
        for d in (400.0, 700.0, 800.0, 1000.0, 1500.0):
            for W in (50, 80, 120, 200, 400):
                want = "off" if gain_minus_cost(d, W) > 0 else "k100"
                self.assertEqual(self._epoch_at("k100", d, W=W, law="v2.1"), want, (d, W))
                seen.add(want)
                self.assertEqual(self._epoch_at("off", d, W=W, law="v2.1"), "off")                     # ở lại: không xét ngưỡng
                self.assertEqual(self._epoch_at("off", d, all_local=False, W=W, law="v2.1"), "k100")
        self.assertEqual(seen, {"off", "k100"})
        self.assertEqual(self._epoch_at("k100", 800.0), "off")                  # luật v2 vào `off` ở điểm mà v2.1 không vào
        self.assertEqual(self._epoch_at("k100", 800.0, law="v2.1"), "k100")

    def test_forecast_switch_cost_matches_ledger(self):
        pol = P.DPP(1.0, self.p)
        pol.bind(self._idle_sim())
        for cur, target in (("off", "base"), ("off", "k100"), ("off", "m1"), ("base", "k100"), ("k100", "base")):
            s = self._idle_sim("base" if cur == "off" else cur)
            if cur == "off":
                s._change_radio("off", 0.0)
            t0 = 60_000.0
            s._accrue(t0)
            e0 = sum(s.res.ledger.values())
            free = s._change_radio(target, t0)
            s._accrue(s.link_done if cur == "off" else free)
            self.assertAlmostEqual(sum(s.res.ledger.values()) - e0, pol._switch_cost(cur, target), places=6,
                                   msg=f"{cur} -> {target}")
        self.assertEqual(pol._switch_cost("base", "base"), 0.0)

    def test_delta_bar_starts_at_nominal(self):
        seen = {}
        for first in (150.0, 800.0, 3500.0):
            class Spy(P.DeviceOnly):
                def choose(self, ctx):
                    seen.setdefault(first, []).append(ctx.delta_bar)
                    return super().choose(ctx)
            beats = traces.BeatTrace([first, first + 700.0, first + 1500.0])
            sim.Sim(self.m, beats, traces.LoadTrace([], []), self.chan, sim.Config(seed=3, p=self.p), Spy()).run()
        for v in seen.values():
            self.assertEqual(v[0], 800.0)
            self.assertAlmostEqual(v[1], 0.7 * 800.0 + 0.3 * 700.0)
            self.assertEqual(v, seen[800.0])

    def test_reconnect_pays_switch_when_target_is_not_base(self):
        for target in ("base", "k100"):
            s = self._idle_sim()
            s._change_radio("off", 0.0)
            t0 = 60_000.0
            s._change_radio(target, t0)
            extra = 0.0 if target == "base" else self.m.t_sw(target)
            self.assertEqual(s.link_done, t0 + self.m.t_link() + extra)
            e0 = sum(s.res.ledger.values())
            s._accrue(s.link_done)
            want = self.m.E_link() + (0.0 if target == "base" else self.m.E_sw(target))
            self.assertAlmostEqual(sum(s.res.ledger.values()) - e0, want, places=6)
            self.assertEqual(s._usable["connecting"], s._usable["off"])
            self.assertEqual(s.res.n_phy_requests, 0)

    def test_status_age_counts_from_reception_and_is_held_when_off(self):
        s = self._idle_sim()
        rad = self.m.radios["base"]
        now = 10_400.0
        recv, gen, _ = s._last_periodic(now)
        self.assertEqual(gen, 10_000.0)
        self.assertTrue(gen <= recv <= gen + (rad.latency + 1) * rad.k_ms)
        self.assertEqual(s._edge_view(now).age_ms, now - recv)
        s._change_radio("off", now)
        self.assertEqual(s._last_periodic(25_000.0)[:2], (recv, gen))
        self.assertEqual(s._edge_view(25_000.0).age_ms, 25_000.0 - recv)
        s._set_connected("base", 30_100.0)                      # kết nối lại, gói mới đầu tiên tạo lúc 30 500
        self.assertEqual(s._last_periodic(30_400.0)[1], gen)
        self.assertEqual(s._last_periodic(30_900.0)[1], 30_500.0)

    def test_status_packet_cut_by_disconnect_is_dropped(self):
        s = self._idle_sim()
        recv, gen, _ = s._last_periodic(10_400.0)
        s._change_radio("off", (gen + recv) / 2)
        self.assertEqual(s._last_periodic(20_000.0)[1], gen - 500.0)

    def test_status_survives_radio_change_while_connected(self):
        s = self._idle_sim()
        s._change_radio("k100", 10_250.0)
        self.assertEqual(s._last_periodic(10_300.0)[1], 10_000.0)


class TestV21(Base):
    """Các sửa đổi của protocol v2.1."""

    def run_capped(self, pol, p, battery, chan=None):
        r = self.simulate(pol, battery=battery, p=p, keep=True, chan=chan)
        local = 0
        for n, (_, a, _, _) in enumerate(r.beats, 1):
            local += a == "s10-fp32"
            self.assertGreaterEqual(local, math.floor(n * p), (pol.name, p, n))
        return r

    def test_y_holds_after_every_beat(self):
        """Y đúng ở mọi tiền tố, nên đúng cả khi hết pin giữa lượt; với V rất lớn, pin rất thiếu và kênh xấu."""
        ge = traces.gilbert_elliott(7, self.beats.t_ms[-1] + 10_000)
        for p in (Fraction(1, 10), Fraction(1, 4), Fraction(1, 3), Fraction(1, 2), Fraction(3, 4), Fraction(1)):
            for V in (0.01, 1e4):
                r = self.run_capped(P.DPP(V, p), p, 0.5 * self.b0, ge)
                self.assertIsNotNone(r.died_at_ms)
            self.run_capped(P.GreedyCount("k100", p), p, 0.5 * self.b0)
        old = self.simulate(P.DPP(1e4, Fraction(3, 4), law="v2"), battery=0.5 * self.b0, p=Fraction(3, 4))
        self.assertLess(old.local_frac, 0.745)                                  # luật v2 trượt Y ở đây

    def test_guard_equals_generator_when_nothing_else_forces_local(self):
        """Edge rảnh, V rất lớn, pin vô hạn: DPP và luật có bộ đếm gửi đúng những nhịp mà G(p) gửi."""
        empty = traces.LoadTrace([], [])
        for p in (Fraction(0), Fraction(1, 4), Fraction(1, 3), Fraction(3, 4)):
            gen = P.LocalGen(p)
            for pol in (P.DPP(1e6, p, fixed_radio="base", z_zero=True), P.GreedyCount("base", p)):
                r = sim.Sim(self.m, self.beats, empty, self.chan, sim.Config(seed=7, p=p, keep_beats=True), pol).run()
                self.assertEqual([b[1] == "s10-fp32" for b in r.beats], [gen.is_local(n) for n in range(r.n_srv)], (pol.name, p))
                self.assertEqual(r.n_y_guard, r.n_local)

    def test_guard_is_inactive_at_p_zero_and_for_law_v2(self):
        self.assertEqual(self.simulate(P.DPP(1.0, Fraction(0)), p=Fraction(0)).n_y_guard, 0)
        self.assertEqual(self.simulate(P.DPP(1.0, Fraction(3, 4), law="v2"), p=Fraction(3, 4)).n_y_guard, 0)
        with self.assertRaises(ValueError):
            P.DPP(1.0, self.p, law="v3")

    def test_budget_when_gauge_reads_zero(self):
        for law, want in (("v2", 0.0), ("v2.1", 0.005 * 1e6 / 40), ("v2.5", 0.005 * 1e6 / 2)):      # v2.5: H = Δ̄₀, n = 100 → N_rem = 2
            pol = P.DPP(1.0, self.p, law=law)
            s = sim.Sim(self.m, traces.BeatTrace([]), traces.LoadTrace([], []), self.chan, sim.Config(seed=1, p=self.p, battery_uJ=1e6), pol)
            s.run()
            pol._refresh_budget(sim.Ctx(100, 0.0, 0.0, 0.0, "base", s._usable["base"], EdgeView(), 800.0, 1.0, 0.0, 1e6, 40, 500.0))
            self.assertAlmostEqual(pol.Eb, want)

    def test_greedy_count_is_argmin_energy_on_F(self):
        s = sim.Sim(self.m, self.beats, self.load, self.chan, sim.Config(seed=7, p=self.p), pol := P.GreedyCount("base", self.p))
        s.run()
        for q, n_local in ((0.0, 50), (4.0, 50), (12.0, 50), (0.0, 0)):
            pol.n_srv, pol.n_local = 100, n_local
            ctx = sim.Ctx(100, 0.0, 0.0, 0.0, "base", s._usable["base"], EdgeView(q, False, 40.0, 0.0), 800.0, 1.0, 1e6, 1e6, 100, 500.0)
            te = {a: s.pred.T_E(a, "base", 0.0, ctx.ev, 800.0, 1.0) for a in ctx.allowed if n_local or a == "s10-fp32"}
            self.assertEqual(pol.choose(ctx)[0], min((a for a in te if te[a][0] <= 500.0), key=lambda a: te[a][1]))

    def test_S8_float32_with_guard(self):
        for p in (Fraction(1, 4), Fraction(3, 4)):
            a = self.simulate(P.DPP(100.0, p), battery=self.b0, p=p, keep=True)
            b = self.simulate(P.DPP(100.0, p, float32=True), battery=self.b0, p=p, keep=True)
            same = sum(x[1] == y[1] for x, y in zip(a.beats, b.beats))
            self.assertGreaterEqual(same / len(a.beats), 0.999)


if __name__ == "__main__":
    unittest.main()
