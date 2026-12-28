"""DS2 privacy round (KA6), items a, b17 and k17: the attackers of protocol v3 r5 and of appendix b17, trained and
evaluated on the 21 DS2 patients (record 202 excluded) under checkpoint A.

Every number is computed by the locked runners attack_m1_v3.py and attack_m1_v3_b17.py. This file only adds what they
refuse to do or do not know: reading DS2, the A1 decoders trained on DS1 train (protocol v2 data.official), the
authorization gate, the outputs and the DS1-DS2 table. Item s10 of the same authorization is run by
score_s10_int8_ds2.py.

`preflight` reads DS2 metadata only (record_id, patient_id, r_peak_sample) and never a DS2 array. `run` needs the
authorization SV1 signs, writes to one fixed directory per attempt and refuses to repeat a completed run. `smoke` uses
synthetic beats, trains its own attackers and reads no MITDB file.
"""
from __future__ import annotations

import attack_m1_v3_b17 as b17  # noqa: I001  (sets CUBLAS_WORKSPACE_CONFIG before torch creates a CUDA context)

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import time  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402

from week3_common import need, read_json, sha, write_json  # noqa: E402
from week3_sv2_common import configure  # noqa: E402

v3, v2 = b17.v3, b17.v2
ROOT = v3.ROOT
PLAN = 'ml/configs/mitdb_m1_ds2_privacy_plan_v1.json'
MANIFEST = 'ml/manifests/mitdb-ds2-privacy-m1-v1/plan-manifest.json'
RUNNER, TESTS = 'ml/scripts/attack_m1_v3_ds2.py', 'ml/scripts/test_attack_m1_v3_ds2.py'
SCORER, SCORER_TESTS = 'ml/scripts/score_s10_int8_ds2.py', 'ml/scripts/test_score_s10_int8_ds2.py'
SCORER_SOURCES = ['ml/scripts/evaluate_ds2_quality_v2.py', 'ml/scripts/evaluate_m1_v4_ds2.py', 'ml/scripts/s10_int8_ref.py']
AUTH_TYPE = 'M1_DS2_PRIVACY_AUTHORIZATION'
OUTPUT_ROOT = 'ml/data/ds2-m1-privacy'
ITEMS = ('a', 'b17', 'k17', 's10')
NEEDS = {'b17': 'a', 'k17': 'b17'}  # Item k17 votes on the outputs of b17, which use the attackers of a.
EXCLUDED = '202'  # Same person as 201, which is in DS1 train.
NAIVE = ('s0', 's2', 's4', 's5', 's8', 's9', 's10', 's0c')
NO_SOFT_ON_DS1 = ('s0', 's2', 's4', 's5', 's8')  # The v2 trial saved argmax only, so DS1 has no soft vote for these.
TABLE = ('s0', 's0c', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 's8', 's9', 'logits')
READING = {'status': 'REPORT_ONLY_NO_DECISION_ON_DS2',
           'Pi_s9': 'Reported only. The bottleneck question was closed on DS1 (r5 part a reading) and is not reopened by a DS2 value',
           'Pi_logits': 'Below 0.5 is recorded as a property of the problem; Pi_min is not lowered'}


# ---------- plan, manifest, preflight, authorization ----------

def plan():
    """The plan, checked against this file, r5 and appendix b17: same data rule, attackers, pairs, keys and seeds."""
    p = read_json(ROOT/PLAN)
    cfg = v3.settings()
    b17.appendix()
    v3.require_lock()
    for name, entry in p['bindings'].items():
        need(sha(ROOT/entry['path']) == entry['sha256'], f'A file the plan binds differs: {name}')
    need((p['bindings']['attack_protocol_v3_r5']['sha256'], p['bindings']['checkpoint_lock']['path']) == (v3.PROTOCOL_SHA, b17.CHECKPOINT_LOCK),
         'The plan does not extend protocol v3 r5')
    a = p['items']['a']
    need(tuple(a['naive_sources']) == NAIVE and a['composites'] == [f'{s}-to-s{t}' for s in v3.SOURCES_B for t in v3.TARGETS_B if t > v3.cut_of(s)]
         and a['pair_keys'] == {s: i for i, s in enumerate(v3.PART_D_ROWS)}, 'Item a differs from the runner')
    need(p['items']['b17']['pairs'] == [f'{s}-to-s{t}' for s, t in b17.PAIRS] and p['items']['k17']['pair_keys'] == b17.PAIR_KEYS,
         'Items b17 or k17 differ from the runner')
    s = p['seeds']
    need((s['attackers'], s['A1'], s['bootstrap'], s['bootstrap_resamples'], s['bootstrap_block_beats'])
         == (cfg['B_seeds'], cfg['A1_seeds'], cfg['bootstrap_seed'], cfg['resamples'], cfg['block_beats']), 'Plan seeds differ from r5')
    need(a['k_values'] == cfg['k_values'] and p['data']['excluded_record'] == EXCLUDED and p['data']['arrays'] == v3.pkg.ARRAYS, 'Plan k values or data differ')
    return p


