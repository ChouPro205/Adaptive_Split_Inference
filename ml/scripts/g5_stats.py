"""Statistics module of G5 v2 (KA7): reads one CSV of per-seed results and writes every number of protocol §14-§15.

  python -B ml/scripts/g5_stats.py --runs runs.csv --spec ml/configs/g5_stats_spec_v1.json --out <dir>

Input CSV, one row per (scenario, s10_config, p, method, seed); extra numeric columns are summarised too:
  scenario, s10_config, p, method, seed, n_arr, n_srv, n_ok, n_late, n_local[, any numeric column...]
  - p is written as in the protocol (0, 0.1, 0.25, ...); method is the role label of the spec (e.g. DPP, static-best).
  - every method of one (scenario, s10_config, p) cell must have the same seed set (no seed is dropped, §15).

Statistics (protocol G5 v2 §14.3 and §15, which keeps v1.1 §14):
- continuous metric per seed: mean ± CI95 Student-t over the seeds;
- paired gain d_X = (N_ok,DPP - N_ok,X) / N_ok,X per seed, computed exactly with fractions; mean ± CI95 Student-t;
  if N_ok,X = 0 on any seed, d_X is undefined: the absolute difference is reported and the comparison cannot pass;
- Wilcoxon signed-rank on d_X, exact: zeros dropped (Wilcoxon), ties get mid-ranks, and the null distribution of T+
  is counted exactly over all 2^n sign patterns of the actual ranks (so it stays exact with ties); two-sided p,
  plus the one-sided p for DPP > X;
- Holm-Bonferroni inside each family of the spec (K1 family, R1 family {K1, K5}, every other cell its own family);
- proportions (late, local): Wilson score on the beats pooled over seeds, plus the per-seed range;
- Cliff's delta: paired (within-seed dominance) as the main effect size, and the unpaired value for reference;
- Friedman test with average ranks and the Nemenyi critical difference per cell (reported, never decisive);
- N1 and R1 of §14.3, the per-seed conditions of N1 (Y and late rate), the p sweep table and the p = 0 row.
Only the standard library, numpy and scipy (t, chi-square and studentized-range quantiles) are used. Output is
deterministic: two runs on the same input give the same bytes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy import stats

VERSION = 'G5-STATS-V1'
KEY = ('scenario', 's10_config', 'p', 'method', 'seed')
COUNTS = ('n_arr', 'n_srv', 'n_ok', 'n_late', 'n_local')
Z95 = 1.959963984540054


class StatsError(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise StatsError(message)


# ---------- input ----------

def read_runs(path):
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        need(all(c in fields for c in KEY + COUNTS), f'CSV needs the columns {KEY + COUNTS}')
        extra = [c for c in fields if c not in KEY + COUNTS]
        rows = []
        for line, raw in enumerate(reader, start=2):
            row = {k: raw[k].strip() for k in ('scenario', 's10_config', 'method')}
            row['p'] = canonical_p(raw['p'])
            row['seed'] = int(raw['seed'])
            for c in COUNTS:
                v = int(raw[c])
                need(v >= 0, f'line {line}: {c} < 0')
                row[c] = v
            need(row['n_srv'] <= row['n_arr'] and row['n_ok'] <= row['n_arr'], f'line {line}: count above n_arr')
            need(row['n_late'] <= row['n_srv'] and row['n_local'] <= row['n_srv'], f'line {line}: count above n_srv')
            for c in extra:
                v = raw[c].strip()
                row[c] = float(v) if v not in ('', 'nan', 'NaN') else math.nan
            rows.append(row)
    return rows, extra


def canonical_p(text):
    """'0.25', '1/4' and '0,25' all become '0.25' (exact decimal of the fraction, at most 6 places)."""
    value = Fraction(str(text).strip().replace(',', '.'))
    need(0 <= value <= 1, f'p out of [0, 1]: {text}')
    s = f'{float(value):.6f}'.rstrip('0').rstrip('.')
    return s if s else '0'


def index(rows):
    table = {}
    for r in rows:
        k = tuple(r[c] for c in KEY)
        need(k not in table, f'duplicate row {k}')
        table[k] = r
    cells = {}
    for (scenario, config, p, method, seed) in table:
        cells.setdefault((scenario, config, p), {}).setdefault(method, set()).add(seed)
    for cell, methods in cells.items():
        seed_sets = {frozenset(s) for s in methods.values()}
        need(len(seed_sets) == 1, f'cell {cell}: methods have different seed sets (no seed may be dropped)')
    return table, {cell: (sorted(m), sorted(next(iter(m.values())))) for cell, m in cells.items()}


# ---------- primitives ----------

def t_interval(values):
    x = np.asarray([v for v in values], dtype=np.float64)
    n = len(x)
    if n == 0 or np.isnan(x).any():
        return {'n': int(n), 'mean': None, 'sd': None, 'ci95': [None, None]}
    mean = float(math.fsum(x)/n)
    if n == 1:
        return {'n': 1, 'mean': mean, 'sd': None, 'ci95': [None, None]}
    sd = float(math.sqrt(math.fsum((x - mean)**2)/(n - 1)))
    half = float(stats.t.ppf(0.975, n - 1))*sd/math.sqrt(n)
    return {'n': int(n), 'mean': mean, 'sd': sd, 'ci95': [mean - half, mean + half]}


def wilson(k, n, z=Z95):
    if n == 0:
        return [None, None]
    phat = k/n
    centre = (phat + z*z/(2*n))/(1 + z*z/n)
    half = z*math.sqrt(phat*(1 - phat)/n + z*z/(4*n*n))/(1 + z*z/n)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def midranks(values):
    """Ranks 1..n of the values, ties get the mean rank; returned doubled so that they are integers."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    doubled = [0]*len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            doubled[order[k]] = (i + 1) + (j + 1)           # 2 * mean of ranks i+1..j+1
        i = j + 1
    return doubled


