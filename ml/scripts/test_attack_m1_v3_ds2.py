"""DS2 privacy round, items a, b17, k17: plan against r5 and the runners, the splits, B_naive against the locked runners,
decoders that never see DS2, the DS1-DS2 table, the authorization gate, the attempt rule and one whole `run`.
Synthetic beats only; reads no MITDB array or metadata file and no saved attacker."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import torch

import attack_m1_v3_ds2 as ds2

b17, v3, v2, ROOT = ds2.b17, ds2.v3, ds2.v2, ds2.ROOT
CFG = {**v3.settings(), 'max_epochs': 1, 'resamples': 30, 'k_resamples': 30}
SMALL = {**CFG, 'k_values': [1, 10], 'scatter_draws': 5}
RHO0 = v2.load_rho(v2.checkpoint_table(v2.protocol())['rho0'])
CPU = torch.device('cpu')
ds2.configure()  # One thread, MKLDNN off, as in a run: the golden z_s are bit-exact only under these settings.
v2.set_precision()


def with_patients(rows):
    return [{**r, 'patient_id': 'P' + r['record_id']} for r in rows]


def beats(records=(301, 302, 303), per=80, seed=3):
    rows, x = v2.synthetic_beats(np.random.default_rng(seed), list(records), per)
    return with_patients(rows), x


def decoder_data(seed=4):
    rows, x = beats((401, 402), 40, seed)
    return SimpleNamespace(x=x, split=ds2.aux_split(rows))


def context(out, x, split, cfg=CFG):
    return v3.Context(model=RHO0, x=x, split=split, cfg=cfg, device=CPU, out=Path(out), v2dir=Path(out), receipt=None, log=lambda m: None)


class PlanTests(unittest.TestCase):
    def test_plan_agrees_with_code_and_r5(self):
        p = ds2.plan()
        self.assertEqual(len(p['items']['a']['composites']), 27)
        self.assertEqual(len(p['items']['b17']['pairs']), 17)
        self.assertEqual(tuple(p['items']), ds2.ITEMS)
        self.assertEqual(p['data']['counts']['ds2']['n_identities'], 21)
        c = p['data']['counts']['ds2']
        self.assertEqual(c['dropped'] + c['attacker_side'] + c['test'], c['beats'])
        self.assertEqual(c['attacker_train'] + c['attacker_validation'], c['attacker_side'])

    def test_changed_plan_is_refused(self):
        good, real = v3.read_json(ROOT/ds2.PLAN), v3.read_json
        for change in (lambda p: p['items']['a']['naive_sources'].pop(), lambda p: p['items']['a']['composites'].pop(), lambda p: p['items']['a']['pair_keys'].update(s0=9),
                       lambda p: p['items']['b17']['pairs'].pop(), lambda p: p['items']['k17']['pair_keys'].update(s1=1), lambda p: p['seeds'].update(bootstrap=1),
                       lambda p: p['seeds']['attackers'].pop(), lambda p: p['data'].update(excluded_record='201'), lambda p: p['items']['a']['k_values'].pop(),
                       lambda p: p['bindings']['ds1_part_b'].update(sha256='0'*64), lambda p: p['bindings']['attack_protocol_v3_r5'].update(p['bindings']['ds1_b17'])):
            p = copy.deepcopy(good)
            change(p)
            with mock.patch.object(ds2, 'read_json', lambda path, p=p: p if Path(path) == ROOT/ds2.PLAN else real(path)), self.assertRaises(ValueError):
                ds2.plan()

    def test_manifest_sources(self):
        m = v3.read_json(ROOT/ds2.MANIFEST)
        self.assertEqual(m['plan'], {'path': ds2.PLAN, 'sha256': v3.sha(ROOT/ds2.PLAN)})
        self.assertEqual(m['sources_sha256'], {nm: v3.sha(ROOT/nm) for nm in ds2.sources()})
        self.assertTrue({ds2.RUNNER, ds2.SCORER, b17.RUNNER, 'ml/scripts/attack_m1_v3.py', 'ml/scripts/attack_m1_v2.py'} <= set(m['sources_sha256']))


class SplitTests(unittest.TestCase):
    def test_decoder_split(self):
        rows = [{'record_id': '9', 'r_peak_sample': str(t)} for t in (50, 10, 40, 30, 20, 60)] + [{'record_id': '10', 'r_peak_sample': str(t)} for t in (1, 2, 3, 4, 5)]
        s = ds2.aux_split(rows)
        self.assertEqual(s['attacker_train'].tolist(), [1, 4, 3, 2, 6, 7, 8, 9])  # ceil(0.2 x 6) = 2 and ceil(0.2 x 5) = 1 beats stop the training.
        self.assertEqual(s['attacker_validation'].tolist(), [0, 5, 10])
        self.assertEqual((len(s['test']), s['records']), (0, [9, 10]))

    def test_ds2_split_refuses_202_and_shared_patients(self):
        rows, _ = beats()
        self.assertEqual(ds2.ds2_split(rows)['records'], [301, 302, 303])
        with self.assertRaises(ValueError):
            ds2.ds2_split(beats((201, 202, 301))[0])
        with self.assertRaises(ValueError):
            ds2.ds2_split([{**r, 'patient_id': 'P1' if r['record_id'] != '303' else 'P2'} for r in rows])

    def test_loader_drops_202_only(self):
        rows, x = beats((301, 202, 303))
        with mock.patch.object(ds2, 'metadata', lambda p, n: rows), mock.patch.object(ds2, 'load_beats', lambda p, n: x):
            got, split = ds2.load_ds2({})
        self.assertEqual(split['records'], [301, 303])
        self.assertTrue(np.array_equal(got, np.concatenate([x[:80], x[160:]])))
        self.assertEqual(split['labels'].tolist(), [0]*80 + [1]*80)


class AttackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.x = beats()
        cls.split, cls.aux = ds2.ds2_split(cls.rows), decoder_data()

    def naive(self, src):
        with tempfile.TemporaryDirectory() as d:
            ctx = context(d, self.x, self.split)
            r = ds2.naive_pair(ctx, self.aux, src)
            return r, v3.naive_source(ctx, src)

    def test_b_naive_equals_the_v2_runner(self):
        for src in ('s0', 's2', 's8'):
            mine, saved = self.naive(src)
            old, arrays, _ = v2.evaluate_pair(RHO0, self.x, self.split, v3.cut_of(src), 'base', CFG, CPU)
            for a, b in zip(mine['B_naive']['seeds'], old['B_naive']['seeds']):
                self.assertEqual({k: a[k] for k in b}, b)
            self.assertEqual((mine['B_naive']['Pi'], mine['B_naive']['ci95']), (old['B_naive']['Pi'], old['B_naive']['ci95']))
            self.assertTrue(np.array_equal(saved['preds'], np.stack([arrays[f'pred_seed{sd}'] for sd in CFG['B_seeds']])))
            self.assertIsNotNone(saved['logprobs'])
        self.assertEqual(self.naive('s0')[0]['A1']['metrics'], v2.evaluate_pair(RHO0, self.x, self.split, 0, 'base', CFG, CPU)[0]['A1']['metrics'])

    def test_b_naive_equals_the_v3_runner(self):
        for src in ('s9', 's10', 's0c'):
            with tempfile.TemporaryDirectory() as d:
                old = v3.part_a_pair(context(d, self.x, self.split), src)
            self.assertEqual(self.naive(src)[0]['B_naive'], old['B_naive'])

    def test_decoder_is_v3_on_other_training_data(self):
        """With the attacker side of the evaluated records as decoder data, A1 is the locked part a decoder."""
        own = SimpleNamespace(x=self.x, split={**self.split, 'test': np.empty(0, np.int64)})
        for src in ('s9', 's0c'):
            with tempfile.TemporaryDirectory() as d:
                ctx = context(d, self.x, self.split)
                mine, _ = ds2.reconstruction(ctx, own, src)
                old = v3.part_a_pair(ctx, src)['A1']
            self.assertEqual(mine['metrics'], old['metrics'])

    def test_decoder_never_sees_ds2_training_beats(self):
        """Other beats on the attacker side of the evaluated patients leave A1 unchanged; other decoder data change it."""
        side = np.concatenate([self.split['attacker_train'], self.split['attacker_validation']])
        other = self.x.copy()
        other[side] = np.random.default_rng(8).standard_normal((len(side), 360))
        for src in ('s2', 's0c'):
            with tempfile.TemporaryDirectory() as d:
                a = ds2.reconstruction(context(d, self.x, self.split), self.aux, src)[0]
                b = ds2.reconstruction(context(d, other, self.split), self.aux, src)[0]
                c = ds2.reconstruction(context(d, self.x, self.split), decoder_data(5), src)[0]
            self.assertEqual(a, b)
            self.assertNotEqual(a, c)


class RunTests(unittest.TestCase):
    """One whole `run` with synthetic loaders and a made-up authorization, then checks on what it wrote."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        rows, x = beats()
        split, aux = ds2.ds2_split(rows), decoder_data()
        cls.auth = root/'auth.json'
        cls.auth.write_text('{}', encoding='utf-8')
        cls.root, cls.order = root/'out', []
        issued = {'approved_by': 'test', 'attempt': 1, 'allow_items': list(ds2.ITEMS)}
        counts = {'ds2': ds2.split_counts(split, len(x)), 'ds1_train': ds2.aux_counts(aux.split)}
        golden = v2.golden_check
        cls.patches = [mock.patch.object(ds2, 'require_authorization', lambda p: issued), mock.patch.object(ds2, 'preflight', lambda: {'counts': counts}),
                       mock.patch.object(v3, 'settings', lambda: SMALL), mock.patch.object(ds2, 'plan', lambda p=v3.read_json(ROOT/ds2.PLAN): p),
                       mock.patch.object(ds2, 'OUTPUT_ROOT', cls.root), mock.patch.object(ds2, 'load_aux', lambda p: aux),
                       mock.patch.object(ds2.new_output, '__defaults__', (cls.root,)),
                       mock.patch.object(v2, 'golden_check', lambda *a: (cls.order.append('golden'), golden(*a))[1]),
                       mock.patch.object(ds2, 'load_ds2', lambda p: (cls.order.append('ds2'), (x, split))[1])]
        for p in cls.patches:
            p.start()
        cls.final = ds2.run(cls.auth, 'cpu')
        cls.out = cls.root/'attempt-1/attack'
        cls.read = staticmethod(lambda name: v3.read_json(cls.out/name))

    @classmethod
    def tearDownClass(cls):
        for p in cls.patches:
            p.stop()
        cls.tmp.cleanup()

    def test_golden_check_comes_before_ds2(self):
        self.assertEqual(self.order[:2], ['golden', 'ds2'])
        self.assertEqual(self.read('run-identity.json')['golden_check']['z_s']['splits'], list(range(11)))

    def test_files_and_status(self):
        names = {f.name for f in self.out.iterdir()}
        self.assertEqual(len([n for n in names if n.startswith('composite-')]), 27 + 17)
        self.assertEqual(len([n for n in names if n.endswith('-attackers.pt')]), len(ds2.NAIVE))
        self.assertTrue({'part-a-summary.json', 'part-b-result.json', 'part-d-result.json', 'b17-result.json', 'k17-result.json', 'comparison-ds1-ds2.json',
                         'run-identity.json', 'run-result.json'} <= names)
        self.assertEqual(self.final, self.read('run-result.json'))
        self.assertEqual((self.final['items'], self.final['DS2_opened'], self.final['status']), (['a', 'b17', 'k17'], True, 'COMPLETED_REPORT_ONLY'))
        self.assertEqual(set(self.final['Pi_DS2']), set(ds2.TABLE))

    def test_texts_about_ds1_are_replaced(self):
        b = self.read('part-b-result.json')
        self.assertEqual({r['naive_from'] for r in b['Pi_v3'].values()}, {'this run, trained on DS2'})
        self.assertEqual(b['reading_declared_before_run'], ds2.READING)
        self.assertNotIn('reopens', json.dumps(b))

    def test_table_against_files(self):
        t, b, d = self.read('comparison-ds1-ds2.json'), self.read('part-b-result.json'), self.read('part-d-result.json')['rows']
        b_17, k_17 = self.read('b17-result.json')['Pi_upper'], self.read('k17-result.json')['rows']
        self.assertEqual(tuple(t['rows']), ds2.TABLE)
        self.assertEqual(t['n_identities'], {'DS1': 22, 'DS2': 3})
        for src, row in t['rows'].items():
            if src in b17.SOURCES:
                pi, k10 = b_17[src]['Pi_upper'], k_17[src]['k']['10']['Pi_k']
                self.assertEqual(row['DS2']['bound'], b17.BOUND)
            else:
                pi = self.read('s10-rho0.json')['B_naive']['Pi'] if src == 'logits' else b['Pi_v3'][src]['Pi_v3']
                k10 = d['s10' if src == 'logits' else src]['k']['10']['Pi_k']
                self.assertNotIn('bound', row['DS2'])
            self.assertEqual((row['DS2']['Pi'], row['DS2']['Pi_k']), (pi, k10))
            self.assertEqual(row['delta_DS2_minus_DS1']['Pi'], row['DS2']['Pi'] - row['DS1']['Pi'])
            self.assertGreaterEqual(row['DS2']['Pi_k_variants_of_DS1'], row['DS2']['Pi_k'])

    def test_soft_vote_exists_for_every_naive_attacker(self):
        d = self.read('part-d-result.json')['rows']
        for src in ds2.NAIVE:
            self.assertEqual({r['aggregator'] for r in d[src]['k']['10']['rows'] if r['attacker'] == f'{src} B_naive'}, {'hard', 'soft', 'mean'})

    def test_completed_run_is_not_repeated(self):
        for attempt in (1, 2):
            with self.assertRaisesRegex(ValueError, 'already completed'):
                ds2.new_output({'attempt': attempt}, 'attack')
        with self.assertRaisesRegex(ValueError, 'already completed'):
            ds2.run(self.auth, 'cpu')

    def test_golden_failure_stops_before_ds2(self):
        def fail(*_):
            raise ValueError('z_s1 differs')
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ds2.new_output, '__defaults__', (Path(d)/'o',)), mock.patch.object(v2, 'golden_check', fail), \
                mock.patch.object(ds2, 'load_ds2', side_effect=AssertionError('DS2 read')), self.assertRaisesRegex(ValueError, 'z_s1 differs'):
            try:
                ds2.run(self.auth, 'cpu')
            finally:
                self.assertFalse((Path(d)/'o').exists())


