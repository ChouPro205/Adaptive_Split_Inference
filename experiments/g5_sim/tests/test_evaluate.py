"""Test lượt eval 30 seed (`g5sim.evaluate`, `run_eval.py`) trên LUT GIẢ: khóa trước khi chạy, cùng trace và cùng pin, CSV đúng dạng.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import copy
import csv
import io
import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
G5 = HERE.parent
sys.path.insert(0, str(G5))

import run_eval  # noqa: E402
from g5sim import evaluate as ev  # noqa: E402
from g5sim import energy, lut, runner, sim  # noqa: E402

FAKE = G5 / "fake" / "lut_fake_r0.json"
FAKE_CYCLES = G5 / "fake" / "cycles_fake_r0.json"
SEEDS = (101, 102, 103)


def selection(model, scn=None, **over) -> dict:
    """Manifest như select_dev.py ghi, tham số đặt tay để test chạy nhanh."""
    scn = scn or runner.Scenario(n_beats=300)
    acts, _ = runner.action_set(model, scn)
    dpp = {"spec": ("dpp", 100.0, ()), "reason": "test"}
    doc = {"scenario": ev.jsonable({k: getattr(scn, k) for k in scn.__dataclass_fields__}), "lut_sha256": model.lut_sha256,
           "dev_seeds": list(runner.DEV_SEEDS), "actions": list(acts), "code_commit": "0" * 40, "dpp": dpp,
           "static_best": {"spec": ("static", "s0-raw", "k30", Fraction(3, 10))},
           "edge_only": {"spec": ("static", "s0-s0c", "base", Fraction(1, 4))},
           "neurosurgeon": {"spec": ("ns", "k30", "T")}, "neurosurgeon_e": {"spec": ("ns", "k30", "E")},
           "heuristic": {"spec": ("heur", "s0-s0c", "k30", Fraction(1, 4))}, "greedy_count": {"spec": ("gc", "k30")},
           "law_v2": {"dpp": {"spec": ("dpp", 100.0, runner.LAW_V2), "reason": "test"},
                      "no_radio_action": {"spec": ("dpp", 10.0, (("fixed_radio", "k30"), *runner.LAW_V2)), "reason": "test"}},
           "no_radio_action": {"spec": ("dpp", 10.0, (("fixed_radio", "k30"),)), "reason": "test"},
           "ablations": {role: {"spec": ("dpp", 10.0, ((flag, True),)), "meets_constraints_on_dev": role != "no-q", "reason": "test"}
                         for role, flag in runner.ABLATIONS}}
    doc.update(over)
    return ev.jsonable(doc)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = lut.load(FAKE)
        cls.pool = runner.Pool(FAKE, workers=0)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, doc, name="sel.json") -> Path:
        p = self.dir / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p

    def plan(self, doc=None, k3=False, seeds=SEEDS):
        self.sel = self.write(doc or selection(self.m))
        return json.loads(ev.dump(ev.make_plan([self.sel], FAKE, "x", self.pool, k3, seeds)))


class TestRun(Base):
    def test_rows_pairing_and_determinism(self):
        plan = self.plan()
        rows = ev.run_plan(plan, self.pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual(len(rows), len(ev.ROLES) * len(SEEDS))
        self.assertEqual({r["method"] for r in rows}, set(ev.ROLES))
        for s in SEEDS:                                                # cùng trace, cùng pin cho mọi phương pháp
            self.assertEqual(len({(r["n_arr"], r["b0_uJ"]) for r in rows if r["seed"] == s}), 1)
        self.assertEqual(ev.to_csv(rows), ev.to_csv(ev.run_plan(plan, self.pool)))

    def test_csv_is_what_g5_stats_reads(self):
        rows = list(csv.DictReader(io.StringIO(ev.to_csv(ev.run_plan(self.plan(), self.pool)))))
        self.assertEqual(tuple(rows[0])[:10], ev.KEY + ev.COUNTS)
        for r in rows:
            self.assertEqual((r["scenario"], r["s10_config"], r["p"]), ("K1", "s10-fp32", "0.25"))
            for c in ev.COUNTS:
                self.assertGreaterEqual(int(r[c]), 0)
            for c in r:
                if c not in ("scenario", "s10_config", "method", "p"):
                    float(r[c])                                        # cột thêm phải là số

    def test_row_equals_direct_simulation(self):
        plan = self.plan()
        rows = {(r["method"], r["seed"]): r for r in ev.run_plan(plan, self.pool)}
        cell = plan["cells"][0]
        scn, acts = ev.scenario_from(cell["scenario"]), tuple(cell["actions"])
        beats, load, chan = runner._traces(scn, 102)
        for role in ("DPP", "static-best", "neurosurgeon-e"):
            pol = runner.build_policy(ev.as_tuple(cell["specs"][role]), scn)
            b0 = rows[(role, 102)]["b0_uJ"]
            res = sim.Sim(self.m, beats, load, chan, sim.Config(seed=102, battery_uJ=b0, actions=acts), pol).run()
            r = rows[(role, 102)]
            self.assertEqual((r["n_ok"], r["n_late"], r["n_local"], r["energy_uJ"]), (res.n_ok, res.n_late, res.n_local, res.energy_uJ))
            f1 = {"s0-raw": self.m.macro_f1("s0-raw", "DPU") or self.m.macro_f1("s0-raw", "FP32"), "s10-fp32": self.m.macro_f1("s10-fp32", "FP32")}
            if role == "static-best":
                want = sum(f1[a] * c for a, c in res.action_counts.items()) / res.n_srv
                self.assertTrue(math.isclose(r["macro_F1_expected"], want, rel_tol=1e-12))

    def test_k3_changes_only_load(self):
        plan = self.plan(k3=True)
        self.assertEqual([c["scenario"]["name"] for c in plan["cells"]], ["K1", "K3-phi0.10", "K3-phi0.35"])
        self.assertEqual([c["scenario"]["phi"] for c in plan["cells"]], [0.2, 0.1, 0.35])
        self.assertEqual(plan["cells"][0]["specs"], plan["cells"][2]["specs"])
        self.assertEqual(len({c["traces"][0]["sha256"] for c in plan["cells"]}), 3)

    def test_s9_and_k2_cells(self):
        """Ô φ = 0 giữ tham số K1, chạy được cùng K2 (kênh mất) trong một kế hoạch; ghi lựa chọn của mọi phương pháp."""
        k1 = self.write(selection(self.m), "k1.json")
        k2 = self.write(selection(self.m, runner.Scenario(name="K2", channel="away", n_beats=900)), "k2.json")
        plan = json.loads(ev.dump(ev.make_plan([k1, k2], FAKE, "x", self.pool, seeds=(101, 102), s9=True)))
        self.assertEqual([c["scenario"]["name"] for c in plan["cells"]], ["K1", "S9-phi0.00", "K2"])
        k1c, s9, k2c = plan["cells"]
        self.assertEqual((s9["specs"], s9["scenario"]["phi"], s9["scenario"]["rr_ms"], s9["scenario"]["channel"]), (k1c["specs"], 0.0, 800.0, "static"))
        self.assertEqual({t["channel"] for t in k2c["traces"]}, {"walk-away"})
        rows = ev.run_plan(plan, self.pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual(ev.check_rows(ev.run_law_v2(plan, self.pool, rows), plan, law_v2=True), [])
        self.assertEqual(ev.s7_failures(rows), [])
        self.assertGreater(sum(r["n_link_loss"] for r in rows if r["scenario"] == "K2"), 0)
        self.assertEqual(sum(r["n_link_loss"] for r in rows if r["scenario"] != "K2"), 0)
        head = ev.to_csv(rows).split("\n", 1)[0]
        for col in ("n_send_fail", "n_link_loss", "act[s0-raw]", "radio[connecting]"):
            self.assertIn(col, head)
        with self.assertRaisesRegex(ev.PlanError, "cần manifest K1"):
            ev.make_plan([k2], FAKE, "x", self.pool, seeds=(101,), s9=True)

    def test_p_sweep_cells_have_their_own_parameters(self):
        a = self.write(selection(self.m), "a.json")
        b = self.write(selection(self.m, runner.Scenario(n_beats=300, p=Fraction(1, 2)),
                                 static_best={"spec": ("static", "s0-raw", "base", Fraction(1, 2))}), "b.json")
        plan = json.loads(ev.dump(ev.make_plan([a, b], FAKE, "x", self.pool, False, (101,))))
        rows = ev.run_plan(plan, self.pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual({r["p"] for r in rows}, {"0.25", "0.5"})
        # b(0) tính một lần ở p = 0,25 rồi giữ nguyên khi quét p (§7.1)
        self.assertEqual(len({r["b0_uJ"] for r in rows}), 1)
        with self.assertRaisesRegex(ev.PlanError, "hai manifest"):
            ev.make_plan([a, a], FAKE, "x", self.pool, False, (101,))

    def test_variant_without_valid_parameters_is_noted_not_run(self):
        plan = self.plan(selection(self.m, no_radio_action={"spec": None, "reason": "không (c, V) nào qua bước 1"}))
        cell = plan["cells"][0]
        self.assertNotIn("no-radio", cell["specs"])
        self.assertIn("không (c, V) nào", cell["notes"]["no-radio"])
        self.assertIn("không đạt ràng buộc trên dev", cell["notes"]["no-q"])


    def test_no_rice_cell(self):
        scn = runner.Scenario(n_beats=300, rice=False)
        a, b = self.write(selection(self.m), "a.json"), self.write(selection(self.m, scn), "b.json")
        plan = json.loads(ev.dump(ev.make_plan([a, b], FAKE, "x", self.pool, False, (101,))))
        self.assertEqual([("s0-rice" in c["actions"]) for c in plan["cells"]], [True, False])
        rows = ev.run_plan(plan, self.pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual({r["s10_config"] for r in rows}, {"s10-fp32", "s10-fp32-norice"})
        self.assertEqual(len({r["b0_uJ"] for r in rows}), 1)                    # b(0) không phụ thuộc M (§7.1)

    def test_law_v2_file(self):
        plan = self.plan()
        rows = ev.run_plan(plan, self.pool)
        old = ev.run_law_v2(plan, self.pool, rows)
        self.assertEqual(ev.check_rows(old, plan, law_v2=True), [])
        by = {(r["method"], r["seed"]): r for r in rows}
        for r in old:
            if r["method"] in ev.LAW_FREE:
                self.assertEqual(r, by[(r["method"], r["seed"])])
        cell = plan["cells"][0]
        scn = ev.scenario_from(cell["scenario"])
        r = next(r for r in old if (r["method"], r["seed"]) == ("DPP", 101))
        b0 = by[("DPP", 101)]["b0_uJ"]
        res = sim.Sim(self.m, *runner._traces(scn, 101), sim.Config(seed=101, battery_uJ=b0, actions=tuple(cell["actions"])),
                      runner.build_policy(("dpp", 100.0, runner.LAW_V2), scn)).run()
        self.assertEqual((r["n_ok"], r["energy_uJ"]), (res.n_ok, res.energy_uJ))
        self.assertTrue(res.policy.startswith("dpp-law-v2"))
        self.assertIn("thiếu", " ".join(ev.check_rows(old[:-1], plan, law_v2=True)))
        none = {"dpp": {"spec": None, "reason": "không V nào"}, "no_radio_action": {"spec": None, "reason": "không V nào"}}
        plan = self.plan(selection(self.m, law_v2=none))
        self.assertEqual(ev.run_law_v2(plan, self.pool, rows), [])              # DPP luật v2 không đạt trên dev: ghi chú, không có dòng
        self.assertIn("không V nào", plan["cells"][0]["law_v2"]["notes"]["DPP"])
        self.assertEqual(ev.check_rows([], plan, law_v2=True), [])


class TestRefusals(Base):
    def refuses(self, pattern, doc, **kw):
        with self.assertRaisesRegex(ev.PlanError, pattern):
            self.plan(doc, **kw)

    def test_plan_refuses_bad_selection(self):
        self.refuses("LUT khác", selection(self.m, lut_sha256="0" * 64))
        self.refuses("seed dev trùng", selection(self.m, dev_seeds=[1, 2, 101]))
        self.refuses("tập hành động khác", selection(self.m, actions=["s0-raw", "s10-fp32"]))
        self.refuses("DPP không đạt", selection(self.m, dpp={"spec": None, "reason": "không V nào"}))

    def test_real_lut_needs_locked_protocol_and_committed_code(self):
        doc = json.loads(FAKE.read_text(encoding="utf-8"))
        doc["lut_id"] = "g5-early-test"
        path = self.write(doc, "lut.json")
        with self.assertRaisesRegex(ev.PlanError, "protocol"):
            ev.make_plan([], path, "x", self.pool)
        doc["protocol"]["sha256"] = ev.sha_text(ev.PROTOCOL)
        path = self.write(doc, "lut.json")
        m = lut.load(path)
        with self.assertRaisesRegex(ev.PlanError, "bộ trace thật"):
            ev.make_plan([], path, "x", self.pool)
        # lượt đạt hết các điều kiện nằm ở test_tracefiles; tải K1 phải có tính chất của §12 trên seed dev (v2.3 G7)
        cycles = energy.Cycles({**json.loads(FAKE_CYCLES.read_text(encoding="utf-8")), "name": "early-r0"}, "1")
        pool = SimpleNamespace(dataset="DS1_val", trace_set=SimpleNamespace(name="early", sha256="0", doc={"load": {"root": "x"}, "channel": None}), cycles=None)
        with self.assertRaisesRegex(ev.PlanError, "bộ chu kỳ đo"):                # v2.4 H9
            ev.make_plan([], path, "x", pool)
        pool.cycles = SimpleNamespace(name="fake-r0")
        with self.assertRaisesRegex(ev.PlanError, "bộ chu kỳ đo"):
            ev.make_plan([], path, "x", pool)
        pool.cycles = cycles
        ref = {"trace_set": {"name": "early", "sha256": "0"}, "energy_cycles": {"name": "early-r0", "sha256": "1"}}
        sel = self.write(selection(m, runner.Scenario(n_beats=0, traces="early"), **ref))
        with self.assertRaisesRegex(ev.PlanError, "chưa lấy mẫu lại"):
            ev.make_plan([sel], path, "x", pool)
        for over, pattern in (({"code_commit": "abc+dirty"}, "chưa commit"), ({"dev_seeds": [1, 2]}, "10 seed dev"), ({"k1_property": {"ok": False}}, "tính chất")):
            sel = self.write(selection(m, runner.Scenario(n_beats=0, traces="early", energy="early-r0"), **ref, **over))
            with self.assertRaisesRegex(ev.PlanError, pattern):
                ev.make_plan([sel], path, "x", pool)
        with self.assertRaises(ev.PlanError):
            run_eval.require_committed([path])

    def test_run_refuses_changed_inputs(self):
        plan = self.plan()
        ev.verify_plan(plan, [self.sel], self.m)
        for key, value, pattern in (("lut_sha256", "0", "LUT khác"), ("protocol_sha256", "0", "protocol khác"),
                                    ("trial_fake_lut", False, "LUT giả")):
            with self.assertRaisesRegex(ev.PlanError, pattern):
                ev.verify_plan({**plan, key: value}, [self.sel], self.m)
        code = dict(plan["code_sha256"])
        code["experiments/g5_sim/g5sim/sim.py"] = "0"
        with self.assertRaisesRegex(ev.PlanError, "sim.py"):
            ev.verify_plan({**plan, "code_sha256": code}, [self.sel], self.m)
        self.sel.write_text(self.sel.read_text(encoding="utf-8") + " ", encoding="utf-8")
        with self.assertRaisesRegex(ev.PlanError, "manifest"):
            ev.verify_plan(plan, [self.sel], self.m)
        bad = copy.deepcopy(plan)
        bad["cells"][0]["traces"][1]["sha256"] = "0"
        with self.assertRaisesRegex(ev.PlanError, "trace khác"):
            ev.run_plan(bad, self.pool)

    def test_output_directory(self):
        with self.assertRaisesRegex(ev.PlanError, "results/"):
            run_eval.out_path("results/g5_sim/thu", True)
        with self.assertRaisesRegex(ev.PlanError, "một lần"):
            run_eval.out_path(str(self.dir), True)

    def test_check_rows_catches_corruption(self):
        plan = self.plan(seeds=(101, 102))
        rows = ev.run_plan(plan, self.pool)
        def broken(change):
            r = copy.deepcopy(rows)
            change(r)
            return " ".join(ev.check_rows(r, plan))
        self.assertIn("n_ok + n_late", broken(lambda r: r[0].update(n_ok=r[0]["n_ok"] + 1)))
        self.assertIn("seed", broken(lambda r: r.pop()))
        self.assertIn("trùng dòng", broken(lambda r: r.append(r[0])))
        self.assertIn("khác pin", broken(lambda r: r[-1].update(b0_uJ=1.0)))
        self.assertIn("phương pháp", broken(lambda r: [r.remove(x) for x in list(r) if x["method"] == "no-Z"]))


class TestSmall(unittest.TestCase):
    def test_p_text(self):
        self.assertEqual([ev.p_text(Fraction(x)) for x in ("0", "1/10", "1/4", "1/2", "3/4", "1")], ["0", "0.1", "0.25", "0.5", "0.75", "1"])

    def test_eval_seeds_and_roles(self):
        self.assertEqual((runner.EVAL_SEEDS[0], runner.EVAL_SEEDS[-1], len(runner.EVAL_SEEDS)), (101, 130, 30))
        self.assertFalse(set(runner.EVAL_SEEDS) & set(runner.DEV_SEEDS))
        self.assertEqual(len(ev.ROLES), 15)     # 14 nhãn ở v2 §15 và `greedy-count` của v2.1
        self.assertEqual(set(ev.LAW_FREE), {"static-best", "edge-only", "device-only", "neurosurgeon", "neurosurgeon-e", "heuristic",
                                            "greedy-count", "oracle"})

    def test_protocol_v21_binds_locked_files(self):
        """v2.1 ghi đúng SHA-256 của v2 và I3 v1 mà nó dựa vào."""
        text = (G5 / "protocol_v2_1.md").read_text(encoding="utf-8")
        self.assertIn(ev.sha_text(G5 / "protocol_v2.md"), text)
        self.assertIn(ev.sha_text(G5.parents[1] / "contracts" / "i3_lut_v1.md"), text)
        self.assertEqual(ev.sha_text(ev.PROTOCOL), "e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64")
        for role in ev.ROLES:
            self.assertIn(f"`{role}`", text)

    def test_protocol_v22_binds_locked_files(self):
        """v2.2 ghi đúng SHA-256 của v2, v2.1 và I3 v1."""
        text = (G5 / "protocol_v2_2.md").read_text(encoding="utf-8")
        for f in (G5 / "protocol_v2.md", G5 / "protocol_v2_1.md", G5.parents[1] / "contracts" / "i3_lut_v1.md"):
            self.assertIn(ev.sha_text(f), text)
        self.assertEqual(ev.sha_text(G5 / "protocol_v2_1.md"), "0f36e770820fde43b94455888b3ddd0458c6ba44d9ca52f836c348c5e7884983")

    def test_protocol_v23_binds_locked_files(self):
        """v2.3 ghi đúng SHA-256 của v2, v2.1, v2.2 và I3 v1."""
        text = (G5 / "protocol_v2_3.md").read_text(encoding="utf-8")
        for f in (G5 / "protocol_v2.md", G5 / "protocol_v2_1.md", G5 / "protocol_v2_2.md", G5.parents[1] / "contracts" / "i3_lut_v1.md"):
            self.assertIn(ev.sha_text(f), text)
        self.assertEqual(ev.sha_text(G5 / "protocol_v2_2.md"), "54d4fb8319b54d7c9abb89858524b249123b8fc5424acb2034fe2129545f2779")
        self.assertIn(ev.S9["name"], text)

    def test_protocol_v24_binds_locked_files(self):
        """v2.4 ghi đúng SHA-256 của bốn bản trước và I3 v1."""
        text = (G5 / "protocol_v2_4.md").read_text(encoding="utf-8")
        for f in (*(G5 / f"protocol_{v}.md" for v in ("v2", "v2_1", "v2_2", "v2_3")), G5.parents[1] / "contracts" / "i3_lut_v1.md"):
            self.assertIn(ev.sha_text(f), text)
        self.assertEqual(ev.sha_text(G5 / "protocol_v2_3.md"), "96b58120e1946e28afd1a761bdb762aceebf518ec39ab603ebdfbe5bef0ce54d")

    def test_protocol_v25_binds_locked_files(self):
        """v2.5 ghi đúng SHA-256 của năm bản trước và I3 v1."""
        text = (G5 / "protocol_v2_5.md").read_text(encoding="utf-8")
        for f in (*(G5 / f"protocol_{v}.md" for v in ("v2", "v2_1", "v2_2", "v2_3", "v2_4")), G5.parents[1] / "contracts" / "i3_lut_v1.md"):
            self.assertIn(ev.sha_text(f), text)
        self.assertEqual(ev.sha_text(G5 / "protocol_v2_4.md"), "e82c95c92c468d2a3d340f2edf642408f1d0b18b98ecf8e31049ef5c39da003d")

    def test_protocol_v26_binds_locked_files(self):
        """v2.6 ghi đúng SHA-256 của sáu bản trước và I3 v1; kế hoạch ghi cả bảy văn bản."""
        text = (G5 / "protocol_v2_6.md").read_text(encoding="utf-8")
        old = ("v2", "v2_1", "v2_2", "v2_3", "v2_4", "v2_5")
        for f in (*(G5 / f"protocol_{v}.md" for v in old), G5.parents[1] / "contracts" / "i3_lut_v1.md"):
            self.assertIn(ev.sha_text(f), text)
        self.assertEqual(ev.sha_text(G5 / "protocol_v2_5.md"), "7c8e2ca1b3abddcba1fbc613908b1ea1509754a42c7afada56f82d3c5942c2e8")
        self.assertEqual(set(ev.protocol_shas()), {f"protocol_{v}.md" for v in (*old, "v2_6")})

    def test_violations(self):
        row = {"scenario": "K1", "s10_config": "x", "p": "0.25", "method": "DPP", "seed": 101, "n_srv": 100, "n_local": 20, "n_late": 6}
        self.assertEqual(ev.violations([{**row, "y_ok": 1, "late_ok": 1}]), [])
        v = ev.violations([{**row, "y_ok": 0, "late_ok": 0}])[0]
        self.assertEqual((v["local_frac"], v["late_frac"]), (0.2, 0.06))


if __name__ == "__main__":
    unittest.main()
