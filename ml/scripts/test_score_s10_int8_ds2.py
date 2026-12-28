"""DS2 privacy round, item s10: package checks, golden beats, labels against the integer reference, gate, agreement,
refusals and one whole `run` with random beats. Reads no MITDB file."""
import csv
import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np

import score_s10_int8_ds2 as s

ds2, q, ref, ROOT = s.ds2, s.q, s.ref, s.ROOT
P = s.package()
X, Y, ROWS, FP32, SUMMARY = s.random_round(60)
RESULT, TABLE = s.evaluate(P, X, Y, ROWS, FP32, SUMMARY)


class PackageTests(unittest.TestCase):
    def test_golden(self):
        self.assertEqual(s.golden_check(P), {'beats': 20, 'layers': 15, 'bytes_equal': True})
        bad = {**P, 'conv3_b': P['conv3_b'] + 4096}
        with self.assertRaisesRegex(ValueError, 'Golden'):
            s.golden_check(bad)

    def test_changed_package_is_refused(self):
        real = s.read_json

        def change(name, f):
            def read(path):
                v = real(path)
                return f(v) if Path(path).name == name else v
            return read
        for name, f in (('manifest.json', lambda m: {**m, 'files': {**m['files'], 's10_int8_params.npz': '0'*64}}),
                        ('quality.json', lambda m: {**m, 'runs': {'minmax': {'gate': {'passes': False}}}})):
            with mock.patch.object(s, 'read_json', change(name, f)), self.assertRaises(ValueError):
                s.package()

    def test_validation_check_compares_every_number(self):
        report = q.rows_report(Y, s.int8_logits(P, X, 512).argmax(1), ROWS, '202', s.VAL_ROWS)
        other = json.loads(json.dumps(report))
        other['validation_all']['confusion_matrix'][0][0] += 1
        with mock.patch.object(s, 'VAL_EXCLUDED', '202'), mock.patch.object(s.base, 'read_split', lambda name: (X, Y, ROWS) if name == 'val' else self.fail(name)):
            with mock.patch.object(s, 'read_json', lambda p: {'runs': {'minmax': {'rows': {'int8_s10': json.loads(json.dumps(report))}}}}):
                self.assertTrue(s.validation_check(P)['equal_to_package'])
            with mock.patch.object(s, 'read_json', lambda p: {'runs': {'minmax': {'rows': {'int8_s10': other}}}}), self.assertRaisesRegex(ValueError, 'validation'):
                s.validation_check(P)


