"""Appendix b17 of attack protocol v3 r5: B_composite from s1, s3, s6, s7 (17 pairs, item b) and the k-beat vote of the
same four sources (item k), on DS1, inference only.

Every computation is a call into the locked runner attack_m1_v3.py; this file adds the pairs, the checks before any new
number, the authorization gate and the outputs. No attacker is trained in a real run and DS2 is never opened. A run needs
the external authorization SV1 signs; `smoke` uses synthetic beats and stand-in attackers it trains itself, and reads no
MITDB array and no saved attacker.
"""
from __future__ import annotations

import attack_m1_v3 as v3  # noqa: I001  (sets CUBLAS_WORKSPACE_CONFIG before torch creates a CUDA context)

import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from week3_common import need, read_json, sha, write_json  # noqa: E402
from week3_sv2_common import configure  # noqa: E402

v2 = v3.v2
ROOT = v3.ROOT
APPENDIX = 'ml/configs/mitdb_m1_attack_v3_r5_appendix_b17_v1.json'
RUNNER = 'ml/scripts/attack_m1_v3_b17.py'
TESTS = 'ml/scripts/test_attack_m1_v3_b17.py'
PLAN = 'ml/manifests/mitdb-attack-m1-v3-b17/plan-manifest.json'
V3_PLAN = f'{v3.PLAN_DIR}/plan-manifest.json'
V3_RUNS = 'ml/data/runs/attack-m1-v3-abd-20261127'
CHECKPOINT_LOCK = v3.pkg.LOCK
AUTH_TYPE = 'M1_ATTACK_V3_R5_B17_RUN_AUTHORIZATION'
ITEMS = ('b', 'k')
SOURCES = ('s1', 's3', 's6', 's7')
PAIRS = [(s, t) for s in SOURCES for t in v3.TARGETS_B if t > v3.cut_of(s)]
PAIR_KEYS = {s: 100 + v3.cut_of(s) for s in SOURCES}
PATH_CHECK = (('s0', 2), ('s2', 4), ('s4', 5), ('s5', 8), ('s8', 9), ('s9', 10))  # One r5 composite per target.
BOUND = 'upper bound, no attacker trained at this split'


# ---------- appendix, plan, preflight, authorization ----------

def appendix():
    """The appendix, checked against this file and against r5: same pairs, keys, seeds and data rule."""
    a = read_json(ROOT/APPENDIX)
    r = a['relation_to_r5']
    cfg = v3.settings()
    need(a['data']['allow_DS2'] is False, 'The appendix must not allow DS2')
    need({s: list(t) for s, t in a['item_b']['pairs'].items()} == {s: [t for q, t in PAIRS if q == s] for s in SOURCES} and len(PAIRS) == 17,
         'Appendix pairs differ from the runner')
    need(a['item_k']['pair_keys'] == PAIR_KEYS, 'Appendix pair keys differ from the runner')
    need((r['protocol']['path'], r['protocol']['sha256']) == (v3.PROTOCOL, v3.PROTOCOL_SHA)
         and (r['protocol_lock']['path'], r['protocol_lock']['sha256']) == (v3.LOCK, v3.LOCK_SHA)
         and r['v3_plan_manifest']['path'] == V3_PLAN and r['checkpoint_lock']['path'] == CHECKPOINT_LOCK, 'Appendix does not extend protocol v3 r5')
    need(all(sha(ROOT/r[k]['path']) == r[k]['sha256'] for k in ('protocol', 'protocol_lock', 'v3_plan_manifest', 'checkpoint_lock')),
         'A file the appendix extends differs')
    need((a['seeds']['attackers_B_naive'], a['seeds']['bootstrap'], a['seeds']['bootstrap_resamples'], a['seeds']['bootstrap_block_beats'])
         == (list(cfg['B_seeds']), cfg['bootstrap_seed'], cfg['resamples'], cfg['block_beats']), 'Appendix seeds differ from r5')
    need(sorted(a['path_check_composites']) == sorted(f'{s}-to-s{t}' for s, t in PATH_CHECK)
         and sorted(a['saved_attackers']['targets']) == sorted(f's{t}' for t in v3.TARGETS_B), 'Appendix file lists differ from the runner')
    return a


def saved_files(a):
    """{path: SHA-256} of every saved file a run reads: 18 attacker files of the six targets and 6 composites of r5."""
    files = {e['path']: e['sha256'] for t in a['saved_attackers']['targets'].values() for k, e in t.items() if k != 'receipt'}
    files.update({e['path']: e['sha256'] for e in a['path_check_composites'].values()})
    return files


