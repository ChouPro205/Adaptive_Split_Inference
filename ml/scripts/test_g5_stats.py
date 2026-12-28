"""Tests of g5_stats.py (KA7) on synthetic data only. Run: python -B ml/scripts/test_g5_stats.py (and with -O)."""
from __future__ import annotations

import contextlib
import csv
import io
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

ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT/'ml/configs/g5_stats_spec_v2.json'
SPEC = json.loads(SPEC_PATH.read_text(encoding='utf-8'))
MAIN, OTHER = 's10-fp32', 's10-int8'
LABELS = SPEC['methods']
SEEDS = range(101, 131)
# N_ok of each method as a share of static-best; DPP gets its own gain and some noise.
LEVEL = {'static-best': 1.0, 'no-radio': 1.10, 'oracle': 1.6, 'edge-only': 0.9, 'device-only': 0.5, 'neurosurgeon': 0.8, 'neurosurgeon-e': 0.95,
         'heuristic': 0.97, 'greedy-count': 1.2, 'fixed-budget': 1.05, 'two-cuts': 1.02, 'no-Z': 1.01, 'no-q': 0.99, 'no-channel': 1.0}


def brute_signed_rank(diffs):
    """Oracle: enumerate every sign pattern of the non-zero |d| with scipy mid-ranks."""
    nz = [float(d) for d in diffs if d != 0]
    ranks = stats.rankdata(np.abs(nz))
    t = sum(r for r, d in zip(ranks, nz) if d > 0)
    dist = [sum(r for r, s in zip(ranks, signs) if s) for signs in itertools.product((0, 1), repeat=len(nz))]
    lower = sum(v <= t + 1e-9 for v in dist)/len(dist)
    upper = sum(v >= t - 1e-9 for v in dist)/len(dist)
    return min(1.0, 2*min(lower, upper)), upper


def cell_rows(scenario, config=MAIN, p='0.25', gain=1.25, seeds=SEEDS, methods=LABELS, rng_seed=7, noise=20):
    """Rows of one cell: 2000 arrivals, everything served, 1 % local share above p."""
    rng = np.random.default_rng(rng_seed)
    rows = []
    for s in seeds:
        base = int(rng.integers(900, 1100))
        for m in methods:
            n_ok = int(base*gain + rng.integers(-noise, noise + 1)) if m == 'DPP' else int(base*LEVEL[m])
            n_srv = math.ceil(n_ok/0.98)
            rows.append({'scenario': scenario, 's10_config': config, 'p': p, 'method': m, 'seed': s, 'n_arr': 2000, 'n_srv': n_srv, 'n_ok': n_ok,
                         'n_late': n_srv - n_ok, 'n_local': math.ceil((float(p) + 0.01)*n_srv), 'e_per_beat_uJ': float(rng.normal(900, 30))})
    return rows


def pick(rows, method, seed=None, **where):
    return [r for r in rows if r['method'] == method and (seed is None or r['seed'] == seed) and all(r[k] == v for k, v in where.items())]


def main_rows(k1=1.25, k5=1.0, **kw):
    return cell_rows('K1', gain=k1, **kw) + cell_rows('K5', gain=k5, rng_seed=8, **kw)


