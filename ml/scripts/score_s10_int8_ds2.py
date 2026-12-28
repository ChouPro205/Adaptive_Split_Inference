"""DS2 privacy round (KA6), item s10: labels and macro-F1 of the s10 INT8 network on DS2, computed once with the integer
reference s10_int8_ref.py of the package ml/results/s10-int8-v1.

The dongle was shown to give the same bytes as this reference, so its labels are the DS2 path of the action `s10-int8`
(protocol G5 v2, sections 3.1 and 14.1). The metrics, both rows, the interval and the 19/20 gate are those of the DS2
quality round of 2026-12-10 (evaluate_ds2_quality_v2.py); its summary gives the threshold and its fp32_A rows give the
beats and the label agreement. Nothing is quantized, calibrated or chosen here.

`run` needs the authorization of the DS2 privacy round with item s10. Before DS2 is opened it reproduces the 20 golden
beats (every layer) and the DS1 validation result stored in the package. `smoke` uses random beats and reads no MITDB file.
"""
from __future__ import annotations

import attack_m1_v3_ds2 as ds2  # noqa: I001  (sets CUBLAS_WORKSPACE_CONFIG before torch creates a CUDA context)

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

import evaluate_ds2_quality_v2 as q  # noqa: E402
import s10_int8_ref as ref  # noqa: E402
from week3_common import need, read_json, sha, text, write_json  # noqa: E402

base, ROOT = q.base, ds2.ROOT
PACKAGE = 'ml/results/s10-int8-v1'
QUALITY = 'ml/data/ds2-m1-quality'
PATH_NAME = 's10-int8'  # Action id of protocol G5 v2; the quality round uses int8_s<N> for an FP32 head with INT8 activations.
ROWS = ['test_main', 'test_aux22']
VAL_ROWS, VAL_EXCLUDED = ['validation_without_118', 'validation_all'], '118'  # Rows of the package quality.json.
BATCHES = (512, 384)  # The two passes also cut the beats differently.
KEYS = ['row_index', 'record_id', 'patient_id', 'r_peak_sample', 'original_symbol', 'true_class']


def package(directory=PACKAGE):
    """Parameters of the package after every file equals the manifest; the reference imported here is the packaged one."""
    d = ROOT/directory
    m = read_json(d/'manifest.json')
    for name, h in m['files'].items():
        need(sha(d/name) == h, f'Package file differs from its manifest: {name}')
    need(sha(Path(ref.__file__)) == m['files']['s10_int8_ref.py'], 'The imported reference is not the packaged one')
    need(read_json(d/'quality.json')['runs']['minmax']['gate']['passes'] is True, 'The package did not pass the DS1 validation gate')
    return ref.load_params(d/'s10_int8_params.npz')


def golden_check(p, directory=PACKAGE):
    g = np.load(ROOT/directory/'s10_int8_golden20.npz', allow_pickle=False)
    layers = ref.forward(p, g['x'])
    need(all(np.array_equal(layers[k], g[k]) for k in ref.LAYERS) and np.array_equal(layers['fc2'].argmax(1), g['label']), 'Golden beats differ')
    return {'beats': int(len(g['x'])), 'layers': len(ref.LAYERS), 'bytes_equal': True}


def int8_logits(p, x, batch):
    """INT8 logits of every beat; only the last layer is kept, so 49,687 beats need little memory."""
    return np.concatenate([ref.forward(p, x[i:i+batch])['fc2'] for i in range(0, len(x), batch)])


def two_passes(p, x):
    a, b = (int8_logits(p, x, n) for n in BATCHES)
    need(a.tobytes() == b.tobytes(), 'The two passes of the integer reference differ')
    return a


def validation_check(p, directory=PACKAGE):
    """DS1 validation through this file must give the rows of the package quality.json, number for number."""
    x, y, rows = base.read_split('val')
    report = q.rows_report(y, int8_logits(p, x, BATCHES[0]).argmax(1), rows, VAL_EXCLUDED, VAL_ROWS)
    need(json.loads(json.dumps(report)) == read_json(ROOT/directory/'quality.json')['runs']['minmax']['rows']['int8_s10'],
         'DS1 validation result differs from the package')
    return {'beats': len(y), 'equal_to_package': True}


def reference_rows(path, h):
    """fp32_A rows of predictions.csv of the quality round, after its SHA-256 check."""
    need(sha(path) == h, 'predictions.csv differs from the summary of the quality round')
    with Path(path).open(encoding='utf-8', newline='') as f:
        return [r for r in csv.DictReader(f) if r['path'] == 'fp32_A']