def sources():
    return list(dict.fromkeys([RUNNER, SCORER, *b17.sources(), *SCORER_SOURCES]))


def prepare(output=MANIFEST):
    path = ROOT/output
    need(not path.exists(), 'Plan manifest exists; a new version needs a new directory')
    plan()
    write_json(path, {'schema': 'm1-ds2-privacy-plan/1', 'status': 'CANDIDATE_NOT_AUTHORIZED', 'plan': {'path': PLAN, 'sha256': sha(ROOT/PLAN)},
                      'rho0': read_json(ROOT/b17.V3_PLAN)['rho0'], 'sources_sha256': {nm: sha(ROOT/nm) for nm in sources()}})
    return sha(path)


def metadata(p, name):
    """Rows of one metadata file after its SHA-256 check."""
    path = ROOT/p['data']['arrays']/name
    need(sha(path) == p['data']['files'][name], f'{name} differs from the plan')
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def ds2_split(rows):
    """v2 time split on the DS2 rows without record 202 (the rule of the trial, protocol v2 data.official)."""
    split = v2.time_split(rows, v2.protocol()['data']['trial_week11'])
    need(len({r['patient_id'] for r in rows}) == split['n'] and EXCLUDED not in {r['record_id'] for r in rows}, 'One record per patient, without 202')
    return split


def aux_split(rows):
    """Decoder data of A1: every DS1 train beat; per record the last ceil(0.2 n) beats by time stop the training."""
    fraction = Fraction(str(v2.protocol()['data']['trial_week11']['attacker_validation']['fraction']))
    beats = {}
    for i, r in enumerate(rows):
        beats.setdefault(int(r['record_id']), []).append((int(r['r_peak_sample']), i))
    parts = {'attacker_train': [], 'attacker_validation': []}
    for rec in sorted(beats):
        ordered = [i for _, i in sorted(beats[rec])]
        n_val = math.ceil(fraction*len(ordered))
        need(n_val < len(ordered), f'Record {rec} has too few beats')
        parts['attacker_train'] += ordered[:-n_val]
        parts['attacker_validation'] += ordered[-n_val:]
    return {**{k: np.array(v, dtype=np.int64) for k, v in parts.items()}, 'test': np.empty(0, np.int64), 'records': sorted(beats)}


def split_counts(split, total):
    return {**v2.split_counts(split, total), 'attacker_train': int(len(split['attacker_train'])),
            'attacker_validation': int(len(split['attacker_validation'])), 'n_identities': split['n']}


def aux_counts(split):
    return {'records': len(split['records']), 'beats': int(sum(len(split[k]) for k in v3.parts_of(split))),
            'decoder_train': int(len(split['attacker_train'])), 'decoder_validation': int(len(split['attacker_validation']))}


def preflight():
    """Plan, sources, checkpoint A and the beat counts from metadata. No array is opened, no model is run."""
    p, m = plan(), read_json(ROOT/MANIFEST)
    need(m['plan'] == {'path': PLAN, 'sha256': sha(ROOT/PLAN)}, 'Manifest does not bind the plan')
    need(sorted(m['sources_sha256']) == sorted(sources()) and all(sha(ROOT/nm) == h for nm, h in m['sources_sha256'].items()), 'Source differs from the manifest')
    need(m['rho0'] == v2.checkpoint_table(v2.protocol())['rho0'] and sha(ROOT/m['rho0']['path']) == m['rho0']['sha256'], 'Checkpoint A differs')
    rows = [r for r in metadata(p, 'test_aux22_metadata.csv') if r['record_id'] != EXCLUDED]
    aux_rows = metadata(p, 'train_metadata.csv')
    split, aux = ds2_split(rows), aux_split(aux_rows)
    counts = {'ds2': split_counts(split, len(rows)), 'ds1_train': aux_counts(aux)}
    need(counts == p['data']['counts'], f'Counts from metadata differ from the plan: {counts}')
    need(not {r['patient_id'] for r in rows} & {r['patient_id'] for r in aux_rows}, 'A DS2 patient is in the decoder data')
    return {'status': 'PASS_PREFLIGHT_METADATA_ONLY_NO_ARRAY_NO_MODEL_NO_FIT', 'counts': counts, 'bound_files': len(p['bindings'])}


