"""Describe clipped logits and ties of the DPU tail, on DS2 and on the DS1 validation dry run of 2026-12-09.

Descriptive only. Written on 2026-12-29, after the DS2 numbers of the DPU paths were seen (checker report of 2026-12-21). It
changes no gate, no action set and no model, and tries no remedy (SV1, 2026-12-21 and 2026-12-24). It runs no inference and opens no
DS2 input array: it reads the 11 prediction files of SV2 and predictions.csv of the CPU round, both bound by the committed
report of check_dpu_predictions.py.

Definitions (DPU logits are multiples of 1/8 between -16 and 127/8; any other value stops the script):
- clipped high: a logit equal to 127/8 = 15.875; clipped low: a logit equal to -16, counted apart;
- tie: the two largest of the five logits are equal;
- label differs / same: predicted class of dpu_s<k> against int8_s<k> of the CPU round, and of dpu_s0c against s0c.
Reported per path: (a) clipped cells and beats by true class and by record; (b) in the beats whose label differs and in the beats whose
label is the same, how many have a clipped logit and how many have a tie. The main row leaves out record 202 (DS2) or 118 (DS1
validation); the row with every record is reported next to it. Beats of one patient are not independent, so the rates have no CI.

    python -B ml/scripts/describe_dpu_tail.py --mode ds2 --output ml/provenance/<new directory>
    python -B ml/scripts/describe_dpu_tail.py --mode val --output ml/provenance/<new directory>
    (--check compares an existing directory with a new computation)
"""
from __future__ import annotations

import check_dpu_predictions as c  # noqa: I001  (imports the locked scorer first)

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from week3_common import need, sha  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CLASSES = ('N', 'S', 'V', 'F', 'Q')
HIGH, LOW, STEP = 127/8, -16.0, 1/8
SOURCES = {
    'ds2': {'dpu_dir': 'ml/data/ds2-dpu-kv260-20261220/kv260', 'report': 'ml/provenance/ds2-dpu-check-20261221/check_dpu_ds2.json',
            'report_sha256': 'b41de04b6c8bd7c20c8bb892c738d0e6a2d7772fb9acbd4def3c321c9198bd94'},
    'val': {'dpu_dir': 'ml/data/dpu-dryrun-ds1val-20261209/kv260', 'report': 'ml/provenance/dpu-dryrun-ds1val-check-20261209/check_dpu_val.json',
            'report_sha256': '796efc583367c95df56beef5e04448d6ef669c3470d12c939192a2cfe73ebffb'}}
COUNTS = ('beats', 'high_cells', 'low_cells', 'beats_high', 'beats_low', 'beats_tie')


def marks(logits, name=''):
    """Cells clipped high and low, and beats whose two largest logits are equal. Stops on a value that is not a DPU logit."""
    need(logits.ndim == 2 and logits.shape[1] == len(CLASSES), f'{name}: five logits per beat expected')
    need(bool((logits*8 == np.round(logits*8)).all()), f'{name}: a logit is not a multiple of 1/8')
    need(bool(((logits >= LOW) & (logits <= HIGH)).all()), f'{name}: a logit is outside [-16, 15.875]')
    top = np.sort(logits, axis=1)
    return logits == HIGH, logits == LOW, top[:, -1] == top[:, -2]


def counts(mask, high, low, tie):
    return dict(zip(COUNTS, (int(mask.sum()), int(high[mask].sum()), int(low[mask].sum()), int(high[mask].any(axis=1).sum()),
                             int(low[mask].any(axis=1).sum()), int(tie[mask].sum()))))


def group(mask, high, low, tie):
    """Beats of one group with a clipped logit, a tie, both, and at least one of the two; rates over the beats of the group."""
    h, lo, t = high.any(axis=1), low.any(axis=1), tie
    out = {'beats': int(mask.sum()), 'beats_high': int((mask & h).sum()), 'beats_low': int((mask & lo).sum()), 'beats_tie': int((mask & t).sum()),
           'beats_high_and_tie': int((mask & h & t).sum()), 'beats_high_or_tie': int((mask & (h | t)).sum())}
    return {**out, **{k.replace('beats_', 'rate_'): (v/out['beats'] if out['beats'] else None) for k, v in out.items() if k != 'beats'}}


