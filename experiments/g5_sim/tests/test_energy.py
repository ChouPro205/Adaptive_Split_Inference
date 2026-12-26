"""Test phần lấy mẫu lại năng lượng thật (`g5sim.energy`, protocol v2 §5.3, v2.4 H1–H9, S23–S26) trên LUT và chu kỳ GIẢ, và bộ chu kỳ đo thật.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import copy
import json
import math
import sys
import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

import make_energy_cycles as mk  # noqa: E402
import run_eval  # noqa: E402
from g5sim import energy, holter, holter_oracle, lut, oracle, runner, sim  # noqa: E402
from g5sim import evaluate as ev  # noqa: E402
from g5sim import policies as P  # noqa: E402
from g5sim.rng import hash_uniform  # noqa: E402
from tests.test_evaluate import selection  # noqa: E402
from tests.test_oracle import Spy  # noqa: E402

FAKE, FAKE_CY = G5 / "fake" / "lut_fake_r0.json", G5 / "fake" / "cycles_fake_r0.json"
REAL = G5 / "cycles" / "early-r0.json"
Q = Fraction(1, 4)
K1 = runner.Scenario(n_beats=600, energy="fake-r0")
K5 = runner.Scenario(name="K5", n_beats=500, holter=True, D=10_000.0, energy="fake-r0")


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.cy = energy.Cycles.load(FAKE_CY)
        cls.pool = runner.Pool(FAKE, workers=0, cycles=FAKE_CY)
        cls.acts, _ = runner.action_set(cls.m, K1)

    def go(self, pol, seed=1, scn=K1, battery=math.inf, cycles=True):
        cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=battery, actions=self.acts, keep_beats=True)
        s = (holter.HolterSim if scn.holter else sim.Sim)(self.m, *runner._traces(scn, seed), cfg, pol, self.cy if cycles else None)
        return s, s.run()

    def true(self, seed=1):
        return energy.SeedEnergy(self.cy, self.m, seed, self.m.t_ctrl())


class TestDraws(Base):
    def test_draws_equal_scalar_hash(self):
        for name, n0, n1, k in (("cycle:x", 0, 50, 7), ("cycle:s0-raw|base", 1000, 1100, 50)):
            want = [int(hash_uniform(3, name, n) * k) for n in range(n0, n1)]
            self.assertEqual(energy.draws(3, name, n0, n1, k).tolist(), want)

    def test_session_is_fixed_in_a_run_and_varies_over_seeds(self):
        t = self.true()
        first = {(a, c): t.win(a, c, 0) for a, c in (("s0-raw", "base"), ("s10-fp32", "off"))}
        for n in (5000, 3, 9000):                                            # gọi lộn xộn, vượt cỡ khối: giá trị cũ không đổi
            t.win("s0-raw", "base", n)
        self.assertEqual(first, {k: t.win(*k, 0) for k in first})
        self.assertEqual({k: v for k, v in t.sessions.items() if k == "s0-raw|base"}, {"s0-raw|base": t.sessions["s0-raw|base"]})
        got = set()
        for seed in range(1, 11):
            t = self.true(seed)
            t.win("s0-raw", "base", 0)
            got.add(t.sessions["s0-raw|base"])
        self.assertEqual(got, set(self.cy.cells["s0-raw|base"]))

    def test_measured_cell_returns_the_drawn_cycle(self):
        """Ô đo trực tiếp: LUT + phần lệch là đúng một chu kỳ của phiên đã gán, và E_dev, C cùng một chu kỳ."""
        for seed in (1, 2, 3):
            t = self.true(seed)
            a, c = "s0-raw", "base"
            t_win = self.m.t_ctrl() + self.m.t_dev(a)
            for n in (0, 17, 400):
                e = self.m.E_dev(a, c) + t.win(a, c, n) + (t.P(c) - self.m.P_base(c)) * t_win
                x = self.m.C(a, c) + t.comm(a, c, n)
                v = self.cy.cells[f"{a}|{c}"][t.sessions[f"{a}|{c}"]]
                i = int(np.argmin(np.abs(np.array(v["E_dev"]) - e)))
                self.assertAlmostEqual(v["E_dev"][i], e, delta=1e-4 * e)
                self.assertAlmostEqual(v["C"][i], x, delta=1e-4 * x)

    def test_expected_shift_is_zero(self):
        """S25: kỳ vọng theo phiên rồi theo chu kỳ bằng 0, trên từng ô và qua nhiều seed."""
        for key, cell in self.cy.cells.items():
            for what in ("E_dev", "C"):
                xs = energy.part(cell, what)
                if xs:
                    p = energy.pooled(xs)
                    self.assertAlmostEqual(sum(np.mean(np.array(v) - p) for v in xs.values()) / p, 0.0, places=12, msg=key)
        mean = np.mean([self.true(s).array("comm", "s2-int8", "k100", 400).mean() for s in range(1000, 1300)])
        self.assertLess(abs(mean) / self.m.C("s2-int8", "k100"), 0.01)

    def test_source_rules(self):
        src = lambda a, c, w: self.cy.source(self.m, a, c, w)                                      # noqa: E731
        self.assertEqual([src("s0-rice", "k100", "C"), src("s0-s0c", "base", "C"), src("s2-int8", "k30", "C"), src("s10-fp32", "off", "E_dev"), src("s2-int8", "L4", "E_dev")],
                         ["s0-raw|base", "s0-raw|base", "s2-int8|base", "s10-fp32|off", "s2-int8|base"])
        only_on = energy.Cycles({**self.cy.doc, "cells": {k: v for k, v in self.cy.cells.items() if not k.endswith("|off")}})
        with self.assertRaisesRegex(energy.EnergyError, "off"):                                    # không lấy chu kỳ radio bật thay cho `off`
            only_on.source(self.m, "s10-fp32", "off", "E_dev")


class TestSim(Base):
    def test_fixed_policy_sees_no_difference(self):
        """S26: cùng hành động, cùng Ê, cùng độ trễ; chỉ năng lượng thật khác."""
        for scn, make in ((K1, lambda: P.StaticMix("s0-raw", "k30", Q)), (K1, lambda: P.StaticMix("s2-int8", "base", Q)),
                          (K5, lambda: holter.HolterStatic("s0-raw", "k100", Q, 4))):
            _, a = self.go(make(), scn=scn, battery=1e6 if scn.holter else math.inf, cycles=False)
            _, b = self.go(make(), scn=scn, battery=1e6 if scn.holter else math.inf)
            k = min(len(a.T_ms), len(b.T_ms))
            self.assertGreater(k, 100)
            self.assertEqual((a.T_ms[:k], a.beats[:k]), (b.T_ms[:k], b.beats[:k]))
            if not scn.holter:
                self.assertEqual((a.energy_hat_uJ, a.time_ledger), (b.energy_hat_uJ, b.time_ledger))
                self.assertNotEqual(a.energy_uJ, b.energy_uJ)
                self.assertLess(abs(b.energy_uJ / a.energy_uJ - 1), 0.12)

    def test_energy_books_match_hand_sum(self):
        """Năng lượng của một chính sách cố định đúng bằng tổng tính tay từ chu kỳ được rút."""
        s, r = self.go(P.StaticMix("s0-raw", "base", Fraction(0)))
        t, n = self.true(), r.n_srv
        self.assertEqual(r.n_local, 0)
        e_win = s._win_terms("s0-raw", "base")[1]
        win = n * e_win + math.fsum(t.win("s0-raw", "base", i) for i in range(n))
        comm = n * self.m.C("s0-raw", "base") + math.fsum(t.comm("s0-raw", "base", i) for i in range(n))
        self.assertAlmostEqual(r.ledger["window"], win, delta=1e-6 * abs(win))
        self.assertAlmostEqual(r.ledger["comm"], comm, delta=1e-6 * comm)
        self.assertAlmostEqual(r.ledger["base:base"], t.P("base") * r.time_ledger["base"], delta=1e-6 * r.ledger["base:base"])

    def test_peek_equals_run(self):
        """S24: Oracle hỏi trước ra đúng thời điểm xong và năng lượng của lượt chạy thật."""
        s, r = self.go(Spy("s0-raw", "base", Q))
        self.assertEqual([round(T, 9) for T, _ in s.policy.seen], [round(T, 9) for T in r.T_ms])
        spent = r.ledger["window"] + r.ledger["comm"] + r.ledger["wait_q"]
        self.assertAlmostEqual(math.fsum(e for _, e in s.policy.seen), spent, delta=1e-9 * spent)

    def test_conservation_and_determinism(self):
        for scn, make in ((K1, lambda: P.DPP(100.0, p=Q)), (K5, lambda: holter.HolterAdaptive(Q, block=100))):
            b0 = runner.batteries(self.pool, scn, [2], self.acts)[2]
            s, r = self.go(make(), 2, scn, b0)
            self.assertAlmostEqual(math.fsum(r.ledger.values()), b0 - s.b, delta=1e-9 * b0)
            _, r2 = self.go(make(), 2, scn, b0)
            self.assertEqual((r.energy_uJ, r.n_ok, r.beats), (r2.energy_uJ, r2.n_ok, r2.beats))

    def test_dpp_sees_true_energy_only_through_the_gauge(self):
        """Pin vô hạn thì fuel gauge không nói gì: DPP phải chọn y hệt lúc không có chu kỳ đo."""
        _, a = self.go(P.DPP(100.0, p=Q), cycles=False)
        _, b = self.go(P.DPP(100.0, p=Q))
        self.assertEqual((a.beats, a.energy_hat_uJ, a.n_radio_changes), (b.beats, b.energy_hat_uJ, b.n_radio_changes))
        self.assertNotEqual(a.energy_uJ, b.energy_uJ)

    def test_oracle_uses_true_energy_and_stays_on_top(self):
        for scn, mod, make in ((K1, oracle, lambda: P.DPP(100.0, p=Q)), (K5, holter_oracle, lambda: holter.HolterAdaptive(Q, block=100))):
            for seed in (1, 2):
                b0 = runner.batteries(self.pool, scn, [seed], self.acts)[seed]
                cfg = sim.Config(seed=seed, D=scn.D, p=scn.p, W=scn.W, K=scn.K, battery_uJ=b0, actions=self.acts)
                best, _ = mod.solve(self.m, *runner._traces(scn, seed), cfg, cycles=self.cy)
                _, r = self.go(make(), seed, scn, b0)
                self.assertGreaterEqual(best.n_ok, r.n_ok, (scn.name, seed))

    def test_battery_uses_the_true_energy_of_the_seed(self):
        a = runner.batteries(self.pool, K1, [1, 2], self.acts)
        b = runner.batteries(self.pool, replace(K1, energy="lut"), [1, 2], self.acts)
        self.assertNotEqual(a[1], b[1])
        self.assertLess(max(abs(a[s] / b[s] - 1) for s in a), 0.1)


class TestGates(Base):
    def test_check_rejects_other_lut_and_missing_cells(self):
        self.cy.check(self.m, self.acts)
        def broken(change):
            doc = copy.deepcopy(self.cy.doc)
            change(doc)
            energy.Cycles(doc).check(self.m, self.acts)
        def scale(xs, f):
            return {s: [x * f for x in v] for s, v in xs.items()}
        for change, pattern in ((lambda d: d["P"].update(k30=scale(d["P"]["k30"], 1.01)), "P\\(k30\\)"), (lambda d: d["P"].pop("k100"), "thiếu P"),
                                (lambda d: d["E_sw"].pop("k100"), "thiếu E_sw"), (lambda d: d.update(E_link=scale(d["E_link"], 1.01)), "E_link"),
                                (lambda d: d["cells"]["s0-raw|base"].update({s: {**v, "C": [x * 1.01 for x in v["C"]]} for s, v in d["cells"]["s0-raw|base"].items()}), "C\\(s0-raw"),
                                (lambda d: d["cells"].pop("s10-fp32|off"), "không có chu kỳ")):
            with self.assertRaisesRegex(energy.EnergyError, pattern):
                broken(change)
        with self.assertRaisesRegex(energy.EnergyError, "phiên rỗng"):
            broken(lambda d: d["cells"]["s0-raw|base"]["f1"].update(C=[1.0]))
        with self.assertRaisesRegex(energy.EnergyError, "schema"):
            energy.Cycles({**self.cy.doc, "schema": "x"})

    def test_scenario_needs_its_cycles(self):
        pool = runner.Pool(FAKE, workers=0)
        self.addCleanup(runner._init, str(FAKE), "DS1_val", None, str(FAKE_CY))
        with self.assertRaisesRegex(energy.EnergyError, "fake-r0"):
            runner.run_one((K1, ("device",), 1, math.inf, self.acts))
        with self.assertRaisesRegex(energy.EnergyError, "fake-r0"):
            runner.check_cycles(pool, self.m, K1, self.acts)

    def test_plan_binds_the_cycles(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sel.json"
            write = lambda scn, **kw: path.write_text(json.dumps(selection(self.m, scn, **kw)), encoding="utf-8")     # noqa: E731
            write(replace(K1, n_beats=300))
            with self.assertRaisesRegex(ev.PlanError, "bộ chu kỳ đo khác"):
                ev.make_plan([path], FAKE, "x", self.pool, False, (101,))
            ref = runner.cycles_ref(self.pool)
            write(replace(K1, n_beats=300), energy_cycles=ref)
            plan = json.loads(ev.dump(ev.make_plan([path], FAKE, "x", self.pool, False, (101,))))
            self.assertEqual(plan["energy_cycles"], {"name": "fake-r0", "sha256": self.cy.sha256})
            ev.verify_plan(plan, [path], self.m, None, ref)
            with self.assertRaisesRegex(ev.PlanError, "bộ chu kỳ đo khác"):
                ev.verify_plan(plan, [path], self.m, None, {**ref, "sha256": "0"})
            rows = ev.run_plan(plan, self.pool)
            self.assertEqual(ev.check_rows(rows, plan), [])

    def test_command_line_needs_cycles_for_a_real_lut(self):
        with tempfile.TemporaryDirectory() as d:
            doc = json.loads(FAKE.read_text(encoding="utf-8"))
            doc["lut_id"] = "g5-early-test"
            path = Path(d) / "lut.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            args = ["plan", "--lut", str(path), "--select", "x.json", "--plan", str(Path(d) / "p.json"), "--trace-set", str(G5 / "traces" / "early-r0.json"),
                    "--out-dir", str(Path(d) / "out")]
            self.assertEqual(run_eval.main(args), 2)


class TestMeasured(unittest.TestCase):
    """Bộ chu kỳ đo thật: dựng lại được từ file đã commit, và khớp các số đã công bố ở báo cáo tuần."""

    @classmethod
    def setUpClass(cls):
        cls.cy = energy.Cycles.load(REAL)

    def test_file_is_reproducible(self):
        self.assertEqual(mk.build(), json.loads(REAL.read_text(encoding="utf-8")))
        self.assertEqual(self.cy.name, "early-r0")

    def test_all_valid_sessions_and_cycles(self):
        for key, cell in self.cy.cells.items():
            a, c = key.split("|")
            self.assertEqual(len(cell), {"base": 5, "off": 6}[c], key)
            self.assertEqual({len(v["E_dev"]) for v in cell.values()}, {50}, key)
            self.assertEqual(all("C" in v for v in cell.values()), c == "base" and a != "s10-fp32", key)
        self.assertEqual(len(self.cy.cells), 22)
        self.assertNotIn("tx-8", {**self.cy.doc["P"], **self.cy.doc["E_sw"]})

    def test_values_match_weekly_reports(self):
        """Tuần 10 (B1, B2), µJ: E_dev,on s0 9,4, s2 718,6, s10 6542; C ở `base` s0 154, s2 783, s9 129. Tuần 9: s10 5238,4. H5: P k100 0,385 mW, RECONNECT 6,5 mJ."""
        def mean(key, what, names):
            return energy.pooled({s: v[what] for s, v in self.cy.cells[key].items() if s.startswith(names)})
        wk10, wk9 = ("B1-", "B2-"), ("B4-",)
        for key, what, names, want in (("s0-raw|base", "E_dev", wk10, 9.4), ("s2-int8|base", "E_dev", wk10, 718.6), ("s10-fp32|base", "E_dev", wk10, 6542.0),
                                       ("s0-raw|base", "C", wk10, 154.0), ("s2-int8|base", "C", wk10, 783.0), ("s9-int8|base", "C", wk10, 129.0),
                                       ("s10-fp32|off", "E_dev", wk9, 5238.4), ("s2-int8|off", "E_dev", wk9, 558.5)):
            self.assertAlmostEqual(mean(key, what, names) / want, 1.0, delta=0.006, msg=key)
        self.assertAlmostEqual(energy.pooled(self.cy.doc["P"]["k100"]), 0.385, places=3)
        self.assertAlmostEqual(energy.pooled(self.cy.doc["E_link"]) / 6500, 1.0, delta=0.01)


if __name__ == "__main__":
    unittest.main()
