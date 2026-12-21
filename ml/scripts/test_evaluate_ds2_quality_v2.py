"""DS2 quality script version 2 on synthetic data only: exact metrics, patient bootstrap, the 19/20 gate, the INT8 and S0c
paths, the S0c stream for the edge, S0c payload statistics, authorization and one-time checks. Never reads MITDB or DS2."""
import csv
import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np
import torch

import evaluate_ds2_quality_v2 as q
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
        self.assertEqual(q.FIELDS[-1], 's0c_body_B')
        self.assertEqual({r[-1] for r in table}, {''})

    def test_s0c_rows_carry_the_body_bytes(self):
        model, x, y, rows = synthetic(10)
        sizes = np.arange(30, 40)
        table = q.prediction_rows('s0c', 1, 'deployment', q.logits_s0c(model, x), y, rows, sizes)
        self.assertEqual([r[-1] for r in table], list(range(30, 40)))
        with self.assertRaises(ValueError):
            q.prediction_rows('s0c', 1, 'deployment', q.logits_s0c(model, x), y, rows, sizes[:5])


class StreamTests(unittest.TestCase):
    """S0c stream for the edge (SV1 03/12, B1): reference coder bytes, FP16 scale little-endian, x_c hash."""

    @classmethod
    def setUpClass(cls):
        cls.ref = q.v3.s0c_reference()
        _, cls.x, _, cls.rows = synthetic(25, seed=3)
        cls.xc = q.s0c_beats(cls.x)
        cls.table, cls.sizes = q.s0c_stream(cls.x, cls.rows, cls.ref, cls.xc)

    def test_stream_decodes_to_the_hashed_x_c_of_the_s0c_path(self):
        self.assertEqual(len(self.table), 25)
        for i, line in enumerate(self.table):
            row = dict(zip(q.STREAM_FIELDS, line))
            self.assertEqual((row['row_index'], row['record_id'], row['r_peak_sample']),
                             (i, self.rows[i]['record_id'], self.rows[i]['r_peak_sample']))
            body = bytes.fromhex(row['body_hex'])
            scale = np.frombuffer(bytes.fromhex(row['scale_fp16_le_hex']), dtype='<f2')[0]
            self.assertEqual(len(bytes.fromhex(row['scale_fp16_le_hex'])), 2)
            self.assertEqual(row['body_B'], len(body))
            self.assertEqual(self.sizes[i], len(body))
            _, decoded = self.ref.decode(body, np.float16(scale))
            self.assertEqual(row['xc_sha256'], hashlib.sha256(decoded.astype('<f4').tobytes()).hexdigest())
            self.assertEqual(row['xc_sha256'], hashlib.sha256(self.xc[i].astype('<f4').tobytes()).hexdigest())

    def test_stream_equals_the_reference_encoder(self):
        for i in (0, 7, 24):
            body, scale, _ = self.ref.encode(self.x[i])
            row = dict(zip(q.STREAM_FIELDS, self.table[i]))
            self.assertEqual(row['body_hex'], body.hex())
            self.assertEqual(row['scale_fp16_le_hex'], struct.pack('<e', float(scale)).hex())

    def test_stream_refuses_a_one_bit_difference_in_x_c(self):
        xc = self.xc.copy()
        xc[4, 100] = np.nextafter(xc[4, 100], np.float32(np.inf), dtype=np.float32)
        with self.assertRaises(ValueError):
            q.s0c_stream(self.x, self.rows, self.ref, xc)

    def test_x_c_hash_is_float32_little_endian(self):
        v = np.linspace(-1, 1, 360, dtype=np.float32)
        self.assertEqual(q.xc_sha256(v), hashlib.sha256(b''.join(np.float32(t).astype('<f4').tobytes() for t in v)).hexdigest())
        with self.assertRaises(ValueError):
            q.xc_sha256(v.astype(np.float64))
        with self.assertRaises(ValueError):
            q.xc_sha256(v[:359])

    def test_join_key_must_be_unique(self):
        self.assertTrue(q.require_unique_join_key(self.rows))
        with self.assertRaises(ValueError):
            q.require_unique_join_key([*self.rows, dict(self.rows[3])])

    def test_stream_csv_round_trip(self):
        text = q.csv_text(q.STREAM_FIELDS, self.table)
        back = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(back), 25)
        self.assertEqual([int(r['body_B']) for r in back], self.sizes.tolist())
        self.assertNotIn('\r', text)


class PayloadTests(unittest.TestCase):
    def test_payload_statistics_per_row(self):
        rows = [{'record_id': '202' if i < 4 else '100'} for i in range(24)]
        sizes = np.array([60, 60, 60, 60] + list(range(30, 50)))
        p = q.payload_stats(sizes, rows, '202', ['main', 'all'])
        self.assertEqual(p['main']['beats'], 20)
        self.assertEqual(p['main']['body_B'], {'mean': 39.5, 'p95': float(np.percentile(np.arange(30, 50), 95)), 'max': 49})
        self.assertEqual(p['main']['body_plus_fp16_scale_B'], {'mean': 41.5, 'p95': p['main']['body_B']['p95'] + 2, 'max': 51})
        self.assertEqual(p['all']['beats'], 24)
        self.assertEqual(p['all']['body_B']['max'], 60)
        self.assertAlmostEqual(p['all']['body_B']['mean'], float(sizes.mean()))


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