def describe_path(pred, logits, cpu_pred, y, records, excluded, row_names, name=''):
    high, low, tie = marks(logits, name)
    first = pred == np.argmax(logits, axis=1)
    need(bool(first.all()), f'{name}: a label is not the first of the largest logits')
    differs = pred != cpu_pred
    out = {'rows': {}, 'by_record': []}
    for row, mask in zip(row_names, (records != excluded, np.ones(len(y), bool)), strict=True):
        out['rows'][row] = {
            'all_beats': counts(mask, high, low, tie),
            'by_true_class': {k: counts(mask & (y == i), high, low, tie) for i, k in enumerate(CLASSES)},
            'high_cells_true_class_by_logit': {k: {f'logit_{j}': int(high[mask & (y == i), n].sum()) for n, j in enumerate(CLASSES)} for i, k in enumerate(CLASSES)},
            'label_differs_from_cpu': group(mask & differs, high, low, tie), 'label_same_as_cpu': group(mask & ~differs, high, low, tie)}
    for r in sorted(set(records.tolist())):
        mask = records == r
        out['by_record'].append({'record_id': r, 'in_main_row': r != excluded, **counts(mask, high, low, tie), 'label_differs': int((mask & differs).sum())})
    return out


def describe(mode, root=ROOT, source=None, profile=None):
    source, profile = source or SOURCES[mode], profile or c.PROFILES[mode]
    report_path = Path(root)/source['report']
    need(sha(report_path) == source['report_sha256'], 'The checker report differs from the pinned one')
    report = json.loads(report_path.read_text(encoding='utf-8'))
    need(report['conditions']['met'] is True and report['mode'] == mode, 'The checker report does not accept the files')
    ref = c.load_reference(profile, root)
    need(ref['sha256'] == report['cpu_round']['sha256'], 'The CPU round differs from the one of the checker report')
    records, paths = np.array([r['record_id'] for r in ref['rows']]), {}
    main_name, all_name = profile['row_names']
    for name in c.PATHS:
        path = Path(root)/source['dpu_dir']/f'{name}.csv'
        info, checks, _, data = c.read_dpu(path, name, ref['ids'])
        need(info['sha256'] == report['files'][name]['sha256'], f'{name}.csv differs from the file of the checker report')
        need(data is not None and all(checks.values()), f'{name}.csv fails the conditions of the checker')
        cpu = c.COMPARATOR[name]
        got = describe_path(data['pred'], data['logits'], ref['pred'][cpu], ref['y'], records, profile['excluded'], profile['row_names'], name)
        known = report['reported_only'][name]['agreement'][cpu]
        same = [got['rows'][r]['label_same_as_cpu']['beats'] for r in (main_name, all_name)]
        need(same == [known['labels_equal_main'], known['labels_equal_all']], f'{name}: label agreement differs from the checker report')
        paths[name] = {'cpu_path': cpu, 'sha256': info['sha256'], **got}
    return {'schema': 'asi-dpu-tail-description/1', 'mode': mode,
            'status': 'DESCRIPTIVE_ONLY: written after the DS2 numbers were seen; changes no gate, action set or model; no remedy tried',
            'definitions': {'clipped_high': '127/8 = 15.875', 'clipped_low': '-16', 'tie': 'the two largest of the five logits are equal',
                            'label_differs': 'predicted class of the DPU path against cpu_path of the CPU round'},
            'script_sha256': sha(Path(__file__)), 'checker_report': {'path': source['report'], 'sha256': source['report_sha256']},
            'cpu_round_sha256': ref['sha256'], 'beats': len(ref['y']), 'main_row': main_name, 'excluded_record': profile['excluded'], 'paths': paths}


# ---------- output ----------

def pct(v):
    return '-' if v is None else f'{100*v:.2f}'