def check_saved(a):
    """Each saved file equals the appendix and the receipt of the run that wrote it."""
    receipts = {}
    for b in a['saved_attackers']['receipts'].values():
        need(sha(ROOT/b['path']) == b['sha256'], f"Receipt differs: {b['path']}")
        receipts.update(read_json(ROOT/b['path'])['outputs_sha256'])
    files = saved_files(a)
    for rel, h in files.items():
        need(receipts.get(rel) == h and sha(ROOT/rel) == h, f'Saved file differs from the appendix or its receipt: {rel}')
    return len(files)


def sources():
    return [RUNNER, *v3.SOURCES]


def prepare(output=PLAN):
    path = ROOT/output
    need(not path.exists(), 'Plan manifest exists; a new version needs a new directory')
    a = appendix()
    check_saved(a)
    v3_plan = read_json(ROOT/V3_PLAN)
    need(all(sha(ROOT/nm) == h for nm, h in v3_plan['sources_sha256'].items()), 'A locked v3 source differs')
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {'schema': 'm1-attack-b17-plan/1', 'status': 'CANDIDATE_NOT_AUTHORIZED', 'appendix': {'path': APPENDIX, 'sha256': sha(ROOT/APPENDIX)},
                      'v3_plan_manifest_sha256': sha(ROOT/V3_PLAN), 'rho0': v3_plan['rho0'], 'saved_files_sha256': saved_files(a),
                      'sources_sha256': {nm: sha(ROOT/nm) for nm in sources()}, 'pairs': [f'{s}-to-s{t}' for s, t in PAIRS],
                      'pair_keys': PAIR_KEYS, 'DS2_access': False})
    return sha(path)


def preflight(plan_path=PLAN):
    """Appendix, sources, saved files, and the v3 preflight (bindings, array SHA-256, DS1 split counts from metadata).
    No array is loaded, no model is run, no DS2 file is touched."""
    plan = read_json(ROOT/plan_path)
    a = appendix()
    need(plan['appendix'] == {'path': APPENDIX, 'sha256': sha(ROOT/APPENDIX)} and plan['v3_plan_manifest_sha256'] == sha(ROOT/V3_PLAN)
         and plan['DS2_access'] is False, 'Plan binding differs')
    need(sorted(plan['sources_sha256']) == sorted(sources()) and all(sha(ROOT/nm) == h for nm, h in plan['sources_sha256'].items()),
         'Source differs from plan')
    need(plan['saved_files_sha256'] == saved_files(a), 'Saved files differ from plan')
    pf = v3.preflight(ROOT/V3_PLAN)
    return {'status': 'PASS_PREFLIGHT_METADATA_ONLY_NO_ARRAY_NO_MODEL_NO_FIT_NO_DS2', 'counts': pf['counts'], 'saved_files_checked': check_saved(a),
            'pairs': len(PAIRS)}


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=False)


def committed(rel):
    return git('ls-files', '--error-unmatch', rel).returncode == 0 and git('diff', '--quiet', 'HEAD', '--', rel).returncode == 0


def bound_files():
    return {'appendix': APPENDIX, 'plan_manifest': PLAN, 'runner': RUNNER, 'tests': TESTS, 'protocol': v3.PROTOCOL, 'protocol_lock': v3.LOCK,
            'checkpoint_lock': CHECKPOINT_LOCK}


def require_authorization(path, items):
    """The file SV1 signs: names the allowed items, forbids DS2 and binds every file by path and SHA-256, all committed."""
    need(path is not None and Path(path).is_file(), 'External run authorization required')
    a = read_json(path)
    need(a.get('type') == AUTH_TYPE, f'Not an {AUTH_TYPE}')
    need(a.get('allow_DS2') is False, 'allow_DS2 must be false')
    need(all(isinstance(a.get(k), str) and a[k].strip() for k in ('approved_by', 'date', 'status')), 'approved_by, date and status are required')
    need(a['status'].startswith('ISSUED'), 'The authorization is a draft: status must start with ISSUED')
    allowed = a.get('allow_items')
    need(isinstance(allowed, list) and items and set(items) <= set(allowed) <= set(ITEMS), 'The authorization does not allow these items')
    b = a.get('bindings') or {}
    for key, rel in bound_files().items():
        entry = b.get(key) or {}
        need(entry.get('path') == rel, f'Authorization binding path differs: {key}')
        need(entry.get('sha256') == sha(ROOT/rel), f'Authorization binding SHA-256 differs: {key}')
        need(committed(rel), f'{rel} must be committed and unchanged')
    return a


