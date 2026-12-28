"""Statistics module of G5 v2 (KA7): reads the per-seed CSV of run_eval.py and writes every number of protocol 14-15.

  python -B ml/scripts/g5_stats.py --runs runs.csv [more.csv ...] --spec ml/configs/g5_stats_spec_v2.json
      --s10-main s10-fp32 --purpose main [--plan plan.json] [--dpp no-radio] --out <dir>

Input CSV, one row per (scenario, s10_config, p, method, seed); extra numeric columns are summarised too:
  scenario, s10_config, p, method, seed, n_arr, n_srv, n_ok, n_late, n_local[, any numeric column...]
  - p is written as in the protocol (0, 0.1, 0.25, ...); method is one of the role labels of the spec.
  - every method of one (scenario, s10_config, p) cell must have the same seed set (no seed is dropped, 15).
  - all scenarios, p values and s10 configurations of one evaluation go into one call: the Holm families span them.

Statistics (protocol G5 v2 14.3 and 15 with the changes of v2.1-v2.6; the rules are written out in the spec):
- continuous metric per seed: mean and CI95 Student-t over the seeds;
- paired gain d_X = (N_ok,DPP - N_ok,X) / N_ok,X per seed, computed exactly with fractions; mean and CI95 Student-t;
  if N_ok,X = 0 on any seed, d_X is undefined: the absolute difference is reported and the comparison cannot pass;
- Wilcoxon signed-rank on d_X, exact: zeros dropped (Wilcoxon), ties get mid-ranks, and the null distribution of T+
  is counted exactly over all 2^n sign patterns of the actual ranks (so it stays exact with ties); two-sided p,
  plus the one-sided p for DPP > X;
- Holm-Bonferroni inside each family of the spec. The K1 and R1 families have a fixed size: a comparison without rows
  or with undefined d counts with p = 1, so a missing run never makes the threshold easier;
- proportions (late, local): Wilson score on the beats pooled over seeds, plus the per-seed range;
- Cliff's delta: paired (within-seed dominance) as the main effect size, and the unpaired value for reference;
- Friedman test with average ranks and the Nemenyi critical difference per cell (reported, never decisive);
- N1 and R1 with every condition listed, the seeds that miss Y (also of the method compared with), the K3 rule for
  branch 1 of 14.3 (DPP against the strongest non-hindsight baseline under load shift), the greedy-count line, the
  p sweep table and the numbers of the abstract sentence.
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

VERSION = 'G5-STATS-V2-R1'
KEY = ('scenario', 's10_config', 'p', 'method', 'seed')
COUNTS = ('n_arr', 'n_srv', 'n_ok', 'n_late', 'n_local')
Z95 = 1.959963984540054
PURPOSES = ('main', 'law-v2', 'sensitivity')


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
            need(row['n_srv'] <= row['n_arr'] and row['n_local'] <= row['n_srv'], f'line {line}: n_local <= n_srv <= n_arr fails')
            need(row['n_ok'] + row['n_late'] == row['n_srv'], f'line {line}: n_ok + n_late differs from n_srv')
            for c in extra:
                v = raw[c].strip()
                row[c] = float(v) if v not in ('', 'nan', 'NaN') else math.nan
            rows.append(row)
    return rows, extra


def read_all(paths):
    """Rows of several CSV files of one evaluation; a column missing in one file is NaN there."""
    rows, extra = [], []
    for path in paths:
        part, names = read_runs(path)
        rows += part
        extra += [c for c in names if c not in extra]
    for r in rows:
        for c in extra:
            r.setdefault(c, math.nan)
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


def share(row, column):
    """Exact share of the served beats; None when nothing was served."""
    return Fraction(row[column], row['n_srv']) if row['n_srv'] else None


def misses_y(rows, p, tolerance):
    """Seeds whose local share is below p - tolerance, exactly; a run that served no beat misses Y as well."""
    return [r['seed'] for r in rows if share(r, 'n_local') is None or share(r, 'n_local') < Fraction(p) - tolerance]


def too_late(rows, cap):
    """Seeds whose late share of the served beats is above the cap."""
    return [r['seed'] for r in rows if share(r, 'n_late') is None or share(r, 'n_late') > cap]


def summarise_method(rows, extra, p, spec):
    n_srv = sum(r['n_srv'] for r in rows)
    late, local = sum(r['n_late'] for r in rows), sum(r['n_local'] for r in rows)
    out = {'n_ok': t_interval([r['n_ok'] for r in rows]),
           'sigma': t_interval([r['n_ok']/r['n_arr'] if r['n_arr'] else math.nan for r in rows]),
           'late_rate': {'pooled': late/n_srv if n_srv else None, 'wilson95': wilson(late, n_srv),
                         'per_seed_range': seed_range([r['n_late']/r['n_srv'] for r in rows if r['n_srv']]),
                         'seeds_above_cap': too_late(rows, Fraction(spec['n1']['max_late_rate']))},
           'local_rate': {'pooled': local/n_srv if n_srv else None, 'wilson95': wilson(local, n_srv),
                          'per_seed_range': seed_range([r['n_local']/r['n_srv'] for r in rows if r['n_srv']]),
                          'seeds_missing_Y': misses_y(rows, p, Fraction(spec['y_tolerance']))}}
    for c in extra:
        out[c] = t_interval([r[c] for r in rows])
    return out


def seed_range(values):
    return [min(values), max(values)] if values else [None, None]


def compare(table, cell, seeds, dpp, other, tested=True):
    """DPP against one method. `tested` is False for the oracle and for cells outside every family: mean and CI95 only."""
    a = [table[(*cell, dpp, s)]['n_ok'] for s in seeds]
    b = [table[(*cell, other, s)]['n_ok'] for s in seeds]
    delta = [x - y for x, y in zip(a, b)]
    out = {'cell': list(cell), 'dpp': dpp, 'other': other, 'seeds': len(seeds),
           'delta_n_ok': t_interval(delta), 'cliffs_delta_paired': cliffs_paired(a, b),
           'cliffs_delta_unpaired': cliffs_unpaired(a, b)}
    zero_seeds = [s for s, y in zip(seeds, b) if y == 0]
    if zero_seeds:
        out.update({'d_defined': False, 'seeds_with_zero_n_ok': zero_seeds, 'd': None,
                    'wilcoxon': wilcoxon_exact(delta) if tested else None,
                    'test_on': 'delta_n_ok (d undefined): reported, counts as p = 1 in its Holm family' if tested else None})
    else:
        d = [Fraction(x - y, y) for x, y in zip(a, b)]
        out.update({'d_defined': True, 'd': t_interval([float(v) for v in d]), 'wilcoxon': wilcoxon_exact(d) if tested else None,
                    'test_on': 'd' if tested else None})
    return out


def mean_d(table, cell, seeds, dpp, other):
    """Exact mean of d as a Fraction, so a threshold is never decided by rounding."""
    values = [(table[(*cell, dpp, s)]['n_ok'], table[(*cell, other, s)]['n_ok']) for s in seeds]
    return sum((Fraction(x - y, y) for x, y in values), Fraction(0))/len(values)


def comparison_name(c):
    return '|'.join([*c['cell'], f"{c['dpp']}>{c['other']}"])


def name_of(scenario, config, p, dpp, other):
    return comparison_name({'cell': [scenario, config, p], 'dpp': dpp, 'other': other})


# ---------- the whole analysis ----------

def check_spec(spec, s10_main, purpose, dpp):
    need(spec.get('type') == 'G5_STATS_SPEC' and (spec.get('version'), spec.get('revision')) == (2, 1), 'g5_stats.py V2-R1 needs spec version 2, revision 1')
    roles, methods = spec['roles'], spec['methods']
    named = [roles[k] for k in ('dpp', 'static_best', 'no_radio', 'oracle', 'greedy_count')] + roles['non_hindsight'] + roles['reference_only']
    need(len(set(methods)) == len(methods) and set(named) <= set(methods), 'A role names a method that is not in `methods`')
    need(s10_main in spec['s10_configs'], f"--s10-main must be one of {spec['s10_configs']}, not {s10_main!r}")
    need(purpose in PURPOSES, f'--purpose must be one of {PURPOSES}')
    need(dpp in (roles['dpp'], roles['no_radio']), f"--dpp must be {roles['dpp']} or {roles['no_radio']}")


def check_cells(table, cells, spec, dpp, warnings):
    """Labels, the method tested, equal arrivals inside a cell (same traces) and the y_ok, late_ok columns of the simulator."""
    for cell, (methods, seeds) in sorted(cells.items()):
        unknown = sorted(set(methods) - set(spec['methods']))
        need(not unknown, f'cell {cell}: unknown method labels {unknown}')
        need(dpp in methods, f'cell {cell}: no {dpp} rows')
        if not cell[0].startswith(spec['endless_scenario_prefix']):
            for s in seeds:
                need(len({table[(*cell, m, s)]['n_arr'] for m in methods}) == 1, f'cell {cell}, seed {s}: methods have different n_arr')
        for m in methods:
            rows = per_seed(table, cell, m, seeds)
            for column, bad in (('y_ok', misses_y(rows, cell[2], Fraction(spec['y_tolerance']))),
                                ('late_ok', too_late(rows, Fraction(spec['n1']['max_late_rate'])))):
                if all(column in r for r in rows):
                    differ = [r['seed'] for r in rows if (r[column] == 0) != (r['seed'] in bad)]
                    if differ:
                        warnings.append(f"{'|'.join(cell)}|{m}: cột {column} của bộ mô phỏng khác phép tính ở đây, seed {differ}")


def family_of(cell, spec, s10_main):
    """Name of the Holm family of the comparisons of a cell; None for a cell outside every family."""
    scenario, config, p = cell
    norice = s10_main + spec['norice_suffix']
    need(config in (*spec['s10_configs'], norice), f'unexpected s10_config {config!r}: the no-Rice copy runs at the main configuration only (v2.1 3.8)')
    if scenario in spec['no_family_scenarios']:
        return None
    if config == norice:
        return f'norice:{norice}'
    if config != s10_main:
        return f'secondary-config:{config}'
    if (scenario, p) == (spec['n1']['scenario'], canonical_p(spec['main_p'])):
        return f'K1-family:{scenario}'
    return f'cell:{scenario}|{config}|{p}'


def fixed_members(spec, s10_main, dpp):
    """The two families of fixed size: every comparison the protocol names, whether it has rows or not."""
    roles, p = spec['roles'], canonical_p(spec['main_p'])
    others = [m for m in spec['methods'] if m != dpp and m not in roles['reference_only']]
    k1 = spec['n1']['scenario']
    out = {f'K1-family:{k1}': [name_of(k1, s10_main, p, dpp, m) for m in others]}
    if dpp == roles['dpp']:
        out['R1-family'] = [name_of(sc, s10_main, p, dpp, roles['no_radio']) for sc in spec['r1']['scenarios']]
    return out


def analyse(rows, extra, spec, s10_main, purpose='main', dpp=None):
    roles = spec['roles']
    dpp = dpp or roles['dpp']
    check_spec(spec, s10_main, purpose, dpp)
    table, cells = index(rows)
    need(any(cell[1] == s10_main for cell in cells), f'main s10_config {s10_main!r} has no rows')
    warnings = []
    check_cells(table, cells, spec, dpp, warnings)
    result = {'version': VERSION, 'spec': spec, 's10_main': s10_main, 'purpose': purpose, 'dpp': dpp, 'cells': {}, 'comparisons': {},
              'families': {}, 'warnings': warnings}

    families = {}
    for cell, (methods, seeds) in sorted(cells.items()):
        family = family_of(cell, spec, s10_main)
        ranked = [m for m in methods if m not in roles['reference_only']]
        matrix = [[table[(*cell, m, s)]['n_ok'] for m in ranked] for s in seeds]
        result['cells']['|'.join(cell)] = {
            'seeds': seeds, 'methods': methods, 'holm_family': family,
            'sigma_comparable_across_methods': not cell[0].startswith(spec['endless_scenario_prefix']),
            'summary': {m: summarise_method(per_seed(table, cell, m, seeds), extra, cell[2], spec) for m in methods},
            'friedman': friedman(matrix, ranked) if family else None}
        for m in methods:
            if m != dpp:
                c = compare(table, cell, seeds, dpp, m, tested=family is not None and m in ranked)
                name = comparison_name(c)
                result['comparisons'][name] = c
                if m in roles['reference_only']:
                    c['reference_only'] = True
                elif family:
                    families.setdefault(family, []).append(name)

    for family, members in fixed_members(spec, s10_main, dpp).items():     # Holm families (15)
        missing = [m for m in members if m not in result['comparisons']]
        families[family] = members
        if missing:
            warnings.append(f'{family}: thiếu {len(missing)} trong {len(members)} phép so, tính p = 1: {missing}')
    for family, members in sorted(families.items()):
        have = {m: result['comparisons'].get(m) for m in members}
        p = {m: c['wilcoxon']['p_two_sided'] if c and c['d_defined'] else 1.0 for m, c in have.items()}
        adjusted = holm(p)
        result['families'][family] = {'size': len(members), 'members': sorted(members), 'holm_p': adjusted,
                                      'counted_as_p_1': sorted(m for m, c in have.items() if not c or not c['d_defined'])}
        for m, c in have.items():
            if c:
                c.setdefault('holm_p', {})[family] = adjusted[m]

    result['decisions'] = decide(result, table, cells, spec)
    result['p_sweep'] = p_sweep(result, cells, spec)
    if dpp == roles['dpp']:
        result['greedy_count_line'] = greedy_count_line(result, spec)
        result['abstract_numbers'] = abstract_numbers(result, table, cells, spec)
    return result


def criterion(result, table, cells, spec, cell, other, family=None, threshold=None, late_warning=None):
    """Every condition of N1, R1 or K3 for one comparison: {condition: {ok, ...}}; `pass` needs all of them.

    Without `threshold` or `family` there is no condition on mean d or on the Holm p (K3). With `late_warning` a late rate
    above the cap is only a warning that ends with this text; without it, it is a condition (N1)."""
    dpp, p = result['dpp'], cell[2]
    name = comparison_name({'cell': list(cell), 'dpp': dpp, 'other': other})
    c = result['comparisons'].get(name)
    out = {'comparison': name} if threshold is None else {'comparison': name, 'threshold': str(threshold)}
    if c is None:
        return {**out, 'pass': False, 'conditions': {'has_rows': {'ok': False}}, 'not_met': ['has_rows']}
    seeds = cells[cell][1]
    mine, theirs = per_seed(table, cell, dpp, seeds), per_seed(table, cell, other, seeds)
    tolerance, cap = Fraction(spec['y_tolerance']), Fraction(spec['n1']['max_late_rate'])
    first, last = spec['eval_seeds']
    low = c['d']['ci95'][0] if c['d_defined'] else None
    late = too_late(mine, cap)
    conditions = {
        'seeds_are_the_evaluation_seeds': {'ok': seeds == list(range(first, last + 1)), 'seeds': len(seeds)},
        'd_defined': {'ok': c['d_defined'], 'seeds_with_zero_n_ok': c.get('seeds_with_zero_n_ok', [])}}
    if threshold is not None:
        conditions['mean_d_reaches_threshold'] = {'ok': c['d_defined'] and mean_d(table, cell, seeds, dpp, other) >= threshold,
                                                  'mean_d': c['d']['mean'] if c['d_defined'] else None}
    conditions['ci95_low_above_0'] = {'ok': low is not None and low > 0, 'ci95': c['d']['ci95'] if c['d_defined'] else None}
    if family is not None:
        holm_p = c['holm_p'][family]
        conditions['holm_p_below_alpha'] = {'ok': holm_p < spec['alpha'], 'holm_p': holm_p, 'family': family}
    conditions['reference_meets_Y'] = {'ok': not misses_y(theirs, p, tolerance), 'seeds_missing_Y': misses_y(theirs, p, tolerance)}
    conditions['dpp_meets_Y'] = {'ok': not misses_y(mine, p, tolerance), 'seeds_missing_Y': misses_y(mine, p, tolerance)}
    if late_warning is None:
        conditions['dpp_late_rate_within_cap'] = {'ok': not late, 'seeds_above_cap': late}
    elif late:
        result['warnings'].append(f'{name}: {dpp} trễ hạn trên {float(cap):.0%} ở seed {late}; {late_warning}')
    not_met = [k for k, v in conditions.items() if not v['ok']]
    return {**out, 'pass': not not_met, 'conditions': conditions, 'not_met': not_met}


def decide(result, table, cells, spec):
    roles, p, s10 = spec['roles'], canonical_p(spec['main_p']), result['s10_main']
    n1, r1 = spec['n1'], spec['r1']
    k1 = criterion(result, table, cells, spec, (n1['scenario'], s10, p), roles['static_best'], f"K1-family:{n1['scenario']}",
                   Fraction(n1['threshold']))
    if result['dpp'] != roles['dpp']:
        return {'N1_form_of_no_radio': {**k1, 'status': 'REPORT_ONLY: does not replace N1 (v2.1 3.7)'}}
    per = {sc: criterion(result, table, cells, spec, (sc, s10, p), roles['no_radio'], 'R1-family', Fraction(r1['threshold']),
                         late_warning='protocol không đặt điều kiện này cho R1') for sc in r1['scenarios']}
    status = {'main': 'CONCLUSION_OF_THE_PROTOCOL', 'law-v2': 'APPENDIX_ONLY: law v2 (v2.1 3.9)', 'sensitivity': 'REPORT_ONLY: not the main parameters'}
    return {'status': status[result['purpose']], 'N1': k1, 'R1': {'pass': any(v['pass'] for v in per.values()), 'by_scenario': per},
            'K3': load_shift(result, table, cells, spec)}


def load_shift(result, table, cells, spec):
    """K3 for branch 1 of 14.3: DPP against the strongest non-hindsight baseline at both load levels (rule K3 of the spec)."""
    per, missing = {}, {}
    for sc in spec['k3']['scenarios']:
        cell = (sc, result['s10_main'], canonical_p(spec['main_p']))
        absent = [m for m in spec['roles']['non_hindsight'] if cell not in cells or m not in cells[cell][0]]
        if absent:
            missing[sc] = absent
            continue
        other = strongest_non_hindsight(result, cell, spec)
        c = criterion(result, table, cells, spec, cell, other, late_warning='ở K3 chỉ cảnh báo')
        d = d_against(result, cell, other)
        small = d is not None and mean_d(table, cell, cells[cell][1], result['dpp'], other) < Fraction(spec['k3']['small_gain'])
        per[sc] = {**c, 'strongest_non_hindsight': other, 'mean_d': d['mean'] if d else None, 'mean_d_below_small_gain': small}
    ok = not missing and all(v['pass'] for v in per.values())
    return {'evaluated': not missing, 'baselines_without_rows': missing, 'pass': ok, 'by_scenario': per,
            'small_gain_sentence_required': ok and any(v['mean_d_below_small_gain'] for v in per.values())}


def d_against(result, cell, other):
    c = result['comparisons'].get(comparison_name({'cell': list(cell), 'dpp': result['dpp'], 'other': other})) if other else None
    return c['d'] if c and c['d_defined'] else None


def strongest_non_hindsight(result, cell, spec):
    entry = result['cells']['|'.join(cell)]
    candidates = [m for m in spec['roles']['non_hindsight'] if m in entry['methods']]
    return max(candidates, key=lambda m: (entry['summary'][m]['n_ok']['mean'], m)) if candidates else None


def p_sweep(result, cells, spec):
    roles, rows = spec['roles'], []
    for cell in sorted(cells):
        summary = result['cells']['|'.join(cell)]['summary']
        strongest = strongest_non_hindsight(result, cell, spec)
        entry = {'scenario': cell[0], 's10_config': cell[1], 'p': cell[2], 'report_only': cell[2] == '0' or None,
                 'strongest_non_hindsight': strongest}
        for label, other in (('static_best', roles['static_best']), ('strongest', strongest), ('oracle', roles['oracle'])):
            entry[f'd_{label}'] = d_against(result, cell, other)
            entry[f'{label}_seeds_missing_Y'] = summary[other]['local_rate']['seeds_missing_Y'] if other in summary else None
        rows.append(entry)
    return rows


def greedy_count_line(result, spec):
    """v2.1 3.4: whether the paper must say that the Lyapunov queues add no measurable gain at K1."""
    rule, other = spec['greedy_count_line'], spec['roles']['greedy_count']
    d = d_against(result, (rule['scenario'], result['s10_main'], canonical_p(spec['main_p'])), other)
    if d is None or d['ci95'][0] is None:
        return {'evaluated': False, 'reason': f"no defined d with a CI95 against {other} at {rule['scenario']}"}
    below, contains_zero = d['mean'] < float(Fraction(rule['threshold'])), d['ci95'][0] <= 0 <= d['ci95'][1]
    return {'evaluated': True, 'd': d, 'mean_below_threshold': below, 'ci95_contains_0': contains_zero, 'sentence_required': below or contains_zero,
            'sentence': 'The gain over the other baselines comes from how Y is counted and from choosing the least energy; the Lyapunov '
                        'queues add no measurable gain in the discharge-only scenario' if below or contains_zero else None}


def abstract_numbers(result, table, cells, spec):
    """14.3: DPP against static-best and against the strongest non-hindsight baseline at K1, with % of the oracle; and K3 for the branch."""
    roles, p, s10 = spec['roles'], canonical_p(spec['main_p']), result['s10_main']
    cell = (spec['n1']['scenario'], s10, p)
    if cell not in cells:
        return None
    methods, seeds = cells[cell]
    strongest = strongest_non_hindsight(result, cell, spec)
    pct = None
    if roles['oracle'] in methods:
        top = [r['n_ok'] for r in per_seed(table, cell, roles['oracle'], seeds)]
        if all(top):
            pct = t_interval([100*r['n_ok']/t for r, t in zip(per_seed(table, cell, result['dpp'], seeds), top)])
    return {'cell': list(cell), 'd_static_best': d_against(result, cell, roles['static_best']), 'strongest_non_hindsight': strongest,
            'd_strongest': d_against(result, cell, strongest), 'pct_of_oracle': pct,
            'K3_against_strongest': {c[0]: {'strongest_non_hindsight': strongest_non_hindsight(result, c, spec),
                                            'd': d_against(result, c, strongest_non_hindsight(result, c, spec))}
                                     for c in sorted(cells) if c[0].startswith('K3') and c[1:] == (s10, p)}}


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


def number(v, digits=4):
    return 'không có' if v is None else f'{v:.{digits}f}'


def explain(c):
    """One Vietnamese line per condition that a criterion misses."""
    text = {'has_rows': 'không có dòng nào cho phép so này', 'seeds_are_the_evaluation_seeds': 'không đủ đúng 30 seed eval 101-130',
            'd_defined': 'd không xác định vì N_ok của mốc so bằng 0', 'mean_d_reaches_threshold': 'mean d dưới ngưỡng',
            'ci95_low_above_0': 'cận dưới CI95 không lớn hơn 0', 'holm_p_below_alpha': 'p Holm không nhỏ hơn 0,05',
            'reference_meets_Y': 'mốc so không thỏa Y', 'dpp_meets_Y': 'phương pháp được xét không thỏa Y',
            'dpp_late_rate_within_cap': 'phương pháp được xét trễ hạn quá 5 %'}
    out = []
    for k in c['not_met']:
        v = c['conditions'][k]
        seeds = v.get('seeds_missing_Y') or v.get('seeds_above_cap') or v.get('seeds_with_zero_n_ok')
        out.append(f'      - {text[k]}' + (f', seed {seeds}' if seeds else ''))
    return out


def verdict(ok, concludes):
    """Only the main run of DPP says ĐẠT; every other run states that the conditions hold, for the report only."""
    return ('ĐẠT' if ok else 'không đạt') if concludes else ('đủ điều kiện' if ok else 'không đủ điều kiện') + ', chỉ báo'


def criterion_lines(label, c, concludes):
    v = c['conditions']
    lines = [f"  {label}: {verdict(c['pass'], concludes)} ({c['comparison']}, ngưỡng {float(Fraction(c['threshold'])):.0%})"]
    if 'mean_d_reaches_threshold' in v:
        ci = v['ci95_low_above_0']['ci95'] or [None, None]
        lines.append(f"      mean d {number(v['mean_d_reaches_threshold']['mean_d'])}, CI95 [{number(ci[0])}; {number(ci[1])}], "
                     f"p Holm {v['holm_p_below_alpha']['holm_p']:.3g} trong họ {v['holm_p_below_alpha']['family']}")
    return lines + explain(c)


def load_shift_lines(k3, concludes):
    """The K3 rule in words: the verdict, one line per load level, and what the paper must or must not write."""
    if not k3['evaluated']:
        absent = '; '.join(f"{sc} ({', '.join(m)})" for sc, m in k3['baselines_without_rows'].items())
        return [f'  K3 (lệch tải): chưa kết luận được, thiếu dòng của {absent}']
    lines = [f"  K3 (lệch tải), DPP hơn baseline không hindsight mạnh nhất ở cả hai mức tải: {verdict(k3['pass'], concludes)}"]
    for sc, c in k3['by_scenario'].items():
        ci = c['conditions']['ci95_low_above_0']['ci95'] or [None, None]
        lines.append(f"      {sc}, so với {c['strongest_non_hindsight']}: mean d {number(c['mean_d'])}, CI95 [{number(ci[0])}; {number(ci[1])}]")
        lines += explain(c)
    if concludes and not k3['pass']:
        lines.append('      Bài KHÔNG viết DPP hơn baseline khi tải lệch. N1 và R1 không phụ thuộc K3: cả hai đạt thì vẫn giữ cấu trúc bài.')
    elif concludes and k3['small_gain_sentence_required']:
        lines.append('      Bài PHẢI ghi: phần hơn khi tải lệch rất nhỏ (mean d dưới 1 % ở ít nhất một mức tải).')
    return lines


def summary_text(result):
    d = result['decisions']
    lines = [f"{VERSION}; mục đích: {result['purpose']}; cấu hình s10 chính: {result['s10_main']}; phương pháp được xét: {result['dpp']}"]
    if result.get('trial_fake_lut'):
        lines.append('LUT GIẢ: chỉ để thử mã, không dùng số nào ở đây.')
    concludes = result['purpose'] == 'main' and 'N1' in d and not result.get('trial_fake_lut')
    if 'N1' in d:
        note = {'main': '', 'law-v2': ' (luật v2, chỉ báo ở phụ lục)', 'sensitivity': ' (độ nhạy, chỉ báo)'}[result['purpose']]
        lines += [f'Tiêu chí{note}:', *criterion_lines('N1', d['N1'], concludes), f"  R1: {verdict(d['R1']['pass'], concludes)}"]
        for sc, c in d['R1']['by_scenario'].items():
            lines += criterion_lines(f'R1 ở {sc}', c, concludes)
        lines += load_shift_lines(d['K3'], concludes)
    else:
        lines += ['Bản không hành động radio, tính theo cách của N1 (chỉ báo, không thay N1; không in R1):', *criterion_lines('so với static-best', d['N1_form_of_no_radio'], False)]
    g = result.get('greedy_count_line')
    if g and g['evaluated']:
        ci = g['d']['ci95']
        lines.append(f"So với greedy-count ở K1: mean d {number(g['d']['mean'])}, CI95 [{number(ci[0])}; {number(ci[1])}]. "
                     + ('Bài PHẢI ghi: hàng đợi Lyapunov không thêm lợi ích đo được (v2.1 mục 3.4).' if g['sentence_required'] else 'Không cần câu của v2.1 mục 3.4.'))
    elif g:
        lines.append('So với greedy-count ở K1: chưa tính được, thiếu dòng hoặc thiếu seed.')
    lines += [f'CẢNH BÁO: {w}' for w in result['warnings']]
    lines.append(f"{len(result['comparisons'])} phép so, {len(result['families'])} họ Holm.")
    return '\n'.join(lines) + '\n'


def write(result, out, inputs):
    out.mkdir(parents=True, exist_ok=True)
    text = summary_text(result)
    result = clean(result)
    result['input'] = [{'name': Path(p).name, 'sha256': hashlib.sha256(Path(p).read_bytes()).hexdigest()} for p in inputs]
    (out/'summary.txt').write_bytes(text.encode('utf-8'))       # LF on every OS: same bytes on Windows and Linux
    (out/'g5_stats.json').write_bytes((json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8'))
    with open(out/'comparisons.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['scenario', 's10_config', 'p', 'dpp', 'other', 'seeds', 'd_defined', 'd_mean', 'd_ci_low', 'd_ci_high', 'delta_mean',
                    'wilcoxon_p', 'wilcoxon_zeros_dropped', 'holm_p', 'cliffs_paired', 'other_seeds_missing_Y'])
        for name, c in sorted(result['comparisons'].items()):
            d = c['d'] or {'mean': None, 'ci95': [None, None]}
            t = c['wilcoxon'] or {'p_two_sided': None, 'n_zero': None}
            y = result['cells']['|'.join(c['cell'])]['summary'][c['other']]['local_rate']['seeds_missing_Y']
            w.writerow([*c['cell'], c['dpp'], c['other'], c['seeds'], c['d_defined'], d['mean'], *d['ci95'], c['delta_n_ok']['mean'], t['p_two_sided'],
                        t['n_zero'], json.dumps(c.get('holm_p', {}), sort_keys=True), c['cliffs_delta_paired'], ' '.join(map(str, y))])
    sums = [f'{hashlib.sha256((out/name).read_bytes()).hexdigest()}  {name}\n' for name in ('comparisons.csv', 'g5_stats.json', 'summary.txt')]
    (out/'SHA256SUMS.txt').write_bytes(''.join(sums).encode('utf-8'))
    return text


def check_plan(path, spec):
    """The evaluation plan of run_eval.py must bind the same protocol texts as the spec."""
    raw = Path(path).read_bytes().replace(b'\r\n', b'\n')
    plan = json.loads(raw)
    need(plan.get('protocol_sha256') == spec['protocol_sha256'], 'The evaluation plan and the spec bind different protocol texts')
    return {'name': Path(path).name, 'sha256': hashlib.sha256(raw).hexdigest()}, bool(plan['trial_fake_lut'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--runs', type=Path, nargs='+', required=True)
    parser.add_argument('--spec', type=Path, required=True)
    parser.add_argument('--s10-main', required=True, help='main s10 configuration, from the manifest SV1 committed (v2 3.1)')
    parser.add_argument('--purpose', choices=PURPOSES, required=True)
    parser.add_argument('--plan', type=Path, help='plan of run_eval.py; its protocol SHA-256 must equal those of the spec')
    parser.add_argument('--dpp', help='role tested: DPP (default) or no-radio (v2.1 3.7, report only)')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        spec = json.loads(args.spec.read_text(encoding='utf-8'))
        plan = check_plan(args.plan, spec) if args.plan else None
        rows, extra = read_all(args.runs)
        result = analyse(rows, extra, spec, args.s10_main, args.purpose, args.dpp)
    except StatsError as e:
        print(f'TỪ CHỐI: {e}')
        return 2
    result['spec_sha256'] = hashlib.sha256(args.spec.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    if plan:
        result['plan'], result['trial_fake_lut'] = plan
    else:
        result['warnings'].append('không có --plan: chưa đối chiếu SHA-256 của các văn bản protocol')
    print(write(result, args.out, args.runs), end='')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
