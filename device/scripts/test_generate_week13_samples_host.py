#!/usr/bin/env python3
"""Host tests of generate_week13_samples.py (D2, no DS2 file is read).

1. Synthetic rounds, checked by hand: quotas 40/25/25/8/2; the excluded record is dropped; beats where an INT8 path
   disagrees with fp32_A are not eligible and are listed apart; the order is ascending SHA-256 of
   "20261213|record|r_peak"; a short class gives all its beats and N fills the shortfall; output in row_index order;
   the same input gives the same output.
2. Refusals: predictions.csv without the SHA-256 recorded in summary.json; a DS1 validation round without --allow-val;
   a round that excludes the wrong record; an existing output directory; an INT8 path missing or in another row
   order; a row count other than the round's; fewer than 100 eligible beats.
3. If the CPU dry run of 03/12 (SV1 copy of 07/12) is on disk: a dry run on DS1 validation gives 100 beats.
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_generate_week13_samples_host.py
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_week13_samples as gs  # noqa: E402

REPO = HERE.parents[1]
DRY_RUN = REPO / "ml/data/ds2q-v2-dryrun-sv1-20261207"
DRY_RUN_PRED_SHA = "d662cca53d12901803c2ca095dcb0c450c566df5f0ee3f626caa62c8854fa787"
FIELDS = ["path", "seed", "role", "row_index", "record_id", "patient_id", "r_peak_sample", "original_symbol",
          "true_class", "predicted_class", "logit_N", "logit_S", "logit_V", "logit_F", "logit_Q", "s0c_body_B"]
PATHS = ["fp32_A", *gs.INT8_PATHS, "s0c"]


def beats(per_class, records=("100", "101", "202")):
    """Beats cycling over records; per_class maps true class index -> count."""
    out = []
    for t, n in per_class.items():
        for k in range(n):
            out.append({"record_id": records[k % len(records)], "r_peak_sample": str(1000 * t + 7 * k + 3), "true_class": t})
    for i, b in enumerate(out):
        b["row_index"] = i
    return out


def make_round(root: Path, rows, split="test_aux22", excluded="202", flip=None, break_sha=False, drop_path=None,
               swap_order_in=None):
    """flip: {(path, row_index): label}. Writes summary.json + predictions.csv like evaluate_ds2_quality_v2.py."""
    flip = flip or {}
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    for path in PATHS:
        if path == drop_path:
            continue
        seq = list(rows)
        if path == swap_order_in:
            seq[0], seq[1] = seq[1], seq[0]
        for b in seq:
            label = flip.get((path, b["row_index"]), b["true_class"])
            w.writerow({"path": path, "seed": "20261101", "role": "x", "row_index": b["row_index"],
                        "record_id": b["record_id"], "patient_id": "P" + b["record_id"], "r_peak_sample": b["r_peak_sample"],
                        "original_symbol": "N", "true_class": b["true_class"], "predicted_class": label,
                        "logit_N": 0, "logit_S": 0, "logit_V": 0, "logit_F": 0, "logit_Q": 0, "s0c_body_B": ""})
    data = buf.getvalue().encode("utf-8")
    root.mkdir(parents=True, exist_ok=True)
    (root / "predictions.csv").write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    summary = {"split_read": split, "excluded_record_for_first_row": excluded,
               "files_sha256": {"predictions.csv": ("0" * 64) if break_sha else sha}}
    (root / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return root


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = dict(gs.EXPECTED_ROWS)

    def tearDown(self):
        gs.EXPECTED_ROWS.clear()
        gs.EXPECTED_ROWS.update(self.saved)
        shutil.rmtree(self.tmp)

    def round(self, rows, **kw):
        gs.EXPECTED_ROWS[kw.get("split", "test_aux22")] = len(rows)
        return make_round(self.tmp / f"round{len(list(self.tmp.iterdir()))}", rows, **kw)

    def read(self, out, name):
        return list(csv.DictReader(io.StringIO((out / name).read_text(encoding="utf-8"))))

    def test_quotas_order_and_excluded_record(self):
        rows = beats({0: 120, 1: 60, 2: 60, 3: 30, 4: 9})
        r = self.round(rows)
        s = gs.run(r, self.tmp / "out")
        chosen = self.read(self.tmp / "out", "samples.csv")
        self.assertEqual(len(chosen), 100)
        got = {c: sum(1 for x in chosen if x["true_class"] == c) for c in gs.CLASSES}
        self.assertEqual(got, {"N": 40, "S": 25, "V": 25, "F": 8, "Q": 2})
        self.assertNotIn("202", {x["record_id"] for x in chosen})
        self.assertEqual([int(x["row_index"]) for x in chosen], sorted(int(x["row_index"]) for x in chosen))
        self.assertEqual([int(x["sample_no"]) for x in chosen], list(range(1, 101)))
        # by hand: the chosen S beats are the 25 lowest keys among eligible S beats (record 202 removed)
        s_beats = [b for b in rows if b["true_class"] == 1 and b["record_id"] != "202"]
        keys = sorted(hashlib.sha256(f"20261213|{b['record_id']}|{b['r_peak_sample']}".encode()).hexdigest() for b in s_beats)
        self.assertEqual(sorted(x["order_key"] for x in chosen if x["true_class"] == "S"), keys[:25])
        self.assertEqual(s["counts"]["S"]["beats"], len(s_beats))
        self.assertEqual(s["shortfall_filled_with_N"], 0)
        self.assertEqual(s["status"], "DS2_SAMPLES_CHOSEN")
        # deterministic
        gs.run(r, self.tmp / "out2")
        self.assertEqual((self.tmp / "out" / "samples.csv").read_bytes(), (self.tmp / "out2" / "samples.csv").read_bytes())

    def test_disagreement_excluded_and_listed(self):
        rows = beats({0: 120, 1: 60, 2: 60, 3: 30, 4: 9})
        target = next(b for b in rows if b["true_class"] == 4 and b["record_id"] != "202")
        other = next(b for b in rows if b["true_class"] == 1 and b["record_id"] != "202")
        r = self.round(rows, flip={("int8_s7", target["row_index"]): 0, ("int8_s0", other["row_index"]): 2,
                                   ("s0c", rows[0]["row_index"]): 3})  # s0c is not an agreement path
        s = gs.run(r, self.tmp / "out")
        chosen = self.read(self.tmp / "out", "samples.csv")
        excl = self.read(self.tmp / "out", "excluded_disagree.csv")
        self.assertEqual({x["row_index"] for x in excl}, {str(target["row_index"]), str(other["row_index"])})
        self.assertNotIn(str(target["row_index"]), {x["row_index"] for x in chosen})
        self.assertEqual(s["counts"]["Q"]["excluded_disagree"], 1)
        self.assertEqual(s["counts"]["S"]["excluded_disagree"], 1)
        self.assertEqual(next(x for x in excl if x["row_index"] == str(target["row_index"]))["int8_s7"], "0")

    def test_short_class_filled_with_n(self):
        # Q: 3 beats, one in record 202 -> 2 eligible but one disagrees -> 1; F: 5 beats (records 100/101/202) -> 4
        rows = beats({0: 150, 1: 60, 2: 60, 3: 5, 4: 3})
        q = [b for b in rows if b["true_class"] == 4 and b["record_id"] != "202"]
        r = self.round(rows, flip={("int8_s3", q[0]["row_index"]): 1})
        s = gs.run(r, self.tmp / "out")
        self.assertEqual(s["counts"]["Q"]["chosen"], 1)
        self.assertEqual(s["counts"]["F"]["chosen"], 4)
        self.assertEqual(s["shortfall_filled_with_N"], 1 + 4)
        self.assertEqual(s["counts"]["N"]["chosen"], 45)
        self.assertEqual(len(self.read(self.tmp / "out", "samples.csv")), 100)

    def refused(self, r, out=None, allow_val=False):
        with self.assertRaises(gs.RuleError):
            gs.run(r, out or self.tmp / "refused", allow_val)

    def test_refusals(self):
        rows = beats({0: 120, 1: 60, 2: 60, 3: 30, 4: 9})
        self.refused(self.round(rows, break_sha=True))
        self.refused(self.round(rows, split="val", excluded="118"))
        self.refused(self.round(rows, excluded="118"))
        self.refused(self.round(rows, drop_path="int8_s9"))
        self.refused(self.round(rows, swap_order_in="int8_s4"))
        good = self.round(rows)
        (self.tmp / "exists").mkdir()
        self.refused(good, self.tmp / "exists")
        gs.EXPECTED_ROWS["test_aux22"] = len(rows) + 1
        self.refused(good)
        few = beats({0: 50, 1: 10, 2: 10, 3: 2, 4: 1})
        self.refused(self.round(few))
        self.assertFalse((self.tmp / "refused").exists())

    def test_val_with_allow_val(self):
        rows = beats({0: 120, 1: 60, 2: 60, 3: 30, 4: 9}, records=("100", "101", "118"))
        s = gs.run(self.round(rows, split="val", excluded="118"), self.tmp / "out", allow_val=True)
        self.assertEqual(s["status"], "DRY_RUN_DS1_VALIDATION")
        self.assertNotIn("118", {x["record_id"] for x in self.read(self.tmp / "out", "samples.csv")})

    def test_main_exit_codes(self):
        rows = beats({0: 120, 1: 60, 2: 60, 3: 30, 4: 9})
        r = self.round(rows, break_sha=True)
        self.assertEqual(gs.main(["--round", str(r), "--out", str(self.tmp / "o")]), 1)


@unittest.skipUnless((DRY_RUN / "predictions.csv").is_file(), "CPU dry run of 03/12 not on disk")
class DryRunDs1Val(unittest.TestCase):
    def test_dry_run(self):
        self.assertEqual(hashlib.sha256((DRY_RUN / "predictions.csv").read_bytes()).hexdigest(), DRY_RUN_PRED_SHA)
        tmp = Path(tempfile.mkdtemp())
        try:
            s = gs.run(DRY_RUN, tmp / "out", allow_val=True)
            n = sum(c["chosen"] for c in s["counts"].values())
            self.assertEqual(n, 100)
            self.assertEqual(s["inputs"]["predictions.csv"]["sha256"], DRY_RUN_PRED_SHA)
            self.assertEqual(s["counts"]["Q"]["beats"], 0)  # DS1 validation has no Q beat
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main(verbosity=2)
