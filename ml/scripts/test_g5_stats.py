"""Tests of g5_stats.py (KA7) on synthetic data only. Run: python -B ml/scripts/test_g5_stats.py (and with -O)."""
from __future__ import annotations

import csv
import itertools
import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import g5_stats as g  # noqa: E402

SPEC = {
    'main': {'s10_config': 's10-fp32', 'p': '0.25'},
    'roles': {'dpp': 'DPP', 'static_best': 'static-best', 'no_radio': 'no-radio', 'oracle': 'oracle',
              'non_hindsight': ['edge-only', 'heuristic'], 'reference_only': ['oracle']},
    'n1': {'scenario': 'K1', 'threshold': 0.10, 'y_tolerance': 0.005, 'max_late_rate': 0.05},
    'r1': {'scenarios': ['K1', 'K5'], 'threshold': 0.05},
}


def brute_signed_rank(diffs):
    """Oracle: enumerate every sign pattern of the non-zero |d| with scipy mid-ranks."""
    nz = [float(d) for d in diffs if d != 0]
    ranks = stats.rankdata(np.abs(nz))
    t = sum(r for r, d in zip(ranks, nz) if d > 0)
    dist = [sum(r for r, s in zip(ranks, signs) if s) for signs in itertools.product((0, 1), repeat=len(nz))]
    lower = sum(v <= t + 1e-9 for v in dist)/len(dist)
    upper = sum(v >= t - 1e-9 for v in dist)/len(dist)
    return min(1.0, 2*min(lower, upper)), upper


def make_runs(path, seeds=range(101, 131), gain=1.25, k5_gain=1.0, zero_static=False, late_seed=None, rng_seed=7):
    rng = np.random.default_rng(rng_seed)
    rows = []
    for scenario in ('K1', 'K5'):
        for p in ('0', '0.25', '0.5'):
            for s in seeds:
                base = int(rng.integers(800, 1200))
                values = {'static-best': 0 if (zero_static and scenario == 'K1' and s == 101) else base,
                          'edge-only': int(base*0.9), 'heuristic': int(base*0.95),
                          'no-radio': int(base*(1.15 if scenario == 'K1' else 1.0)),
                          'oracle': int(base*1.6)}
                g_ = gain if scenario == 'K1' else k5_gain
                values['DPP'] = int(base*g_ + rng.integers(-20, 21))
                for m, n_ok in values.items():
                    n_arr = 2000
                    n_srv = max(n_ok, 1500)
                    late = int(0.02*n_srv)
                    if m == 'DPP' and s == late_seed and scenario == 'K1' and p == '0.25':
                        late = int(0.08*n_srv)
                    local = int(math.ceil((float(p) + 0.01)*n_srv))
                    rows.append({'scenario': scenario, 's10_config': 's10-fp32', 'p': p, 'method': m, 'seed': s,
                                 'n_arr': n_arr, 'n_srv': n_srv, 'n_ok': n_ok, 'n_late': late, 'n_local': local,
                                 'e_per_beat_uJ': float(rng.normal(900, 30))})
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    return rows


class Primitives(unittest.TestCase):
    def test_wilson_protocol_example(self):
        low, high = g.wilson(2, 11)                       # protocol §3.2: p_fail = 2/11, Wilson CI95 0.05-0.48
        self.assertEqual((round(low, 2), round(high, 2)), (0.05, 0.48))

    def test_t_interval_matches_scipy(self):
        x = np.random.default_rng(1).normal(5, 2, 30)
        r = g.t_interval(x)
        lo, hi = stats.t.interval(0.95, 29, loc=x.mean(), scale=stats.sem(x))
        self.assertAlmostEqual(r['ci95'][0], lo, places=10)
        self.assertAlmostEqual(r['ci95'][1], hi, places=10)

    def test_wilcoxon_matches_scipy_without_ties(self):
        rng = np.random.default_rng(2)
        for n in (8, 15, 30):
            d = rng.normal(0.3, 1, n)
            ours = g.wilcoxon_exact([Fraction(float(v)) for v in d])
            ref2 = stats.wilcoxon(d, method='exact').pvalue
            ref1 = stats.wilcoxon(d, method='exact', alternative='greater').pvalue
            self.assertAlmostEqual(ours['p_two_sided'], ref2, places=12)
            self.assertAlmostEqual(ours['p_greater'], ref1, places=12)

    def test_wilcoxon_exact_with_ties_and_zeros(self):
        rng = np.random.default_rng(3)
        for _ in range(20):
            d = [Fraction(int(v), 4) for v in rng.integers(-3, 5, 12)]
            ours = g.wilcoxon_exact(d)
            two, greater = brute_signed_rank(d)
            self.assertAlmostEqual(ours['p_two_sided'], two, places=12)
            self.assertAlmostEqual(ours['p_greater'], greater, places=12)
            self.assertEqual(ours['n_zero'], sum(v == 0 for v in d))

    def test_holm_textbook(self):
        adj = g.holm({'a': 0.01, 'b': 0.04, 'c': 0.03, 'd': 0.005})
        self.assertEqual({k: round(v, 12) for k, v in adj.items()}, {'d': 0.02, 'a': 0.03, 'c': 0.06, 'b': 0.06})
        self.assertEqual(g.holm({'x': 0.7, 'y': 0.6})['x'], 1.0)

    def test_cliffs(self):
        a, b = [3, 5, 5, 2], [1, 5, 6, 0]
        self.assertEqual(g.cliffs_paired(a, b), (2 - 1)/4)
        brute = sum((x > y) - (x < y) for x in a for y in b)/16
        self.assertEqual(g.cliffs_unpaired(a, b), brute)

    def test_nemenyi_critical_value(self):
        m = np.random.default_rng(4).integers(0, 100, (30, 4))
        r = g.friedman(m, ['a', 'b', 'c', 'd'])
        q = r['nemenyi_cd_0.05']/math.sqrt(4*5/(6*30))
        self.assertAlmostEqual(q, 2.569, places=3)          # Demsar 2006, Table 5(a), k = 4
        self.assertAlmostEqual(r['chi2'], stats.friedmanchisquare(*m.T).statistic, places=10)

    def test_canonical_p(self):
        self.assertEqual({g.canonical_p(v) for v in ('0.25', '1/4', '0,25')}, {'0.25'})
        self.assertEqual(g.canonical_p('0'), '0')
        with self.assertRaises(g.StatsError):
            g.canonical_p('1.5')


