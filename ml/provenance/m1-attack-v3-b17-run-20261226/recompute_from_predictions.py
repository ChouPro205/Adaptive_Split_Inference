# Recomputes every number of items b and k that depends only on the saved per-beat predictions, without importing the runner:
# bacc, Adv, Pi_upper and the block bootstrap CI95 (item b); the hard and soft votes of both block modes for every k, and Pi_k with
# its winner from the listed rows (item k). Reads the 17 local composite files and the two result files; no model, no MITDB array,
# no DS2. Not recomputed: the mean aggregator (it needs the model) and the CI95 of item k. Run from the worktree root.
import json
import sys
from pathlib import Path

import numpy as np

OUT = Path('ml/data/runs/attack-m1-v3-b17-20261226')
N, SEEDS = 22, (20261030, 20261031, 20261101)
b = json.loads((OUT/'b17-result.json').read_text(encoding='utf-8'))
k = json.loads((OUT/'k17-result.json').read_text(encoding='utf-8'))
worst = {'b_scores': 0.0, 'b_ci95': 0.0, 'k_votes': 0.0}
compared = dict.fromkeys(worst, 0)
skipped = 0


def check(kind, got, saved, what):
    d = abs(got - saved)
    worst[kind] = max(worst[kind], d)
    compared[kind] += 1
    if d > 1e-12:
        sys.exit(f'DIFFERS {what}: {got} against {saved}')


def adv(bacc):
    return min(max((bacc - 1/N)/(1 - 1/N), 0.0), 1.0)


files, y0 = {}, None
for name in b['composites']:
    d = np.load(OUT/f'composite-{name}.npz', allow_pickle=False)
    y = d['test_labels']
    y0 = y if y0 is None else y0
    if not np.array_equal(y, y0) or len(y) != 24475 or len(np.unique(y)) != N:
        sys.exit(f'labels differ in {name}')
    files[name] = ([d[f'pred_seed{s}'] for s in SEEDS], [d[f'logprob_seed{s}'] for s in SEEDS])
    for p, lp in zip(*files[name]):
        if not np.array_equal(lp.argmax(1), p):
            sys.exit(f'predictions are not the argmax of the log-probabilities in {name}')
index = [np.flatnonzero(y0 == c) for c in range(N)]
for name, (preds, _) in files.items():
    got = [adv(float(np.mean([np.mean(p[i] == c) for c, i in enumerate(index)]))) for p in preds]
    for g, row in zip(got, b['composites'][name]['seeds']):
        check('b_scores', g, row['Adv'], f'{name} Adv')
    check('b_scores', float(np.mean(got)), b['composites'][name]['Adv_mean'], f'{name} mean Adv')
for s, row in b['Pi_upper'].items():
    mine = {n: r['Adv_mean'] for n, r in b['composites'].items() if n.startswith(s + '-to-')}
    win = max(mine, key=mine.get)
    if row['winner'] != f'{win} B_composite':
        sys.exit(f'winner differs at {s}')
    check('b_scores', 1 - mine[win], row['Pi_upper'], f'{s} Pi_upper')
    rng = np.random.default_rng(20261105)
    recall = np.zeros((3, 2000, N))
    for c, i in enumerate(index):
        cuts = [i[a:a + 10] for a in range(0, len(i), 10)]
        size = np.array([len(x) for x in cuts])
        hit = np.array([[np.sum(p[x] == c) for x in cuts] for p in files[win][0]])
        draw = rng.integers(0, len(cuts), size=(2000, len(cuts)))
        recall[:, :, c] = hit[:, draw].sum(-1)/size[draw].sum(-1)
    pi = 1 - np.clip((recall.mean(-1) - 1/N)/(1 - 1/N), 0, 1).mean(0)
    for q, key in ((0.025, 'low'), (0.975, 'high')):
        check('b_ci95', float(np.quantile(pi, q)), row['ci95'][key], f'{s} CI95 {key}')
for s, src in k['rows'].items():
    for size, table in src['k'].items():
        size = int(size)
        rng = np.random.default_rng(np.random.SeedSequence([20261120, 4, 100 + int(s[1:]), size]))   # appendix b17: pair_key = 100 + s
        blocks = {'consecutive': [i[:len(i)//size*size].reshape(-1, size) for i in index],
                  'scattered': [np.stack([i[rng.choice(len(i), size, replace=False)] for _ in range(200)]) for i in index]}
        for row in table['rows']:
            if row['aggregator'] == 'mean':
                skipped += 1
                continue
            pos = blocks[row['mode']]
            if sum(map(len, pos)) != row['blocks']:
                sys.exit(f'blocks differ: {s} k={size} {row["mode"]}')
            for p, lp, saved in zip(*files[row['attacker'].split(' ')[0]], row['Adv_per_seed']):
                if row['aggregator'] == 'soft':
                    right = [np.mean(lp[x].astype(np.float64).sum(1).argmax(1) == c) for c, x in enumerate(pos)]
                else:
                    right = [np.mean((p[x][..., None] == np.arange(N)).sum(1).argmax(1) == c) for c, x in enumerate(pos)]
                check('k_votes', adv(float(np.mean(right))), saved, f'{s} k={size} {row["mode"]} {row["attacker"]} {row["aggregator"]}')
        best = max(table['rows'], key=lambda r: r['Adv_mean'])
        if abs(1 - best['Adv_mean'] - table['Pi_k']) > 1e-15 or table['winner'] != {x: best[x] for x in ('mode', 'attacker', 'aggregator')}:
            sys.exit(f'Pi_k is not the worst row: {s} k={size}')
print(json.dumps({'status': 'ALL_EQUAL_WITHIN_1e-12', 'compared': compared, 'largest_difference': worst, 'mean_aggregator_rows_not_recomputed': skipped}))
