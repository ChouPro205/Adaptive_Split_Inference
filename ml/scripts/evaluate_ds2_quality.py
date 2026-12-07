"""DS2 quality round (H12, 2026-12-10): one CPU pass over DS2 for every quality number the project reports.

Paths, all on CPU:
- fp32: the three locked C5 checkpoints (protocol v4 ds2_report rows), deployment checkpoint A first;
- int8_s0 ... int8_s9: checkpoint A, FP32 head, INT8 activation with one FP16 scale per channel (registry v2), FP32 tail;
- s0c: checkpoint A on the S0c v1 beat the edge reconstructs (46 bins, INT8 + FP16 scale, interpolation to 360).

For every path and both rows (test_main = DS2 without record 202, the main row; test_aux22 = all 22 records):
accuracy, macro-F1 over N, S, V, F (main metric) and over N, S, V, F, Q, Se and +P of S and V, and a 95 % patient
bootstrap interval of the macro-F1 over N, S, V, F. The DS2 gate of every checkpoint-A path is
macro-F1_DS2(path) >= 19/20 x macro-F1_DS2(A, FP32) on test_main, compared as exact fractions (TC3; attack protocol r5).

`dry-run` runs the same code on DS1 validation, never opens a DS2 file, and checks the FP32 confusions of the three
checkpoints against the lock and the FP32 and S0c confusions of checkpoint A against the week 11 codec probe on main.
`ds2` refuses to start without an authorization that binds the checkpoint lock, the edge xmodel lock, the S0c reference,
SV1's review and this script, writes to one fixed path, and refuses if any DS2 output already exists.
`score` applies the same metrics, interval and gate to an external prediction file (for example the DPU path of SV2).
"""
from __future__ import annotations

import attack_m1_v3 as v3  # noqa: I001  (imports attack_m1_v2, which sets CUBLAS_WORKSPACE_CONFIG first)

import argparse  # noqa: E402
import csv  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402

import evaluate_m1_v4_ds2 as base  # noqa: E402
import package_m1_v4_a as pkg  # noqa: E402
from m1_metrics_v4 import confusion  # noqa: E402
from quantization import dequantize_per_channel, from_ncl, quantize_per_channel, to_ncl  # noqa: E402
from week3_common import need, read_json, sha, text, write_json  # noqa: E402
from week3_sv2_common import wrappers  # noqa: E402

ROOT = pkg.ROOT
DS2_OUTPUT = 'ml/data/ds2-m1-quality'
OTHER_DS2_OUTPUTS = [base.DS2_OUTPUT]  # The v4 FP32-only DS2 mode is replaced by this round and must never have run.
PACKAGE = 'ml/data/package-a/m1-v4-package-a-20261105-v1'
CODEC_PROBE = 'results/week11/device/analysis/compression-20261120/codec_results.json'
CODEC_PROBE_SHA = '65185afe4be3b0db73eee5b16510dba478fccbd9cfbc2e80bb48390729c0ea7b'
AUTH_TYPE = 'M1_DS2_QUALITY_AUTHORIZATION'
GATE = Fraction(19, 20)
BOOT_RESAMPLES = 2000
BOOT_SEED = 20261210
SPLITS = range(10)
FIELDS = ['path', 'seed', 'role', 'row_index', 'record_id', 'patient_id', 'r_peak_sample', 'original_symbol',
          'true_class', 'predicted_class', 'logit_N', 'logit_S', 'logit_V', 'logit_F', 'logit_Q']


# ---------- metrics ----------

def macro_f1_exact(c, classes=4):
    """Exact macro-F1 over the first `classes` classes of a 5 x 5 confusion; F1 = 2 TP / (support + predicted), 0 if empty."""
    c = np.asarray(c, dtype=np.int64)
    support, predicted, tp = c.sum(1), c.sum(0), c.diagonal()
    f = [Fraction(2*int(tp[i]), int(support[i] + predicted[i])) if support[i] + predicted[i] else Fraction(0) for i in range(classes)]
    return sum(f, Fraction(0))/classes