def analyse(rows, s10=MAIN, purpose='main', dpp=None, spec=SPEC):
    """Through the CSV reader, as in a real call; the result as it is written to JSON."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'runs.csv'
        write_csv(path, rows)
        data, extra = g.read_runs(path)
    return json.loads(json.dumps(g.clean(g.analyse(data, extra, spec, s10, purpose, dpp))))


def write_csv(path, rows):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def cli(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = g.main([str(a) for a in args])
    return code, out.getvalue()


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


class SpecTests(unittest.TestCase):
    def test_labels_and_protocols(self):
        self.assertEqual(len(LABELS), 15)                               # v2.1 3.8
        self.assertEqual(SPEC['roles']['non_hindsight'], ['edge-only', 'neurosurgeon', 'neurosurgeon-e', 'heuristic', 'greedy-count'])
        self.assertEqual(sorted(SPEC['protocol_sha256']), ['protocol_v2.md'] + [f'protocol_v2_{i}.md' for i in range(1, 7)])
        self.assertTrue(all(len(h) == 64 for h in SPEC['protocol_sha256'].values()))
        self.assertEqual(set(LEVEL) | {'DPP'}, set(LABELS))
        self.assertEqual(SPEC['k3'], {'scenarios': ['K3-phi0.10', 'K3-phi0.35'], 'small_gain': '0.01'})
        seen = ' '.join(SPEC['data_seen_before_the_K3_rule'])
        self.assertTrue(all(w in seen for w in ('g5-early-r0', 'FAKE LUT', '2026-12-24 and 25', 'K1, K3, K5 and S9, 2026-12-28')))

    def test_refuses_other_specs_and_roles(self):
        rows = main_rows()
        for change in ({'version': 1}, {'revision': None}, {'methods': LABELS[:-1] + ['DPP']}, {'methods': [m for m in LABELS if m != 'greedy-count']}):
            with self.assertRaises(g.StatsError):
                analyse(rows, spec={**SPEC, **change})
        for kw in ({'s10': 'SET_ON_2027-01-10'}, {'s10': MAIN + '-norice'}, {'purpose': 'final'}, {'dpp': 'static-best'}, {'s10': OTHER}):
            with self.assertRaises(g.StatsError):
                analyse(rows, **kw)


class Families(unittest.TestCase):
    """Which comparisons share a Holm correction (protocol 15, v2.1 3.8, v2.3 3.6)."""
    @classmethod
    def setUpClass(cls):
        cls.rows = (main_rows() + cell_rows('K1', p='0') + cell_rows('K1', p='0.5') + cell_rows('K2') + cell_rows('S9-phi0.00')
                    + cell_rows('K1', OTHER) + cell_rows('K5', OTHER) + cell_rows('K1', OTHER, p='0.5') + cell_rows('S9-phi0.00', OTHER)
                    + cell_rows('K1', MAIN + '-norice') + cell_rows('K5', MAIN + '-norice') + cell_rows('S9-phi0.00', MAIN + '-norice'))
        cls.r = analyse(cls.rows)

    def test_families_and_sizes(self):
        sizes = {k: v['size'] for k, v in self.r['families'].items()}
        self.assertEqual(sizes, {'K1-family:K1': 13, 'R1-family': 2, f'cell:K1|{MAIN}|0': 13, f'cell:K1|{MAIN}|0.5': 13, f'cell:K2|{MAIN}|0.25': 13,
                                 f'cell:K5|{MAIN}|0.25': 13, f'secondary-config:{OTHER}': 39, f'norice:{MAIN}-norice': 26})
        self.assertIn(f'K1|{MAIN}|0.25|DPP>greedy-count', self.r['families']['K1-family:K1']['members'])
        self.assertEqual(self.r['families']['R1-family']['members'], [f'K1|{MAIN}|0.25|DPP>no-radio', f'K5|{MAIN}|0.25|DPP>no-radio'])
        self.assertEqual(self.r['warnings'], [])

    def test_secondary_family_is_one_holm_correction(self):
        """The adjusted p of the secondary configuration equals Holm over all its comparisons at once, not per cell."""
        mine = {k: c for k, c in self.r['comparisons'].items() if c['cell'][1] == OTHER and c['wilcoxon']}
        p = sorted((c['wilcoxon']['p_two_sided'], k) for k, c in mine.items())
        running = 0.0
        for i, (value, name) in enumerate(p):
            running = max(running, min(1.0, (39 - i)*value))
            self.assertEqual(mine[name]['holm_p'], {f'secondary-config:{OTHER}': running})
        self.assertIn(f'K1|{OTHER}|0.25|DPP>no-radio', mine)            # Also the two comparisons against no-radio.

    def test_scenario_without_congestion_and_oracle_have_no_test(self):
        for name, c in self.r['comparisons'].items():
            untested = c['cell'][0] == 'S9-phi0.00' or c['other'] == 'oracle'
            self.assertEqual(c['wilcoxon'] is None, untested, name)
            self.assertEqual('holm_p' in c, not untested, name)
            self.assertIsNotNone(c['d']['ci95'][0])                     # Mean and CI95 stay.
        cells = self.r['cells']
        self.assertIsNone(cells[f'S9-phi0.00|{MAIN}|0.25']['friedman'])
        self.assertNotIn('oracle', cells[f'K1|{MAIN}|0.25']['friedman']['methods'])
        self.assertEqual({k: v['holm_family'] for k, v in cells.items() if k.startswith('S9')}, {f'S9-phi0.00|{c}|0.25': None for c in (MAIN, OTHER, MAIN + '-norice')})

    def test_reported_cells_do_not_change_n1_and_r1(self):
        alone = analyse(main_rows())
        self.assertEqual(alone['decisions'], self.r['decisions'])

    def test_unexpected_labels_are_refused(self):
        for bad in (cell_rows('K1', OTHER + '-norice'), cell_rows('K1', 's10-fp16')):
            with self.assertRaisesRegex(g.StatsError, 'unexpected s10_config'):
                analyse(main_rows() + bad)
        rows = main_rows()
        for r in pick(rows, 'greedy-count'):
            r['method'] = 'greedy_count'
        with self.assertRaisesRegex(g.StatsError, 'unknown method labels'):
            analyse(rows)


class Decisions(unittest.TestCase):
    def test_n1_and_r1_pass(self):
        r = analyse(main_rows())
        d = r['decisions']
        self.assertTrue(d['N1']['pass'], d['N1'])
        self.assertEqual((d['R1']['pass'], d['R1']['by_scenario']['K1']['pass'], d['R1']['by_scenario']['K5']['pass']), (True, True, False))
        self.assertEqual(d['status'], 'CONCLUSION_OF_THE_PROTOCOL')
        self.assertIn('mean_d_reaches_threshold', d['R1']['by_scenario']['K5']['not_met'])
        self.assertTrue(all(row['report_only'] for row in r['p_sweep'] if row['p'] == '0'))

    def test_r1_through_k5_only(self):
        r = analyse(main_rows(k1=1.11, k5=1.25))['decisions']['R1']
        self.assertEqual((r['pass'], r['by_scenario']['K1']['pass'], r['by_scenario']['K5']['pass']), (True, False, True))

    def test_threshold_is_exact(self):
        """Mean d of exactly 10 % passes the threshold, one beat less does not."""
        rows = main_rows()
        for r in pick(rows, 'static-best', scenario='K1'):
            r.update(n_ok=1000, n_srv=1010, n_late=10, n_local=300)
        for r in pick(rows, 'DPP', scenario='K1'):
            r.update(n_ok=1100 + (-7 if r['seed'] % 2 else 7), n_local=300)
            r.update(n_srv=r['n_ok'], n_late=0)
        self.assertTrue(analyse(rows)['decisions']['N1']['pass'])
        pick(rows, 'DPP', 101, scenario='K1')[0].update(n_ok=1092, n_srv=1092)
        self.assertEqual(analyse(rows)['decisions']['N1']['not_met'], ['mean_d_reaches_threshold'])

    def test_reference_that_misses_y_blocks_the_conclusion(self):
        """v2.1 3.6, asked by SV1 on 2026-12-25: numbers reported, no pass, seeds printed."""
        rows = main_rows()
        for method, seeds in (('static-best', (103, 117)), ('no-radio', (120,))):
            for s in seeds:
                r = pick(rows, method, s, scenario='K1')[0]
                r['n_local'] = math.ceil(0.245*r['n_srv']) - 1
        r = analyse(rows)
        n1, r1 = r['decisions']['N1'], r['decisions']['R1']['by_scenario']['K1']
        self.assertEqual((n1['pass'], n1['not_met'], n1['conditions']['reference_meets_Y']['seeds_missing_Y']), (False, ['reference_meets_Y'], [103, 117]))
        self.assertEqual((r1['pass'], r1['not_met'], r1['conditions']['reference_meets_Y']['seeds_missing_Y']), (False, ['reference_meets_Y'], [120]))
        self.assertFalse(r['decisions']['R1']['pass'])
        self.assertGreater(n1['conditions']['mean_d_reaches_threshold']['mean_d'], 0.1)     # The number is still reported.
        self.assertIn('mốc so không thỏa Y, seed [103, 117]', g.summary_text(r))

    def test_y_boundary_is_exact(self):
        """A local share of exactly p - 0.005 meets Y, for every p of the sweep."""
        for p, k in (('0.1', 95), ('0.25', 245), ('0.5', 495), ('0.75', 745)):
            row = {'seed': 1, 'n_srv': 1000, 'n_local': k}
            self.assertEqual(g.misses_y([row], p, Fraction('0.005')), [])
            self.assertEqual(g.misses_y([{**row, 'n_local': k - 1}], p, Fraction('0.005')), [1])
        self.assertEqual(g.misses_y([{'seed': 1, 'n_srv': 0, 'n_local': 0}], '0', Fraction('0.005')), [1])
        self.assertEqual(g.too_late([{'seed': 1, 'n_srv': 100, 'n_late': 5}, {'seed': 2, 'n_srv': 100, 'n_late': 6}], Fraction('0.05')), [2])

    def test_dpp_constraints_on_every_seed(self):
        rows = main_rows()
        for sc in ('K1', 'K5'):
            r = pick(rows, 'DPP', 117, scenario=sc)[0]
            r.update(n_late=int(0.08*r['n_srv']))
            r.update(n_srv=r['n_ok'] + r['n_late'], n_local=r['n_srv'])
        r = analyse(rows)
        self.assertEqual(r['decisions']['N1']['not_met'], ['dpp_late_rate_within_cap'])
        self.assertEqual(r['decisions']['N1']['conditions']['dpp_late_rate_within_cap']['seeds_above_cap'], [117])
        self.assertTrue(r['decisions']['R1']['by_scenario']['K1']['pass'])  # The protocol sets no late cap for R1; it warns.
        self.assertEqual(sum('trễ hạn trên 5%' in w for w in r['warnings']), 2)
        pick(rows, 'DPP', 105, scenario='K1')[0]['n_local'] = 0
        r = analyse(rows)['decisions']
        self.assertIn('dpp_meets_Y', r['N1']['not_met'])
        self.assertEqual(r['R1']['by_scenario']['K1']['not_met'], ['dpp_meets_Y'])

    def test_missing_k5_keeps_two_comparisons(self):
        """SV1, 2026-12-25 (6a): without K5 the p of K1 is still doubled, and a warning is printed."""
        rows = cell_rows('K1', gain=1.25)
        r = analyse(rows)
        p = r['comparisons'][f'K1|{MAIN}|0.25|DPP>no-radio']['wilcoxon']['p_two_sided']
        fam = r['families']['R1-family']
        self.assertEqual((fam['size'], fam['counted_as_p_1']), (2, [f'K5|{MAIN}|0.25|DPP>no-radio']))
        self.assertEqual(fam['holm_p'][f'K1|{MAIN}|0.25|DPP>no-radio'], 2*p)
        self.assertEqual(r['decisions']['R1']['by_scenario']['K5']['not_met'], ['has_rows'])
        self.assertEqual([w.split(':')[0] for w in r['warnings']], ['R1-family'])

    def test_a_missing_method_does_not_shrink_the_k1_family(self):
        full = analyse(main_rows())['families']['K1-family:K1']
        r = analyse([x for x in main_rows() if x['method'] not in ('no-Z', 'no-q')])
        fam = r['families']['K1-family:K1']
        self.assertEqual((fam['size'], len(fam['counted_as_p_1'])), (13, 2))
        smallest = min(full['holm_p'], key=full['holm_p'].get)
        self.assertEqual(fam['holm_p'][smallest], full['holm_p'][smallest])
        self.assertTrue(any('no-Z' in w for w in r['warnings']))

    def test_undefined_d(self):
        rows = main_rows()
        r0 = pick(rows, 'static-best', 101, scenario='K1')[0]
        r0.update(n_ok=0, n_late=r0['n_srv'])
        r = analyse(rows)
        n1 = r['decisions']['N1']
        c = r['comparisons'][n1['comparison']]
        self.assertFalse(n1['pass'])
        self.assertEqual((c['d_defined'], c['seeds_with_zero_n_ok'], c['holm_p']['K1-family:K1']), (False, [101], 1.0))
        self.assertLess(c['wilcoxon']['p_two_sided'], 1e-6)             # Reported on the absolute difference.
        self.assertIsNotNone(c['delta_n_ok']['mean'])

    def test_all_differences_zero(self):
        rows = main_rows()
        for a, b in zip(pick(rows, 'DPP', scenario='K1'), pick(rows, 'static-best', scenario='K1')):
            a.update({k: b[k] for k in ('n_ok', 'n_srv', 'n_late', 'n_local')})
        c = analyse(rows)['comparisons'][f'K1|{MAIN}|0.25|DPP>static-best']
        self.assertEqual((c['wilcoxon']['p_two_sided'], c['wilcoxon']['n_zero'], c['d']['mean'], c['d']['n']), (1.0, 30, 0, 30))

    def test_only_the_thirty_evaluation_seeds_can_pass(self):
        for seeds in (range(101, 130), range(1, 31)):
            d = analyse(main_rows(seeds=seeds))['decisions']
            self.assertEqual(d['N1']['not_met'], ['seeds_are_the_evaluation_seeds'])
            self.assertFalse(d['R1']['pass'])


K3 = ('K3-phi0.10', 'K3-phi0.35')


def k3_rows(low=1.25, high=1.25, **kw):
    """Both load levels; DPP over greedy-count, the strongest baseline here, is about gain/1.2 - 1."""
    return cell_rows(K3[0], gain=low, rng_seed=9, **kw) + cell_rows(K3[1], gain=high, rng_seed=10, **kw)


def set_ratio(rows, scenario, method, ratio, wobble=2):
    """N_ok of DPP = 1000*ratio +- wobble against 1000 of `method`, so mean d is ratio - 1 exactly."""
    for s in SEEDS:
        pick(rows, method, s, scenario=scenario)[0].update(n_ok=1000, n_srv=1010, n_late=10, n_local=300)
        n = round(1000*ratio) + (wobble if s % 2 else -wobble)
        pick(rows, 'DPP', s, scenario=scenario)[0].update(n_ok=n, n_srv=n, n_late=0, n_local=400)


class LoadShift(unittest.TestCase):
    """Rule K3 of the spec: branch 1 of 14.3, defined by SV1 on 2026-12-28."""
    def k3(self, rows, **kw):
        r = analyse(main_rows() + rows, **kw)
        return r['decisions']['K3'], r

    def test_better_at_both_load_levels(self):
        rows = k3_rows()
        k, r = self.k3(rows)
        self.assertEqual((k['evaluated'], k['pass'], k['small_gain_sentence_required']), (True, True, False))
        self.assertEqual(sorted(k['by_scenario']), list(K3))
        for sc, c in k['by_scenario'].items():
            d = [x['n_ok']/y['n_ok'] - 1 for x, y in zip(pick(rows, 'DPP', scenario=sc), pick(rows, 'greedy-count', scenario=sc))]
            low, high = stats.t.interval(0.95, 29, loc=np.mean(d), scale=stats.sem(d))
            self.assertEqual(c['strongest_non_hindsight'], 'greedy-count')
            self.assertAlmostEqual(c['mean_d'], np.mean(d), places=12)
            self.assertAlmostEqual(c['conditions']['ci95_low_above_0']['ci95'][0], low, places=12)
            self.assertAlmostEqual(c['conditions']['ci95_low_above_0']['ci95'][1], high, places=12)
        text = g.summary_text(r)
        self.assertIn('ở cả hai mức tải: ĐẠT', text)
        self.assertNotIn('KHÔNG viết', text)

    def test_one_load_level_is_not_enough(self):
        for gains, failed in (((1.25, 1.1), K3[1]), ((1.1, 1.25), K3[0])):
            k, r = self.k3(k3_rows(*gains))
            self.assertFalse(k['pass'])
            self.assertEqual({sc: c['not_met'] for sc, c in k['by_scenario'].items() if not c['pass']}, {failed: ['ci95_low_above_0']})
            self.assertTrue('ở cả hai mức tải: không đạt' in g.summary_text(r) and 'Bài KHÔNG viết DPP hơn baseline khi tải lệch' in g.summary_text(r))

    def test_n1_and_r1_do_not_depend_on_k3(self):
        without = analyse(main_rows())['decisions']
        for rows in (k3_rows(), k3_rows(1.1, 1.1)):
            d = self.k3(rows)[1]['decisions']
            self.assertEqual((d['N1'], d['R1']), (without['N1'], without['R1']))

    def test_positive_mean_with_a_ci95_that_contains_0_fails(self):
        rows = k3_rows()
        set_ratio(rows, K3[1], 'greedy-count', 1.3, wobble=0)
        for m in ('edge-only', 'neurosurgeon', 'neurosurgeon-e', 'heuristic'):
            for r in pick(rows, m, scenario=K3[1]):
                r.update(n_ok=500, n_srv=510, n_late=10, n_local=200)
        for r in pick(rows, 'DPP', scenario=K3[1]):
            r['n_ok'] = r['n_srv'] = 1505 if r['seed'] % 2 else 515
        k, _ = self.k3(rows)
        c = k['by_scenario'][K3[1]]
        self.assertGreater(c['mean_d'], 0)
        self.assertEqual((k['pass'], c['not_met']), (False, ['ci95_low_above_0']))

    def test_small_gain_sentence(self):
        """Below 1 % at either level: still better, and the paper must say that the gain is very small. 1 % exactly is not below."""
        for ratio, below in ((1.005, True), (1.009, True), (1.01, False), (1.03, False)):
            for sc in K3:
                rows = k3_rows()
                for m in ('edge-only', 'neurosurgeon', 'neurosurgeon-e', 'heuristic'):
                    for r in pick(rows, m, scenario=sc):
                        r.update(n_ok=900, n_srv=910, n_late=10, n_local=300)
                set_ratio(rows, sc, 'greedy-count', ratio)
                k, r = self.k3(rows)
                self.assertEqual((k['pass'], k['small_gain_sentence_required']), (True, below), (ratio, sc))
                self.assertEqual('phần hơn khi tải lệch rất nhỏ' in g.summary_text(r), below)
        self.assertFalse(self.k3(k3_rows(1.1, 1.1))[0]['small_gain_sentence_required'])     # Not better: no sentence about a gain.

    def test_baseline_or_dpp_that_misses_y_blocks_the_conclusion(self):
        for method, condition in (('greedy-count', 'reference_meets_Y'), ('DPP', 'dpp_meets_Y')):
            rows = k3_rows()
            r = pick(rows, method, 112, scenario=K3[0])[0]
            r['n_local'] = math.ceil(0.245*r['n_srv']) - 1
            c = self.k3(rows)[0]
            self.assertFalse(c['pass'])
            self.assertEqual((c['by_scenario'][K3[0]]['not_met'], c['by_scenario'][K3[0]]['conditions'][condition]['seeds_missing_Y']), ([condition], [112]))
            self.assertTrue(c['by_scenario'][K3[1]]['pass'])
        rows = k3_rows()
        pick(rows, 'heuristic', 112, scenario=K3[0])[0]['n_local'] = 0      # Not the strongest baseline: no effect.
        self.assertTrue(self.k3(rows)[0]['pass'])

    def test_late_dpp_is_a_warning(self):
        rows = k3_rows()
        r = pick(rows, 'DPP', 117, scenario=K3[1])[0]
        r.update(n_late=int(0.08*r['n_srv']))
        r.update(n_srv=r['n_ok'] + r['n_late'], n_local=r['n_srv'])
        k, r = self.k3(rows)
        self.assertTrue(k['pass'])
        self.assertEqual([w for w in r['warnings'] if 'K3' in w], [f'{K3[1]}|{MAIN}|0.25|DPP>greedy-count: DPP trễ hạn trên 5% ở seed [117]; ở K3 chỉ cảnh báo'])

    def test_the_strongest_baseline_is_chosen_per_load_level(self):
        rows = k3_rows()
        for r in pick(rows, 'heuristic', scenario=K3[1]):
            r['n_ok'] = pick(rows, 'greedy-count', r['seed'], scenario=K3[1])[0]['n_ok'] + 100
            r.update(n_srv=r['n_ok'], n_late=0, n_local=r['n_ok'])
        k, _ = self.k3(rows)
        self.assertEqual({sc: c['strongest_non_hindsight'] for sc, c in k['by_scenario'].items()}, {K3[0]: 'greedy-count', K3[1]: 'heuristic'})
        self.assertEqual((k['pass'], k['by_scenario'][K3[1]]['not_met']), (False, ['ci95_low_above_0']))

    def test_missing_rows_give_no_conclusion(self):
        """Without one of the five baselines the strongest one may be the missing one, so K3 is not concluded."""
        five = SPEC['roles']['non_hindsight']
        for rows, absent in (([], {K3[0]: five, K3[1]: five}), (k3_rows()[:30*15], {K3[1]: five}),
                             ([r for r in k3_rows() if (r['method'], r['scenario']) != ('greedy-count', K3[0])], {K3[0]: ['greedy-count']}),
                             (k3_rows(config=OTHER) + k3_rows(p='0.5'), {K3[0]: five, K3[1]: five})):
            k, r = self.k3(rows)
            self.assertEqual((k['evaluated'], k['pass'], k['baselines_without_rows']), (False, False, absent))
            self.assertIn('K3 (lệch tải): chưa kết luận được', g.summary_text(r))
            self.assertNotIn('KHÔNG viết', g.summary_text(r))

    def test_undefined_d_and_other_seeds_fail(self):
        rows = k3_rows()
        r = pick(rows, 'greedy-count', 101, scenario=K3[0])[0]
        r.update(n_ok=0, n_late=r['n_srv'])
        c = self.k3(rows)[0]['by_scenario'][K3[0]]
        self.assertEqual((c['strongest_non_hindsight'], c['not_met'], c['mean_d']), ('greedy-count', ['d_defined', 'ci95_low_above_0'], None))
        k = self.k3(k3_rows(seeds=range(1, 31)))[0]
        self.assertEqual({tuple(c['not_met']) for c in k['by_scenario'].values()}, {('seeds_are_the_evaluation_seeds',)})

    def test_no_threshold_and_no_holm_condition(self):
        c = self.k3(k3_rows())[0]['by_scenario'][K3[0]]
        self.assertEqual(sorted(c['conditions']), ['ci95_low_above_0', 'd_defined', 'dpp_meets_Y', 'reference_meets_Y', 'seeds_are_the_evaluation_seeds'])
        self.assertNotIn('threshold', c)

    def test_other_runs_only_report(self):
        for purpose in ('law-v2', 'sensitivity'):
            for rows in (k3_rows(), k3_rows(1.1, 1.1)):
                text = g.summary_text(self.k3(rows, purpose=purpose)[1])
                self.assertTrue('đủ điều kiện, chỉ báo' in text and 'ĐẠT' not in text and 'Bài KHÔNG' not in text, purpose)
        r = analyse(main_rows() + k3_rows(), dpp='no-radio')
        self.assertNotIn('K3', r['decisions'])
        self.assertNotIn('K3 (lệch tải)', g.summary_text(r))


class ReportedLines(unittest.TestCase):
    def line(self, level, noise=20):
        rows = cell_rows('K1', gain=1.25, noise=noise)
        for r in pick(rows, 'greedy-count'):
            dpp = pick(rows, 'DPP', r['seed'])[0]['n_ok']
            r['n_ok'] = round(dpp/level) + (3 if r['seed'] % 2 else -3)
            r.update(n_srv=r['n_ok'], n_late=0)
        return analyse(rows)['greedy_count_line']

    def test_greedy_count_line(self):
        """v2.1 3.4: below 1 %, or a CI95 that contains 0."""
        small, equal, large, worse = self.line(1.005), self.line(1.0), self.line(1.03), self.line(0.97)
        self.assertEqual((small['mean_below_threshold'], small['ci95_contains_0'], small['sentence_required']), (True, False, True))
        self.assertTrue(equal['ci95_contains_0'] and equal['sentence_required'])
        self.assertEqual((large['sentence_required'], large['sentence']), (False, None))
        self.assertTrue(worse['sentence_required'])

    def test_abstract_numbers(self):
        rows = main_rows() + cell_rows('K3-phi0.10') + cell_rows('K3-phi0.35', gain=1.1)
        r = analyse(rows)
        a = r['abstract_numbers']
        self.assertEqual(a['strongest_non_hindsight'], 'greedy-count')
        d = [Fraction(x['n_ok'], y['n_ok']) - 1 for x, y in zip(pick(rows, 'DPP', scenario='K1'), pick(rows, 'greedy-count', scenario='K1'))]
        self.assertAlmostEqual(a['d_strongest']['mean'], float(sum(d)/30), places=12)
        pct = [100*x['n_ok']/y['n_ok'] for x, y in zip(pick(rows, 'DPP', scenario='K1'), pick(rows, 'oracle', scenario='K1'))]
        self.assertAlmostEqual(a['pct_of_oracle']['mean'], sum(pct)/30, places=10)
        self.assertEqual(sorted(a['K3_against_strongest']), ['K3-phi0.10', 'K3-phi0.35'])
        self.assertGreater(a['K3_against_strongest']['K3-phi0.10']['d']['mean'], 0)
        self.assertLess(a['K3_against_strongest']['K3-phi0.35']['d']['mean'], 0)

    def test_no_radio_in_the_place_of_dpp(self):
        """v2.1 3.7: the N1 computation for no-radio, report only, without R1."""
        rows = main_rows()
        r = analyse(rows, dpp='no-radio')
        self.assertEqual(list(r['decisions']), ['N1_form_of_no_radio'])
        n = r['decisions']['N1_form_of_no_radio']
        d = [Fraction(x['n_ok'], y['n_ok']) - 1 for x, y in zip(pick(rows, 'no-radio', scenario='K1'), pick(rows, 'static-best', scenario='K1'))]
        self.assertAlmostEqual(n['conditions']['mean_d_reaches_threshold']['mean_d'], float(sum(d)/30), places=12)
        self.assertTrue(n['status'].startswith('REPORT_ONLY'))
        self.assertEqual((r['families']['K1-family:K1']['size'], 'R1-family' in r['families']), (13, False))
        text = g.summary_text(r)
        self.assertNotIn('R1 ở', text)
        self.assertTrue('đủ điều kiện, chỉ báo' in text and 'ĐẠT' not in text)
        self.assertNotIn('greedy_count_line', r)

    def test_k5_is_compared_by_n_ok_only(self):
        rows = main_rows()
        for i, r in enumerate(pick(rows, 'edge-only', scenario='K5')):
            r['n_arr'] += i                                             # Runs end with the battery, so arrivals differ (v2.2 3.9).
        r = analyse(rows)
        self.assertEqual({k: c['sigma_comparable_across_methods'] for k, c in r['cells'].items()}, {f'K1|{MAIN}|0.25': True, f'K5|{MAIN}|0.25': False})
        pick(rows, 'edge-only', 110, scenario='K1')[0]['n_arr'] += 1
        with self.assertRaisesRegex(g.StatsError, 'different n_arr'):
            analyse(rows)

    def test_simulator_flags_are_cross_checked(self):
        rows = main_rows()
        for r in rows:
            r.update(y_ok=1, late_ok=1)
        self.assertEqual(analyse(rows)['warnings'], [])
        pick(rows, 'heuristic', 108, scenario='K1')[0]['y_ok'] = 0
        pick(rows, 'neurosurgeon', 109, scenario='K5')[0]['late_ok'] = 0
        w = analyse(rows)['warnings']
        self.assertEqual(len(w), 2)
        self.assertIn('heuristic: cột y_ok', w[0])


class Wording(unittest.TestCase):
    def test_only_the_main_run_of_dpp_says_dat(self):
        rows = main_rows()
        for kw, says in (({}, True), ({'purpose': 'law-v2'}, False), ({'purpose': 'sensitivity'}, False), ({'dpp': 'no-radio'}, False)):
            text = g.summary_text(analyse(rows, **kw))
            self.assertEqual('ĐẠT' in text, says, kw)
            self.assertEqual('đủ điều kiện, chỉ báo' in text, not says, kw)
        self.assertNotIn('ĐẠT', g.summary_text({**analyse(rows), 'trial_fake_lut': True}))


class EndToEnd(unittest.TestCase):
    def test_files_are_deterministic_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            write_csv(t/'runs.csv', main_rows())
            args = ('--runs', t/'runs.csv', '--spec', SPEC_PATH, '--s10-main', MAIN, '--purpose', 'main')
            code, text = cli(*args, '--out', t/'a')
            self.assertEqual(code, 0)
            cli(*args, '--out', t/'b')
            names = sorted(f.name for f in (t/'a').iterdir())
            self.assertEqual(names, ['SHA256SUMS.txt', 'comparisons.csv', 'g5_stats.json', 'summary.txt'])
            for n in names:
                self.assertEqual((t/'a'/n).read_bytes(), (t/'b'/n).read_bytes(), n)
                self.assertNotIn(b'\r', (t/'a'/n).read_bytes())
            for line in (t/'a'/'SHA256SUMS.txt').read_text().splitlines():
                h, n = line.split('  ')
                self.assertEqual(h, g.hashlib.sha256((t/'a'/n).read_bytes()).hexdigest())
            self.assertEqual(text, (t/'a'/'summary.txt').read_text(encoding='utf-8'))
            self.assertIn('N1: ĐẠT', text)
            self.assertIn('không có --plan', text)
            with open(t/'a'/'comparisons.csv', encoding='utf-8', newline='') as f:
                table = list(csv.DictReader(f))
            self.assertEqual(len(table), 28)
            self.assertEqual({r['wilcoxon_p'] for r in table if r['other'] == 'oracle'}, {''})

    def test_split_files_equal_one_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            k1, k5 = cell_rows('K1'), [{**r, 'batch[8]': 3} for r in cell_rows('K5', rng_seed=8)]
            write_csv(t/'k1.csv', k1)
            write_csv(t/'k5.csv', k5)
            data, extra = g.read_all([t/'k1.csv', t/'k5.csv'])
            r = g.analyse(data, extra, SPEC, MAIN)
            self.assertEqual(extra, ['e_per_beat_uJ', 'batch[8]'])
            self.assertEqual(r['decisions'], g.analyse(*g.read_all([t/'k5.csv', t/'k1.csv']), SPEC, MAIN)['decisions'])
            self.assertEqual(r['families']['R1-family']['counted_as_p_1'], [])
            self.assertEqual((r['cells'][f'K5|{MAIN}|0.25']['summary']['DPP']['batch[8]']['mean'], r['cells'][f'K1|{MAIN}|0.25']['summary']['DPP']['batch[8]']['mean']), (3, None))
            with self.assertRaisesRegex(g.StatsError, 'duplicate row'):
                g.analyse(*g.read_all([t/'k1.csv', t/'k1.csv']), SPEC, MAIN)

    def test_plan_must_bind_the_same_protocol_texts(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            write_csv(t/'runs.csv', main_rows())
            args = ('--runs', t/'runs.csv', '--spec', SPEC_PATH, '--s10-main', MAIN, '--purpose', 'law-v2', '--plan', t/'plan.json', '--out', t/'out')
            (t/'plan.json').write_text(json.dumps({'protocol_sha256': SPEC['protocol_sha256'], 'trial_fake_lut': True}), encoding='utf-8')
            code, text = cli(*args)
            self.assertEqual(code, 0)
            self.assertTrue('LUT GIẢ' in text and 'chỉ báo ở phụ lục' in text and 'không có --plan' not in text)
            self.assertTrue('N1: đủ điều kiện, chỉ báo' in text and 'ĐẠT' not in text)
            older = {k: v for k, v in SPEC['protocol_sha256'].items() if k != 'protocol_v2_6.md'}
            (t/'plan.json').write_text(json.dumps({'protocol_sha256': older, 'trial_fake_lut': False}), encoding='utf-8')
            code, text = cli(*args[:-1], t/'none')
            self.assertEqual((code, (t/'none').exists()), (2, False))
            self.assertIn('TỪ CHỐI', text)

    def test_refuses_dropped_seed_duplicates_and_bad_counts(self):
        rows = main_rows()
        with self.assertRaisesRegex(g.StatsError, 'different seed sets'):
            analyse([r for r in rows if not (r['method'] == 'heuristic' and r['seed'] == 130 and r['scenario'] == 'K1')])
        with self.assertRaisesRegex(g.StatsError, 'duplicate row'):
            analyse(rows + rows[:1])
        with self.assertRaisesRegex(g.StatsError, 'no DPP rows'):
            analyse([r for r in rows if r['method'] != 'DPP'])
        for change in ({'n_late': 0}, {'n_local': 5000}, {'n_arr': 10}):
            with self.assertRaises(g.StatsError):
                analyse([{**rows[0], **change}] + rows[1:])


if __name__ == '__main__':
    unittest.main(verbosity=1)
