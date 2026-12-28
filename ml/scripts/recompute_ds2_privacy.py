"""Second computation of the DS2 privacy round (KA6) from its saved per-beat predictions, written before the round.

It imports no attack runner and no scorer, runs no model and opens no DS2 input array. Two parts:

attack   every number of items a, b17 and k17 that depends only on the saved predictions: Adv and Pi of the 24 B_naive attackers and
         of the 27 + 17 composites, the winners, Pi_v3 and Pi_upper with their block bootstrap CI95; the hard and soft k-beat votes for
         every k, Pi_k with its winner from the listed rows, the CI95 of the votes at k = 10; the DS2 column and the differences of
         comparison-ds1-ds2.json, with the DS1 side taken from the committed DS1 LUT rows r2. Not recomputed: the mean aggregator (it
         needs the model), the CI95 of its rows and A1.
s10-int8 both rows of the report (confusion, exact macro-F1, patient bootstrap CI95), the gate and the label agreement, from
         predictions.csv of the round and of the quality round of 2026-12-10.

A difference above 1e-12, another winner or other beats stop the script. It prints one JSON line.

    python -B ml/scripts/recompute_ds2_privacy.py attack ml/data/ds2-m1-privacy/attempt-1/attack
    python -B ml/scripts/recompute_ds2_privacy.py s10-int8 ml/data/ds2-m1-privacy/attempt-1/s10-int8
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
TOLERANCE = 1e-12
SEEDS = (20261030, 20261031, 20261101)
BOOTSTRAP_SEED, BLOCK = 20261105, 10
SETTINGS = {'n': 21, 'test': 22919, 'resamples': 2000, 'draws': 200, 'k_values': [1, 2, 5, 10, 20, 50, 100], 'k_ci': 10}
NAIVE = {'s0': 's0-rho0-base', 's0c': 's0c-rho0', **{f's{s}': f's{s}-rho0' for s in (2, 4, 5, 8, 9, 10)}}
KEYS = {'s0c': 0, 's0': 1, 's2': 2, 's4': 3, 's5': 4, 's8': 5, 's9': 6, 's10': 7, 's1': 101, 's3': 103, 's6': 106, 's7': 107}
TARGETS = (2, 4, 5, 8, 9, 10)
TRAINED, BOUND_ONLY = ('s0', 's0c', 's2', 's4', 's5', 's8', 's9'), ('s1', 's3', 's6', 's7')
NO_SOFT_ON_DS1 = ('s0', 's2', 's4', 's5', 's8')
DS1_ROWS = ('ml/results/i3-ds1-rows-r2/sv3_ds1_rows_r2.json', '7efd068719231159b82f0f0dc904b4deb57b959e609476c8fd238b7103d924ed')
DS1_LOGITS = ('ml/provenance/m1-attack-v3-abd-run-20261127/results/s10-rho0.json', 'c94de04f150db3ceead8ed86b4388e8f1e476660055040327d89b7b12225de03')
DS1_PART_D = ('ml/provenance/m1-attack-v3-abd-run-20261127/results/part-d-result.json', 'eb9465568d73bedf0ac67fa6bfd161e831afc23ee0f038006c9ccd024ec3c375')
QUALITY = 'ml/data/ds2-m1-quality/predictions.csv'
QUALITY_SUMMARY = ('ml/provenance/ds2-quality-round-20261210/summary.json', '5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78')


class Differs(SystemExit):
    pass


def need(ok, message):
    if not ok:
        raise Differs(f'DIFFERS {message}')


def read(path, digest=None):
    raw = Path(path).read_bytes()
    need(digest is None or hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest() == digest, f'{Path(path).name}: SHA-256')
    return json.loads(raw)


class Tally:
    """Counts the numbers compared and keeps the largest difference of each kind."""
    def __init__(self):
        self.compared, self.worst = {}, {}

    def check(self, kind, got, saved, what):
        d = abs(float(got) - float(saved))
        self.compared[kind] = self.compared.get(kind, 0) + 1
        self.worst[kind] = max(self.worst.get(kind, 0.0), d)
        need(d <= TOLERANCE, f'{what}: {got} against {saved}')

    def add(self, other):
        for k, v in other.compared.items():
            self.compared[k] = self.compared.get(k, 0) + v
            self.worst[k] = max(self.worst.get(k, 0.0), other.worst[k])


# ---------- item a, b17: scores ----------

def predictions(path):
    """(labels, positions of every patient, predictions per seed, log-probabilities per seed) of one per-beat file."""
    with np.load(path, allow_pickle=False) as d:
        y = d['test_labels']
        preds, logs = [d[f'pred_seed{s}'] for s in SEEDS], [d[f'logprob_seed{s}'] for s in SEEDS]
    need(all(len(p) == len(y) and np.array_equal(lp.argmax(1), p) for p, lp in zip(preds, logs)), f'{path.name}: a prediction is not the argmax of its log-probabilities')
    return y, preds, logs


def advantage(bacc, n):
    return min(max((bacc - 1/n)/(1 - 1/n), 0.0), 1.0)


def positions(y, n):
    out = [np.flatnonzero(y == c) for c in range(n)]
    need(all(len(i) and np.array_equal(i, np.arange(i[0], i[-1] + 1)) for i in out) and sum(map(len, out)) == len(y), 'the beats of a patient are not contiguous')
    return out


def advantages(preds, index, n):
    return [advantage(float(np.mean([np.mean(p[i] == c) for c, i in enumerate(index)])), n) for p in preds]


def quantiles(pi):
    return float(np.quantile(pi, 0.025)), float(np.quantile(pi, 0.975))


def interval(preds, index, n, resamples):
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    recall = np.zeros((len(preds), resamples, n))
    for c, i in enumerate(index):
        cuts = [i[a:a + BLOCK] for a in range(0, len(i), BLOCK)]
        size = np.array([len(x) for x in cuts])
        hit = np.array([[np.sum(p[x] == c) for x in cuts] for p in preds])
        draw = rng.integers(0, len(cuts), size=(resamples, len(cuts)))
        recall[:, :, c] = hit[:, draw].sum(-1)/size[draw].sum(-1)
    return quantiles(1 - np.clip((recall.mean(-1) - 1/n)/(1 - 1/n), 0, 1).mean(0))


def first_largest(values):
    """Key of the largest value; of equal values the first in file order, as the runner keeps it."""
    best = None
    for k, v in values.items():
        if best is None or v > values[best]:
            best = k
    return best


def scores(job):
    """One source: its B_naive attacker, its composites, the winner and the interval."""
    out, src, cfg = Path(job[0]), job[1], job[2]
    n, t, mine, files = cfg['n'], Tally(), {}, {}
    if src in NAIVE:
        saved = read(out/f'{NAIVE[src]}.json')['B_naive']
        y, preds, _ = predictions(out/f'{NAIVE[src]}-arrays.npz')
        index = positions(y, n)
        got = advantages(preds, index, n)
        for g, row in zip(got, saved['seeds'], strict=True):
            t.check('scores', g, row['Adv'], f'{src} B_naive Adv')
        mine[f'{src} B_naive'], files[f'{src} B_naive'] = float(np.mean(got)), preds
        t.check('scores', mine[f'{src} B_naive'], saved['Adv_mean'], f'{src} B_naive mean Adv')
        t.check('scores', 1 - mine[f'{src} B_naive'], saved['Pi'], f'{src} B_naive Pi')
        for g, key in zip(interval(preds, index, n, cfg['resamples']), ('low', 'high')):
            t.check('intervals', g, saved['ci95'][key], f'{src} B_naive CI95 {key}')
    if src == 's10':
        return t
    table = read(out/('b17-result.json' if src in BOUND_ONLY else 'part-b-result.json'))
    cut = 0 if src == 's0c' else int(src[1:])
    names = [f'{src}-to-s{s}' for s in TARGETS if s > cut]
    need(names == [k for k, r in table['composites'].items() if r['source'] == src], f'{src}: composites')
    for name in names:
        y, preds, _ = predictions(out/f'composite-{name}.npz')
        index, saved = positions(y, n), table['composites'][name]
        got = advantages(preds, index, n)
        for g, row in zip(got, saved['seeds'], strict=True):
            t.check('scores', g, row['Adv'], f'{name} Adv')
        mine[f'{name} B_composite'], files[f'{name} B_composite'] = float(np.mean(got)), preds
        t.check('scores', mine[f'{name} B_composite'], saved['Adv_mean'], f'{name} mean Adv')
    row = table['Pi_upper' if src in BOUND_ONLY else 'Pi_v3'][src]
    listed = {(k if k.endswith(('B_naive', 'B_composite')) else f'{k} B_composite'): v for k, v in row['Adv_per_variant'].items()}
    need(set(listed) == set(mine), f'{src}: variants')
    for k, v in listed.items():
        t.check('scores', mine[k], v, f'{src} variant {k}')
    win = first_largest(listed)
    need(row['winner'] == win, f'{src}: winner {row["winner"]} against {win}')
    t.check('scores', 1 - mine[win], row['Pi_upper' if src in BOUND_ONLY else 'Pi_v3'], f'{src} Pi')
    for g, key in zip(interval(files[win], index, n, cfg['resamples']), ('low', 'high')):
        t.check('intervals', g, row['ci95'][key], f'{src} CI95 {key}')
    return t


# ---------- item d, k17: votes ----------

def votes(job):
    """One source and one k: the hard and soft votes of every attacker in both block modes, Pi_k and its winner."""
    out, src, k, cfg = Path(job[0]), job[1], job[2], job[3]
    n, t = cfg['n'], Tally()
    part = read(out/('k17-result.json' if src in BOUND_ONLY else 'part-d-result.json'))['rows'][src]
    need(part['pair_key'] == KEYS[src], f'{src}: pair key')
    table, files, skipped = part['k'][str(k)], {}, 0
    for name in part['attackers']:
        stem = name.split(' ')[0]
        files[name] = predictions(out/(f'{NAIVE[stem]}-arrays.npz' if name.endswith('B_naive') else f'composite-{stem}.npz'))
    y = files[part['attackers'][0]][0]
    need(all(np.array_equal(y, f[0]) for f in files.values()) and len(y) == cfg['test'], f'{src}: labels or test size')
    index = positions(y, n)
    rng = np.random.default_rng(np.random.SeedSequence([20261120, 4, KEYS[src], k]))
    blocks = {'consecutive': [i[:len(i)//k*k].reshape(-1, k) for i in index],
              'scattered': [np.stack([i[rng.choice(len(i), k, replace=False)] for _ in range(cfg['draws'])]) for i in index]}
    need([(r['mode'], r['attacker'], r['aggregator']) for r in table['rows']]
         == [(m, a, g) for m in blocks for a in part['attackers'] for g in ('hard', 'soft', 'mean')], f'{src} k={k}: rows')
    for row in table['rows']:
        pos, what = blocks[row['mode']], f'{src} k={k} {row["mode"]} {row["attacker"]} {row["aggregator"]}'
        need(sum(map(len, pos)) == row['blocks'], f'{what}: blocks')
        t.check('votes', float(np.mean(row['Adv_per_seed'])), row['Adv_mean'], f'{what} mean over seeds')
        if row['aggregator'] == 'mean':
            skipped += 1
            continue
        _, preds, logs = files[row['attacker']]
        if row['aggregator'] == 'soft':
            right = [[lp[x].astype(np.float64).sum(1).argmax(1) == c for c, x in enumerate(pos)] for lp in logs]
        else:
            right = [[(p[x][..., None] == np.arange(n)).sum(1).argmax(1) == c for c, x in enumerate(pos)] for p in preds]
        for r, saved in zip(right, row['Adv_per_seed'], strict=True):
            t.check('votes', advantage(float(np.mean([np.mean(v) for v in r])), n), saved, what)
        if k == cfg['k_ci']:
            if row['mode'] == 'consecutive':
                rng_ci, recall = np.random.default_rng(BOOTSTRAP_SEED), np.zeros((len(right), cfg['resamples'], n))
                for c in range(n):
                    hit = np.array([r[c] for r in right], dtype=np.float64)
                    recall[:, :, c] = hit[:, rng_ci.integers(0, hit.shape[1], size=(cfg['resamples'], hit.shape[1]))].mean(-1)
            else:
                recall = np.stack([np.stack(r, axis=1) for r in right]).astype(np.float64)
            pi = 1 - np.clip((recall.mean(-1) - 1/n)/(1 - 1/n), 0, 1).mean(0)
            for g, key in zip(quantiles(pi), ('low', 'high')):
                t.check('vote_intervals', g, row['ci95'][key], f'{what} CI95 {key}')
    best = table['rows'][first_largest({i: r['Adv_mean'] for i, r in enumerate(table['rows'])})]
    need(table['winner'] == {x: best[x] for x in ('mode', 'attacker', 'aggregator')} and table['ci95_winner'] == best['ci95'], f'{src} k={k}: winner')
    t.check('votes', 1 - best['Adv_mean'], table['Pi_k'], f'{src} k={k} Pi_k')
    return t, skipped


# ---------- comparison table ----------

def comparison(out, cfg):
    """DS2 column from the result files, DS1 column from the DS1 LUT rows r2 (another script), differences, run-result.json."""
    t, table, k = Tally(), read(out/'comparison-ds1-ds2.json'), str(cfg['k_ci'])
    b, d, b17, k17 = (read(out/f'{x}-result.json') for x in ('part-b', 'part-d', 'b17', 'k17'))
    lut = {(r['action_id'], r['metric']): r for r in read(ROOT/DS1_ROWS[0], DS1_ROWS[1])['rows'] if r['metric'].startswith('Pi')}
    logits, final = read(ROOT/DS1_LOGITS[0], DS1_LOGITS[1])['B_naive'], read(out/'run-result.json')
    need(list(table['rows']) == ['s0', 's0c', *(f's{s}' for s in range(1, 10)), 'logits'] and table['k'] == cfg['k_ci'], 'comparison: rows')
    for src, row in table['rows'].items():
        if src == 'logits':
            naive = read(out/f'{NAIVE["s10"]}.json')['B_naive']
            two, entry = (naive['Pi'], naive['ci95'], 's10 B_naive'), d['rows']['s10']['k'][k]
            one = (logits['Pi'], logits['ci95'], read(ROOT/DS1_PART_D[0], DS1_PART_D[1])['rows']['s10']['k'][k]['Pi_k'])
        else:
            r = b17['Pi_upper'][src] if src in BOUND_ONLY else b['Pi_v3'][src]
            two = (r['Pi_upper' if src in BOUND_ONLY else 'Pi_v3'], r['ci95'], r['winner'])
            entry = (k17 if src in BOUND_ONLY else d)['rows'][src]['k'][k]
            pi, pk = (lut[({'s0': 's0-raw', 's0c': 's0-s0c'}.get(src, f'{src}-int8'), m)] for m in ('Pi', 'Pi_k10'))
            one = (pi['value'], {'low': pi['ci95_low'], 'high': pi['ci95_high']}, pk['value'])
        shared = 1 - max(r['Adv_mean'] for r in entry['rows'] if not (src in NO_SOFT_ON_DS1 and r['attacker'] == f'{src} B_naive' and r['aggregator'] == 'soft'))
        need(row['DS2']['winner'] == two[2] and ('bound' in row['DS2']) == (src in BOUND_ONLY), f'comparison {src}: winner or bound')
        for name, got, saved in (('DS2 Pi', two[0], row['DS2']['Pi']), ('DS2 low', two[1]['low'], row['DS2']['ci95'][0]), ('DS2 high', two[1]['high'], row['DS2']['ci95'][1]),
                                 ('DS2 Pi_k', entry['Pi_k'], row['DS2']['Pi_k']), ('DS2 Pi_k shared', shared, row['DS2']['Pi_k_variants_of_DS1']),
                                 ('DS1 Pi', one[0], row['DS1']['Pi']), ('DS1 low', one[1]['low'], row['DS1']['ci95'][0]), ('DS1 high', one[1]['high'], row['DS1']['ci95'][1]),
                                 ('DS1 Pi_k', one[2], row['DS1']['Pi_k']), ('delta Pi', two[0] - one[0], row['delta_DS2_minus_DS1']['Pi']),
                                 ('delta Pi_k', shared - one[2], row['delta_DS2_minus_DS1'][f'Pi_k{k}']),
                                 ('run-result Pi', two[0], final['Pi_DS2'][src]), ('run-result Pi_k', entry['Pi_k'], final[f'Pi_k{k}_DS2'][src])):
            t.check('comparison', got, saved, f'comparison {src} {name}')
    return t


def attack(out, cfg=None, workers=None):
    """Every check of the attack part; workers=0 keeps the work in this process."""
    out, cfg = Path(out), {**SETTINGS, **(cfg or {})}
    y0 = None
    for f in sorted(out.glob('*.npz')):
        with np.load(f, allow_pickle=False) as d:
            y0 = d['test_labels'] if y0 is None else y0
            need(np.array_equal(d['test_labels'], y0) and len(y0) == cfg['test'], f'{f.name}: labels or test size')
    need(len(list(out.glob('*.npz'))) == 52, '24 naive attackers in 8 files and 44 composites expected')
    total, skipped = comparison(out, cfg), 0
    workers = max(1, min(6, (os.cpu_count() or 2)//2)) if workers is None else workers
    with ProcessPoolExecutor(workers) if workers else contextlib.nullcontext() as pool:
        run = pool.map if pool else map
        for t in run(scores, [(str(out), s, cfg) for s in (*TRAINED, 's10', *BOUND_ONLY)]):
            total.add(t)
        for t, n in run(votes, [(str(out), s, k, cfg) for k in cfg['k_values'] for s in KEYS]):
            total.add(t)
            skipped += n
    return {'status': 'ALL_EQUAL_WITHIN_1e-12', 'part': 'attack', 'test_beats': cfg['test'], 'n_identities': cfg['n'], 'compared': total.compared, 'largest_difference': total.worst,
            'mean_aggregator_rows_not_recomputed': skipped}


# ---------- item s10 ----------

def macro_f1(c):
    total = Fraction(0)
    for i in range(4):
        size = sum(c[i]) + sum(row[i] for row in c)
        total += Fraction(2*c[i][i], size) if size else 0
    return total/4


def confusion(rows):
    c = [[0]*5 for _ in range(5)]
    for r in rows:
        c[int(r['true_class'])][int(r['predicted_class'])] += 1
    return c


def f1_interval(rows, resamples, seed):
    groups = {}
    for r in rows:
        groups.setdefault(r['patient_id'], []).append(r)
    per = np.array([confusion(groups[p]) for p in sorted(groups)])
    rng = np.random.default_rng(np.random.SeedSequence([seed, len(per)]))
    values = [float(macro_f1(per[rng.integers(0, len(per), len(per))].sum(0).tolist())) for _ in range(resamples)]
    return quantiles(values), len(per)


def s10(out, quality=None, summary=None, beats=49687):
    out, t = Path(out), Tally()
    saved = read(out/'run-result.json')
    summary = summary or read(ROOT/QUALITY_SUMMARY[0], QUALITY_SUMMARY[1])
    quality = Path(quality or ROOT/QUALITY)
    for path, digest in ((out/'predictions.csv', saved['predictions']['sha256']), (quality, summary['files_sha256']['predictions.csv'])):
        need(hashlib.sha256(path.read_bytes()).hexdigest() == digest, f'{path.name}: SHA-256')
    with (out/'predictions.csv').open(encoding='utf-8', newline='') as f:
        mine = list(csv.DictReader(f))
    with quality.open(encoding='utf-8', newline='') as f:
        fp32 = [r for r in csv.DictReader(f) if r['path'] == 'fp32_A']
    same = ('row_index', 'record_id', 'patient_id', 'r_peak_sample', 'original_symbol', 'true_class')
    need(len(mine) == len(fp32) == beats and all(a[k] == b[k] for a, b in zip(mine, fp32) for k in same), 'beats differ from the quality round')
    for r in mine:
        v = [float(r[f'logit_{c}']) for c in 'NSVFQ']
        need(r['path'] == 's10-int8' and v.index(max(v)) == int(r['predicted_class']), 'a label is not the first largest logit')
    for name, keep in (('test_main', lambda r: r['record_id'] != '202'), ('test_aux22', lambda r: True)):
        rows, report = [r for r in mine if keep(r)], saved['rows'][name]
        c, ci = confusion(rows), report['macro_f1_NSVF_fixed4_ci95']
        need(c == report['confusion_matrix'] and str(macro_f1(c)) == report['macro_f1_NSVF_fixed4_exact'], f'{name}: confusion or macro-F1')
        t.check('scores', macro_f1(c), report['macro_f1_NSVF_fixed4'], f'{name} macro-F1')
        (low, high), patients = f1_interval(rows, ci['resamples'], ci['seed'])
        need(patients == ci['patients'], f'{name}: patients')
        t.check('intervals', low, ci['low'], f'{name} CI95 low')
        t.check('intervals', high, ci['high'], f'{name} CI95 high')
        equal = sum(a['predicted_class'] == b['predicted_class'] for a, b in zip(mine, fp32) if keep(a))
        need((equal, len(rows)) == (saved['agreement_with_fp32_A'][name]['labels_equal'], saved['agreement_with_fp32_A'][name]['beats']), f'{name}: agreement')
        t.check('scores', equal/len(rows), saved['agreement_with_fp32_A'][name]['fraction'], f'{name} agreement')
    threshold = Fraction(19, 20)*macro_f1(confusion([r for r in fp32 if r['record_id'] != '202']))
    value = Fraction(saved['rows']['test_main']['macro_f1_NSVF_fixed4_exact'])
    need(str(threshold) == saved['gate']['threshold_exact'] == summary['gate']['threshold_exact'] and saved['gate']['value_exact'] == str(value)
         and saved['gate']['passes'] is (value >= threshold), 'gate')
    return {'status': 'ALL_EQUAL_WITHIN_1e-12', 'part': 's10-int8', 'beats': beats, 'compared': t.compared, 'largest_difference': t.worst, 'gate_recomputed': True}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('part', choices=['attack', 's10-int8'])
    p.add_argument('directory', type=Path)
    a = p.parse_args()
    print(json.dumps(attack(a.directory) if a.part == 'attack' else s10(a.directory)))


if __name__ == '__main__':
    sys.exit(main())