def bound_files():
    return {'plan': PLAN, 'plan_manifest': MANIFEST, 'runner': RUNNER, 'runner_tests': TESTS, 'scorer': SCORER, 'scorer_tests': SCORER_TESTS,
            'attack_runner_v3': 'ml/scripts/attack_m1_v3.py', 'attack_runner_b17': b17.RUNNER, 'protocol': v3.PROTOCOL, 'protocol_lock': v3.LOCK,
            'appendix_b17': b17.APPENDIX, 'checkpoint_lock': b17.CHECKPOINT_LOCK, 's10_int8_manifest': 'ml/results/s10-int8-v1/manifest.json',
            'ds2_quality_summary': 'ml/provenance/ds2-quality-round-20261210/summary.json'}


def require_authorization(path):
    """The file SV1 signs: names the items and the attempt, allows DS2 and binds every file by path and SHA-256."""
    need(path is not None and Path(path).is_file(), 'DS2 needs the external authorization file; none given')
    a = read_json(path)
    need(a.get('type') == AUTH_TYPE, f'Not an {AUTH_TYPE}')
    need(a.get('allow_DS2') is True, 'allow_DS2 must be true')
    need(all(isinstance(a.get(k), str) and a[k].strip() for k in ('approved_by', 'date', 'status')), 'approved_by, date and status are required')
    need(a['status'].startswith('ISSUED'), 'The authorization is a draft: status must start with ISSUED')
    items = a.get('allow_items')
    need(isinstance(items, list) and items and len(set(items)) == len(items) and set(items) <= set(ITEMS), 'allow_items must name items of the plan')
    need(all(NEEDS[i] in items for i in items if i in NEEDS), 'b17 needs a, and k17 needs b17, in the same file')
    need('s10' not in items or (isinstance(a.get('s10_golden_evidence'), str) and a['s10_golden_evidence'].strip()),
         'Item s10 needs s10_golden_evidence: where the byte-exact golden result on the dongle is recorded')
    attempt = a.get('attempt')
    need(type(attempt) is int and attempt >= 1, 'attempt must be a positive integer')
    need(attempt == 1 or (isinstance(a.get('rerun_reason'), str) and a['rerun_reason'].strip()), 'A rerun needs rerun_reason (technical fault)')
    b = a.get('bindings') or {}
    for key, rel in bound_files().items():
        entry = b.get(key) or {}
        need(entry.get('path') == rel, f'Authorization binding path differs: {key}')
        need(entry.get('sha256') == sha(ROOT/rel), f'Authorization binding SHA-256 differs: {key}')
        need(b17.committed(rel), f'{rel} must be committed and unchanged')
    return a


def new_output(auth, name, root=OUTPUT_ROOT):
    """ml/data/ds2-m1-privacy/attempt-<n>/<name>; refused when this part has already completed or this attempt exists."""
    root = ROOT/root
    done = sorted(root.glob(f'attempt-*/{name}/run-result.json'))
    need(not done, f'{name} has already completed on DS2; a completed run is final')
    out = root/f"attempt-{auth['attempt']}"/name
    earlier = [int(d.name.split('-')[1]) for d in root.glob('attempt-*') if (d/name).is_dir()]
    need(auth['attempt'] > max(earlier, default=0), f'{name} was already started in attempt {max(earlier, default=0)}; a rerun after a fault needs a new attempt number')
    return out


# ---------- data ----------

def load_beats(p, name):
    path = ROOT/p['data']['arrays']/name
    need(sha(path) == p['data']['files'][name], f'{name} differs from the plan')
    x = np.load(path, allow_pickle=False)
    need(x.dtype == np.dtype('<f4') and x.ndim == 2 and x.shape[1] == 360 and bool(np.isfinite(x).all()), f'{name} contract differs')
    return x