# ---------- computation (calls into the locked v3 runner) ----------

class Targets:
    """The saved attackers of the six targets, gated by the r5 reproduction gate. `ctx.out` is the directory of the v3
    parts a and b run and `ctx.v2dir` that of the v2 trial; both are only read."""

    def __init__(self, ctx):
        self.ctx, self.cache = ctx, {}
        for t in v3.TARGETS_B:
            v3.target_of(ctx, t, self.cache)
        ctx.log(f'reproduction gate passed for targets {sorted(self.cache)}')

    def __getitem__(self, t):
        return self.cache[t]


def composite_predictions(ctx, targets, view, src, s_to):
    u = v3.composite(v3.frozen_ops(ctx.model, v3.cut_of(src), s_to), v3.start_of(view, src), s_to)
    tgt = targets[s_to]
    return v3.predict_seeds(tgt['models'], v3.attacker_input(u, tgt['stats'], s_to), ctx.device)


def path_check(ctx, targets):
    """Six r5 composites, one per target, recomputed through composite_predictions; must equal the saved predictions."""
    rows = {}
    for src, t in PATH_CHECK:
        name = f'{src}-to-s{t}'
        d = np.load(Path(ctx.out)/f'composite-{name}.npz', allow_pickle=False)
        need(np.array_equal(d['test_rows'], ctx.split['test']), f'Saved test rows differ: {name}')
        preds, lps = composite_predictions(ctx, targets, ctx.views(src)[2], src, t)
        saved = np.stack([d[f'pred_seed{sd}'] for sd in ctx.cfg['B_seeds']])
        need(np.array_equal(preds, saved), f'Path check failed: {name} does not reproduce the saved r5 predictions')
        saved_lp = np.stack([d[f'logprob_seed{sd}'] for sd in ctx.cfg['B_seeds']])
        rows[name] = {'predictions_equal': True, 'beats': int(preds.shape[1]), 'max_abs_logprob_diff': float(np.abs(lps - saved_lp).max())}
    ctx.log(f'path check passed for {len(rows)} r5 composites')
    return rows


def source_views(ctx):
    """Observed test tensors of the four sources, computed exactly as r5 (all three parts together), test part kept."""
    out = {}
    for src in SOURCES:
        out[src] = ctx.views(src)[2].copy()
        del ctx._views[src]
    return out


def item_b(ctx, targets, views, output):
    cfg, n, y_te = ctx.cfg, ctx.split['n'], ctx.labels()[2]
    rows, preds_of, table = {}, {}, {}
    for src, t in PAIRS:
        name = f'{src}-to-s{t}'
        preds, lps = composite_predictions(ctx, targets, views[src], src, t)
        seeds = v3.score_seeds(preds, y_te, n, cfg)
        preds_of[name] = preds
        rows[name] = {'source': src, 'target': t, 'seeds': seeds, 'Adv_mean': float(np.mean([r['Adv'] for r in seeds])),
                      'bacc_mean': float(np.mean([r['test_bacc'] for r in seeds])),
                      'seed_range': {k: [min(r[k] for r in seeds), max(r[k] for r in seeds)] for k in ('test_bacc', 'Adv', 'Pi')},
                      'session_bacc_per_seed': [v2.session_bacc(y_te, p, n, cfg['block_beats']) for p in preds]}
        np.savez(Path(output)/f'composite-{name}.npz', test_rows=ctx.split['test'], test_labels=y_te,
                 **{f'pred_seed{sd}': p for sd, p in zip(cfg['B_seeds'], preds)}, **{f'logprob_seed{sd}': p for sd, p in zip(cfg['B_seeds'], lps)})
        ctx.log(f"item b {name}: Adv={rows[name]['Adv_mean']:.4f}")
    for src in SOURCES:
        variants = {name: r['Adv_mean'] for name, r in rows.items() if r['source'] == src}
        win = max(variants, key=variants.get)
        pi = 1 - variants[win]
        table[src] = {'Pi_upper': pi, 'bound': BOUND, 'winner': f'{win} B_composite', 'Adv_per_variant': variants,
                      'reading': 'below_Pi_min' if pi < cfg['Pi_min'] else 'undecided_report_to_SV1',
                      'ci95': v2.bootstrap_pi(y_te, list(preds_of[win]), n, cfg['resamples'], cfg['bootstrap_seed'], cfg['block_beats'])}
    result = {'composites': rows, 'Pi_upper': table, 'n_identities': n, 'test_beats': int(len(y_te))}
    write_json(Path(output)/'b17-result.json', result)
    return result