def metrics(y, pred):
    c = confusion(y, pred)
    support, predicted, tp = c.sum(1), c.sum(0), c.diagonal()
    rate = lambda a, b: float(a/b) if b else 0.0  # noqa: E731
    f4, f5 = macro_f1_exact(c, 4), macro_f1_exact(c, 5)
    return {'confusion_matrix': c.tolist(), 'samples': int(c.sum()), 'accuracy': rate(tp.sum(), c.sum()),
            'macro_f1_NSVF_fixed4': float(f4), 'macro_f1_NSVF_fixed4_exact': str(f4),
            'macro_f1_NSVFQ_fixed5': float(f5), 'Se_S': rate(tp[1], support[1]), 'P_S': rate(tp[1], predicted[1]),
            'Se_V': rate(tp[2], support[2]), 'P_V': rate(tp[2], predicted[2]), 'Q_beats': int(support[4])}


def patient_bootstrap(y, pred, patients, resamples=BOOT_RESAMPLES, seed=BOOT_SEED):
    """95 % percentile interval of the fixed4 macro-F1: patients drawn with replacement, confusions summed."""
    patients = np.asarray(patients)
    ids = sorted(set(patients.tolist()))
    per = np.stack([confusion(y[patients == p], pred[patients == p]) for p in ids])
    rng = np.random.default_rng(np.random.SeedSequence([seed, len(ids)]))
    values = np.empty(resamples)
    for b in range(resamples):
        values[b] = float(macro_f1_exact(per[rng.integers(0, len(ids), len(ids))].sum(0)))
    low, high = np.quantile(values, [0.025, 0.975], method='linear')
    return {'method': 'patient bootstrap, percentile', 'resamples': resamples, 'seed': seed, 'patients': len(ids),
            'low': float(low), 'high': float(high)}


def rows_report(y, pred, rows, excluded, names):
    keep = np.array([r['record_id'] != excluded for r in rows])
    need(keep.any() and not keep.all(), 'Excluded record must split the rows')
    patients = np.array([r['patient_id'] for r in rows])
    out = {}
    for name, mask in ((names[0], keep), (names[1], np.ones(len(rows), bool))):
        m = metrics(y[mask], pred[mask])
        m['macro_f1_NSVF_fixed4_ci95'] = patient_bootstrap(y[mask], pred[mask], patients[mask])
        out[name] = m
    need((np.array(out[names[0]]['confusion_matrix']) + confusion(y[~keep], pred[~keep]) == np.array(out[names[1]]['confusion_matrix'])).all(),
         'Row confusions are not one partition')
    return out


def gate(paths, reference='fp32_A', row='test_main'):
    """19/20 x macro-F1(A, FP32) on the main row, exact; every other path of checkpoint A passes or fails."""
    denominator = Fraction(paths[reference]['rows'][row]['macro_f1_NSVF_fixed4_exact'])
    threshold = GATE*denominator
    return {'rule': 'macro_f1_NSVF_fixed4(path) >= 19/20 x macro_f1_NSVF_fixed4(A, FP32), exact fractions, row ' + row,
            'reference_path': reference, 'reference_exact': str(denominator), 'threshold_exact': str(threshold),
            'threshold': float(threshold),
            'passes': {p: Fraction(v['rows'][row]['macro_f1_NSVF_fixed4_exact']) >= threshold for p, v in paths.items() if p != reference}}


# ---------- prediction paths ----------

def logits_fp32(model, x):
    return base.predict(model, x, torch.device('cpu'))


def logits_int8(model, x, s, batch=base.BATCH):
    """FP32 head to z_s, registry v2 INT8 + FP16 per channel, dequantized, FP32 tail."""
    _, tail = wrappers(model, s)
    q, scale = quantize_per_channel(to_ncl(v3.v2.head_output(model, x, s), s))
    z = from_ncl(dequantize_per_channel(q, scale), s)
    out = []
    with torch.no_grad():
        for i in range(0, len(z), batch):
            out.append(tail(torch.from_numpy(np.ascontiguousarray(z[i:i+batch]))).float().numpy().copy())
    out = np.concatenate(out)
    need(out.shape == (len(x), 5) and bool(np.isfinite(out).all()), f'int8_s{s} logits differ from contract')
    return out


def s0c_beats(x):
    return v3.s0c_transmit(v3.reduce46(np.ascontiguousarray(x, dtype=np.float32)))['xc']


def logits_s0c(model, x):
    return logits_fp32(model, s0c_beats(x))


def prediction_rows(path, seed, role, logits, y, rows):
    pred = logits.argmax(1)
    return [[path, seed, role, i, r['record_id'], r['patient_id'], r['r_peak_sample'], r['original_symbol'], int(y[i]), int(pred[i]),
             *[repr(float(v)) for v in logits[i]]] for i, r in enumerate(rows)]


# ---------- one pass ----------