def wilcoxon_exact(diffs):
    """Exact signed-rank test on exact (Fraction or int) differences; zeros dropped, mid-ranks for ties."""
    nonzero = [d for d in diffs if d != 0]
    n = len(nonzero)
    result = {'n_used': n, 'n_zero': len(diffs) - n, 'zero_method': 'wilcox (zeros dropped)',
              'ties': 'mid-ranks, exact conditional distribution'}
    if n == 0:
        return {**result, 't_plus': None, 'p_two_sided': 1.0, 'p_greater': 1.0, 'p_less': 1.0}
    ranks = midranks([abs(d) for d in nonzero])
    t2 = sum(r for r, d in zip(ranks, nonzero) if d > 0)          # doubled T+
    total = sum(ranks)
    counts = [0]*(total + 1)
    counts[0] = 1
    for r in ranks:                                             # distribution of doubled T+ over 2^n sign patterns
        for s in range(total, r - 1, -1):
            counts[s] += counts[s - r]
    denom = 2**n
    lower = Fraction(sum(counts[:t2 + 1]), denom)
    upper = Fraction(sum(counts[t2:]), denom)
    two = min(Fraction(1), 2*min(lower, upper))
    return {**result, 't_plus': t2/2, 'p_two_sided': float(two), 'p_greater': float(upper), 'p_less': float(lower)}


def holm(pvalues):
    """{name: p} -> {name: Holm-adjusted p} (step-down, monotone, capped at 1)."""
    items = sorted(pvalues.items(), key=lambda kv: (kv[1], kv[0]))
    m = len(items)
    adjusted, running = {}, 0.0
    for i, (name, p) in enumerate(items):
        running = max(running, min(1.0, (m - i)*p))
        adjusted[name] = running
    return adjusted


def cliffs_paired(a, b):
    """Within-seed dominance: (#{a_i > b_i} - #{a_i < b_i}) / n."""
    n = len(a)
    return (sum(x > y for x, y in zip(a, b)) - sum(x < y for x, y in zip(a, b)))/n if n else None