def load_ds2(p):
    rows = metadata(p, 'test_aux22_metadata.csv')
    x = load_beats(p, 'test_aux22_X.npy')
    need(len(x) == len(rows), 'DS2 beats and metadata differ in length')
    keep = np.array([r['record_id'] != EXCLUDED for r in rows])
    return np.ascontiguousarray(x[keep]), ds2_split([r for r, k in zip(rows, keep) if k])


def load_aux(p):
    rows = metadata(p, 'train_metadata.csv')
    x = load_beats(p, 'train_X.npy')
    need(len(x) == len(rows), 'DS1 train beats and metadata differ in length')
    return SimpleNamespace(x=x, split=aux_split(rows))


# ---------- item a: B_naive on DS2, A1 from DS1 train ----------

def reconstruction(ctx, aux, src):
    """A1 (reported, not part of Pi): decoder and its standardization fitted on DS1 train, metrics on the DS2 test part."""
    cfg, x_te, te = ctx.cfg, ctx.x[ctx.split['test']], ctx.views(src)[2]
    if src == 's0':
        return {'decoder': 'identity (dequantized input)', 'metrics': v2.reconstruction_metrics(te[:, 0, :], x_te)}, None
    raw = v3.cut_parts(v3.view_of(ctx.model, aux.x[v3.split_rows(aux.split)], src), aux.split)[:2]
    x_aux = [aux.x[aux.split[k]] for k in ('attacker_train', 'attacker_validation')]
    target = [np.ascontiguousarray(a.reshape(-1, 1, 360), dtype='<f4') for a in x_aux]
    seed = cfg['A1_seeds'][0]
    info_of = lambda i: {'seed': seed, 'best_epoch': i['best_epoch'], 'epochs_run': i['epochs_run'],  # noqa: E731
                         'decoder_validation_mse': i['validation'], 'history': i['history']}
    if src != 's0c':
        s = v3.cut_of(src)
        stats = v3.fit_stats(raw[0], cfg['std_floor'])
        f = [v3.attacker_input(r, stats, s) for r in (*raw, te)]
        m, info, state = v2.fit(lambda: v2.a1_decoder(s), seed, {'train_x': f[0], 'train_y': target[0], 'val_x': f[1], 'val_y': target[1]}, 'A1', cfg, ctx.device)
        recon = v2.predict(m, torch.from_numpy(f[2]), ctx.device).reshape(len(te), 360)
        return {'decoder': f'mirror of head_s{s}, trained on DS1 train', **info_of(info), 'metrics': v2.reconstruction_metrics(recon, x_te)}, state
    xc = [v3.start_of(r, 's0c') for r in (*raw, te)]
    m, info, state = v2.fit(v3.s0c_refiner, seed, {'train_x': xc[0], 'train_y': target[0], 'val_x': xc[1], 'val_y': target[1]}, 'A1', cfg, ctx.device)
    refined = [v2.predict(m, torch.from_numpy(a), ctx.device).reshape(len(a), 360) for a in xc[1:]]
    val = {'floor': v3.nrmse_mean(xc[1][:, 0, :], x_aux[1]), 'refiner': v3.nrmse_mean(refined[0], x_aux[1])}
    out = {'floor': {'decoder': 'x_c (edge interpolation, training-free)', 'metrics': v2.reconstruction_metrics(xc[2][:, 0, :], x_te)},
           'refiner': {'decoder': 's0c refiner on x_c, trained on DS1 train', **info_of(info), 'metrics': v2.reconstruction_metrics(refined[1], x_te)}}
    headline = 'floor' if val['floor'] <= val['refiner'] else 'refiner'
    return {**out, 'decoder_validation_NRMSE_mean': val, 'headline': headline, 'metrics': out[headline]['metrics']}, state


