"""DPU prediction checker on synthetic CPU-round outputs only: blocking conditions, SHA256SUMS, the S0c x_c rule and the
reported numbers. Never reads MITDB, DS1 or DS2 files."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import check_dpu_predictions as c
from week3_common import sha

N = 60
RECORDS = ['118', '119', '205']
NAMES = ['validation_without_118', 'validation_all']
REF_PATHS = ['fp32_A', *[f'int8_s{s}' for s in range(10)], 's0c']
FIELDS = ['path', 'seed', 'role', 'row_index', 'record_id', 'patient_id', 'r_peak_sample', 'original_symbol',
          'true_class', 'predicted_class', 'logit_N', 'logit_S', 'logit_V', 'logit_F', 'logit_Q', 's0c_body_B']


def write_reference(directory, seed=0):
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 5, N)
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(FIELDS)
    for p in REF_PATHS:
        logits = rng.standard_normal((N, 5))
        logits[np.arange(N), y] += rng.random(N) < 0.8  # mostly right, a few wrong
        for k in range(N):
            rec = RECORDS[k % 3]
            w.writerow([p, '20261101', 'deployment', k, rec, f'P{rec}', 100 + 7*k, 'N', int(y[k]), int(np.argmax(logits[k])),
                        *[repr(float(v)) for v in logits[k]], ''])
    directory.mkdir(parents=True)
    (directory/'predictions.csv').write_bytes(buf.getvalue().encode('utf-8'))
    (directory/'summary.json').write_text(json.dumps({'rows': NAMES, 'excluded_record_for_first_row': '118',
                                                      'gate': {'threshold_exact': '1/2'}}), encoding='utf-8')
    return {'reference': str(directory), 'rows': N, 'main_rows': 40, 'excluded': '118', 'row_names': NAMES,
            'pins': {n: sha(directory/n) for n in ('predictions.csv', 'summary.json')}}


def rewrite(path, edit):
    """Apply edit(header, rows) to a DPU CSV and write it back (UTF-8, LF)."""
    with path.open(encoding='utf-8', newline='') as f:
        rows = list(csv.reader(f))
    header, body = rows[0], rows[1:]
    header, body = edit(header, body)
    buf = io.StringIO(newline='')
    csv.writer(buf, lineterminator='\n').writerows([header, *body])
    path.write_bytes(buf.getvalue().encode('utf-8'))


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.profile = write_reference(base/'cpu')
        self.dpu = base/'dpu'
        c.standin(self.dpu, profile=self.profile)

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, **kw):
        return c.check(self.dpu, profile=self.profile, **kw)

    def test_standin_meets_conditions_and_equals_cpu_paths(self):
        r = self.run_check(sha256sums=self.dpu/'SHA256SUMS.txt')
        self.assertTrue(r['conditions']['met'], r['conditions']['failures'])
        self.assertEqual(set(r['reported_only']), set(c.PATHS))
        for name, n in r['reported_only'].items():
            a = n['agreement'][c.COMPARATOR[name]]
            self.assertEqual(a['rate_all'], 1.0)
            self.assertEqual(a['logit_abs_error']['max'], 0.0)
            self.assertEqual(n['tier1']['max_difference'], 0)  # (40 - 1) // 200
        self.assertEqual(r['reported_only']['dpu_s0c']['xc_mismatch']['beats'], 0)
        self.assertEqual(r['reported_only']['dpu_s0c']['tier1']['difference'], 0)  # reference is the s0c CPU path

    def test_missing_file_fails(self):
        (self.dpu/'dpu_s7.csv').unlink()
        r = self.run_check()
        self.assertFalse(r['conditions']['met'])
        self.assertIn('dpu_s7: file missing', r['conditions']['failures'])

    def test_short_file_fails_rows_and_order(self):
        rewrite(self.dpu/'dpu_s2.csv', lambda h, b: (h, b[:-1]))
        failures = self.run_check()['conditions']['failures']
        self.assertIn('dpu_s2: rows', failures)
        self.assertIn('dpu_s2: order', failures)

    def test_swapped_rows_fail_order(self):
        rewrite(self.dpu/'dpu_s3.csv', lambda h, b: (h, [b[1], b[0], *b[2:]]))
        r = self.run_check()
        self.assertEqual(r['conditions']['failures'], ['dpu_s3: order'])
        self.assertEqual(r['files']['dpu_s3']['problems']['order_first_row_index'], [0, 1])
        self.assertNotIn('dpu_s3', r['reported_only'])

    def test_error_rows(self):
        def bad_class(h, b):
            b[4][h.index('predicted_class')] = '7'
            return h, b

        def nan_logit(h, b):
            b[5][h.index('logit_S')] = 'nan'
            return h, b

        def not_argmax(h, b):
            i = h.index('predicted_class')
            b[6][i] = str((int(b[6][i]) + 1) % 5)
            return h, b

        def short_row(h, b):
            b[7] = b[7][:-1]
            return h, b
        for name, edit, reason in [('dpu_s1', bad_class, 'predicted_class outside 0-4'), ('dpu_s4', nan_logit, 'non-finite logit'),
                                   ('dpu_s5', not_argmax, 'predicted_class is not the first argmax of the logits'),
                                   ('dpu_s6', short_row, 'field count differs from header')]:
            rewrite(self.dpu/f'{name}.csv', edit)
            r = self.run_check()
            self.assertIn(f'{name}: error_rows', r['conditions']['failures'])
            first = r['files'][name]['problems']['error_rows_first']
            self.assertTrue(any(reason in v for v in first.values()), first)

    def test_s0c_needs_xc_match_column_and_values(self):
        rewrite(self.dpu/'dpu_s0c.csv', lambda h, b: (h[:-1], [row[:-1] for row in b]))
        r = self.run_check()
        self.assertIn('dpu_s0c: columns', r['conditions']['failures'])
        self.assertEqual(r['files']['dpu_s0c']['problems']['missing_columns'], ['xc_match'])

    def test_xc_match_value_two_is_error(self):
        def two(h, b):
            b[3][h.index('xc_match')] = '2'
            return h, b
        rewrite(self.dpu/'dpu_s0c.csv', two)
        self.assertIn('dpu_s0c: error_rows', self.run_check()['conditions']['failures'])

    def test_xc_mismatch_is_reported_not_blocking(self):
        def zeros(h, b):
            for k in (3, 10):
                b[k][h.index('xc_match')] = '0'
            return h, b
        rewrite(self.dpu/'dpu_s0c.csv', zeros)
        r = self.run_check()
        self.assertTrue(r['conditions']['met'], r['conditions']['failures'])
        n = r['reported_only']['dpu_s0c']
        self.assertEqual(n['xc_mismatch']['row_index'], [3, 10])
        s = n['section_14_1']
        self.assertEqual(s['main_without_mismatched']['validation_all']['samples'], N - 2)
        self.assertEqual(s['secondary_mismatched_as_wrong']['validation_all']['samples'], N)
        self.assertGreaterEqual(n['tier1']['difference'], 0)

    def test_sha256sums_mismatch_fails(self):
        sums = self.dpu/'SHA256SUMS.txt'
        text = sums.read_text(encoding='utf-8').replace(sha(self.dpu/'dpu_s9.csv'), '0'*64)
        sums.write_text(text, encoding='utf-8')
        self.assertEqual(self.run_check(sha256sums=sums)['conditions']['failures'], ['dpu_s9: sha256sums'])

    def test_bom_and_crlf_are_noted_not_blocking(self):
        p = self.dpu/'dpu_s8.csv'
        p.write_bytes(b'\xef\xbb\xbf' + p.read_bytes().replace(b'\n', b'\r\n'))
        r = self.run_check()
        self.assertTrue(r['conditions']['met'], r['conditions']['failures'])
        self.assertTrue(r['files']['dpu_s8']['bom'] and r['files']['dpu_s8']['crlf'])

    def test_extra_column_is_listed_not_blocking(self):
        rewrite(self.dpu/'dpu_s0.csv', lambda h, b: ([*h, 'logits_hex_le'], [[*row, 'ab'] for row in b]))
        r = self.run_check()
        self.assertTrue(r['conditions']['met'])
        self.assertEqual(r['files']['dpu_s0']['extra_columns'], ['logits_hex_le'])

    def test_tier1_and_tier2_are_reported_only(self):
        def all_wrong(h, b):
            yi, pi, li = h.index('true_class'), h.index('predicted_class'), h.index('logit_N')
            for row in b:
                wrong = (int(row[yi]) + 1) % 5
                row[pi] = str(wrong)
                row[li:li + 5] = ['0.0']*5
                row[li + wrong] = '1.0'
            return h, b
        rewrite(self.dpu/'dpu_s5.csv', all_wrong)
        r = self.run_check()
        self.assertTrue(r['conditions']['met'])
        n = r['reported_only']['dpu_s5']
        self.assertFalse(n['tier1']['passes'])
        self.assertEqual(n['tier1']['correct_dpu'], 0)
        self.assertLess(n['agreement']['int8_s5']['rate_all'], 1.0)
        self.assertGreater(n['agreement']['int8_s5']['logit_abs_error']['max'], 0.0)

    def test_reference_pin_is_enforced(self):
        bad = {**self.profile, 'pins': {**self.profile['pins'], 'summary.json': '0'*64}}
        with self.assertRaisesRegex(ValueError, 'pinned'):
            c.check(self.dpu, profile=bad)

    def ds2_like(self, flag=True):
        ref = Path(self.profile['reference'])
        s = json.loads((ref/'summary.json').read_text(encoding='utf-8'))
        s['files_sha256'] = {'predictions.csv': sha(ref/'predictions.csv')}
        if flag:
            s['test_main_equals_aux22_without_202'] = True
        (ref/'summary.json').write_text(json.dumps(s), encoding='utf-8')
        return {**self.profile, 'pins': None}, sha(ref/'summary.json')

    def test_ds2_branch_binds_summary(self):
        profile, summary_sha = self.ds2_like()
        r = c.check(self.dpu, profile=profile, expect_summary_sha=summary_sha)
        self.assertTrue(r['conditions']['met'], r['conditions']['failures'])
        with self.assertRaisesRegex(ValueError, 'expected SHA-256'):
            c.check(self.dpu, profile=profile, expect_summary_sha='0'*64)

    def test_ds2_branch_refuses_other_summary(self):
        profile, _ = self.ds2_like(flag=False)
        with self.assertRaisesRegex(ValueError, 'not the DS2 round summary'):
            c.check(self.dpu, profile=profile)

    def test_scorer_is_the_locked_script(self):
        self.assertEqual(sha(Path(c.q.__file__)), c.SCORER_SHA)

    def test_profiles_match_the_rounds(self):
        self.assertEqual((c.PROFILES['val']['rows'], c.PROFILES['val']['main_rows'], c.PROFILES['val']['excluded']), (9523, 7246, '118'))
        self.assertEqual((c.PROFILES['ds2']['rows'], c.PROFILES['ds2']['main_rows'], c.PROFILES['ds2']['excluded']), (49687, 47552, '202'))
        self.assertEqual((47552 - 1)//200, 237)


if __name__ == '__main__':
    unittest.main()