def evaluate(split, excluded, names, output, check=None, package=PACKAGE):
    base.configure('cpu')
    lock, entries = base.checkpoints()
    x, y, rows = base.read_split(split)
    s0c_check = v3.s0c_golden_check(v3.s0c_reference(), ROOT/package)
    s0c_all = v3.s0c_reference_check(x, v3.s0c_reference())
    output.mkdir(parents=True)
    paths, table = {}, []

    def add(name, entry, logits):
        result = rows_report(y, logits.argmax(1), rows, excluded, names)
        paths[name] = {'seed': entry['seed'], 'role': entry['role'], 'checkpoint_sha256': entry['sha256'], 'rows': result}
        table.extend(prediction_rows(name, entry['seed'], entry['role'], logits, y, rows))

    for entry, config in entries:
        model = pkg.load_model(entry, config)
        add('fp32_A' if entry['role'] == 'deployment' else f"fp32_seed{entry['seed']}", entry, logits_fp32(model, x))
        if entry['role'] == 'deployment':
            deployment = (entry, model)
    entry, model = deployment
    for s in SPLITS:
        add(f'int8_s{s}', entry, logits_int8(model, x, s))
    add('s0c', entry, logits_s0c(model, x))
    if check is not None:
        check(paths)
    out = io.StringIO(newline='')
    w = csv.writer(out, lineterminator='\n')
    w.writerow(FIELDS)
    w.writerows(table)
    text(output/'predictions.csv', out.getvalue())
    summary = {'split_read': split, 'rows': names, 'excluded_record_for_first_row': excluded,
               'checkpoint_lock_sha256': pkg.LOCK_SHA, 'script_sha256': sha(Path(__file__)),
               'environment': {'device': 'cpu', 'torch': torch.__version__, 'python': sys.version.split()[0], 'threads': 1,
                               'deterministic': True, 'batch_size': base.BATCH},
               's0c_checks': {'golden': s0c_check, 'every_beat': s0c_all},
               'paths': paths, 'gate': gate({p: v for p, v in paths.items() if not p.startswith('fp32_seed')}, row=names[0]),
               'fp32_three_checkpoints': {n: paths[n]['rows'] for n in paths if n.startswith('fp32')},
               'notes': ['The DPU path is run by SV2 in the same round and scored with `score` against this summary',
                         'Sample SD over the three FP32 checkpoints is descriptive; the interval is the patient bootstrap'],
               'files_sha256': {'predictions.csv': sha(output/'predictions.csv')}}
    write_json(output/'summary.json', summary)
    return summary


def dry_run(output, package=PACKAGE):
    output = Path(output).resolve()
    need(output.is_relative_to(ROOT/'ml/data') and not output.exists(), 'Output must be a new path under ignored ml/data')
    lock = read_json(ROOT/pkg.LOCK)
    analysis = read_json(ROOT/lock['bindings']['analyze_stdout']['path'])
    config = next(c for c in analysis['configurations'] if c['configuration'] == lock['selection']['configuration'])
    expected = {s['seed']: s['validation']['confusion_matrix'] for s in config['seeds']}
    need(sha(ROOT/CODEC_PROBE) == CODEC_PROBE_SHA, 'Week 11 codec probe differs from the pinned file')
    probe = read_json(ROOT/CODEC_PROBE)
    need(probe['records'] == ['118', '119', '205', '223'], 'Codec probe was not run on the DS1 validation records')

    def check(paths):
        for name, p in paths.items():
            if name.startswith('fp32'):
                need(p['rows']['validation_all']['confusion_matrix'] == expected[p['seed']], f'{name}: validation confusion differs from lock')
        need(paths['fp32_A']['rows']['validation_all']['confusion_matrix'] == probe['methods']['fp32']['confusion'],
             'fp32_A differs from the codec probe')
        need(paths['s0c']['rows']['validation_all']['confusion_matrix'] == probe['methods']['s0_rice_46']['confusion'],
             's0c differs from the codec probe s0_rice_46')

    summary = evaluate('val', base.DRY_RUN_EXCLUDED, [f'validation_without_{base.DRY_RUN_EXCLUDED}', 'validation_all'], output, check, package)
    summary['dry_run'] = {'status': 'VALIDATION_REPRODUCED_FP32_3_CHECKPOINTS_AND_S0C', 'DS2_opened': False,
                          'codec_probe': {'path': CODEC_PROBE, 'sha256': CODEC_PROBE_SHA}}
    write_json(output/'summary.json', summary)
    return summary['dry_run']