class TableTests(unittest.TestCase):
    def test_ds1_side_equals_the_lut_rows(self):
        """The DS1 column equals the DS1 LUT rows r2, which another script built."""
        p, k = v3.read_json(ROOT/ds2.PLAN), '10'
        one = {n: v3.read_json(ROOT/p['bindings'][f'ds1_{n}']['path']) for n in ('part_b', 'part_d', 'logits', 'b17', 'k17')}
        lut = {(r['action_id'], r['metric']): r for r in v3.read_json(ROOT/'ml/results/i3-ds1-rows-r2/sv3_ds1_rows_r2.json')['rows'] if r['metric'].startswith('Pi')}
        name = {'s0': 's0-raw', 's0c': 's0-s0c'}
        for src in ds2.TABLE[:-1]:
            side = ds2.table_side(src, None, one['part_b'], one['part_d']['rows'], one['b17'], one['k17']['rows'], k)
            action = name.get(src, f'{src}-int8')
            row = lut[(action, 'Pi')]
            self.assertEqual((side['Pi'], *side['ci95']), (row['value'], row['ci95_low'], row['ci95_high']))
            self.assertEqual(side['Pi_k'], lut[(action, 'Pi_k10')]['value'])
            self.assertEqual(side['Pi_k'], side['Pi_k_variants_of_DS1'])
        self.assertAlmostEqual(ds2.table_side('logits', one['logits']['B_naive'], one['part_b'], one['part_d']['rows'], None, None, k)['Pi'], 0.2875, places=4)

    def test_soft_vote_is_dropped_only_where_ds1_lacks_it(self):
        rows = [{'attacker': 's2 B_naive', 'aggregator': 'soft', 'Adv_mean': 0.9}, {'attacker': 's2 B_naive', 'aggregator': 'hard', 'Adv_mean': 0.5},
                {'attacker': 's2-to-s8 B_composite', 'aggregator': 'soft', 'Adv_mean': 0.7}]
        self.assertAlmostEqual(ds2.pi_k_like_ds1('s2', {'rows': rows}), 0.3)
        self.assertAlmostEqual(ds2.pi_k_like_ds1('s9', {'rows': [{**rows[0], 'attacker': 's9 B_naive'}, rows[1]]}), 0.1)

    def test_items_not_run_are_empty(self):
        p = v3.read_json(ROOT/ds2.PLAN)
        one = {n: v3.read_json(ROOT/p['bindings'][f'ds1_{n}']['path']) for n in ('part_b', 'part_d', 'logits', 'b17')}
        t = ds2.comparison(p, {'naive': {'s10': one['logits']}, 'b': one['part_b'], 'd': one['part_d']['rows']}, 10)['rows']
        self.assertTrue(all(t[s]['DS2'] is None and t[s]['delta_DS2_minus_DS1'] is None for s in b17.SOURCES))
        self.assertTrue(all(t[s]['delta_DS2_minus_DS1'] == {'Pi': 0, 'Pi_k10': 0} for s in ds2.TABLE if s not in b17.SOURCES))
        t = ds2.comparison(p, {'naive': {'s10': one['logits']}, 'b': one['part_b'], 'd': one['part_d']['rows'], 'b17': one['b17']}, 10)['rows']
        self.assertEqual(t['s1']['delta_DS2_minus_DS1'], {'Pi': 0, 'Pi_k10': None})


