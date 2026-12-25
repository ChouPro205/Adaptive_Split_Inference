"""Check and score the DPU prediction files of SV2 against the CPU round of SV3: DS1 validation dry run or DS2 round.

Written on 2026-12-08, before any DPU file was received, for SV1's message of 2026-12-08 (C5, C6, C7): SV2 runs the
11 DPU paths (dpu_s0 ... dpu_s9, dpu_s0c) on DS1 validation with the script that will run DS2; SV3 checks rows, order
and completeness and compares with int8_sN and s0c of the CPU dry run of 2026-12-03. On DS2 (`--mode ds2`) the same
checks and numbers are SV3's cross-check of SV2's T4 tiers.

Blocking conditions (SV1, C5), per file; the script exits 1 if any fails:
- the file is present and is UTF-8 CSV with the columns row_index, record_id, patient_id, r_peak_sample, true_class,
  predicted_class, logit_N, logit_S, logit_V, logit_F, logit_Q; dpu_s0c also has xc_match;
- exactly as many rows as the CPU round (9,523 on DS1 validation, 49,687 on DS2);
- row k has the identity (row_index, record_id, patient_id, r_peak_sample, true_class) of row k of fp32_A of the CPU round;
- 0 error rows. A row is an error row if a field is missing or extra, predicted_class is not an integer 0-4, a logit is
  not a finite number, predicted_class is not the first argmax of the five logits (the format sent to SV2 on
  2026-12-07, point 4), or xc_match is not 0 or 1;
- if a SHA256SUMS file of SV2 is given: every file is listed and its SHA-256 matches.

Reported only, never blocking (SV1, C5 and C7):
- `score` of evaluate_ds2_quality_v2.py (sha256 pinned below) with the excluded record of the round ('118' on DS1
  validation, '202' on DS2): macro-F1, patient bootstrap CI95 and the 19/20 gate, for both rows;
- tier 1 of T4: 200 x (correct_ref - correct_dpu) < N on the main row; tier 2: one-sided drop of more than 0.02 in Se or
  +P of S or V on the main row. ref is fp32_A for dpu_sN and the CPU s0c path (FP32 on the same x_c) for dpu_s0c;
- label agreement and logit error by row against int8_sN (dpu_sN) or s0c (dpu_s0c), and against fp32_A;
- dpu_s0c: beats with xc_match = 0. G5 v2 section 14.1: the main macro-F1 leaves them out; the secondary one counts
  them wrong as a false negative of the true class (predicted as Q, outside the four classes of the main metric; a
  mismatched beat of true class Q is listed apart because it cannot be made a false negative of Q in a 5 x 5 confusion
  without adding a false positive to N, S, V or F). Tiers 1 and 2 of dpu_s0c count these beats as wrong.

Never opens a DS2 input array; on DS2 it reads only the output files of the CPU round and of SV2.
"""
from __future__ import annotations

import evaluate_ds2_quality_v2 as q  # noqa: I001  (locked scorer; imports torch and the attack modules first)

import argparse  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from week3_common import need, read_json, sha, write_json  # noqa: E402

SCORER_SHA = '013b86eb4278cd6e68409cd879b5fb6b7538b8af4137d065002fa92830ffc124'
PATHS = [f'dpu_s{s}' for s in range(10)] + ['dpu_s0c']
COMPARATOR = {**{f'dpu_s{s}': f'int8_s{s}' for s in range(10)}, 'dpu_s0c': 's0c'}
TIER_REFERENCE = {**{f'dpu_s{s}': 'fp32_A' for s in range(10)}, 'dpu_s0c': 's0c'}
LOGITS = ['logit_N', 'logit_S', 'logit_V', 'logit_F', 'logit_Q']
IDENTITY = ['row_index', 'record_id', 'patient_id', 'r_peak_sample', 'true_class']
REQUIRED = IDENTITY + ['predicted_class'] + LOGITS
TIER2_KEYS = ('Se_S', 'P_S', 'Se_V', 'P_V')
TIER2_DROP = 0.02
FIRST = 20  # row indices listed per problem
PROFILES = {
    'val': {'reference': 'ml/data/ds2q-v2-dryrun-20261203', 'rows': 9523, 'main_rows': 7246, 'excluded': '118',
            'row_names': ['validation_without_118', 'validation_all'],
            'pins': {'predictions.csv': 'd662cca53d12901803c2ca095dcb0c450c566df5f0ee3f626caa62c8854fa787',
                     'summary.json': '869c12bfd8a492773de1b9ca070d4762448d11e36d199d57f7c17157d34ba789'}},
    'ds2': {'reference': q.DS2_OUTPUT, 'rows': 49687, 'main_rows': 47552, 'excluded': '202',
            'row_names': ['test_main', 'test_aux22'], 'pins': None},
}