def require_authorization(path):
    need(path is not None and Path(path).is_file(), 'DS2 needs an external authorization file; none given')
    a = read_json(path)
    hexsha = lambda v: isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) is not None  # noqa: E731
    s0c_ref = v3.protocol()['source_bindings']['s0c_definition']['reference']['sha256']
    need(a.get('type') == AUTH_TYPE and a.get('checkpoint_lock_sha256') == pkg.LOCK_SHA and a.get('script_sha256') == sha(Path(__file__))
         and a.get('s0c_reference_sha256') == s0c_ref and hexsha(a.get('xmodel_lock_sha256')) and hexsha(a.get('review_evidence_sha256'))
         and a.get('device') == 'cpu' and bool(a.get('approved_by')),
         'Authorization does not bind the checkpoint lock, S0c reference, xmodel lock, review, CPU and this script')
    return a


def refuse_if_opened(outputs):
    for o in outputs:
        need(not (ROOT/o).exists(), f'DS2 output exists ({o}): DS2 is evaluated once')


def ds2(authorization, package=PACKAGE):
    a = require_authorization(authorization)  # Before any DS2 path is touched.
    refuse_if_opened([DS2_OUTPUT, *OTHER_DS2_OUTPUTS])
    main_x, main_y, main_rows = base.read_split('test_main')
    summary = evaluate('test_aux22', base.EXCLUDED_FROM_MAIN, ['test_main', 'test_aux22'], (ROOT/DS2_OUTPUT).resolve(), None, package)
    x, y, rows = base.read_split('test_aux22')
    keep = np.array([r['record_id'] != base.EXCLUDED_FROM_MAIN for r in rows])
    need(np.array_equal(x[keep], main_x) and np.array_equal(y[keep], main_y) and [r for r, k in zip(rows, keep) if k] == main_rows,
         'test_main is not test_aux22 without record 202')
    summary['test_main_equals_aux22_without_202'] = True
    summary['authorization_sha256'] = sha(Path(authorization))
    write_json(ROOT/DS2_OUTPUT/'summary.json', summary)
    return {'status': 'DS2_QUALITY_EVALUATED_ONCE', 'output': DS2_OUTPUT}


def score(predictions, summary_path, name, excluded=base.EXCLUDED_FROM_MAIN):
    """External predictions (columns record_id, patient_id, true_class, predicted_class), same rows, metrics and gate."""
    s = read_json(summary_path)
    with Path(predictions).open(encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f))
    need(rows and {'record_id', 'patient_id', 'true_class', 'predicted_class'} <= set(rows[0]), 'Prediction columns differ')
    y = np.array([int(r['true_class']) for r in rows])
    pred = np.array([int(r['predicted_class']) for r in rows])
    reference = [r for r in csv.DictReader(io.StringIO((Path(summary_path).parent/'predictions.csv').read_text(encoding='utf-8')))
                 if r['path'] == 'fp32_A']
    need([(r['record_id'], r['true_class']) for r in rows] == [(r['record_id'], r['true_class']) for r in reference],
         'External rows are not the rows of the round in the same order')
    result = rows_report(y, pred, rows, excluded, s['rows'])
    threshold = Fraction(s['gate']['threshold_exact'])
    return {'path': name, 'predictions_sha256': sha(Path(predictions)), 'summary_sha256': sha(Path(summary_path)), 'rows': result,
            'gate': {'threshold_exact': str(threshold),
                     'passes': Fraction(result[s['rows'][0]]['macro_f1_NSVF_fixed4_exact']) >= threshold}}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('mode', choices=['dry-run', 'ds2', 'score'])
    p.add_argument('--output', type=Path)
    p.add_argument('--authorization', type=Path)
    p.add_argument('--package', default=PACKAGE)
    p.add_argument('--predictions', type=Path)
    p.add_argument('--summary', type=Path)
    p.add_argument('--name')
    a = p.parse_args()
    if a.mode == 'dry-run':
        need(a.output is not None, 'dry-run needs --output')
        print(json.dumps(dry_run(a.output, a.package), indent=2))
    elif a.mode == 'ds2':
        print(json.dumps(ds2(a.authorization, a.package), indent=2))
    else:
        need(a.predictions and a.summary and a.name, 'score needs --predictions, --summary and --name')
        print(json.dumps(score(a.predictions, a.summary, a.name), indent=2))


if __name__ == '__main__':
    main()