class GateTests(unittest.TestCase):
    def auth(self, d, **change):
        a = {'type': ds2.AUTH_TYPE, 'status': 'ISSUED by a test', 'approved_by': 'test', 'date': '2026-01-01', 'allow_DS2': True, 'allow_items': list(ds2.ITEMS),
             'attempt': 1, 's10_golden_evidence': 'test', 'bindings': {k: {'path': rel, 'sha256': v3.sha(ROOT/rel)} for k, rel in ds2.bound_files().items()}}
        for k, v in change.items():
            if k == 'binding':
                a['bindings'][v[0]] = {**a['bindings'][v[0]], **v[1]}
            else:
                a[k] = v
        path = Path(d)/'auth.json'
        path.write_text(json.dumps(a), encoding='utf-8')
        return path

    def check(self, committed=True, **change):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(b17, 'committed', lambda rel: committed):
            return ds2.require_authorization(self.auth(d, **change))

    def test_accepts(self):
        self.assertEqual(self.check()['allow_items'], list(ds2.ITEMS))
        for items in (['a'], ['a', 'b17'], ['a', 'b17', 'k17'], ['s10']):
            self.assertEqual(self.check(allow_items=items)['allow_items'], items)
        self.assertEqual(self.check(allow_items=['a'], s10_golden_evidence=None)['attempt'], 1)
        self.assertEqual(self.check(attempt=2, rerun_reason='power cut')['attempt'], 2)

    def test_refusals(self):
        cases = [dict(type=b17.AUTH_TYPE), dict(allow_DS2=False), dict(allow_DS2=None), dict(allow_DS2='true'), dict(approved_by=''), dict(date=None), dict(status='DRAFT'),
                 dict(allow_items=[]), dict(allow_items='a'), dict(allow_items=['a', 'c']), dict(allow_items=['a', 'a']), dict(allow_items=['b17']), dict(allow_items=['a', 'k17']),
                 dict(s10_golden_evidence=''), dict(s10_golden_evidence=None), dict(attempt=0), dict(attempt=None), dict(attempt=True), dict(attempt=2), dict(attempt=2, rerun_reason=' '),
                 dict(bindings={}), dict(binding=('plan', {'path': 'x.json'}))]
        cases += [dict(binding=(k, {'sha256': '0'*64})) for k in ds2.bound_files()]
        for c in cases:
            with self.assertRaises(ValueError, msg=str(c)):
                self.check(**c)
        with self.assertRaisesRegex(ValueError, 'must be committed'):
            self.check(committed=False)

    def test_no_ds2_without_authorization(self):
        with mock.patch.object(ds2, 'load_ds2', side_effect=AssertionError('DS2 read')), mock.patch.object(ds2, 'metadata', side_effect=AssertionError('metadata read')):
            with self.assertRaisesRegex(ValueError, 'external authorization'):
                ds2.run(None)
            with mock.patch.object(ds2, 'require_authorization', lambda p: {'allow_items': ['s10'], 'attempt': 1}), self.assertRaisesRegex(ValueError, 's10 only'):
                ds2.run('x')

    def test_attempt_rule(self):
        with tempfile.TemporaryDirectory() as d:
            new = lambda n, name='attack': ds2.new_output({'attempt': n}, name, Path(d))  # noqa: E731
            self.assertEqual(new(1), Path(d)/'attempt-1/attack')
            new(1).mkdir(parents=True)  # Attempt 1 starts and stops without run-result.json.
            with self.assertRaisesRegex(ValueError, 'new attempt number'):
                new(1)
            self.assertEqual(new(1, 's10-int8'), Path(d)/'attempt-1/s10-int8')  # The other part keeps its own count.
            self.assertEqual(new(2, 's10-int8'), Path(d)/'attempt-2/s10-int8')
            new(2).mkdir(parents=True)
            (Path(d)/'attempt-2/attack/run-result.json').write_text('{}')
            for n in (1, 2, 3):
                with self.assertRaisesRegex(ValueError, 'already completed'):
                    new(n)


if __name__ == '__main__':
    unittest.main()
