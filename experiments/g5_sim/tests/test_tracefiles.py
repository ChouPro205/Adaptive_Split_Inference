"""Test bộ đọc trace thật (nhịp MITDB, tải và kênh của SV2) bằng file dựng tay, và phép chia 11/11 bản ghi DS1.

    python -B -m unittest discover -s experiments/g5_sim/tests -v
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import make_trace_set as mk  # noqa: E402
from g5sim import evaluate as ev  # noqa: E402
from g5sim import lut, runner, traces  # noqa: E402
from g5sim import tracefiles as tf  # noqa: E402
from tests.test_evaluate import selection  # noqa: E402

FAKE = HERE.parent / "fake" / "lut_fake_r0.json"
FAKE_CYCLES = HERE.parent / "fake" / "cycles_fake_r0.json"
REC_MS = tf.RECORD_SAMPLES * 1000.0 / tf.FS_HZ
RECORDS = (11, 12, 13, 14)
HORIZON = 2 * REC_MS + tf.TAIL_MS


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Base(unittest.TestCase):
    """Bộ trace nhỏ: 4 bản ghi (2 dev, 2 eval) nhịp đều, tải K1 và `light` cho seed 1, 101, 102, một cặp trace kênh cho mỗi nhóm."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name)
        cls.m = lut.load(FAKE)
        beats = cls.dir / "beats.csv"
        # nhịp đầu của bản ghi r ở mẫu r; nhãn để trống: bộ đọc không được động tới
        beats.write_text("patient_id,record_id,r_peak_sample,aami_class\n" + "".join(
            f"P{r},{r},{x},\n" for r in RECORDS for x in range(r, tf.RECORD_SAMPLES, 3000)), encoding="utf-8")
        cls.dur = 3_700_000
        shas = {}
        for scenario, phi in (("K1", 0.2), ("light", 0.0)):
            for seed in (1, 101, 102):
                folder = cls.dir / "load" / scenario / str(seed)
                folder.mkdir(parents=True)
                shas[f"{scenario}/{seed}"] = cls.write_load(folder, scenario, seed, phi)
        chans = {}
        for g, away in (("dev", [2000] * 300 + [500] * 100 + [3] * 50 + [0] * 100 + [900] * 50), ("eval", [1000] * 200 + [0] * 60 + [2000] * 40)):
            chans[g] = {}
            for kind, xs in (("still", [900, 1100] * 50), ("away", away)):
                f = cls.dir / f"{kind}-{g}.csv"
                f.write_text("t_ms,goodput_B,rssi_dbm\n" + "".join(f"{100 * i},{x},-60\n" for i, x in enumerate(xs)), encoding="utf-8")
                chans[g][kind] = {"path": str(f), "sha256": sha(f)}
        dev, ev_ = tf.split_records(list(RECORDS))
        files = [{"path": str(beats), "sha256": sha(beats)}]
        cls.doc = {"schema": tf.SCHEMA, "name": "early",
                   "beats": {"dev": {"records": dev, "files": files}, "eval": {"records": ev_, "files": files}},
                   "load": {"root": str(cls.dir / "load"), "trace_sha256": shas}, "channel": {"shared": False, **chans}}
        cls.path = cls.write_set(cls.doc, "early.json")
        cls.ts = tf.TraceSet.load(cls.path)

    @classmethod
    def write_load(cls, folder: Path, scenario: str, seed: int, phi: float, over: dict | None = None) -> str:
        t = traces.lburst_load(seed, cls.dur, 1, phi=phi).arrival_ms
        (folder / "trace.csv").write_text("t_arrival_ms,job_id,service_ms_nominal\n" + "".join(
            f"{round(x, 6)},{i},{30.0 + i % 5}\n" for i, x in enumerate(t, 1)), encoding="utf-8")
        doc = {"scenario": scenario, "seed": seed, "seed_group": "dev" if seed <= 10 else "eval", "duration_ms": cls.dur, "generator_sha256": "g",
               "source_sha256": "s", "service_samples": 5, "trace_sha256": sha(folder / "trace.csv"), **(over or {})}
        (folder / "manifest.json").write_text(json.dumps(doc), encoding="utf-8")
        return doc["trace_sha256"]

    @classmethod
    def write_set(cls, doc: dict, name: str) -> Path:
        p = cls.dir / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p