def cliffs_unpaired(a, b):
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if not len(a) or not len(b):
        return None
    diff = a[:, None] - b[None, :]
    return float(((diff > 0).sum() - (diff < 0).sum())/diff.size)


def friedman(matrix, methods):
    """matrix [seeds x methods] of N_ok (higher is better). Average ranks (1 = best), chi-square, Nemenyi CD."""
    m = np.asarray(matrix, dtype=np.float64)
    n, k = m.shape
    if k < 3 or n < 2:
        return None
    ranks = np.vstack([stats.rankdata(-row) for row in m])
    chi2, p = stats.friedmanchisquare(*m.T)
    q = float(stats.studentized_range.ppf(0.95, k, np.inf))/math.sqrt(2)
    cd = q*math.sqrt(k*(k + 1)/(6*n))
    return {'methods': list(methods), 'average_rank': [float(v) for v in ranks.mean(axis=0)],
            'chi2': float(chi2), 'p': float(p), 'nemenyi_cd_0.05': cd, 'note': 'reported, never decisive (v1.1 §14)'}


# ---------- cell statistics ----------

def per_seed(table, cell, method, seeds):
    return [table[(*cell, method, s)] for s in seeds]


def summarise_method(rows, extra, p_value):
    n_srv = sum(r['n_srv'] for r in rows)
    late, local = sum(r['n_late'] for r in rows), sum(r['n_local'] for r in rows)
    out = {'n_ok': t_interval([r['n_ok'] for r in rows]),
           'sigma': t_interval([r['n_ok']/r['n_arr'] if r['n_arr'] else math.nan for r in rows]),
           'late_rate': {'pooled': late/n_srv if n_srv else None, 'wilson95': wilson(late, n_srv),
                         'per_seed_range': seed_range([r['n_late']/r['n_srv'] for r in rows if r['n_srv']])},
           'local_rate': {'pooled': local/n_srv if n_srv else None, 'wilson95': wilson(local, n_srv),
                          'per_seed_range': seed_range([r['n_local']/r['n_srv'] for r in rows if r['n_srv']]),
                          'seeds_below_p_minus_0.005': [r['seed'] for r in rows if r['n_srv'] and
                                                        r['n_local']/r['n_srv'] < p_value - 0.005]}}
    for c in extra:
        out[c] = t_interval([r[c] for r in rows])
    return out


def seed_range(values):
    return [min(values), max(values)] if values else [None, None]


def compare(table, cell, seeds, dpp, other):
    a = [table[(*cell, dpp, s)]['n_ok'] for s in seeds]
    b = [table[(*cell, other, s)]['n_ok'] for s in seeds]
    delta = [x - y for x, y in zip(a, b)]
    out = {'cell': list(cell), 'dpp': dpp, 'other': other, 'seeds': len(seeds),
           'delta_n_ok': t_interval(delta), 'cliffs_delta_paired': cliffs_paired(a, b),
           'cliffs_delta_unpaired': cliffs_unpaired(a, b)}
    zero_seeds = [s for s, y in zip(seeds, b) if y == 0]
    if zero_seeds:
        out.update({'d_defined': False, 'seeds_with_zero_n_ok': zero_seeds, 'd': None,
                    'wilcoxon': wilcoxon_exact(delta), 'test_on': 'delta_n_ok (d undefined)'})
    else:
        d = [Fraction(x - y, y) for x, y in zip(a, b)]
        out.update({'d_defined': True, 'd': t_interval([float(v) for v in d]), 'wilcoxon': wilcoxon_exact(d),
                    'test_on': 'd'})
    return out


def comparison_name(c):
    return '|'.join([*c['cell'], f"{c['dpp']}>{c['other']}"])


# ---------- the whole analysis ----------