def item_k(ctx, targets, views, output, k_values=None, draws=None, result_name='k17-result.json'):
    cfg, n, y_te = ctx.cfg, ctx.split['n'], ctx.labels()[2]
    out = {}
    for src in SOURCES:
        attackers = []
        for t in [t for s, t in PAIRS if s == src]:
            d = np.load(Path(output)/f'composite-{src}-to-s{t}.npz', allow_pickle=False)
            attackers.append({'name': f'{src}-to-s{t} B_composite', 'preds': np.stack([d[f'pred_seed{sd}'] for sd in cfg['B_seeds']]),
                              'logprobs': np.stack([d[f'logprob_seed{sd}'] for sd in cfg['B_seeds']]),
                              'mean_fn': v3.composite_mean_fn(ctx.model, src, t, targets[t], ctx.device)})
        out[src] = {'pair_key': PAIR_KEYS[src], 'bound': BOUND, 'attackers': [a['name'] for a in attackers],
                    'k': v3.k_beat(attackers, views[src], y_te, n, cfg, PAIR_KEYS[src], k_values, draws)}
        ctx.log(f"item k {src}: Pi_k10={out[src]['k'][str(cfg['k_decision'])]['Pi_k']}")
    write_json(Path(output)/result_name, {'status': 'DISCUSSION_ONLY_RHO0_NOT_A_DECISION_RULE', 'rows': out})
    return out


# ---------- run ----------

def run(items, output, authorization, device='auto'):
    items = [i for i in ITEMS if i in items]
    auth = require_authorization(authorization, items)  # Before any data, model or output.
    need('b' in items, 'Item k uses the outputs of item b of the same run')
    output = (ROOT/output).resolve()
    need(output.is_relative_to(ROOT/'ml/data') and not output.exists(), 'Output must be a new path under ignored ml/data')
    head = git('rev-parse', 'HEAD').stdout.decode().strip()
    pf = preflight()
    cfg = v3.settings()
    precision = v2.set_precision()
    configure()
    dev = v2.device_of(device)
    x, split, rho0, _ = v3.load_trial(ROOT/V3_PLAN)
    need(v2.split_counts(split, len(x)) == pf['counts'], 'Split counts differ from preflight')
    golden = v2.golden_check(rho0, ROOT/v2.protocol()['source_bindings']['package_A']['path'], [v3.cut_of(s) for s in SOURCES])
    output.mkdir(parents=True)
    receipt = read_json(ROOT/v3.protocol()['source_bindings']['attack_v2_trial_receipt']['path'])['outputs_sha256']
    ctx = v3.Context(model=rho0, x=x, split=split, cfg=cfg, device=dev, out=ROOT/V3_RUNS, v2dir=ROOT/v3.V2_RUNS, receipt=receipt,
                     log=lambda m: print(m, flush=True))
    targets = Targets(ctx)
    checks = path_check(ctx, targets)
    write_json(output/'run-identity.json', {'authorization_sha256': sha(authorization), 'appendix_sha256': sha(ROOT/APPENDIX), 'plan_manifest_sha256': sha(ROOT/PLAN),
                                            'protocol_sha256': v3.PROTOCOL_SHA, 'source_head': head, 'items': items, **v2.environment(dev, precision),
                                            'golden_check': golden, 'reproduction_gate': {'targets': sorted(targets.cache), 'element_equal': True},
                                            'path_check': checks, 'counts': pf['counts'], 'DS2_opened': False})
    views = source_views(ctx)
    result = {'b': {s: r['Pi_upper'] for s, r in item_b(ctx, targets, views, output)['Pi_upper'].items()}}
    if 'k' in items:
        result['k'] = {s: r['k'][str(cfg['k_decision'])]['Pi_k'] for s, r in item_k(ctx, targets, views, output).items()}
    write_json(output/'run-result.json', {'status': 'COMPLETED_REPORT_ONLY', 'approved_by': auth['approved_by'], 'bound': BOUND, **result, 'DS2_opened': False})
    return result