def naive_pair(ctx, aux, src):
    """Three B_naive attackers trained on the attacker side of the DS2 patients, and A1, for one source."""
    t0 = time.time()
    cfg, raw = ctx.cfg, ctx.views(src)
    stats = v3.fit_stats(raw[0], cfg['std_floor'])
    f = [v3.attacker_input(r, stats, 's0c' if src == 's0c' else v3.cut_of(src)) for r in raw]
    y = ctx.labels()
    b, preds, lps, states, _ = v3.train_b(f, y, ctx.split['n'], cfg, ctx.device)
    a1, state = reconstruction(ctx, aux, src)
    if state is not None:
        states['A1'] = state
    result = {'pair': f'{src}-rho0', 's': src, 'n_identities': ctx.split['n'], 'parts': {k: int(len(ctx.split[k])) for k in v3.parts_of(ctx.split)},
              'observed_shape': list(raw[0].shape[1:]), 'B_naive': b, 'A1': a1, 'seconds': round(time.time() - t0, 1)}
    arrays = {'test_rows': ctx.split['test'], 'test_labels': y[2], 'std_mean': stats[0], 'std_std': stats[1],
              **{f'pred_seed{sd}': q for sd, q in zip(cfg['B_seeds'], preds)}, **{f'logprob_seed{sd}': q for sd, q in zip(cfg['B_seeds'], lps)}}
    v3.write_pair(ctx.out, 's0-rho0-base' if src == 's0' else f'{src}-rho0', result, arrays, states)  # File names v3.naive_source reads.
    ctx.log(f"a {src}: Pi={b['Pi']:.4f} CI95=[{b['ci95']['low']:.4f}, {b['ci95']['high']:.4f}] bacc={b['bacc_mean']:.4f} "
            f"A1_NRMSE={a1['metrics']['NRMSE']['mean']:.4f} {result['seconds']} s")
    return result


def composites(ctx):
    """Part b of r5 by the locked runner on the attackers of this run; two texts that describe DS1 are replaced."""
    r = v3.part_b(ctx)
    for row in r['Pi_v3'].values():
        row['naive_from'] = 'this run, trained on DS2'
    r['reading_declared_before_run'] = READING
    write_json(Path(ctx.out)/'part-b-result.json', r)
    return r


def compute(ctx, aux, items, k_values=None, draws=None):
    """Items a, b17, k17 in that order into ctx.out. Returns the aggregated results and the seconds of each stage."""
    seconds, t = {}, time.time()

    def lap(name):
        nonlocal t
        seconds[name], t = round(time.time() - t, 1), time.time()

    out = {'naive': {src: naive_pair(ctx, aux, src) for src in NAIVE}}
    write_json(Path(ctx.out)/'part-a-summary.json', {'Pi_naive': {s: r['B_naive']['Pi'] for s, r in out['naive'].items()}, 'reading_declared_before_run': READING})
    lap('a_train_and_A1')
    out['b'] = composites(ctx)
    lap('a_composites')
    out['d'] = v3.part_d(ctx, k_values=k_values, draws=draws)
    lap('a_k_beat')
    if 'b17' in items:
        targets = b17.Targets(ctx)
        out['path_check'] = b17.path_check(ctx, targets)
        views = b17.source_views(ctx)
        out['b17'] = b17.item_b(ctx, targets, views, ctx.out)
        lap('b17')
        if 'k17' in items:
            out['k17'] = b17.item_k(ctx, targets, views, ctx.out, k_values, draws)
            lap('k17')
    return out, seconds


# ---------- DS1 against DS2 (aggregated files only) ----------

def pi_k_like_ds1(src, entry):
    """Pi_k over the variants DS1 also had: the soft vote of B_naive at s0, s2, s4, s5, s8 is left out."""
    drop = f'{src} B_naive' if src in NO_SOFT_ON_DS1 else None
    return 1 - max(r['Adv_mean'] for r in entry['rows'] if not (r['attacker'] == drop and r['aggregator'] == 'soft'))


def table_side(src, naive_logits, b, d, b17_result, k17, k):
    """Pi, its CI95 and Pi_k of one action from the aggregated results of one data set; None when it was not run."""
    if src in b17.SOURCES:
        if b17_result is None:
            return None
        r = b17_result['Pi_upper'][src]
        entry = None if k17 is None else k17[src]['k'][k]
        return {'Pi': r['Pi_upper'], 'ci95': [r['ci95']['low'], r['ci95']['high']], 'winner': r['winner'], 'bound': b17.BOUND,
                'Pi_k': None if entry is None else entry['Pi_k'], 'Pi_k_variants_of_DS1': None if entry is None else entry['Pi_k']}
    entry = d['s10' if src == 'logits' else src]['k'][k]
    if src == 'logits':
        side = {'Pi': naive_logits['Pi'], 'ci95': [naive_logits['ci95'][e] for e in ('low', 'high')], 'winner': 's10 B_naive'}
    else:
        r = b['Pi_v3'][src]
        side = {'Pi': r['Pi_v3'], 'ci95': [r['ci95']['low'], r['ci95']['high']], 'winner': r['winner']}
    return {**side, 'Pi_k': entry['Pi_k'], 'Pi_k_variants_of_DS1': pi_k_like_ds1(src, entry)}