def analyse(rows, extra, spec):
    table, cells = index(rows)
    roles = spec['roles']
    dpp = roles['dpp']
    reference_only = set(roles.get('reference_only', []))
    main = spec['main']
    main_p = canonical_p(main['p'])
    need(any(cell[1] == main['s10_config'] for cell in cells),
         f"main s10_config {main['s10_config']!r} has no rows (set it per protocol §3.1 before running)")
    result = {'version': VERSION, 'spec': spec, 'cells': {}, 'comparisons': {}, 'families': {}}

    for cell, (methods, seeds) in sorted(cells.items()):
        need(dpp in methods, f'cell {cell}: no {dpp} rows')
        key = '|'.join(cell)
        summary = {m: summarise_method(per_seed(table, cell, m, seeds), extra, float(cell[2])) for m in methods}
        matrix = [[table[(*cell, m, s)]['n_ok'] for m in methods] for s in seeds]
        result['cells'][key] = {'seeds': seeds, 'methods': methods, 'summary': summary,
                                'friedman': friedman(matrix, methods)}
        for m in methods:
            if m != dpp and m not in reference_only:
                c = compare(table, cell, seeds, dpp, m)
                result['comparisons'][comparison_name(c)] = c
        if reference_only & set(methods):
            for m in sorted(reference_only & set(methods)):
                c = compare(table, cell, seeds, dpp, m)
                c['reference_only'] = True
                result['comparisons'][comparison_name(c)] = c

    # Holm families (§15)
    families = {}
    for name, c in result['comparisons'].items():
        if c.get('reference_only'):
            continue
        scenario, config, p = c['cell']
        families.setdefault(f'cell:{scenario}|{config}|{p}', []).append(name)
    k1 = spec['n1']['scenario']
    families = {(f'K1-family:{k1}' if fam == f'cell:{k1}|{main["s10_config"]}|{main_p}' else fam): members
                for fam, members in families.items()}
    r1_members = [comparison_name({'cell': [sc, main['s10_config'], main_p], 'dpp': dpp, 'other': roles['no_radio']})
                  for sc in spec['r1']['scenarios']]
    r1_members = [m for m in r1_members if m in result['comparisons']]
    families['R1-family'] = r1_members
    for fam, members in sorted(families.items()):
        adjusted = holm({m: result['comparisons'][m]['wilcoxon']['p_two_sided'] for m in members})
        result['families'][fam] = {'members': sorted(members), 'holm_p': adjusted}
        for m in members:
            result['comparisons'][m].setdefault('holm_p', {})[fam] = adjusted[m]

    result['decisions'] = decide(result, table, cells, spec, main_p)
    result['p_sweep'] = p_sweep(result, cells, spec)
    return result


def passes(c, family, threshold):
    if not c or not c['d_defined']:
        return False, 'd undefined (N_ok of the other method is 0 on some seed) or comparison missing'
    mean, low = c['d']['mean'], c['d']['ci95'][0]
    p = c.get('holm_p', {}).get(family)
    ok = mean is not None and mean >= threshold and low is not None and low > 0 and p is not None and p < 0.05
    return ok, f'mean d {mean} (>= {threshold}), CI95 low {low} (> 0), Holm p in {family} {p} (< 0.05)'