class TestBeats(Base):
    def test_split_of_ds1_is_fixed(self):
        """Phép chia seed 20261113 của 22 bản ghi DS1: khóa bằng giá trị cụ thể."""
        dev, eva = tf.split_records(list(mk.DS1))
        self.assertEqual(dev, [106, 109, 114, 115, 124, 205, 208, 209, 220, 223, 230])
        self.assertEqual(eva, [101, 108, 112, 116, 118, 119, 122, 201, 203, 207, 215])
        self.assertEqual(tf.split_records(list(reversed(mk.DS1))), (dev, eva))

    def test_records_are_shifted_by_whole_records(self):
        for seed in (1, 2, 101, 130):
            b = self.ts.beats(seed)
            recs = set(self.doc["beats"][self.ts.group(seed)]["records"])
            per = len(range(0, tf.RECORD_SAMPLES - 14, 3000))
            firsts = [round((b.t_ms[j * per] - j * REC_MS) * tf.FS_HZ / 1000.0) for j in range(2)]
            self.assertEqual(set(firsts), recs, seed)                          # nhịp đầu của mỗi bản ghi nằm đúng chỗ, hoán vị theo seed
            self.assertTrue(all(x < y for x, y in zip(b.t_ms, b.t_ms[1:])))
            self.assertEqual((b.period_ms, b.label, len(b.t_ms)), (2 * REC_MS, None, 2 * per))
            self.assertEqual(self.ts.beats(seed, 5).t_ms, b.t_ms[:5])
        orders = {tuple(self.ts.beats(s, 1).t_ms) for s in range(1, 11)}
        self.assertEqual(len(orders), 2)                                       # seed khác nhau có thứ tự khác nhau

    def test_refuses_bad_input(self):
        for seed in (0, 11, 100, 131):
            with self.assertRaisesRegex(tf.TraceError, "không phải dev"):
                self.ts.beats(seed)
        doc = json.loads(json.dumps(self.doc))
        doc["beats"]["dev"]["files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(tf.TraceError, "SHA-256"):
            tf.TraceSet.load(self.write_set(doc, "bad1.json")).beats(1)
        doc = json.loads(json.dumps(self.doc))
        doc["beats"]["dev"]["records"], doc["beats"]["eval"]["records"] = doc["beats"]["eval"]["records"], doc["beats"]["dev"]["records"]
        with self.assertRaisesRegex(tf.TraceError, "phép chia"):
            tf.TraceSet.load(self.write_set(doc, "bad2.json"))
        doc["beats"]["dev"]["records"] = doc["beats"]["eval"]["records"]
        with self.assertRaisesRegex(tf.TraceError, "chung bản ghi"):
            tf.TraceSet.load(self.write_set(doc, "bad3.json"))


class TestLoad(Base):
    def test_cut_at_horizon_or_whole(self):
        want = [round(x, 6) for x in traces.lburst_load(1, self.dur, 1, phi=0.2).arrival_ms]
        cut, whole = self.ts.load_trace(1, 0.2, 60_000.0), self.ts.load_trace(1, 0.2, None)
        self.assertEqual(list(cut.arrival_ms), [x for x in want if x < 60_000.0])
        self.assertEqual((list(whole.arrival_ms), whole.period_ms, whole.name), (want, float(self.dur), "sv2-K1"))
        self.assertEqual(whole.service_ms[4], 30.0)

    def test_refuses_short_missing_or_wrong(self):
        with self.assertRaisesRegex(tf.TraceError, "cần"):
            self.ts.load_trace(1, 0.2, self.dur + 1.0)
        with self.assertRaisesRegex(tf.TraceError, "không có trace tải"):
            self.ts.load_trace(1, 0.35, None)
        with self.assertRaisesRegex(tf.TraceError, "không có trace tải"):
            self.ts.load_trace(1, 0.25, None)
        with tempfile.TemporaryDirectory() as d:
            for over, pattern in (({"seed": 2}, "manifest"), ({"seed_group": "eval"}, "manifest"), ({"duration_ms": 1000}, "ra ngoài")):
                s = self.write_load(Path(d), "K1", 1, 0.2, over)
                with self.assertRaisesRegex(tf.TraceError, pattern):
                    tf.read_load(Path(d), s, "K1", 1, None)


class TestChannel(Base):
    def test_normalised_capped_and_looped(self):
        base = [1.0] * 300 + [0.5] * 100 + [0.0] * 150 + [0.9] * 50            # 3/1000 làm tròn 0,01 thành 0
        c = self.ts.channel(1, 100_000.0)
        self.assertEqual(len(c.g), 1001)
        k = next(k for k in range(600) if base[k:] + base[:k] == c.g[:600])
        self.assertEqual(c.g, (base[k:] + base[:k] + base[k:] + base[:k])[:1001])
        self.assertGreater(len(c.losses), 0)
        self.assertGreater(len({tuple(self.ts.channel(s, 60_000.0).g) for s in range(1, 6)}), 3)     # mỗi seed bắt đầu một chỗ
        self.assertNotIn(0.5, self.ts.channel(101, 60_000.0).g)                                      # seed eval chỉ thấy trace eval

    def test_refuses_gaps(self):
        for text in ("t_ms,goodput_B,rssi_dbm\n0,1,-60\n200,1,-60\n", "t_ms,goodput_B,rssi_dbm\n0,-1,-60\n", "t_ms,goodput_B\n0,1\n", "t_ms,goodput_B,rssi_dbm\n"):
            with self.assertRaises(tf.TraceError):
                tf.goodput(text.encode(), "x")


class TestPipeline(Base):
    SCN = runner.Scenario(n_beats=200, traces="early")

    def write(self, doc, name) -> Path:
        p = self.dir / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return p

    def test_plan_and_run_on_a_trace_set(self):
        pool = runner.Pool(FAKE, workers=0, trace_set=self.path)
        ref = runner.trace_set_ref(pool)
        sel = [self.write(selection(self.m, scn, trace_set=ref), f"sel-{scn.name}.json")
               for scn in (self.SCN, replace(self.SCN, name="K2", channel="away"))]
        plan = json.loads(ev.dump(ev.make_plan(sel, FAKE, "x", pool, seeds=(101, 102), s9=True)))
        self.assertEqual(plan["trace_set"], ref)
        first = [c["traces"][0] for c in plan["cells"]]
        self.assertEqual([t["beats"] for t in first], ["mitdb-early-eval", "even-800ms", "mitdb-early-eval"])
        self.assertEqual([t["load"] for t in first], ["sv2-K1", "sv2-light", "sv2-K1"])
        self.assertTrue(first[2]["channel"].startswith("sv2-away"))
        rows = ev.run_plan(plan, pool)
        self.assertEqual(ev.check_rows(rows, plan), [])
        self.assertEqual(ev.s7_failures(rows), [])
        ev.verify_plan(plan, sel, self.m, ref)
        for other in (None, {**ref, "sha256": "0"}):
            with self.assertRaisesRegex(ev.PlanError, "bộ trace"):
                ev.verify_plan(plan, sel, self.m, other)
        with self.assertRaisesRegex(ev.PlanError, "bộ trace khác"):
            ev.make_plan(sel, FAKE, "x", runner.Pool(FAKE, workers=0), seeds=(101,))
        with self.assertRaisesRegex(tf.TraceError, "chưa mở"):                 # tiến trình không mở bộ trace nào
            runner._traces(self.SCN, 1)

    def test_full_length_and_k5(self):
        pool = runner.Pool(FAKE, workers=0, trace_set=self.path)
        per = len(range(0, tf.RECORD_SAMPLES - 14, 3000))
        beats, load, _ = runner._traces(replace(self.SCN, n_beats=0), 1)
        self.assertEqual(len(beats.t_ms), 2 * per)
        self.assertLess(load.arrival_ms[-1], HORIZON)
        self.assertGreater(load.arrival_ms[-1], HORIZON - 5000.0)
        beats, load, _ = runner._traces(replace(self.SCN, n_beats=0, holter=True), 1)
        self.assertEqual((beats.period_ms, load.period_ms), (2 * REC_MS, float(self.dur)))     # hai trace lặp độc lập
        beats, _, _ = runner._traces(replace(self.SCN, n_beats=0, **ev.S9), 1)
        self.assertEqual(len(beats.t_ms), int(2 * REC_MS // 800.0))
        self.assertIsNotNone(pool.trace_set)

    def test_generator_fills_missing_parts(self):
        """Bộ trace mới có nhịp: tải và kênh vẫn là bộ sinh, và digest ghi rõ."""
        path = self.write_set({**self.doc, "load": None, "channel": None}, "beats-only.json")
        runner.Pool(FAKE, workers=0, trace_set=path)
        d = runner.trace_digest((replace(self.SCN, channel="away"), 1))
        self.assertEqual((d["beats"], d["load"], d["channel"]), ("mitdb-early-dev", "lburst-phi0.2", "walk-away"))

    def test_real_lut_needs_real_traces(self):
        doc = json.loads(FAKE.read_text(encoding="utf-8"))
        doc["lut_id"], doc["protocol"]["sha256"] = "g5-early-test", ev.sha_text(ev.PROTOCOL)
        path = self.write(doc, "lut.json")
        m = lut.load(path)
        with self.assertRaisesRegex(ev.PlanError, "bộ trace thật"):
            ev.make_plan([], path, "x", runner.Pool(path, workers=0))
        only = self.write_set({**self.doc, "load": None}, "no-load.json")
        with self.assertRaisesRegex(ev.PlanError, "bộ trace thật"):
            ev.make_plan([], path, "x", runner.Pool(path, workers=0, trace_set=only))
        cycles = self.write({**json.loads(FAKE_CYCLES.read_text(encoding="utf-8")), "name": "early-r0"}, "cycles.json")
        pool = runner.Pool(path, workers=0, trace_set=self.path, cycles=cycles)
        full = replace(self.SCN, n_beats=0, energy="early-r0")
        ok = {"trace_set": runner.trace_set_ref(pool), "energy_cycles": runner.cycles_ref(pool), "k1_property": {"ok": True}}
        for scn in (replace(full, traces="synthetic"), replace(full, n_beats=300)):
            with self.assertRaisesRegex(ev.PlanError, "cả trace nhịp"):
                ev.make_plan([self.write(selection(m, scn, **ok), "s.json")], path, "x", pool, seeds=(101,))
        ev.make_plan([self.write(selection(m, full, **ok), "s.json")], path, "x", pool, seeds=(101,))
        no_chan = runner.Pool(path, workers=0, trace_set=self.write_set({**self.doc, "channel": None}, "no-chan.json"), cycles=cycles)
        k2 = selection(m, replace(full, name="K2", channel="away"), trace_set=runner.trace_set_ref(no_chan), energy_cycles=runner.cycles_ref(no_chan))
        with self.assertRaisesRegex(ev.PlanError, "K2 chưa có trace kênh"):
            ev.make_plan([self.write(k2, "s.json")], path, "x", no_chan, seeds=(101,))


class TestBuilder(Base):
    def test_load_is_checked_against_locked_generator(self):
        root = str(self.dir / "load")
        with mock.patch.object(tf, "REPO", self.dir), mock.patch.object(mk, "SEEDS", (1, 101)), \
                mock.patch.object(tf, "LOAD_OF_PHI", {0.2: "K1", 0.0: "light"}):
            part = mk.load_part(Path(root), HORIZON, 0)
        self.assertEqual((part["root"], part["duration_ms"], sorted(part["trace_sha256"])), ("load", self.dur, ["K1/1", "K1/101", "light/1", "light/101"]))
        with self.assertRaisesRegex(tf.TraceError, "cần"):
            mk.check_load((root, 0.2, 1, self.dur + 1.0))
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "K1" / "1"
            folder.mkdir(parents=True)
            self.write_load(folder, "K1", 1, 0.35)                             # đến theo φ khác, khai là K1
            with self.assertRaisesRegex(tf.TraceError, "khác bộ sinh"):
                mk.check_load((d, 0.2, 1, HORIZON))

    def test_sensitivity_load_is_optional_but_protocol_loads_are_not(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tf, "REPO", Path(d)), mock.patch.object(mk, "SEEDS", (1,)), \
                mock.patch.object(tf, "LOAD_OF_PHI", {0.2: "K1", 0.5: "S11-phi0.50"}):
            root = Path(d) / "load"
            (root / "K1" / "1").mkdir(parents=True)
            self.write_load(root / "K1" / "1", "K1", 1, 0.2)
            self.assertEqual(list(mk.load_part(root, HORIZON, 0)["trace_sha256"]), ["K1/1"])                 # thiếu φ 0,5 vẫn lập được
            (root / "S11-phi0.50" / "1").mkdir(parents=True)
            self.write_load(root / "S11-phi0.50" / "1", "S11-phi0.50", 1, 0.5)
            self.assertEqual(sorted(mk.load_part(root, HORIZON, 0)["trace_sha256"]), ["K1/1", "S11-phi0.50/1"])
            (root / "K1" / "1" / "trace.csv").unlink()
            with self.assertRaises(FileNotFoundError):
                mk.load_part(root, HORIZON, 0)

    @unittest.skipUnless((tf.REPO / mk.BEATS / "train_metadata.csv").is_file(), "không có ml/data trên máy này")
    def test_ds1_beats(self):
        part = mk.beats_part()
        self.assertEqual((part["dev"]["n_beats"], part["eval"]["n_beats"]), (25_522, 25_473))
        self.assertTrue(all("test" not in f["path"] for g in ("dev", "eval") for f in part[g]["files"]))      # không đụng DS2


if __name__ == "__main__":
    unittest.main()