class EndToEnd(unittest.TestCase):
    def run_case(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)/'runs.csv'
            make_runs(runs, **kw)
            spec = Path(tmp)/'spec.json'
            spec.write_text(json.dumps(SPEC), encoding='utf-8')
            g.main(['--runs', str(runs), '--spec', str(spec), '--out', str(Path(tmp)/'out')])
            first = (Path(tmp)/'out'/'g5_stats.json').read_bytes()
            g.main(['--runs', str(runs), '--spec', str(spec), '--out', str(Path(tmp)/'out2')])
            self.assertEqual(first, (Path(tmp)/'out2'/'g5_stats.json').read_bytes(), 'output not deterministic')
            return json.loads(first)

    def test_n1_and_r1_pass(self):
        r = self.run_case(gain=1.25, k5_gain=1.0)
        self.assertTrue(r['decisions']['N1']['pass'], r['decisions']['N1'])
        self.assertTrue(r['decisions']['R1']['by_scenario']['K1']['pass'])
        self.assertFalse(r['decisions']['R1']['by_scenario']['K5']['pass'])
        self.assertTrue(r['decisions']['R1']['pass'])
        k1 = r['families']['K1-family:K1']['members']
        self.assertEqual(len(k1), 4)                        # static-best, edge-only, heuristic, no-radio; oracle excluded
        self.assertEqual(len(r['families']['R1-family']['members']), 2)
        zero = [row for row in r['p_sweep'] if row['p'] == '0']
        self.assertTrue(all(row['report_only'] for row in zero))

    def test_small_gain_fails_n1(self):
        r = self.run_case(gain=1.05)
        self.assertFalse(r['decisions']['N1']['pass'])

    def test_late_seed_blocks_n1(self):
        r = self.run_case(gain=1.25, late_seed=117)
        self.assertFalse(r['decisions']['N1']['pass'])
        self.assertEqual([v['seed'] for v in r['decisions']['N1']['per_seed_violations']], [117])

    def test_undefined_d(self):
        r = self.run_case(gain=1.25, zero_static=True)
        self.assertFalse(r['decisions']['N1']['pass'])
        c = r['comparisons'][r['decisions']['N1']['comparison']]
        self.assertFalse(c['d_defined'])
        self.assertEqual(c['seeds_with_zero_n_ok'], [101])

    def test_refuses_dropped_seed_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)/'runs.csv'
            rows = make_runs(runs)
            lines = runs.read_text(encoding='utf-8').splitlines()
            dropped = [l for l in lines if not (',heuristic,130,' in l and l.startswith('K1,s10-fp32,0.25'))]
            runs.write_text('\n'.join(dropped) + '\n', encoding='utf-8')
            data, extra = g.read_runs(runs)
            with self.assertRaises(g.StatsError):
                g.analyse(data, extra, SPEC)
            runs.write_text('\n'.join(lines + [lines[1]]) + '\n', encoding='utf-8')
            data, extra = g.read_runs(runs)
            with self.assertRaises(g.StatsError):
                g.analyse(data, extra, SPEC)
            self.assertTrue(rows)

    def test_refuses_unset_main_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)/'runs.csv'
            make_runs(runs)
            data, extra = g.read_runs(runs)
            spec = json.loads(json.dumps(SPEC))
            spec['main']['s10_config'] = 'SET_ON_2027-01-10'
            with self.assertRaises(g.StatsError):
                g.analyse(data, extra, spec)


if __name__ == '__main__':
    unittest.main(verbosity=1)