def decide(result, table, cells, spec, main_p):
    roles, main = spec['roles'], spec['main']
    dpp = roles['dpp']
    n1 = spec['n1']
    cell = (n1['scenario'], main['s10_config'], main_p)
    out = {}
    if cell in cells:
        name = comparison_name({'cell': list(cell), 'dpp': dpp, 'other': roles['static_best']})
        c = result['comparisons'].get(name)
        ok, why = passes(c, f'K1-family:{n1["scenario"]}', n1['threshold'])
        violations = []
        for s in cells[cell][1]:
            r = table[(*cell, dpp, s)]
            local = r['n_local']/r['n_srv'] if r['n_srv'] else 0.0
            late = r['n_late']/r['n_srv'] if r['n_srv'] else 0.0
            if local < float(main_p) - n1['y_tolerance'] or late > n1['max_late_rate']:
                violations.append({'seed': s, 'local_rate': local, 'late_rate': late})
        out['N1'] = {'pass': bool(ok and not violations), 'comparison': name, 'rule': why,
                     'per_seed_violations': violations}
    else:
        out['N1'] = {'pass': False, 'rule': f'cell {cell} missing'}
    r1 = spec['r1']
    per = {}
    for sc in r1['scenarios']:
        name = comparison_name({'cell': [sc, main['s10_config'], main_p], 'dpp': dpp, 'other': roles['no_radio']})
        ok, why = passes(result['comparisons'].get(name), 'R1-family', r1['threshold'])
        per[sc] = {'pass': bool(ok), 'comparison': name, 'rule': why}
    out['R1'] = {'pass': any(v['pass'] for v in per.values()), 'by_scenario': per}
    return out


def p_sweep(result, cells, spec):
    roles = spec['roles']
    rows = []
    for (scenario, config, p), (methods, seeds) in sorted(cells.items()):
        summary = result['cells']['|'.join((scenario, config, p))]['summary']
        candidates = [m for m in roles['non_hindsight'] if m in methods]
        strongest = max(candidates, key=lambda m: (summary[m]['n_ok']['mean'], m)) if candidates else None
        entry = {'scenario': scenario, 's10_config': config, 'p': p, 'report_only': p == '0' or None,
                 'strongest_non_hindsight': strongest}
        for label, other in (('static_best', roles['static_best']), ('strongest', strongest),
                             ('oracle', roles.get('oracle'))):
            c = result['comparisons'].get(comparison_name({'cell': [scenario, config, p], 'dpp': roles['dpp'],
                                                           'other': other})) if other else None
            entry[f'd_{label}'] = c['d'] if c and c['d_defined'] else None
        rows.append(entry)
    return rows


# ---------- output ----------

def clean(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return clean(float(o))
    return o


def write(result, out, runs_path):
    out.mkdir(parents=True, exist_ok=True)
    result = clean(result)
    result['input'] = {'runs_sha256': hashlib.sha256(Path(runs_path).read_bytes()).hexdigest()}
    text = json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + '\n'
    (out/'g5_stats.json').write_bytes(text.encode('utf-8'))    # LF on every OS: same bytes on Windows and Linux
    with open(out/'comparisons.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['scenario', 's10_config', 'p', 'dpp', 'other', 'seeds', 'd_defined', 'd_mean', 'd_ci_low',
                    'd_ci_high', 'delta_mean', 'wilcoxon_p', 'holm_p', 'cliffs_paired'])
        for name, c in sorted(result['comparisons'].items()):
            d = c['d'] or {'mean': None, 'ci95': [None, None]}
            w.writerow([*c['cell'], c['dpp'], c['other'], c['seeds'], c['d_defined'], d['mean'], *d['ci95'],
                        c['delta_n_ok']['mean'], c['wilcoxon']['p_two_sided'],
                        json.dumps(c.get('holm_p', {}), sort_keys=True), c['cliffs_delta_paired']])
    sums = []
    for name in ('g5_stats.json', 'comparisons.csv'):
        sums.append(f'{hashlib.sha256((out/name).read_bytes()).hexdigest()}  {name}\n')
    (out/'SHA256SUMS.txt').write_bytes(''.join(sums).encode('utf-8'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--runs', type=Path, required=True)
    parser.add_argument('--spec', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    spec = json.loads(args.spec.read_text(encoding='utf-8'))
    rows, extra = read_runs(args.runs)
    result = analyse(rows, extra, spec)
    write(result, args.out, args.runs)
    d = result['decisions']
    print(f"N1 {'PASS' if d['N1']['pass'] else 'not met'}; R1 {'PASS' if d['R1']['pass'] else 'not met'}; "
          f"{len(result['comparisons'])} comparisons, {len(result['families'])} Holm families -> {args.out}")
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
