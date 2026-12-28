"""recompute_ds2_privacy.py against one whole synthetic run of attack_m1_v3_ds2.py (three made-up patients) and one of the s10 scorer on
random beats: every number is reproduced, and a changed number, winner, label or file is found. Reads no MITDB file."""
import contextlib
import csv
import io
import json
import shutil
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np

import attack_m1_v3_ds2 as ds2
import recompute_ds2_privacy as r
import score_s10_int8_ds2 as s10
from test_attack_m1_v3_ds2 import beats, decoder_data
from week3_common import sha, text, write_json

CFG = {**ds2.v3.settings(), 'max_epochs': 1, 'k_values': [1, 10], 'k_resamples': 2000}      # bootstrap and draws as in the real run


def tiny_attack_run(root, attempt=1):
    """One `run` of the DS2 runner with synthetic loaders; returns its output directory, the counts and the settings to recompute."""
    root = Path(root)
    rows, x = beats()
    split, aux = ds2.ds2_split(rows), decoder_data()
    auth = root/'any-authorization.json'
    auth.write_text('{}', encoding='utf-8')
    issued = {'approved_by': 'test', 'attempt': attempt, 'allow_items': list(ds2.ITEMS)}
    counts = {'ds2': ds2.split_counts(split, len(x)), 'ds1_train': ds2.aux_counts(aux.split)}
    plan = ds2.read_json(ds2.ROOT/ds2.PLAN)
    with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(ds2, 'require_authorization', lambda p: issued), mock.patch.object(ds2, 'preflight', lambda: {'counts': counts}), \
            mock.patch.object(ds2.v3, 'settings', lambda: CFG), mock.patch.object(ds2, 'plan', lambda: plan), mock.patch.object(ds2, 'load_aux', lambda p: aux), \
            mock.patch.object(ds2.new_output, '__defaults__', (root/'out',)), mock.patch.object(ds2, 'load_ds2', lambda p: (x, split)):
        ds2.run(auth, 'cpu')
    return root/f'out/attempt-{attempt}/attack', counts, {'n': 3, 'test': counts['ds2']['test'], 'k_values': [1, 10]}


def tiny_s10_run(root, n=300):
    """The scorer on random beats with a stand-in of the quality round; returns directory, predictions of that round, its summary and n."""
    root = Path(root)
    p = s10.package()
    x, y, rows, fp32, _ = s10.random_round(n)
    c = r.confusion([q for q in fp32 if q['record_id'] != '202'])
    threshold = Fraction(19, 20)*r.macro_f1(c)
    result, table = s10.evaluate(p, x, y, rows, fp32, {'gate': {'threshold_exact': str(threshold), 'rule': 'test'}})
    out = root/'s10-int8'
    text(out/'predictions.csv', s10.q.csv_text(s10.q.FIELDS, table))
    buf = io.StringIO(newline='')
    w = csv.DictWriter(buf, ['path', *fp32[0]], lineterminator='\n')
    w.writeheader()
    w.writerows({'path': q, **row} for q in ('fp32_A', 'other') for row in fp32)
    text(root/'quality.csv', buf.getvalue())
    write_json(out/'run-result.json', {**result, 'predictions': {'sha256': sha(out/'predictions.csv'), 'rows': n}})
    return out, root/'quality.csv', {'gate': {'threshold_exact': str(threshold)}, 'files_sha256': {'predictions.csv': sha(root/'quality.csv')}}, n


class AttackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out, cls.counts, cls.cfg = tiny_attack_run(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def parts(self, sources=('s0', 's1', 's2', 's7', 's9', 's10', 's0c')):
        """The same calls as r.attack, in this process."""
        cfg = {**r.SETTINGS, **self.cfg}
        for s in sources:
            r.scores((str(self.out), s, cfg))
            for k in cfg['k_values']:
                r.votes((str(self.out), s, k, cfg))
        r.comparison(self.out, cfg)

    def changed(self, name, change, sources):
        path, keep = self.out/name, (self.out/name).read_bytes()
        doc = json.loads(keep)
        change(doc)
        path.write_text(json.dumps(doc), encoding='utf-8')
        try:
            with self.assertRaises(r.Differs, msg=name):
                self.parts(sources)
        finally:
            path.write_bytes(keep)

    def test_every_number_is_reproduced(self):
        got = r.attack(self.out, self.cfg, workers=2)
        self.assertEqual(got['status'], 'ALL_EQUAL_WITHIN_1e-12')
        # 8 naive x (3 Adv + mean + Pi), 44 composites x (3 + mean), 11 sources x Pi and their 27 + 17 + 7 variants.
        self.assertEqual(got['compared']['scores'], 8*5 + 44*4 + 11 + 27 + 17 + 7)
        self.assertEqual(got['compared']['intervals'], 2*(8 + 11))
        attackers = 8 + 27 + 17
        self.assertEqual(got['mean_aggregator_rows_not_recomputed'], attackers*2*2)
        self.assertEqual(got['compared']['votes'], attackers*2*2*(2*3 + 3) + 12*2)
        self.assertEqual(got['compared']['vote_intervals'], attackers*2*2*2)
        self.assertEqual(got['compared']['comparison'], 12*13)

    def test_changed_numbers_are_found(self):
        up = lambda d, *path: self._bump(d, path)  # noqa: E731
        for name, path, sources in (
                ('s2-rho0.json', ('B_naive', 'seeds', 1, 'Adv'), ('s2',)), ('s0c-rho0.json', ('B_naive', 'Pi'), ('s0c',)), ('s9-rho0.json', ('B_naive', 'ci95', 'low'), ('s9',)),
                ('part-b-result.json', ('composites', 's0-to-s8', 'seeds', 0, 'Adv'), ('s0',)), ('part-b-result.json', ('Pi_v3', 's9', 'Pi_v3'), ('s9',)),
                ('part-b-result.json', ('Pi_v3', 's2', 'ci95', 'high'), ('s2',)), ('b17-result.json', ('Pi_upper', 's7', 'Pi_upper'), ('s7',)),
                ('b17-result.json', ('composites', 's1-to-s2', 'Adv_mean'), ('s1',)), ('part-d-result.json', ('rows', 's2', 'k', '10', 'rows', 0, 'Adv_per_seed', 2), ('s2',)),
                ('part-d-result.json', ('rows', 's2', 'k', '10', 'rows', 1, 'ci95', 'high'), ('s2',)), ('part-d-result.json', ('rows', 's10', 'k', '10', 'Pi_k'), ('s10',)),
                ('k17-result.json', ('rows', 's1', 'k', '1', 'rows', 1, 'Adv_mean'), ('s1',)), ('comparison-ds1-ds2.json', ('rows', 's4', 'delta_DS2_minus_DS1', 'Pi'), ()),
                ('comparison-ds1-ds2.json', ('rows', 's3', 'DS1', 'Pi'), ()), ('comparison-ds1-ds2.json', ('rows', 's0', 'DS2', 'Pi_k_variants_of_DS1'), ()),
                ('run-result.json', ('Pi_k10_DS2', 's8'), ())):
            with self.subTest(name=name, path=path):
                self.changed(name, lambda d: up(d, *path), sources)

    @staticmethod
    def _bump(d, path):
        for key in path[:-1]:
            d = d[key]
        d[path[-1]] += 1e-9

    def test_changed_winner_pair_key_or_rows_are_found(self):
        self.changed('part-b-result.json', lambda d: d['Pi_v3']['s0'].update(winner='s0 other'), ('s0',))
        self.changed('part-d-result.json', lambda d: d['rows']['s2'].update(pair_key=9), ('s2',))
        self.changed('k17-result.json', lambda d: d['rows']['s7']['k']['10']['winner'].update(mode='other'), ('s7',))
        self.changed('part-d-result.json', lambda d: d['rows']['s9']['k']['10']['rows'].pop(), ('s9',))
        self.changed('comparison-ds1-ds2.json', lambda d: d['rows']['s1']['DS2'].pop('bound'), ())

    def test_a_winner_changed_in_both_files_is_found(self):
        path = self.out/'comparison-ds1-ds2.json'
        keep = path.read_bytes()
        d = json.loads(keep)
        d['rows']['s0']['DS2']['winner'] = 's0 other'
        path.write_text(json.dumps(d), encoding='utf-8')
        try:
            self.changed('part-b-result.json', lambda d: d['Pi_v3']['s0'].update(winner='s0 other'), ('s0',))
        finally:
            path.write_bytes(keep)

    def test_shared_variants_leave_out_the_soft_vote_ds1_lacks(self):
        """A soft vote of B_naive that is the strongest row changes the DS1-DS2 column at s9, not at s2, where DS1 has none."""
        path, cfg = self.out/'part-d-result.json', {**r.SETTINGS, **self.cfg}
        keep = path.read_bytes()
        try:
            for src, found in (('s2', False), ('s9', True)):
                d = json.loads(keep)
                row = next(x for x in d['rows'][src]['k']['10']['rows'] if x['attacker'] == f'{src} B_naive' and x['aggregator'] == 'soft')
                row['Adv_mean'] = 2.0
                path.write_text(json.dumps(d), encoding='utf-8')
                with self.assertRaises(r.Differs) if found else contextlib.nullcontext():
                    r.comparison(self.out, cfg)
        finally:
            path.write_bytes(keep)

    def test_label_that_is_not_the_argmax_is_found(self):
        """One wrong label replaced by another wrong label changes no score, only the agreement with the log-probabilities."""
        path = self.out/'s10-rho0-arrays.npz'
        with np.load(path) as d:
            a = {k: d[k].copy() for k in d.files}
        i = int(np.flatnonzero(a['pred_seed20261030'] != a['test_labels'])[0])
        a['pred_seed20261030'][i] = 3 - a['pred_seed20261030'][i] - a['test_labels'][i]
        with tempfile.TemporaryDirectory() as t:
            np.savez(Path(t)/'x.npz', **a)
            with self.assertRaisesRegex(SystemExit, 'not the argmax'):
                r.predictions(Path(t)/'x.npz')

    def test_changed_predictions_are_found(self):
        for name, source in (('s9-rho0-arrays.npz', 's9'), ('composite-s7-to-s8.npz', 's7')):
            path, keep = self.out/name, (self.out/name).read_bytes()
            for both in (False, True):
                with np.load(path) as d:
                    a = {k: d[k].copy() for k in d.files}
                i, label = 5, int(a['test_labels'][5])
                new = (label + 1) % 3 if a['pred_seed20261030'][i] == label else label      # right becomes wrong, or wrong right
                a['pred_seed20261030'][i] = new
                if both:                                            # a consistent change of label and log-probability
                    a['logprob_seed20261030'][i, new] = 1.0
                np.savez(path, **a)
                try:
                    with self.assertRaises(r.Differs, msg=(name, both)):
                        self.parts((source,))
                finally:
                    path.write_bytes(keep)

    def test_missing_file_is_found(self):
        path = self.out/'composite-s0-to-s2.npz'
        keep = path.read_bytes()
        path.unlink()
        try:
            with self.assertRaisesRegex(SystemExit, '44 composites'):
                r.attack(self.out, self.cfg, workers=0)
        finally:
            path.write_bytes(keep)

    def test_settings_are_those_of_the_plan(self):
        p = ds2.read_json(ds2.ROOT/ds2.PLAN)
        c, s = p['data']['counts']['ds2'], p['seeds']
        self.assertEqual((r.SETTINGS['n'], r.SETTINGS['test'], r.SETTINGS['resamples'], r.SETTINGS['k_values']), (c['n_identities'], c['test'], s['bootstrap_resamples'], p['items']['a']['k_values']))
        self.assertEqual((list(r.SEEDS), r.BOOTSTRAP_SEED, r.BLOCK, r.SETTINGS['draws'], r.SETTINGS['k_ci']), (s['attackers'], s['bootstrap'], s['bootstrap_block_beats'], 200, 10))
        self.assertEqual(r.KEYS, {**p['items']['a']['pair_keys'], **p['items']['k17']['pair_keys']})
        self.assertEqual(tuple(r.NO_SOFT_ON_DS1), ds2.NO_SOFT_ON_DS1)


class S10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.args = tiny_s10_run(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_reproduced(self):
        got = r.s10(*self.args)
        self.assertEqual((got['status'], got['beats'], got['compared']), ('ALL_EQUAL_WITHIN_1e-12', 300, {'scores': 4, 'intervals': 4}))

    def test_changes_are_found(self):
        out, quality, summary, n = self.args

        def flip_gate(d):
            d['gate']['passes'] = not d['gate']['passes']
        for change in (flip_gate, lambda d: d['gate'].update(threshold_exact='1/3'), lambda d: d['rows']['test_main']['confusion_matrix'][0].__setitem__(0, 1),
                       lambda d: d['rows']['test_aux22'].update(macro_f1_NSVF_fixed4_exact='1/7'), lambda d: d['agreement_with_fp32_A']['test_main'].update(labels_equal=0),
                       lambda d: d['rows']['test_main']['macro_f1_NSVF_fixed4_ci95'].update(low=0.0), lambda d: d['predictions'].update(sha256='0'*64)):
            with tempfile.TemporaryDirectory() as t:
                copy = Path(shutil.copytree(out, Path(t)/'x'))
                d = json.loads((copy/'run-result.json').read_text(encoding='utf-8'))
                change(d)
                (copy/'run-result.json').write_text(json.dumps(d), encoding='utf-8')
                with self.assertRaises(r.Differs):
                    r.s10(copy, quality, summary, n)
        with self.assertRaisesRegex(SystemExit, 'beats differ'):
            r.s10(out, quality, summary, n + 1)


if __name__ == '__main__':
    unittest.main(verbosity=1)