def comparison(p, results, k):
    """Delta = Pi_DS2 - Pi_DS1 for the 12 rows, both CI95, no threshold. DS1 numbers come from the files the plan binds."""
    one = {name: read_json(ROOT/p['bindings'][f'ds1_{name}']['path']) for name in ('part_b', 'part_d', 'logits', 'b17', 'k17')}
    k, rows = str(k), {}
    for src in TABLE:
        ds1 = table_side(src, one['logits']['B_naive'], one['part_b'], one['part_d']['rows'], one['b17'], one['k17']['rows'], k)
        ds2 = table_side(src, results['naive']['s10']['B_naive'], results['b'], results['d'], results.get('b17'), results.get('k17'), k)
        delta = None if ds2 is None else {'Pi': ds2['Pi'] - ds1['Pi'],
                                          f'Pi_k{k}': None if ds2['Pi_k'] is None else ds2['Pi_k_variants_of_DS1'] - ds1['Pi_k_variants_of_DS1']}
        rows[src] = {'DS1': ds1, 'DS2': ds2, 'delta_DS2_minus_DS1': delta}
    return {'status': 'REPORT_ONLY_NO_THRESHOLD', 'n_identities': {'DS1': one['logits']['n_identities'], 'DS2': results['naive']['s10']['n_identities']},
            'k': int(k), 'note': 'Pi uses Adv normalized by chance, so N = 22 and N = 21 can be compared. Delta of Pi_k uses the variants available on both '
                                 'sides: the v2 trial saved no log-probabilities, so DS1 has no soft vote of B_naive at s0, s2, s4, s5, s8',
            'rows': rows}


# ---------- run ----------

def run(authorization, device='auto'):
    auth = require_authorization(authorization)  # Before any DS2 file, model or output.
    items = [i for i in ITEMS if i in auth['allow_items'] and i != 's10']
    need(items, 'This authorization allows item s10 only; use score_s10_int8_ds2.py')
    out = new_output(auth, 'attack')
    pf, p = preflight(), plan()
    cfg = v3.settings()
    precision = v2.set_precision()
    configure()
    dev = v2.device_of(device)
    rho0 = v2.load_rho(read_json(ROOT/MANIFEST)['rho0'])
    package = ROOT/v2.protocol()['source_bindings']['package_A']['path']
    ref = v3.s0c_reference()
    golden = {'z_s': v2.golden_check(rho0, package, list(range(11))), 's0c': v3.s0c_golden_check(ref, package)}
    aux = load_aux(p)
    out.mkdir(parents=True)  # From here on the attempt counts: a stop leaves its directory and needs a new authorization.
    x, split = load_ds2(p)  # First DS2 array of the run.
    need({'ds2': split_counts(split, len(x)), 'ds1_train': aux_counts(aux.split)} == pf['counts'], 'Split counts differ from preflight')
    write_json(out/'run-identity.json', {
        'authorization_sha256': sha(authorization), 'plan_sha256': sha(ROOT/PLAN), 'plan_manifest_sha256': sha(ROOT/MANIFEST), 'protocol_sha256': v3.PROTOCOL_SHA,
        'source_head': b17.git('rev-parse', 'HEAD').stdout.decode().strip(), 'attempt': auth['attempt'], 'items': items, **v2.environment(dev, precision),
        'golden_check': golden, 's0c_reference_check_DS2_beats': v3.s0c_reference_check(x, ref), 'counts': pf['counts'], 'DS2_opened': True,
        'DS2_files_read': ['test_aux22_X.npy', 'test_aux22_metadata.csv']})
    ctx = v3.Context(model=rho0, x=x, split=split, cfg=cfg, device=dev, out=out, v2dir=out, receipt=None, log=lambda m: print(m, flush=True))
    results, seconds = compute(ctx, aux, items)
    table = comparison(p, results, cfg['k_decision'])
    write_json(out/'comparison-ds1-ds2.json', table)
    final = {'status': 'COMPLETED_REPORT_ONLY', 'approved_by': auth['approved_by'], 'attempt': auth['attempt'], 'items': items, 'seconds': seconds,
             'Pi_DS2': {s: None if r['DS2'] is None else r['DS2']['Pi'] for s, r in table['rows'].items()},
             f"Pi_k{cfg['k_decision']}_DS2": {s: None if r['DS2'] is None else r['DS2']['Pi_k'] for s, r in table['rows'].items()},
             'upper_bound_only': [s for s in b17.SOURCES if 'b17' in items], 'DS2_opened': True}
    write_json(out/'run-result.json', final)  # Written last: marks the run as completed and final.
    return final