def evaluate(p, x, y, rows, fp32, summary):
    """Labels, both report rows, the gate on test_main and the agreement with fp32_A, plus the prediction table."""
    mine = [[str(i), r['record_id'], r['patient_id'], r['r_peak_sample'], r['original_symbol'], str(int(c))] for i, (r, c) in enumerate(zip(rows, y))]
    need(len(mine) == len(x) == len(fp32) and mine == [[r[k] for k in KEYS] for r in fp32], 'Beats differ from the quality round')
    logits = two_passes(p, x)
    real = ref.dequantize_logits(p, logits)
    label = logits.argmax(1)
    need(np.array_equal(real.argmax(1), label), 'Dequantized logits change a label')
    report = q.rows_report(y, label, rows, base.EXCLUDED_FROM_MAIN, ROWS)
    threshold = Fraction(summary['gate']['threshold_exact'])
    same = label == np.array([int(r['predicted_class']) for r in fp32])
    keep = np.array([r['record_id'] != base.EXCLUDED_FROM_MAIN for r in rows])
    result = {'rows': report,
              'gate': {'rule': summary['gate']['rule'], 'threshold_exact': str(threshold), 'threshold': float(threshold),
                       'value_exact': report[ROWS[0]]['macro_f1_NSVF_fixed4_exact'],
                       'passes': Fraction(report[ROWS[0]]['macro_f1_NSVF_fixed4_exact']) >= threshold},
              'agreement_with_fp32_A': {name: {'labels_equal': int(same[k].sum()), 'beats': int(k.sum()), 'fraction': float(same[k].mean())}
                                        for name, k in ((ROWS[0], keep), (ROWS[1], np.ones(len(rows), bool)))},
              'two_passes_bytes_equal': True}
    return result, q.prediction_rows(PATH_NAME, fp32[0]['seed'], fp32[0]['role'], real, y, rows)


def run(authorization):
    auth = ds2.require_authorization(authorization)  # Before any DS2 file or output.
    need('s10' in auth['allow_items'], 'This authorization does not allow item s10')
    out = ds2.new_output(auth, 's10-int8')
    ds2.preflight()
    p = package()
    checks = {'golden20': golden_check(p), 'ds1_validation': validation_check(p)}
    summary = read_json(ROOT/ds2.bound_files()['ds2_quality_summary'])
    out.mkdir(parents=True)  # From here on the attempt counts.
    x, y, rows = base.read_split('test_aux22')  # First DS2 array of the run.
    result, table = evaluate(p, x, y, rows, reference_rows(ROOT/QUALITY/'predictions.csv', summary['files_sha256']['predictions.csv']), summary)
    text(out/'predictions.csv', q.csv_text(q.FIELDS, table))
    final = {'status': 'COMPLETED_REPORT_ONLY', 'path': PATH_NAME, 'approved_by': auth['approved_by'], 'attempt': auth['attempt'],
             's10_golden_evidence': auth['s10_golden_evidence'], 'authorization_sha256': sha(authorization), 'plan_sha256': sha(ROOT/ds2.PLAN),
             'script_sha256': sha(Path(__file__)), 'package_manifest_sha256': sha(ROOT/PACKAGE/'manifest.json'),
             'source_head': ds2.b17.git('rev-parse', 'HEAD').stdout.decode().strip(), 'checks_before_DS2': checks, **result,
             'predictions': {'file': 'predictions.csv', 'sha256': sha(out/'predictions.csv'), 'rows': len(table), 'columns': q.FIELDS,
                             'logits': 'dequantized INT8 logits (q - zero_point) x scale; the label is the first index of the maximum',
                             'custody': 'Per-beat file: SV1 and SV3 only, never on GitHub'},
             'DS2_opened': True, 'DS2_files_read': [f'test_aux22{s}' for s in ('_X.npy', '_y.npy', '_metadata.csv')]}
    write_json(out/'run-result.json', final)  # Written last: marks the run as completed and final.
    return final


def random_round(n, seed=1):
    """n random beats of three made-up records (one is 202), random classes, and the matching stand-in of the quality round."""
    rng = np.random.default_rng(seed)
    x = np.ascontiguousarray(rng.standard_normal((n, 360)), dtype='<f4')
    y = rng.integers(0, 5, n)
    rows = [{'record_id': str(r), 'patient_id': f'P{r}', 'r_peak_sample': str(i), 'original_symbol': 'N'} for i, r in enumerate(np.sort(rng.choice([301, 302, 202], n)))]
    fp32 = [{**r, 'row_index': str(i), 'true_class': str(c), 'predicted_class': str(rng.integers(0, 5)), 'seed': '0', 'role': 'smoke'} for i, (r, c) in enumerate(zip(rows, y))]
    return x, y, rows, fp32, {'gate': {'threshold_exact': '1/10', 'rule': 'smoke'}}


def smoke(output, n=2000):
    output = (ROOT/output).resolve()
    need(output.is_relative_to(ROOT/'ml/data') and not output.exists(), 'Smoke output must be a new path under ignored ml/data')
    p = package()
    golden = golden_check(p)
    x, y, rows, fp32, summary = random_round(n)
    t = time.time()
    result, table = evaluate(p, x, y, rows, fp32, summary)
    seconds = round(time.time() - t, 1)
    text(output/'predictions.csv', q.csv_text(q.FIELDS, table))
    out = {'status': 'SMOKE_PASS_RANDOM_DATA_NOT_MITDB', 'beats': n, 'golden20': golden, 'two_passes_bytes_equal': result['two_passes_bytes_equal'],
           'seconds': seconds, 'seconds_per_49687_beats': round(seconds*49687/n, 1)}
    write_json(output/'smoke-result.json', out)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('mode', choices=['smoke', 'run'])
    a.add_argument('--authorization', type=Path)
    a.add_argument('--output', type=Path)
    a.add_argument('--beats', type=int, default=2000)
    args = a.parse_args()
    print(json.dumps(run(args.authorization) if args.mode == 'run' else smoke(args.output, args.beats), indent=2))


if __name__ == '__main__':
    main()