# ---------- smoke (synthetic beats, stand-in attackers) ----------

def smoke(output, device='auto', epochs=2, per=400, full_k=False):
    """All 17 pairs and the k-beat vote on synthetic beats of 22 made-up records. The stand-ins of the v2 trial and of
    the v3 parts a and b are trained and written by the locked runner itself, so the path check compares this file with
    attack_m1_v3.part_b. Items b and k are computed twice and must be identical."""
    output = (ROOT/output).resolve()
    need(output.is_relative_to(ROOT/'ml/data') and not output.exists(), 'Smoke output must be a new path under ignored ml/data')
    cfg = {**v3.settings(), 'max_epochs': epochs}
    if not full_k:
        cfg.update(resamples=200, k_resamples=200)
    k_values, draws = (None, None) if full_k else ([1, 5, 10], 20)
    precision = v2.set_precision()
    configure()
    dev = v2.device_of(device)
    records = [101, 106, 108, 109, 112, 114, 115, 116, 118, 119, 122, 124, 201, 203, 205, 207, 208, 209, 215, 220, 223, 230]
    rows, x = v2.synthetic_beats(np.random.default_rng(12345), records, per)
    split = v2.time_split(rows, v2.protocol()['data']['trial_week11'])
    rho0 = v2.load_rho(v2.checkpoint_table(v2.protocol())['rho0'])
    golden = v2.golden_check(rho0, ROOT/v2.protocol()['source_bindings']['package_A']['path'], [v3.cut_of(s) for s in SOURCES])
    old, new = output/'v3-stand-in', output/'run'
    for d in (output/'v2-stand-in', old, new):
        d.mkdir(parents=True)
    ctx = v3.Context(model=rho0, x=x, split=split, cfg=cfg, device=dev, out=old, v2dir=output/'v2-stand-in', receipt=None, log=lambda m: print(m, flush=True))
    t0 = time.time()
    for src in ('s0', 's2', 's4', 's5', 's8'):
        v3.smoke_naive(ctx, src)
    for src in ('s9', 's10'):
        v3.part_a_pair(ctx, src)
    v3.part_b(ctx, sources=[s for s, _ in PATH_CHECK])
    t1 = time.time()
    targets = Targets(ctx)
    checks = path_check(ctx, targets)
    views = source_views(ctx)
    b = item_b(ctx, targets, views, new)
    t2 = time.time()
    k = item_k(ctx, targets, views, new, k_values, draws)
    t3 = time.time()
    if not full_k:
        again = output/'rerun'
        again.mkdir()
        need(item_b(ctx, targets, views, again) == b and item_k(ctx, targets, views, again, k_values, draws) == k, 'Smoke rerun differs')
    result = {'status': 'SMOKE_PASS_RANDOM_DATA_NOT_MITDB', 'epochs': epochs, 'counts': v2.split_counts(split, len(rows)), **v2.environment(dev, precision),
              'golden_check': golden, 'path_check': checks, 'pairs': len(b['composites']), 'rerun_identical': None if full_k else True,
              'Pi_upper_random_data': {s: r['Pi_upper'] for s, r in b['Pi_upper'].items()},
              'Pi_k10_random_data': {s: r['k']['10']['Pi_k'] for s, r in k.items()}}
    write_json(output/'smoke-result.json', result)
    print(json.dumps({'seconds': {'stand_ins': round(t1 - t0, 1), 'gates_and_item_b': round(t2 - t1, 1), 'item_k': round(t3 - t2, 1)}}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['prepare', 'preflight', 'smoke', 'run'])
    p.add_argument('--items', default='bk')
    p.add_argument('--output', type=Path)
    p.add_argument('--authorization', type=Path)
    p.add_argument('--device', default='auto')
    p.add_argument('--epochs', type=int, default=2)
    p.add_argument('--per', type=int, default=400)
    p.add_argument('--full-k', action='store_true')
    a = p.parse_args()
    if a.mode == 'prepare':
        print('PLAN', prepare())
    elif a.mode == 'preflight':
        print(json.dumps(preflight(), indent=2))
    elif a.mode == 'smoke':
        print(json.dumps(smoke(a.output, a.device, a.epochs, a.per, a.full_k), indent=2))
    else:
        need(set(a.items) <= set(ITEMS), 'Unknown item')
        print(json.dumps(run(list(a.items), a.output, a.authorization, a.device), indent=2))


if __name__ == '__main__':
    main()