def identity(r):
    return (int(r['row_index']), r['record_id'], r['patient_id'], int(r['r_peak_sample']), int(r['true_class']))


def load_reference(profile, root, expect_summary_sha=None):
    """CPU round outputs: pinned (DS1 validation) or bound by summary.json and an optional summary SHA (DS2)."""
    ref = Path(root)/profile['reference']
    files = {n: ref/n for n in ('predictions.csv', 'summary.json')}
    need(all(p.is_file() for p in files.values()), f'CPU round outputs missing in {ref}')
    shas = {n: sha(p) for n, p in files.items()}
    if profile['pins'] is not None:
        need(shas == profile['pins'], 'CPU round outputs differ from the pinned dry run of 2026-12-03')
    if expect_summary_sha is not None:
        need(shas['summary.json'] == expect_summary_sha, 'summary.json differs from the expected SHA-256')
    s = read_json(files['summary.json'])
    need(s.get('rows') == profile['row_names'] and s.get('excluded_record_for_first_row') == profile['excluded'],
         'summary.json rows or excluded record differ from the profile')
    if profile['pins'] is None:
        need(s.get('files_sha256', {}).get('predictions.csv') == shas['predictions.csv'],
             'predictions.csv differs from the SHA-256 in summary.json')
        need(s.get('test_main_equals_aux22_without_202') is True, 'summary.json is not the DS2 round summary')
    by_path = {}
    with files['predictions.csv'].open(encoding='utf-8', newline='') as f:
        for r in csv.DictReader(f):
            by_path.setdefault(r['path'], []).append(r)
    needed = ['fp32_A', *sorted(set(COMPARATOR.values()))]
    need(all(len(by_path.get(p, [])) == profile['rows'] for p in needed), 'CPU round paths or row counts differ')
    ids = [identity(r) for r in by_path['fp32_A']]
    need(all([identity(r) for r in by_path[p]] == ids for p in needed), 'CPU round paths are not in one row order')
    need(sum(i[1] != profile['excluded'] for i in ids) == profile['main_rows'], 'Main row size differs from the profile')
    return {'dir': ref, 'sha256': shas, 'summary': s, 'ids': ids,
            'rows': [{'record_id': r['record_id'], 'patient_id': r['patient_id']} for r in by_path['fp32_A']],
            'y': np.array([i[4] for i in ids]),
            'pred': {p: np.array([int(r['predicted_class']) for r in by_path[p]]) for p in needed},
            'logits': {p: np.array([[float(r[c]) for c in LOGITS] for r in by_path[p]]) for p in needed}}


def read_sha256sums(path):
    out = {}
    for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            out[Path(name.lstrip('*').strip()).name] = digest.lower()
    return out


