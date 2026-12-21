"""DS2 quality script on synthetic data only: exact metrics, patient bootstrap, the 19/20 gate, the INT8 and S0c paths,
authorization and one-time checks. Never reads MITDB or DS2."""
import csv
import io
import json
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np
import torch

import evaluate_ds2_quality as q
from quantization import dequantize_per_channel, from_ncl, quantize_per_channel, to_ncl
from week3_common import sha
from week3_sv2_common import wrappers

sys.path.insert(0, str(q.ROOT/'ml/src'))
from mitdb_baseline_model import MitdbBaselineCNN  # noqa: E402


def synthetic(n=60, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal((n, 360)).astype('<f4')
    torch.manual_seed(seed)
    model = MitdbBaselineCNN().eval()
    rows = [{'record_id': str(100 + i % 6), 'patient_id': f'P{100 + i % 6}', 'r_peak_sample': str(i), 'original_symbol': 'N'}
            for i in range(n)]
    y = rng.integers(0, 4, n)
    return model, x, y, rows


class MetricTests(unittest.TestCase):
    def test_exact_macro_f1_matches_float_and_zero_division(self):
        c = np.array([[5, 1, 0, 0, 0], [2, 3, 0, 0, 0], [0, 0, 4, 1, 0], [0, 0, 0, 0, 0], [0, 0, 0, 0, 0]])
        f = q.macro_f1_exact(c)
        expected = (Fraction(10, 13) + Fraction(6, 9) + Fraction(8, 9) + 0)/4
        self.assertEqual(f, expected)
        self.assertAlmostEqual(q.metrics(*self._labels(c))['macro_f1_NSVF_fixed4'], float(expected))

    @staticmethod
    def _labels(c):
        y, p = [], []
        for i in range(5):
            for j in range(5):
                y += [i]*int(c[i][j])
                p += [j]*int(c[i][j])
        return np.array(y), np.array(p)

    def test_bootstrap_is_deterministic_and_ordered(self):
        _, _, y, rows = synthetic()
        pred = np.roll(y, 3)
        patients = [r['patient_id'] for r in rows]
        a, b = q.patient_bootstrap(y, pred, patients, 200), q.patient_bootstrap(y, pred, patients, 200)
        self.assertEqual(a, b)
        self.assertLessEqual(a['low'], a['high'])
        self.assertEqual(a['patients'], 6)

    def test_perfect_prediction_interval_is_one_point(self):
        _, _, y, rows = synthetic()
        r = q.patient_bootstrap(y, y, [r['patient_id'] for r in rows], 100)
        self.assertEqual((r['low'], r['high']), (1.0, 1.0))

    def test_rows_partition_and_gate_boundary(self):
        _, _, y, rows = synthetic()
        rep = q.rows_report(y, y, rows, '100', ['main', 'all'])
        self.assertEqual(rep['main']['samples'] + int((np.array([r['record_id'] for r in rows]) == '100').sum()), rep['all']['samples'])
        ref = {'rows': {'test_main': {'macro_f1_NSVF_fixed4_exact': '4/5'}}}
        at = {'rows': {'test_main': {'macro_f1_NSVF_fixed4_exact': str(Fraction(19, 20)*Fraction(4, 5))}}}
        below = {'rows': {'test_main': {'macro_f1_NSVF_fixed4_exact': str(Fraction(19, 20)*Fraction(4, 5) - Fraction(1, 10**9))}}}
        g = q.gate({'fp32_A': ref, 'at': at, 'below': below})
        self.assertEqual(g['passes'], {'at': True, 'below': False})


class PathTests(unittest.TestCase):
    def test_int8_path_equals_manual_quantized_tail(self):
        model, x, _, _ = synthetic(20)
        for s in (0, 2, 8, 9):
            _, tail = wrappers(model, s)
            qv, scale = quantize_per_channel(to_ncl(q.v3.v2.head_output(model, x, s), s))
            with torch.no_grad():
                manual = tail(torch.from_numpy(np.ascontiguousarray(from_ncl(dequantize_per_channel(qv, scale), s)))).numpy()
            np.testing.assert_array_equal(q.logits_int8(model, x, s), manual)

    def test_fp32_path_is_the_model(self):
        model, x, _, _ = synthetic(20)
        with torch.no_grad():
            direct = model(torch.from_numpy(x).reshape(-1, 1, 360)).numpy()
        np.testing.assert_allclose(q.logits_fp32(model, x), direct, rtol=0, atol=1e-5)

    def test_s0c_path_runs_the_model_on_the_reconstructed_beat(self):
        model, x, _, _ = synthetic(20)
        xc = q.s0c_beats(x)
        self.assertEqual(xc.shape, (20, 360))
        np.testing.assert_array_equal(q.logits_s0c(model, x), q.logits_fp32(model, xc))

    def test_prediction_rows_follow_the_fields(self):
        model, x, y, rows = synthetic(10)
        table = q.prediction_rows('int8_s2', 1, 'deployment', q.logits_int8(model, x, 2), y, rows)
        self.assertEqual(len(table[0]), len(q.FIELDS))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.good = {'type': q.AUTH_TYPE, 'checkpoint_lock_sha256': q.pkg.LOCK_SHA, 'script_sha256': sha(Path(q.__file__)),
                     's0c_reference_sha256': q.v3.protocol()['source_bindings']['s0c_definition']['reference']['sha256'],
                     'xmodel_lock_sha256': 'a'*64, 'review_evidence_sha256': 'b'*64, 'device': 'cpu', 'approved_by': 'SV3'}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, a):
        p = Path(self.tmp.name)/'auth.json'
        p.write_text(json.dumps(a), encoding='utf-8')
        return p

    def test_good_authorization_passes(self):
        self.assertEqual(q.require_authorization(self.write(self.good))['type'], q.AUTH_TYPE)

    def test_bad_authorizations_are_refused(self):
        bad = [('type', 'M1_V4_DS2_FP32_AUTHORIZATION'), ('checkpoint_lock_sha256', 'c'*64), ('script_sha256', 'd'*64),
               ('s0c_reference_sha256', 'e'*64), ('xmodel_lock_sha256', 'not-a-sha'), ('review_evidence_sha256', ''),
               ('device', 'cuda'), ('approved_by', '')]
        for key, value in bad:
            with self.subTest(key=key), self.assertRaises(ValueError):
                q.require_authorization(self.write({**self.good, key: value}))
        with self.assertRaises(ValueError):
            q.require_authorization(None)

    def test_existing_output_is_refused(self):
        with tempfile.TemporaryDirectory(dir=q.ROOT/'ml/data', prefix='test-ds2q-') as d:
            rel = Path(d).relative_to(q.ROOT).as_posix()
            with self.assertRaises(ValueError):
                q.refuse_if_opened([rel])
        q.refuse_if_opened(['ml/data/this-path-does-not-exist-ds2q'])

    def test_score_matches_rows_and_gate(self):
        model, x, y, rows = synthetic(30)
        d = Path(self.tmp.name)
        out = io.StringIO(newline='')
        w = csv.writer(out, lineterminator='\n')
        w.writerow(q.FIELDS)
        w.writerows(q.prediction_rows('fp32_A', 1, 'deployment', q.logits_fp32(model, x), y, rows))
        (d/'predictions.csv').write_text(out.getvalue(), encoding='utf-8')
        summary = {'rows': ['test_main', 'test_aux22'], 'gate': {'threshold_exact': '1/2'}}
        (d/'summary.json').write_text(json.dumps(summary), encoding='utf-8')
        ext = d/'dpu.csv'
        with ext.open('w', encoding='utf-8', newline='') as f:
            w = csv.writer(f, lineterminator='\n')
            w.writerow(['record_id', 'patient_id', 'true_class', 'predicted_class'])
            w.writerows([[r['record_id'], r['patient_id'], int(y[i]), int(y[i])] for i, r in enumerate(rows)])
        r = q.score(ext, d/'summary.json', 'dpu', excluded='100')
        self.assertTrue(r['gate']['passes'])
        self.assertEqual(r['rows']['test_main']['macro_f1_NSVF_fixed4'], 1.0)
        shuffled = d/'bad.csv'
        lines = ext.read_text(encoding='utf-8').splitlines()
        shuffled.write_text('\n'.join([lines[0], *reversed(lines[1:])]) + '\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            q.score(shuffled, d/'summary.json', 'dpu', excluded='100')


if __name__ == '__main__':
    unittest.main(verbosity=2)