# ---------- smoke (synthetic beats) ----------

def smoke(output, device='auto', epochs=2, per=300, per_aux=200, full_k=False):
    """Items a, b17, k17 on synthetic beats of 21 made-up patients, decoders on 18 other made-up records. Without
    --full-k everything is computed twice and every aggregated result must be identical."""
    output = (ROOT/output).resolve()
    need(output.is_relative_to(ROOT/'ml/data') and not output.exists(), 'Smoke output must be a new path under ignored ml/data')
    cfg = {**v3.settings(), 'max_epochs': epochs}
    if not full_k:
        cfg.update(resamples=200, k_resamples=200)
    k_values, draws = (None, None) if full_k else ([1, 5, 10], 20)
    precision = v2.set_precision()
    configure()
    dev = v2.device_of(device)
    rows, x = v2.synthetic_beats(np.random.default_rng(12345), list(range(301, 322)), per)
    rows_aux, x_aux = v2.synthetic_beats(np.random.default_rng(54321), list(range(401, 419)), per_aux)
    split = ds2_split([{**r, 'patient_id': 'P' + r['record_id']} for r in rows])
    aux = SimpleNamespace(x=x_aux, split=aux_split(rows_aux))
    rho0 = v2.load_rho(v2.checkpoint_table(v2.protocol())['rho0'])
    golden = v2.golden_check(rho0, ROOT/v2.protocol()['source_bindings']['package_A']['path'], list(range(11)))
    passes = []
    for name in ('run',) if full_k else ('run', 'rerun'):
        (output/name).mkdir(parents=True)
        ctx = v3.Context(model=rho0, x=x, split=split, cfg=cfg, device=dev, out=output/name, v2dir=output/name, receipt=None, log=lambda m: print(m, flush=True))
        passes.append(compute(ctx, aux, ITEMS[:3], k_values, draws))
    strip = lambda r: json.dumps({**r, 'naive': {s: {k: v for k, v in e.items() if k != 'seconds'} for s, e in r['naive'].items()}}, sort_keys=True)  # noqa: E731
    need(len({strip(r) for r, _ in passes}) == 1, 'Smoke rerun differs')
    r, seconds = passes[0]
    result = {'status': 'SMOKE_PASS_RANDOM_DATA_NOT_MITDB', 'epochs': epochs, 'counts': {'ds2': split_counts(split, len(x)), 'ds1_train': aux_counts(aux.split)},
              **v2.environment(dev, precision), 'golden_check': golden, 'rerun_identical': None if full_k else True, 'path_check': r['path_check'],
              'epochs_run': {s: {'B': [q['epochs_run'] for q in e['B_naive']['seeds']], 'A1': e['A1'].get('epochs_run') or e['A1'].get('refiner', {}).get('epochs_run'),
                                 'seconds': e['seconds']} for s, e in r['naive'].items()},
              'seconds': seconds, 'Pi_random_data': {s: q['Pi_v3'] for s, q in r['b']['Pi_v3'].items()}}
    write_json(output/'smoke-result.json', result)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['prepare', 'preflight', 'smoke', 'run'])
    p.add_argument('--authorization', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--device', default='auto')
    p.add_argument('--epochs', type=int, default=2)
    p.add_argument('--per', type=int, default=300)
    p.add_argument('--per-aux', type=int, default=200)
    p.add_argument('--full-k', action='store_true')
    a = p.parse_args()
    if a.mode == 'prepare':
        print('PLAN_MANIFEST', prepare())
    elif a.mode == 'preflight':
        print(json.dumps(preflight(), indent=2))
    elif a.mode == 'smoke':
        print(json.dumps(smoke(a.output, a.device, a.epochs, a.per, a.per_aux, a.full_k), indent=2))
    else:
        print(json.dumps(run(a.authorization, a.device), indent=2))


if __name__ == '__main__':
    main()