def read_dpu(path, name, ids):
    """Parse one DPU file; returns the blocking checks, problems by row and, if aligned, predictions and logits."""
    raw = path.read_bytes()
    info = {'sha256': sha(path), 'bytes': len(raw), 'bom': raw.startswith(b'\xef\xbb\xbf'), 'crlf': b'\r\n' in raw}
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return info, {'utf8': False}, {}, None
    reader = csv.DictReader(io.StringIO(text, newline=''))
    header = reader.fieldnames or []
    columns = REQUIRED + (['xc_match'] if name == 'dpu_s0c' else [])
    missing = [c for c in columns if c not in header]
    info['columns'] = header
    info['extra_columns'] = [c for c in header if c not in columns]
    rows = list(reader)
    info['rows'] = len(rows)
    checks = {'utf8': True, 'columns': not missing, 'rows': len(rows) == len(ids)}
    problems = {'missing_columns': missing, 'order': [], 'error_rows': {}}
    if missing:
        return info, checks, problems, None
    pred, logits, xc = [], [], []
    for k, r in enumerate(rows):
        reasons = []
        if None in r or any(v is None for v in r.values()):
            reasons.append('field count differs from header')
        try:
            if k >= len(ids) or identity(r) != ids[k]:
                problems['order'].append(k)
        except (TypeError, ValueError):
            reasons.append('identity not parseable')
            problems['order'].append(k)
        p = None
        try:
            p = int(r['predicted_class'])
            if not 0 <= p <= 4:
                reasons.append('predicted_class outside 0-4')
        except (TypeError, ValueError):
            reasons.append('predicted_class not an integer')
        v = None
        try:
            v = [float(r[c]) for c in LOGITS]
            if not all(math.isfinite(a) for a in v):
                reasons.append('non-finite logit')
            elif p is not None and int(np.argmax(v)) != p:
                reasons.append('predicted_class is not the first argmax of the logits')
        except (TypeError, ValueError):
            reasons.append('logit not a number')
        if name == 'dpu_s0c':
            if r.get('xc_match') not in ('0', '1'):
                reasons.append('xc_match not 0 or 1')
            xc.append(r.get('xc_match') == '1')
        if reasons:
            problems['error_rows'][k] = reasons
        pred.append(p if p is not None else -1)
        logits.append(v if v is not None and len(v) == 5 else [math.nan]*5)
    checks['order'] = checks['rows'] and not problems['order']
    checks['error_rows'] = not problems['error_rows']
    if name == 'dpu_s0c':
        checks['xc_match_column'] = True
    aligned = checks['rows'] and checks['order'] and checks['error_rows']
    data = {'pred': np.array(pred), 'logits': np.array(logits), 'xc_match': np.array(xc, bool)} if aligned else None
    return info, checks, problems, data


def correct(y, pred, mask):
    return int((y[mask] == pred[mask]).sum())