class EvaluateTests(unittest.TestCase):
    def test_labels_equal_the_reference(self):
        layers, label = ref.run(P, X)
        self.assertEqual([r[9] for r in TABLE], label.tolist())
        logits = np.array([[float(v) for v in r[10:15]] for r in TABLE])
        self.assertTrue(np.array_equal(logits, ref.dequantize_logits(P, layers['fc2'])))

    def test_table_has_the_columns_and_beats_of_the_quality_round(self):
        rows = list(csv.DictReader(q.csv_text(q.FIELDS, TABLE).splitlines()))
        self.assertEqual(list(rows[0]), q.FIELDS)
        self.assertEqual([[r[k] for k in s.KEYS] for r in rows], [[r[k] for k in s.KEYS] for r in FP32])
        self.assertEqual({(r['path'], r['s0c_body_B']) for r in rows}, {('s10-int8', '')})

    def test_confusion_and_agreement_by_hand(self):
        label = ref.run(P, X)[1]
        keep = [i for i, r in enumerate(ROWS) if r['record_id'] != '202']
        self.assertTrue(0 < len(keep) < len(ROWS))
        for name, idx in (('test_main', keep), ('test_aux22', range(len(ROWS)))):
            m = [[sum(Y[i] == a and label[i] == b for i in idx) for b in range(5)] for a in range(5)]
            self.assertEqual(RESULT['rows'][name]['confusion_matrix'], m)
            self.assertEqual(RESULT['agreement_with_fp32_A'][name]['labels_equal'], sum(int(FP32[i]['predicted_class']) == label[i] for i in idx))

    def test_gate_is_exact(self):
        value = Fraction(RESULT['gate']['value_exact'])
        self.assertEqual(value, Fraction(RESULT['rows']['test_main']['macro_f1_NSVF_fixed4_exact']))
        for threshold, passes in ((value, True), (value + Fraction(1, 10**30), False)):
            r, _ = s.evaluate(P, X, Y, ROWS, FP32, {'gate': {'threshold_exact': str(threshold), 'rule': 'x'}})
            self.assertIs(r['gate']['passes'], passes)

    def test_refusals(self):
        swapped = [FP32[1], FP32[0], *FP32[2:]]
        relabelled = [{**FP32[0], 'true_class': str((int(FP32[0]['true_class']) + 1) % 5)}, *FP32[1:]]
        for fp32 in (swapped, relabelled, FP32[:-1]):
            with self.assertRaisesRegex(ValueError, 'Beats differ'):
                s.evaluate(P, X, Y, ROWS, fp32, SUMMARY)
        real = s.int8_logits
        with mock.patch.object(s, 'int8_logits', lambda p, x, n: real(p, x, n) + (n == s.BATCHES[1])), self.assertRaisesRegex(ValueError, 'two passes'):
            s.evaluate(P, X, Y, ROWS, FP32, SUMMARY)

    def test_reference_rows_check_the_hash(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'predictions.csv'
            path.write_text('path,row_index\nfp32_A,0\nint8_s0,0\nfp32_A,1\n', encoding='utf-8')
            self.assertEqual([r['row_index'] for r in s.reference_rows(path, s.sha(path))], ['0', '1'])
            with self.assertRaises(ValueError):
                s.reference_rows(path, '0'*64)


class RunTests(unittest.TestCase):
    def run_with(self, root, items=('s10',), validation=None, read=None):
        auth = root/'auth.json'
        auth.write_text('{}', encoding='utf-8')
        issued = {'approved_by': 'test', 'attempt': 1, 'allow_items': list(items), 's10_golden_evidence': 'test'}
        real = s.read_json
        summary = {**SUMMARY, 'files_sha256': {'predictions.csv': 'x'}}
        with mock.patch.object(ds2, 'require_authorization', lambda p: issued), mock.patch.object(ds2.new_output, '__defaults__', (root/'out',)), \
                mock.patch.object(ds2, 'preflight', lambda: {}), mock.patch.object(s, 'validation_check', validation or (lambda p: {'ok': True})), \
                mock.patch.object(s.base, 'read_split', read or (lambda name: (X, Y, ROWS) if name == 'test_aux22' else self.fail(name))), \
                mock.patch.object(s, 'reference_rows', lambda path, h: FP32), \
                mock.patch.object(s, 'read_json', lambda p: summary if Path(p).name == 'summary.json' else real(p)):
            return s.run(auth)

    def test_whole_run_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            r = self.run_with(root)
            out = root/'out/attempt-1/s10-int8'
            self.assertEqual(json.loads((out/'run-result.json').read_text(encoding='utf-8')), json.loads(json.dumps(r)))
            self.assertEqual((r['predictions']['sha256'], r['predictions']['rows']), (s.sha(out/'predictions.csv'), 60))
            self.assertEqual((r['rows'], r['gate'], r['path']), (RESULT['rows'], RESULT['gate'], 's10-int8'))
            with self.assertRaisesRegex(ValueError, 'already completed'):
                self.run_with(root)

    def test_stops_before_ds2(self):
        def fail(p):
            raise ValueError('DS1 validation result differs')
        closed = mock.Mock(side_effect=AssertionError('DS2 read'))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, 'DS1 validation'):
                self.run_with(Path(d), validation=fail, read=closed)
            with self.assertRaisesRegex(ValueError, 'does not allow item s10'):
                self.run_with(Path(d), items=('a',), read=closed)
            self.assertFalse((Path(d)/'out').exists())
        with mock.patch.object(s.base, 'read_split', closed), self.assertRaisesRegex(ValueError, 'external authorization'):
            s.run(None)


if __name__ == '__main__':
    unittest.main()