def markdown(d):
    L = [f"Descriptive only, written after DS2 was seen. Mode {d['mode']}, row {d['main_row']} (record {d['excluded_record']} left out). Clipped high: a logit equal to 15.875; "
         'low: -16; tie: the two largest logits equal. The rates have no CI: beats of one patient are not independent.', '']

    def table(head_row, body):
        L.append('| ' + ' | '.join(head_row) + ' |')
        L.append('|' + '---|'*len(head_row))
        L.extend('| ' + ' | '.join(map(str, r)) + ' |' for r in body)
        L.append('')
    rows = {p: x['rows'][d['main_row']] for p, x in d['paths'].items()}
    L += ['## Beats whose label differs from the CPU path, and beats whose label is the same', '']
    body = []
    for p, r in rows.items():
        a, b = r['label_differs_from_cpu'], r['label_same_as_cpu']
        body.append([p, a['beats'], b['beats'], *(f"{g[f'beats_{k}']} ({pct(g[f'rate_{k}'])} %)" for k in ('high', 'low', 'tie', 'high_or_tie') for g in (a, b))])
    table(['Path', 'Differ', 'Same', 'Clipped high, differ', 'Clipped high, same', 'Clipped low, differ', 'Clipped low, same', 'Tie, differ', 'Tie, same',
           'High or tie, differ', 'High or tie, same'], body)
    L += ['## Clipped cells by true class: high / low', '']
    table(['Path', 'All'] + [f'{k} ({rows[c.PATHS[0]]["by_true_class"][k]["beats"]} beats)' for k in CLASSES],
          [[p] + [f"{x['high_cells']} / {x['low_cells']}" for x in (r['all_beats'], *(r['by_true_class'][k] for k in CLASSES))] for p, r in rows.items()])
    L += ['## Beats with a logit clipped high, by record', '']
    records = [x['record_id'] for x in d['paths'][c.PATHS[0]]['by_record']]
    by = {p: {x['record_id']: x for x in v['by_record']} for p, v in d['paths'].items()}
    table(['Record', 'Beats'] + list(d['paths']), [[r + ('' if by[c.PATHS[0]][r]['in_main_row'] else ' (not in the main row)'), by[c.PATHS[0]][r]['beats'], *(by[p][r]['beats_high'] for p in by)] for r in records])
    return '\n'.join(L).rstrip('\n') + '\n'


def files(d):
    buf = io.StringIO(newline='')
    w = csv.DictWriter(buf, ['path', *d['paths'][c.PATHS[0]]['by_record'][0]], lineterminator='\n')
    w.writeheader()
    w.writerows({'path': p, **x} for p, v in d['paths'].items() for x in v['by_record'])
    blobs = {'description.json': json.dumps(d, indent=1) + '\n', 'by_record.csv': buf.getvalue(), 'table.md': markdown(d)}
    blobs = {k: v.encode('utf-8') for k, v in blobs.items()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return blobs


def need_committed(root=ROOT):
    """SV1, 2026-12-21: the script is committed before it runs."""
    for name in ('describe_dpu_tail.py', 'check_dpu_predictions.py'):
        r = subprocess.run(['git', 'show', f'HEAD:ml/scripts/{name}'], cwd=root, capture_output=True)
        need(r.returncode == 0 and r.stdout.replace(b'\r\n', b'\n') == (Path(root)/'ml/scripts'/name).read_bytes().replace(b'\r\n', b'\n'),
             f'{name} is not committed as it is on disk: commit it before the run')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--mode', choices=sorted(SOURCES), required=True)
    p.add_argument('--output', type=Path, required=True, help='new directory')
    p.add_argument('--check', action='store_true')
    a = p.parse_args(argv)
    need_committed()
    need(a.check or not a.output.exists(), '--output must be a new directory')
    blobs = files(describe(a.mode))
    if a.check:
        bad = [k for k, b in blobs.items() if not (a.output/k).is_file() or (a.output/k).read_bytes() != b]
        need(not bad, f'differs from the new computation: {bad}')
        print('describe_dpu_tail check OK')
        return 0
    a.output.mkdir(parents=True)
    for k, b in blobs.items():
        (a.output/k).write_bytes(b)
    print(blobs['table.md'].decode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
