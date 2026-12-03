"""Part d tables (Pi_k at rho0 on DS1) in the presentation SV1 asked for on 2026-11-28 (item 2(a)).

k = 1 is the per-beat Pi over all test beats (Pi_v3 of part b; the logits Pi of part a for s10). For k >= 2 the
consecutive and scattered ways of choosing beats are reported separately, each with its own interval and its
number of blocks. The worst case over both ways (the locked definition of Pi_k) is kept in the JSON.

Reads only tracked JSON files of the parts a, b, d receipt and checks them first. No training, no MITDB, no DS2.

    python -I -B ml/provenance/m1-attack-v3-ds1-report-v2-20261129/make_part_d_tables.py           # write
    python -I -B ml/provenance/m1-attack-v3-ds1-report-v2-20261129/make_part_d_tables.py --check   # compare only
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ABD = 'ml/provenance/m1-attack-v3-abd-run-20261127'
RECEIPT = f'{ABD}/receipt.json'
RECEIPT_SHA = 'e3996a01b843ebbaca696b57f4cb167d600c6ee5e396a9ef13a8e428f0cc730c'
SV1_MESSAGE = 'ml/provenance/m1-sv1-evidence-20261128/tra_loi_Ky_Anh_ket_qua_ds1_20261128.txt'
SV1_SHA = '1be930c1c75df6d8468be7f272805c7cf346752859493f13b84af704041aed44'
ROWS = ['s0c', 's0', 's2', 's4', 's5', 's8', 's9', 's10']
LABEL = {'s0c': 'S0c', 's10': 's10 (logits FP32)'}
MODE_VI = {'consecutive': 'liên tiếp', 'scattered': 'rải rác'}


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def need(ok, msg):
    if not ok:
        sys.exit(f'part d tables: {msg}')


def load(rel, expected):
    got = sha(rel)
    need(got == expected, f'{rel}: SHA-256 {got} differs from {expected}')
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


def best(rows, mode):
    r = max((x for x in rows if x['mode'] == mode), key=lambda x: x['Adv_mean'])
    return {'Pi_k': 1 - r['Adv_mean'], 'attacker': r['attacker'], 'aggregator': r['aggregator'], 'blocks': r['blocks'],
            'interval': {'method': r['ci95']['method'], 'low': r['ci95']['low'], 'high': r['ci95']['high']}}


def build():
    need(sha(SV1_MESSAGE) == SV1_SHA, f'{SV1_MESSAGE}: SHA-256 differs from the pinned value')
    receipt = load(RECEIPT, RECEIPT_SHA)
    copies = receipt['tracked_copies']
    part_d = load(f'{ABD}/results/part-d-result.json', copies[f'{ABD}/results/part-d-result.json'])
    part_b = load(f'{ABD}/results/part-b-result.json', copies[f'{ABD}/results/part-b-result.json'])
    s10 = load(f'{ABD}/results/s10-rho0.json', copies[f'{ABD}/results/s10-rho0.json'])
    need(list(part_d['rows']) == ROWS, 'part d rows differ from the expected order')

    table = {}
    for name in ROWS:
        ks = part_d['rows'][name]['k']
        if name == 's10':
            per_beat = {'Pi': s10['B_naive']['Pi'], 'ci95': s10['B_naive']['ci95'], 'winner': 's10 B_naive',
                        'source': f'{ABD}/results/s10-rho0.json'}
        else:
            pb = part_b['Pi_v3'][name]
            per_beat = {'Pi': pb['Pi_v3'], 'ci95': pb['ci95'], 'winner': pb['winner'],
                        'source': f'{ABD}/results/part-b-result.json'}
        cons1 = best(ks['1']['rows'], 'consecutive')
        need(cons1['Pi_k'] == per_beat['Pi'], f'{name}: consecutive k = 1 differs from the per-beat Pi')
        by_k = {}
        for k, e in ks.items():
            c, s = best(e['rows'], 'consecutive'), best(e['rows'], 'scattered')
            need(abs(min(c['Pi_k'], s['Pi_k']) - e['Pi_k']) < 1e-15, f'{name} k = {k}: worst case differs from part d')
            by_k[k] = {'consecutive': c, 'scattered': s, 'worst_case_locked_definition': e['Pi_k']}
        table[name] = {'k1_per_beat': {'Pi': per_beat['Pi'], 'ci95': {x: per_beat['ci95'][x] for x in ('low', 'high')},
                                       'winner': per_beat['winner'], 'source': per_beat['source']},
                       'by_k': by_k}
    return {
        'type': 'M1_ATTACK_V3_PART_D_TABLES_DS1_V2',
        'prepared_by': 'SV3',
        'date': '2026-11-29',
        'status': part_d['status'],
        'presentation': ('SV1 2026-11-28 item 2(a): k = 1 is the per-beat Pi over all test beats; for k >= 2 the '
                         'consecutive and scattered curves are reported separately, each with its own interval; the '
                         'number of blocks of each mode is given. The scattered value at k = 1 is a 4,400-beat sample '
                         'of the same per-beat Pi and is not reported.'),
        'modes': {
            'consecutive': 'per patient, non-overlapping blocks of k consecutive test beats; CI95 by within-patient '
                           'block bootstrap (2000 resamples)',
            'scattered': ('per patient, 200 draws of k test beats without replacement (22 patients x 200 = 4,400 '
                          'blocks); interval = 2.5 and 97.5 percentiles over the 200 draws, each draw holding one '
                          'block per patient (22 blocks)'),
        },
        'sv1_message': {'path': SV1_MESSAGE, 'sha256': SV1_SHA},
        'inputs': {RECEIPT: RECEIPT_SHA, **{p: copies[p] for p in (f'{ABD}/results/part-d-result.json',
                                                                  f'{ABD}/results/part-b-result.json',
                                                                  f'{ABD}/results/s10-rho0.json')}},
        'rows': table,
    }


def num(x):
    return f'{x:.3f}'.replace('.', ',')


def cell(v):
    return f"{num(v['Pi_k'])} ({num(v['interval']['low'])}–{num(v['interval']['high'])})"


def markdown(t):
    ks = [k for k in t['rows']['s0c']['by_k'] if k != '1']
    out = []
    for mode in ('consecutive', 'scattered'):
        head = '| Hàng | ' + ('k = 1 (toàn bộ nhịp) | ' if mode == 'consecutive' else '') + ' | '.join(f'k = {k}' for k in ks) + ' |'
        out += [f'**{MODE_VI[mode].capitalize()}**', '', head, '|---|' + '---|' * (len(ks) + (mode == 'consecutive'))]
        for name, r in t['rows'].items():
            cells = []
            if mode == 'consecutive':
                k1 = r['k1_per_beat']
                cells.append(f"{num(k1['Pi'])} ({num(k1['ci95']['low'])}–{num(k1['ci95']['high'])})")
            cells += [cell(r['by_k'][k][mode]) for k in ks]
            out.append(f"| {LABEL.get(name, name)} | " + ' | '.join(cells) + ' |')
        blocks = [str(t['rows']['s0c']['by_k'][k][mode]['blocks']) for k in ks]
        if mode == 'consecutive':
            blocks = [str(t['rows']['s0c']['by_k']['1']['consecutive']['blocks'])] + blocks
        out += [f'| Số khối | ' + ' | '.join(f'{int(b):,}'.replace(',', '.') for b in blocks) + ' |', '']
    return '\n'.join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true', help='compare with the files on disk and write nothing')
    args = ap.parse_args()
    t = build()
    blobs = {'part_d_tables.json': (json.dumps(t, ensure_ascii=False, indent=1) + '\n').encode('utf-8'),
             'part_d_tables.md': markdown(t).encode('utf-8'),
             'make_part_d_tables.py': (HERE / 'make_part_d_tables.py').read_bytes()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{n}\n' for n, b in blobs.items()).encode('utf-8')
    if args.check:
        bad = [n for n, b in blobs.items() if not (HERE / n).is_file() or (HERE / n).read_bytes() != b]
        need(not bad, f'differs from the regenerated content: {", ".join(bad)}')
        print(f'part d tables check OK: {len(t["rows"])} rows')
        return
    for n, b in blobs.items():
        if n != 'make_part_d_tables.py':
            (HERE / n).write_bytes(b)
    print(f'part d tables written: {len(t["rows"])} rows')


if __name__ == '__main__':
    main()
