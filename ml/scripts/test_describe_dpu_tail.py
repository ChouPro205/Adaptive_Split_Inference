"""describe_dpu_tail.py on synthetic files only: counts against a slow second computation, the guards and the output. Never reads
MITDB, DS1 or DS2 files."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import check_dpu_predictions as c
import describe_dpu_tail as t
from test_check_dpu_predictions import FIELDS, NAMES, REF_PATHS, rewrite
from week3_common import sha

N, RECORDS = 240, ('118', '119', '205', '207')


def make(base, seed=0, edit=None):
    """A CPU round and 11 DPU files with many clipped logits and ties, and the checker report that binds them."""
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 5, N)
    cpu, dpu = {}, {}
    for p in REF_PATHS:
        cpu[p] = np.round(rng.normal(0, 9, (N, 5)), 3)
    for name in c.PATHS:
        noisy = cpu[c.COMPARATOR[name]] + rng.normal(0, 2, (N, 5))
        dpu[name] = np.clip(np.round(noisy*8)/8, -16, 15.875)
        some = rng.random(N) < 0.1
        dpu[name][some, 1] = dpu[name][some].max(axis=1)
    ident = lambda k: [k, RECORDS[k % 4], f'P{RECORDS[k % 4]}', 100 + 7*k]  # noqa: E731
    (base/'cpu').mkdir(parents=True)
    (base/'dpu').mkdir()
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(FIELDS)
    for p in REF_PATHS:
        for k in range(N):
            w.writerow([p, '20261101', 'deployment', *ident(k), 'N', int(y[k]), int(np.argmax(cpu[p][k])), *map(repr, map(float, cpu[p][k])), ''])
    (base/'cpu/predictions.csv').write_bytes(buf.getvalue().encode())
    (base/'cpu/summary.json').write_text(json.dumps({'rows': NAMES, 'excluded_record_for_first_row': '118', 'gate': {'threshold_exact': '1/2'}}), encoding='utf-8')
    for name in c.PATHS:
        buf = io.StringIO(newline='')
        w = csv.writer(buf, lineterminator='\n')
        w.writerow(c.REQUIRED + (['xc_match'] if name == 'dpu_s0c' else []))
        for k in range(N):
            w.writerow([*ident(k), int(y[k]), int(np.argmax(dpu[name][k])), *map(repr, map(float, dpu[name][k])), *(['1'] if name == 'dpu_s0c' else [])])
        (base/f'dpu/{name}.csv').write_bytes(buf.getvalue().encode())
    if edit:
        edit(base/'dpu')
    profile = {'reference': str(base/'cpu'), 'rows': N, 'main_rows': N*3//4, 'excluded': '118', 'row_names': NAMES,
               'pins': {n: sha(base/'cpu'/n) for n in ('predictions.csv', 'summary.json')}}
    report = c.check(base/'dpu', profile=profile)
    (base/'report.json').write_text(json.dumps(report), encoding='utf-8')
    source = {'dpu_dir': str(base/'dpu'), 'report': str(base/'report.json'), 'report_sha256': sha(base/'report.json')}
    return source, profile, y, cpu, dpu


class DescribeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.source, cls.profile, cls.y, cls.cpu, cls.dpu = make(Path(cls.tmp.name)/'a')
        cls.d = t.describe('val', source=cls.source, profile=cls.profile)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def slow(self, name, keep):
        """Counts beat by beat with plain Python."""
        out = {'beats': 0, 'high_cells': 0, 'low_cells': 0, 'beats_high': 0, 'beats_low': 0, 'beats_tie': 0, 'high_and_tie': 0, 'high_or_tie': 0}
        for k in range(N):
            v = [float(x) for x in self.dpu[name][k]]
            label, cpu = v.index(max(v)), max(range(5), key=lambda j: (self.cpu[c.COMPARATOR[name]][k][j], -j))
            if keep(k, label != cpu):
                high, low, tie = v.count(15.875), v.count(-16.0), v.count(max(v)) > 1
                for key, n in (('beats', 1), ('high_cells', high), ('low_cells', low), ('beats_high', high > 0), ('beats_low', low > 0), ('beats_tie', tie),
                               ('high_and_tie', high > 0 and tie), ('high_or_tie', high > 0 or tie)):
                    out[key] += int(n)
        return out

    def test_every_count(self):
        seen = 0
        for name in c.PATHS:
            for row, main in zip(NAMES, (True, False)):
                r, inside = self.d['paths'][name]['rows'][row], lambda k: not main or RECORDS[k % 4] != '118'
                want = self.slow(name, lambda k, _: inside(k))
                self.assertEqual(r['all_beats'], {k: want[k] for k in t.COUNTS})
                for i, cls in enumerate(t.CLASSES):
                    want = self.slow(name, lambda k, _: inside(k) and self.y[k] == i)
                    self.assertEqual(r['by_true_class'][cls], {k: want[k] for k in t.COUNTS})
                    self.assertEqual(sum(r['high_cells_true_class_by_logit'][cls].values()), want['high_cells'])
                for key, flag in (('label_differs_from_cpu', True), ('label_same_as_cpu', False)):
                    want, got = self.slow(name, lambda k, differs: inside(k) and differs == flag), r[key]
                    self.assertEqual([got[k] for k in ('beats', 'beats_high', 'beats_low', 'beats_tie', 'beats_high_and_tie', 'beats_high_or_tie')],
                                     [want[k] for k in ('beats', 'beats_high', 'beats_low', 'beats_tie', 'high_and_tie', 'high_or_tie')])
                    self.assertEqual(got['rate_tie'], want['beats_tie']/want['beats'])
                    seen += min(want['beats_high'], want['beats_low'], want['beats_tie'], want['high_and_tie'])
            for x in self.d['paths'][name]['by_record']:
                want = self.slow(name, lambda k, _: RECORDS[k % 4] == x['record_id'])
                self.assertEqual({k: x[k] for k in t.COUNTS}, {k: want[k] for k in t.COUNTS})
                self.assertEqual(x['label_differs'], self.slow(name, lambda k, differs: RECORDS[k % 4] == x['record_id'] and differs)['beats'])
                self.assertEqual(x['in_main_row'], x['record_id'] != '118')
        self.assertGreater(seen, 50)                                    # The synthetic files contain every case.

    def test_parts_add_up(self):
        for v in self.d['paths'].values():
            for r in v['rows'].values():
                self.assertEqual(sum(x['high_cells'] for x in r['by_true_class'].values()), r['all_beats']['high_cells'])
                self.assertEqual(r['label_differs_from_cpu']['beats_tie'] + r['label_same_as_cpu']['beats_tie'], r['all_beats']['beats_tie'])
            self.assertEqual(sum(x['low_cells'] for x in v['by_record']), v['rows'][NAMES[1]]['all_beats']['low_cells'])
            self.assertEqual(sum(x['beats'] for x in v['by_record'] if x['in_main_row']), v['rows'][NAMES[0]]['all_beats']['beats'])

    def test_comparators(self):
        self.assertEqual({p: v['cpu_path'] for p, v in self.d['paths'].items()}, {**{f'dpu_s{s}': f'int8_s{s}' for s in range(10)}, 'dpu_s0c': 's0c'})

    def test_marks(self):
        v = np.array([[15.875, 15.875, 0, 0, 0], [15.75, 15.875, -16, -16, 0], [1, 1, 2, 0, 0], [-16, -15.875, -16, -16, -16], [3, 0, 3, 3, 0]])
        high, low, tie = t.marks(v)
        self.assertEqual((high.sum(axis=1).tolist(), low.sum(axis=1).tolist(), tie.tolist()), ([2, 1, 0, 0, 0], [0, 2, 0, 4, 0], [True, False, False, False, True]))
        for bad, text in ((0.1, 'multiple of 1/8'), (16.0, 'outside'), (-16.125, 'outside')):
            with self.assertRaisesRegex(ValueError, text):
                t.marks(np.array([[bad, 0, 0, 0, 0]]))

    def test_empty_group_has_no_rate(self):
        n = np.zeros(3, bool)
        self.assertIsNone(t.group(n, np.zeros((3, 5), bool), np.zeros((3, 5), bool), n)['rate_high'])

    def test_label_must_be_the_first_of_the_tied_logits(self):
        v = np.array([[1.0, 1.0, 0, 0, 0]])
        with self.assertRaisesRegex(ValueError, 'not the first'):
            t.describe_path(np.array([1]), v, np.array([0]), np.array([0]), np.array(['119']), '118', NAMES)

    def test_changed_inputs_are_refused(self):
        base = Path(self.tmp.name)/'b'
        source, profile, *_ = make(base, seed=1)
        with self.assertRaisesRegex(ValueError, 'differs from the pinned one'):
            t.describe('val', source={**source, 'report_sha256': '0'*64}, profile=profile)
        with self.assertRaisesRegex(ValueError, 'does not accept'):
            t.describe('ds2', source=source, profile=profile)

        def swap(h, b):
            b[3][h.index('logit_Q')] = '-7.0'
            return h, b
        rewrite(base/'dpu/dpu_s4.csv', swap)
        with self.assertRaisesRegex(ValueError, 'dpu_s4.csv differs'):
            t.describe('val', source=source, profile=profile)

    def test_output_has_no_beat_level_rows_and_is_deterministic(self):
        a, b = t.files(self.d), t.files(t.describe('val', source=self.source, profile=self.profile))
        self.assertEqual(a, b)
        self.assertEqual(sorted(a), ['SHA256SUMS.txt', 'by_record.csv', 'description.json', 'table.md'])
        self.assertEqual(len(a['by_record.csv'].splitlines()), 1 + 11*len(RECORDS))
        self.assertTrue(b'r_peak' not in a['description.json'] and b'row_index' not in a['description.json'])
        self.assertTrue(json.loads(a['description.json'])['status'].startswith('DESCRIPTIVE_ONLY'))
        self.assertTrue(a['table.md'].startswith(b'Descriptive only, written after DS2 was seen.'))

    def test_real_run_needs_the_committed_script(self):
        done = mock.Mock(returncode=0, stdout=b'other bytes')
        with mock.patch.object(t.subprocess, 'run', return_value=done), mock.patch.object(t, 'describe') as d:
            with self.assertRaisesRegex(ValueError, 'commit it before the run'):
                t.main(['--mode', 'ds2', '--output', str(Path(self.tmp.name)/'out')])
            d.assert_not_called()

    def test_sources(self):
        self.assertEqual(set(t.SOURCES), {'ds2', 'val'})
        for s in t.SOURCES.values():
            self.assertEqual(sha(t.ROOT/s['report']), s['report_sha256'])
            self.assertTrue(all(s[k].startswith('ml/') for k in ('dpu_dir', 'report')))     # Relative paths only in the output.


if __name__ == '__main__':
    unittest.main(verbosity=1)