def report(name, data, ref, profile, path):
    """Numbers that are reported only: score, T4 tiers, agreement, logit error, S0c x_c mismatches."""
    y, rows, excluded, names = ref['y'], ref['rows'], profile['excluded'], profile['row_names']
    main = np.array([r['record_id'] != excluded for r in rows])
    threshold = Fraction(ref['summary']['gate']['threshold_exact'])
    pred = data['pred']
    out = {'score': q.score(path, ref['dir']/'summary.json', name, excluded)}
    if name == 'dpu_s0c':
        bad = ~data['xc_match']
        out['xc_mismatch'] = {'beats': int(bad.sum()), 'row_index': [int(k) for k in np.flatnonzero(bad)[:FIRST]],
                              'true_class_Q': int((bad & (y == 4)).sum())}
        if bad.any():
            keep = ~bad
            primary = q.rows_report(y[keep], pred[keep], [r for r, k in zip(rows, keep) if k], excluded, names)
            wrong = pred.copy()
            wrong[bad & (y != 4)] = 4
            secondary = q.rows_report(y, wrong, rows, excluded, names)
            out['section_14_1'] = {
                'main_without_mismatched': primary, 'secondary_mismatched_as_wrong': secondary,
                'gate_main_without_mismatched': Fraction(primary[names[0]]['macro_f1_NSVF_fixed4_exact']) >= threshold}
        pred = pred.copy()
        pred[bad] = np.where(y[bad] == 4, 0, 4)  # counted wrong in the tiers
    tier_ref = TIER_REFERENCE[name]
    c_ref, c_dpu, n = correct(y, ref['pred'][tier_ref], main), correct(y, pred, main), int(main.sum())
    out['tier1'] = {'reference': tier_ref, 'row': names[0], 'N': n, 'correct_reference': c_ref, 'correct_dpu': c_dpu,
                    'difference': c_ref - c_dpu, 'max_difference': (n - 1)//200, 'passes': 200*(c_ref - c_dpu) < n}
    m_ref, m_dpu = q.metrics(y[main], ref['pred'][tier_ref][main]), q.metrics(y[main], pred[main])
    drops = {k: m_ref[k] - m_dpu[k] for k in TIER2_KEYS}
    out['tier2'] = {'reference': tier_ref, 'row': names[0], 'reference_values': {k: m_ref[k] for k in TIER2_KEYS},
                    'dpu_values': {k: m_dpu[k] for k in TIER2_KEYS}, 'drop': drops,
                    'warnings': [k for k, d in drops.items() if d > TIER2_DROP]}
    out['agreement'] = {}
    for other in dict.fromkeys([COMPARATOR[name], 'fp32_A']):
        same = data['pred'] == ref['pred'][other]
        err = np.abs(data['logits'] - ref['logits'][other])
        out['agreement'][other] = {
            'labels_equal_all': int(same.sum()), 'labels_equal_main': int(same[main].sum()),
            'rate_all': float(same.mean()), 'rate_main': float(same[main].mean()),
            'differing_row_index': [int(k) for k in np.flatnonzero(~same)[:FIRST]],
            'logit_abs_error': {'max': float(err.max()), 'mean': float(err.mean())}}
    return out


def check(dpu_dir, mode='val', root=q.ROOT, sha256sums=None, expect_summary_sha=None, profile=None):
    need(sha(Path(q.__file__)) == SCORER_SHA, 'evaluate_ds2_quality_v2.py differs from the locked scorer')
    profile = profile or PROFILES[mode]
    ref = load_reference(profile, root, expect_summary_sha)
    sums = read_sha256sums(sha256sums) if sha256sums else None
    files, failures, numbers = {}, [], {}
    for name in PATHS:
        path = Path(dpu_dir)/f'{name}.csv'
        if not path.is_file():
            files[name] = {'checks': {'present': False}}
            failures.append(f'{name}: file missing')
            continue
        info, checks, problems, data = read_dpu(path, name, ref['ids'])
        checks = {'present': True, **checks}
        if sums is not None:
            checks['sha256sums'] = sums.get(path.name) == info['sha256']
        for k, ok in checks.items():
            if not ok:
                failures.append(f'{name}: {k}')
        listed = dict(list(problems.get('error_rows', {}).items())[:FIRST])
        files[name] = {**info, 'checks': checks,
                       'problems': {'missing_columns': problems.get('missing_columns', []),
                                    'order_rows': len(problems.get('order', [])),
                                    'order_first_row_index': problems.get('order', [])[:FIRST],
                                    'error_rows': len(problems.get('error_rows', {})),
                                    'error_rows_first': {str(k): v for k, v in listed.items()}}}
        if data is not None:
            numbers[name] = report(name, data, ref, profile, path)
    return {'schema': 'asi-dpu-prediction-check/1', 'mode': mode,
            'checker_sha256': sha(Path(__file__)), 'scorer': {'path': 'ml/scripts/evaluate_ds2_quality_v2.py', 'sha256': SCORER_SHA},
            'cpu_round': {'dir': profile['reference'], 'sha256': ref['sha256'], 'rows': profile['rows'],
                          'main_rows': profile['main_rows'], 'excluded': profile['excluded'], 'row_names': profile['row_names']},
            'dpu_dir_name': Path(dpu_dir).name, 'sha256sums': sums is not None,
            'conditions': {'met': not failures, 'failures': failures,
                           'rule': 'SV1 2026-12-08 C5: every file present, rows and order of fp32_A, 0 error rows, '
                                   'xc_match on dpu_s0c (and SHA256SUMS if given)'},
            'files': files, 'reported_only': numbers}


def standin(output, mode='val', root=q.ROOT, profile=None):
    """Rehearsal only: write the CPU int8_sN and s0c paths in the DPU file format (xc_match = 1), with SHA256SUMS."""
    profile = profile or PROFILES[mode]
    ref = load_reference(profile, root)
    output = Path(output)
    need(not output.exists(), 'Stand-in output exists')
    output.mkdir(parents=True)
    with (Path(root)/profile['reference']/'predictions.csv').open(encoding='utf-8', newline='') as f:
        by_path = {}
        for r in csv.DictReader(f):
            by_path.setdefault(r['path'], []).append(r)
    lines = []
    for name in PATHS:
        columns = REQUIRED + (['xc_match'] if name == 'dpu_s0c' else [])
        buf = io.StringIO(newline='')
        w = csv.writer(buf, lineterminator='\n')
        w.writerow(columns)
        for r in by_path[COMPARATOR[name]]:
            w.writerow([r[c] for c in REQUIRED] + (['1'] if name == 'dpu_s0c' else []))
        (output/f'{name}.csv').write_bytes(buf.getvalue().encode('utf-8'))
        lines.append(f"{sha(output/f'{name}.csv')}  {name}.csv")
    (output/'SHA256SUMS.txt').write_bytes(('\n'.join(lines) + '\n').encode('utf-8'))
    return {'standin': str(output), 'files': len(PATHS), 'source': 'CPU paths int8_s0..int8_s9 and s0c of the round'}


def summary_lines(result):
    yield f"conditions met: {result['conditions']['met']}"
    for f in result['conditions']['failures']:
        yield f'  FAIL {f}'
    for name, n in result['reported_only'].items():
        sc = n['score']['rows']
        main, all_ = result['cpu_round']['row_names']
        agree = n['agreement'][COMPARATOR[name]]
        t1 = n['tier1']
        yield (f"{name}: macro-F1 {sc[main]['macro_f1_NSVF_fixed4']:.4f} ({main}), {sc[all_]['macro_f1_NSVF_fixed4']:.4f} ({all_}); "
               f"gate {n['score']['gate']['passes']}; tier1 diff {t1['difference']} <= {t1['max_difference']} {t1['passes']}; "
               f"tier2 warnings {n['tier2']['warnings']}; labels = {COMPARATOR[name]} {agree['rate_all']:.4%}, "
               f"max |logit error| {agree['logit_abs_error']['max']:.4g}"
               + (f"; xc mismatches {n['xc_mismatch']['beats']}" if 'xc_mismatch' in n else ''))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('command', choices=['check', 'standin'])
    p.add_argument('--mode', choices=sorted(PROFILES), default='val')
    p.add_argument('--dpu-dir', type=Path, help='directory with dpu_s0.csv ... dpu_s9.csv and dpu_s0c.csv')
    p.add_argument('--sha256sums', type=Path, help="SV2's SHA256SUMS of the 11 files")
    p.add_argument('--expect-summary-sha256', help='DS2: SHA-256 of summary.json of the CPU round (receipt)')
    p.add_argument('--output', type=Path, help='new JSON report (check) or new directory (standin)')
    a = p.parse_args()
    need(a.output is not None and not a.output.exists(), '--output must be a new path')
    if a.command == 'standin':
        print(json.dumps(standin(a.output, a.mode), indent=2))
        return 0
    need(a.dpu_dir is not None and a.dpu_dir.is_dir(), 'check needs --dpu-dir')
    result = check(a.dpu_dir, a.mode, sha256sums=a.sha256sums, expect_summary_sha=a.expect_summary_sha256)
    write_json(a.output, result)
    print('\n'.join(summary_lines(result)))
    return 0 if result['conditions']['met'] else 1


if __name__ == '__main__':
    sys.exit(main())
