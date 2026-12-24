"""Appendix b17 of attack v3 r5: pairs, appendix against r5, composites from s1, s3, s6, s7 against the head of
checkpoint A, the checks that stop a run, item b against the locked runner, and the authorization gate.
Synthetic beats and random attackers only; reads no MITDB array or metadata file and no saved attacker."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import torch

import attack_m1_v3_b17 as b17

v3, v2 = b17.v3, b17.v2
ROOT = b17.ROOT
CFG = {**v3.settings(), 'resamples': 50, 'k_resamples': 50}
RHO0 = v2.load_rho(v2.checkpoint_table(v2.protocol())['rho0'])
CPU = torch.device('cpu')
b17.configure()  # One thread, MKLDNN off, as in a run: the golden z_s are bit-exact only under these settings.


def beats(n, seed=0):
    return np.ascontiguousarray(np.random.default_rng(seed).standard_normal((n, 360)), dtype=np.float32)


def fixture(root):
    """Context over 3 made-up records x 120 beats with untrained attackers saved in the file formats of the v2 trial and
    of the v3 run, and the six r5 composites written by the locked part_b."""
    old, trial = Path(root)/'v3', Path(root)/'v2'
    old.mkdir()
    trial.mkdir()
    rows, x = v2.synthetic_beats(np.random.default_rng(3), [101, 106, 108], 120)
    split = v2.time_split(rows, v2.protocol()['data']['trial_week11'])
    ctx = v3.Context(model=RHO0, x=x, split=split, cfg=CFG, device=CPU, out=old, v2dir=trial, receipt=None, log=lambda m: None)
    n, y_te = split['n'], ctx.labels()[2]
    arch = CFG['architectures']['base']
    for src in ('s0', 's2', 's4', 's5', 's8', 's9', 's10'):
        raw = ctx.views(src)
        f = v3.attacker_input(raw[2], v3.fit_stats(raw[0], CFG['std_floor']), v3.cut_of(src))
        models, states = [], {}
        for sd in CFG['B_seeds']:
            v2.seed_all(sd)
            m = v2.b_classifier(f.shape[1:], n, arch).eval()
            models.append(m)
            states[f'B_seed{sd}'] = {k: v.clone() for k, v in m.state_dict().items()}
        preds, lps = v3.predict_seeds(models, f, CPU)
        res = v3.b_summary(v3.score_seeds(preds, y_te, n, CFG), preds, y_te, n, CFG, 'base')
        new = src in ('s9', 's10')
        arrays = {'test_rows': split['test'], **{f'pred_seed{sd}': p for sd, p in zip(CFG['B_seeds'], preds)}}
        if new:
            arrays.update({f'logprob_seed{sd}': p for sd, p in zip(CFG['B_seeds'], lps)})
        v3.write_pair(old if new else trial, 's0-rho0-base' if src == 's0' else f'{src}-rho0', {'B_naive': res}, arrays, states)
    part_b = v3.part_b(ctx, sources=[s for s, _ in b17.PATH_CHECK])
    return ctx, part_b


class AppendixTests(unittest.TestCase):
    def test_seventeen_pairs(self):
        self.assertEqual(len(b17.PAIRS), 17)
        self.assertEqual({s: [t for q, t in b17.PAIRS if q == s] for s in b17.SOURCES},
                         {'s1': [2, 4, 5, 8, 9, 10], 's3': [4, 5, 8, 9, 10], 's6': [8, 9, 10], 's7': [8, 9, 10]})
        r5 = {(s, t) for s in v3.SOURCES_B for t in v3.TARGETS_B if t > v3.cut_of(s)}
        self.assertFalse(r5 & set(b17.PAIRS))
        self.assertTrue(set(b17.PATH_CHECK) <= r5)
        self.assertEqual(sorted(t for _, t in b17.PATH_CHECK), v3.TARGETS_B)

    def test_appendix_agrees_with_runner_and_r5(self):
        a = b17.appendix()
        self.assertEqual(a['status'], 'CANDIDATE_FOR_SV1_SIGNATURE_NOT_AUTHORIZED')
        self.assertEqual(len(b17.saved_files(a)), 24)

    def test_pair_keys_are_new(self):
        plan = v3.read_json(ROOT/b17.V3_PLAN)
        used = set(plan['part_d_pair_keys'].values())
        self.assertFalse(used & set(b17.PAIR_KEYS.values()))
        self.assertGreater(min(b17.PAIR_KEYS.values()), plan['part_c_pair_key_offset'] + 50)

    def test_changed_appendix_is_refused(self):
        good = v3.read_json(ROOT/b17.APPENDIX)
        real = v3.read_json

        def change(f):
            a = copy.deepcopy(good)
            f(a)
            return lambda p: a if Path(p) == ROOT/b17.APPENDIX else real(p)
        for f in (lambda a: a['data'].update(allow_DS2=True), lambda a: a['item_b']['pairs']['s6'].remove(9),
                  lambda a: a['item_k']['pair_keys'].update(s1=1), lambda a: a['seeds'].update(bootstrap=1),
                  lambda a: a['relation_to_r5']['protocol'].update(sha256='0'*64), lambda a: a['path_check_composites'].pop('s0-to-s2')):
            with mock.patch.object(b17, 'read_json', change(f)), self.assertRaises(ValueError):
                b17.appendix()


class CompositeTests(unittest.TestCase):
    def test_golden_heads(self):
        r = v2.golden_check(RHO0, ROOT/v2.protocol()['source_bindings']['package_A']['path'], [1, 3, 6, 7])
        self.assertTrue(r['bitwise_equal'] and r['beats'] == 20)

    def test_run_configures_the_cpu_before_the_golden_check(self):
        """A run whose golden check fails must stop before it creates its output directory."""
        calls = []
        rows, x = v2.synthetic_beats(np.random.default_rng(3), [101, 106, 108], 60)
        split = v2.time_split(rows, v2.protocol()['data']['trial_week11'])

        def golden(*_):
            calls.append('golden')
            raise ValueError('z_s1 differs')
        out = ROOT/'ml/data/never-b17-test'
        with mock.patch.multiple(b17, require_authorization=lambda *_: {'approved_by': 'test'}, configure=lambda: calls.append('configure'),
                                 preflight=lambda: {'counts': v2.split_counts(split, len(x))}), \
                mock.patch.object(v3, 'load_trial', lambda *_: (x, split, RHO0, None)), mock.patch.object(v2, 'golden_check', golden), \
                self.assertRaisesRegex(ValueError, 'z_s1 differs'):
            b17.run(['b'], out, 'unused', 'cpu')
        self.assertEqual(calls, ['configure', 'golden'])
        self.assertFalse(out.exists())

    def test_chain_from_unquantized_head(self):
        """Frozen ops from an unquantized z_s to s' give the observed tensor of s' for every one of the 17 pairs."""
        x = beats(4, 5)
        for src, t in b17.PAIRS:
            z = v2.head_output(RHO0, x, v3.cut_of(src))
            u = v3.composite(v3.frozen_ops(RHO0, v3.cut_of(src), t), z, t)
            self.assertTrue(np.array_equal(u, v2.observed(RHO0, x, t)), (src, t))

    def test_source_view_is_the_quantized_tensor(self):
        x = beats(3, 6)
        for src, shape in (('s1', (3, 16, 360)), ('s3', (3, 32, 180)), ('s6', (3, 48, 45)), ('s7', (3, 64, 45))):
            view = v3.view_of(RHO0, x, src)
            self.assertEqual(view.shape, shape)
            self.assertIs(v3.start_of(view, src), view)
            self.assertFalse(np.array_equal(view, v2.head_output(RHO0, x, v3.cut_of(src))))


class RunLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ctx, cls.part_b = fixture(cls.tmp.name)
        cls.targets = b17.Targets(cls.ctx)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_path_check_equals_locked_part_b(self):
        rows = b17.path_check(self.ctx, self.targets)
        self.assertEqual(sorted(rows), sorted(f'{s}-to-s{t}' for s, t in b17.PATH_CHECK))
        self.assertTrue(all(r['predictions_equal'] and r['max_abs_logprob_diff'] == 0 for r in rows.values()))

    def test_path_check_stops_on_one_changed_prediction(self):
        path = Path(self.ctx.out)/'composite-s4-to-s5.npz'
        raw = path.read_bytes()
        d = dict(np.load(path))
        key = f"pred_seed{CFG['B_seeds'][1]}"
        d[key] = d[key].copy()
        d[key][7] = (d[key][7] + 1) % 3
        try:
            np.savez(path, **d)
            with self.assertRaisesRegex(ValueError, 'Path check failed: s4-to-s5'):
                b17.path_check(self.ctx, self.targets)
        finally:
            path.write_bytes(raw)

    def test_reproduction_gate_stops_on_one_changed_prediction(self):
        path = Path(self.ctx.v2dir)/'s8-rho0-arrays.npz'
        raw = path.read_bytes()
        d = dict(np.load(path))
        key = f"pred_seed{CFG['B_seeds'][0]}"
        d[key] = d[key].copy()
        d[key][0] = (d[key][0] + 1) % 3
        try:
            np.savez(path, **d)
            with self.assertRaisesRegex(ValueError, 'Reproduction gate failed'):
                b17.Targets(self.ctx)
        finally:
            path.write_bytes(raw)

    def test_items_b_and_k(self):
        views = b17.source_views(self.ctx)
        self.assertFalse(set(b17.SOURCES) & set(self.ctx._views))
        with tempfile.TemporaryDirectory() as d:
            r = b17.item_b(self.ctx, self.targets, views, d)
            self.assertEqual(sorted(r['composites']), sorted(f'{s}-to-s{t}' for s, t in b17.PAIRS))
            for src, row in r['Pi_upper'].items():
                adv = [c['Adv_mean'] for c in r['composites'].values() if c['source'] == src]
                self.assertEqual(row['Pi_upper'], 1 - max(adv))
                self.assertEqual(row['bound'], b17.BOUND)
                self.assertEqual(row['reading'], 'below_Pi_min' if row['Pi_upper'] < 0.5 else 'undecided_report_to_SV1')
                self.assertTrue(row['winner'].startswith(f'{src}-to-'))
            k = b17.item_k(self.ctx, self.targets, views, d, [1, 10], 5)
            for src, row in k.items():
                self.assertEqual(row['pair_key'], 100 + int(src[1:]))
                self.assertEqual(len(row['attackers']), sum(s == src for s, _ in b17.PAIRS))
                self.assertEqual({q['aggregator'] for q in row['k']['10']['rows']}, {'hard', 'soft', 'mean'})
                # k = 1, consecutive, hard: the per-beat value of item b.
                per_beat = {q['attacker']: q['Adv_mean'] for q in row['k']['1']['rows'] if (q['mode'], q['aggregator']) == ('consecutive', 'hard')}
                for name, adv in per_beat.items():
                    self.assertAlmostEqual(adv, r['composites'][name.split()[0]]['Adv_mean'], places=12)

    def test_item_b_equals_locked_part_b_on_a_shared_source(self):
        """Same function on an r5 source (s2) gives the Adv of attack_m1_v3.part_b."""
        view, y, n = self.ctx.views('s2')[2], self.ctx.labels()[2], self.ctx.split['n']
        for t in (4, 5, 8, 9, 10):
            preds, _ = b17.composite_predictions(self.ctx, self.targets, view, 's2', t)
            adv = float(np.mean([r['Adv'] for r in v3.score_seeds(preds, y, n, CFG)]))
            self.assertEqual(adv, self.part_b['composites'][f's2-to-s{t}']['Adv_mean'])


class GateTests(unittest.TestCase):
    def auth(self, d, **change):
        a = {'type': b17.AUTH_TYPE, 'status': 'ISSUED by a test', 'approved_by': 'test', 'date': '2026-01-01', 'allow_DS2': False, 'allow_items': ['b', 'k'],
             'bindings': {k: {'path': rel, 'sha256': v3.sha(ROOT/rel) if (ROOT/rel).is_file() else '0'*64} for k, rel in b17.bound_files().items()}}
        for k, v in change.items():
            if k == 'binding':
                a['bindings'][v[0]] = {**a['bindings'][v[0]], **v[1]}
            else:
                a[k] = v
        path = Path(d)/'auth.json'
        path.write_text(json.dumps(a), encoding='utf-8')
        return path

    def check(self, items, committed=True, **change):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(b17, 'committed', lambda rel: committed):
            return b17.require_authorization(self.auth(d, **change), items)

    def test_accepts(self):
        self.assertEqual(self.check(['b', 'k'])['approved_by'], 'test')
        self.assertEqual(self.check(['b'], allow_items=['b'])['allow_items'], ['b'])

    def test_refusals(self):
        cases = [dict(type='M1_ATTACK_V3_RUN_AUTHORIZATION'), dict(allow_DS2=True), dict(allow_DS2=None), dict(approved_by=''), dict(approved_by=None),
                 dict(date=''), dict(status='DRAFT, not signed'), dict(status=None), dict(allow_items=['b']), dict(allow_items=['b', 'k', 'ds2']),
                 dict(allow_items='bk'), dict(bindings={})]
        cases += [dict(binding=(k, {'sha256': '0'*64})) for k in b17.bound_files()] + [dict(binding=('plan_manifest', {'path': 'x.json'}))]
        for c in cases:
            with self.assertRaises(ValueError, msg=str(c)):
                self.check(['b', 'k'], **c)
        with self.assertRaises(ValueError):
            self.check(['b', 'k'], committed=False)
        with self.assertRaises(ValueError):
            self.check([])

    def test_run_stops_before_data_without_authorization(self):
        with mock.patch.object(v3, 'load_trial', side_effect=AssertionError('data read')), self.assertRaisesRegex(ValueError, 'authorization required'):
            b17.run(['b'], 'ml/data/runs/never', None)

    def test_plan(self):
        plan = v3.read_json(ROOT/b17.PLAN)
        self.assertEqual(plan['pairs'], [f'{s}-to-s{t}' for s, t in b17.PAIRS])
        self.assertEqual(plan['appendix']['sha256'], v3.sha(ROOT/b17.APPENDIX))
        self.assertEqual(plan['sources_sha256'], {nm: v3.sha(ROOT/nm) for nm in b17.sources()})
        self.assertFalse(plan['DS2_access'])


if __name__ == '__main__':
    unittest.main()
