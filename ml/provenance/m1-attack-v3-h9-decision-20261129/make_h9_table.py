"""H9 decision table for route R (part c of attack protocol v3 r5), built from the DS1 receipts.

Reads only tracked JSON files, checks every input against a pinned SHA-256 or against the receipt that binds it,
re-applies the rule declared before the run and writes h9_decision_table.json, h9_decision_table.md and
SHA256SUMS.txt next to this script. No training, no MITDB access, no DS2.

    python -I -B ml/provenance/m1-attack-v3-h9-decision-20261129/make_h9_table.py           # write
    python -I -B ml/provenance/m1-attack-v3-h9-decision-20261129/make_h9_table.py --check   # compare, write nothing
"""
import argparse
import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
C = 'ml/provenance/m1-attack-v3-c-run-20261127'
ABD = 'ml/provenance/m1-attack-v3-abd-run-20261127'
PROTOCOL = 'ml/configs/mitdb_m1_attack_protocol_v3_r5.json'
LOCK = 'ml/provenance/m1-attack-v3-r5-lock-20261126/m1_attack_v3_r5_protocol_lock.json'
SV1_DECISION = 'ml/provenance/m1-sv1-evidence-20261128/tra_loi_Ky_Anh_ket_qua_ds1_20261128.txt'
PINNED = {
    PROTOCOL: '9235b795ec53b9d4c79e90cad4f1114c260e05b8070c67a62fc23be656ca82fb',
    LOCK: 'b3a89cbb07c23ca05671c3d8e95435a2de86d810775e80ec0d077c94d0eafff3',
    f'{C}/receipt.json': '2e571b70e3d1b705b70a7a1a9ab983c2b6b6dbdcc4e12b51e47ce342875bd926',
    f'{ABD}/receipt.json': 'e3996a01b843ebbaca696b57f4cb167d600c6ee5e396a9ef13a8e428f0cc730c',
    SV1_DECISION: '1be930c1c75df6d8468be7f272805c7cf346752859493f13b84af704041aed44',
}
PI_MIN = 0.5
TARGET_LABEL = {'99/100': '99 %', '49/50': '98 %', '97/100': '97 %', '19/20': '95 %'}
EFFORT = {
    'person_days_since_lock': 2,
    'counted_days': ['2026-11-26', '2026-11-27'],
    'basis': ('Self-reported by SV3 on 2026-11-29; no detailed time log was kept. Counted from the lock of r5 '
              '(2026-11-26) to the end of the part c run (2026-11-27): 2026-11-26 lock of r5 and code, tests and '
              'smoke of parts a-d (shared with parts a, b, d); 2026-11-27 run authorization, run of part c and '
              'results. Preparing this table on 2026-11-29 is not counted.'),
    'cap': '1.5 person-weeks counted from the lock (protocol r5 part c status; guidance weeks 11-24 section 3.1 item 9)',
}
SV1 = {
    'by': 'SV1, under the delegation of the supervisor',
    'date': '2026-11-28',
    'decision': ('Route R closed on 2026-11-28 without waiting for 2026-12-13. No noisy action enters the action set '
                 'and there is no identity-protected mode. The official DS2 privacy round (week 14) keeps parts a, b '
                 'and d of r5 only; part c is reported in the paper as a negative result on DS1 for the mechanism '
                 'and range tried, with the per-beat Pi, Pi_k10 and the privacy-utility curves of both '
                 'configurations, and the limitations state that part c exists on DS1 only.'),
    'evidence': {'path': SV1_DECISION, 'sha256': PINNED[SV1_DECISION], 'section': '3'},
}
LIMITATIONS = [
    ('DS1 only (N = 22): these patients were in the training set of checkpoint A. Part c is not repeated on DS2 '
     '(SV1 2026-11-28 section 3).'),
    ('Adaptive attackers stop on attacker-validation patience: 15 of 164 adaptive trainings stopped before epoch 20, '
     'all of them B_composite_adaptive to s8 (16-39 epochs), which is also the strongest per-beat attacker at all '
     '8 points. An attacker that saw fewer fresh noise draws can only be weaker, so the reported Pi are upper bounds; '
     'with Pi near 0.07 against Pi_min = 0.5 the reading does not depend on this (SV1 2026-11-28 item 2(b)).'),
    'The classifier is frozen; no noise-aware fine-tuning was tried.',
]


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def need(ok, msg):
    if not ok:
        sys.exit(f'H9: {msg}')


def load(rel, expected):
    got = sha(rel)
    need(got == expected, f'{rel}: SHA-256 {got} differs from {expected}')
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


def best_by_mode(rows):
    """Strongest row (highest mean-seed Adv) per mode at one k, with its interval."""
    out = {}
    for row in rows:
        m = row['mode']
        if m not in out or row['Adv_mean'] > out[m]['Adv_mean']:
            out[m] = row
    return {m: {'Pi_k': 1 - r['Adv_mean'], 'attacker': r['attacker'], 'aggregator': r['aggregator'],
                'blocks': r['blocks'], 'interval': {'method': r['ci95']['method'], 'low': r['ci95']['low'],
                                                     'high': r['ci95']['high']}}
            for m, r in out.items()}


def build():
    for rel, h in PINNED.items():
        need(sha(rel) == h, f'{rel}: SHA-256 differs from the pinned value')
    protocol = json.loads((ROOT / PROTOCOL).read_text(encoding='utf-8'))
    receipt_c = load(f'{C}/receipt.json', PINNED[f'{C}/receipt.json'])
    receipt_abd = load(f'{ABD}/receipt.json', PINNED[f'{ABD}/receipt.json'])
    need(receipt_c['bindings']['protocol_sha256'] == PINNED[PROTOCOL], 'part c receipt binds another protocol')
    need(receipt_c['scope']['DS2_opened'] is False, 'part c receipt says DS2 was opened')
    copies = receipt_c['tracked_copies']
    part_c = load(f'{C}/results/part-c-result.json', copies[f'{C}/results/part-c-result.json'])
    utility = load(f'{C}/results/utility.json', copies[f'{C}/results/utility.json'])
    part_b = load(f'{ABD}/results/part-b-result.json',
                  receipt_abd['tracked_copies'][f'{ABD}/results/part-b-result.json'])

    rules = protocol['part_c_rho2_and_s0c_noise_control']['action_set_rules_declared_before_run']
    gate_exact = Fraction(protocol['part_c_rho2_and_s0c_noise_control']['utility']['gate'].split(' = ')[1].split()[0])
    need(gate_exact == Fraction(utility['R2']['gate_exact']) == Fraction(utility['C0c']['gate_exact']),
         'gate in utility.json differs from the protocol')

    points = []
    for p in part_c['points']:
        cfg, key = p['config'], round(p['alpha'] * 1e6)
        rel = f'{C}/results/point-{cfg}-alpha{key}.json'
        pt = load(rel, copies[rel])
        targets = [t for t, v in utility[cfg]['targets'].items() if v['alpha_t'] == p['alpha']]
        need(len(targets) == 1, f'{rel}: alpha matches {len(targets)} targets')
        ev = [e for e in utility[cfg]['evaluated'] if e['alpha_key'] == key]
        need(len(ev) == 1, f'{rel}: alpha evaluated {len(ev)} times')
        f1 = Fraction(ev[0]['macro_f1'])
        gate = f1 >= gate_exact
        k10 = pt['k_beat']['10']
        passes = bool(gate and pt['Pi'] >= PI_MIN and pt['Pi_k10'] >= PI_MIN)
        need(passes == p['pass_on_DS1'] and gate == p['passes_gate'], f'{rel}: recomputed pass differs from part c')
        need(pt['Pi'] == p['Pi'] and pt['Pi_k10'] == p['Pi_k10'] == k10['Pi_k'], f'{rel}: Pi differs from part c')
        head = pt['reconstruction']['headline']
        rec = pt['reconstruction'][head]['metrics']
        row = {
            'config': cfg, 'target': targets[0], 'alpha_t': p['alpha'],
            'macro_f1_exact': ev[0]['macro_f1'], 'macro_f1': float(f1), 'passes_gate': gate,
            'Pi': pt['Pi'], 'Pi_ci95': {'low': pt['ci95']['low'], 'high': pt['ci95']['high']}, 'Pi_winner': pt['winner'],
            'Pi_k10': pt['Pi_k10'], 'Pi_k10_winner': k10['winner'],
            'Pi_k10_interval': {x: k10['ci95_winner'][x] for x in ('method', 'low', 'high')},
            'Pi_k10_by_mode': best_by_mode(k10['rows']),
            'reconstruction': {'headline': head, 'beats': rec['beats'], 'NRMSE_mean': rec['NRMSE']['mean'],
                               'pearson_mean': rec['pearson']['mean'],
                               'r_peak_error_ms_mean': rec['r_peak_error_ms']['mean']},
            'adaptive_epochs': receipt_c['epochs_run_adaptive'][f'{cfg}-alpha{key}'],
            'pass_on_DS1': passes, 'source': {'path': rel, 'sha256': copies[rel]},
        }
        if cfg == 'C0c':
            row['payload_rice_body_bytes'] = ev[0]['rice_body_bytes']
        points.append(row)

    selected = {cfg: [r['alpha_t'] for r in points if r['config'] == cfg and r['pass_on_DS1']] for cfg in ('R2', 'C0c')}
    reading = 'control_selected' if selected['C0c'] else 'only_R2_selected' if selected['R2'] else 'neither'
    need(selected == part_c['selected_on_DS1'], 'recomputed selection differs from part c')
    need(reading == part_c['reading_declared_before_run'], 'recomputed reading differs from part c')
    need(len(points) == 8 and all(r['passes_gate'] for r in points), 'expected 8 reachable points above the gate')

    return {
        'type': 'M1_ATTACK_V3_ROUTE_R_H9_DECISION_TABLE',
        'prepared_by': 'SV3',
        'date': '2026-11-29',
        'scope': 'Route R (part c of attack protocol v3 r5) on DS1, N = 22; DS2 not opened; development numbers',
        'criterion_declared_before_run': {
            'source': {'path': PROTOCOL, 'sha256': PINNED[PROTOCOL], 'lock': {'path': LOCK, 'sha256': PINNED[LOCK]},
                       'section': 'part_c_rho2_and_s0c_noise_control.action_set_rules_declared_before_run'},
            'gate_exact': str(gate_exact), 'gate': float(gate_exact), 'Pi_min': PI_MIN,
            'rules': {x: rules[x] for x in ('pass_on_DS1', 'control_selected', 'only_R2_selected', 'neither')},
        },
        'noise_free_reference': {
            s: {'Pi_v3': part_b['Pi_v3'][s]['Pi_v3'], 'ci95': {x: part_b['Pi_v3'][s]['ci95'][x] for x in ('low', 'high')},
                'winner': part_b['Pi_v3'][s]['winner']} for s in ('s2', 's0c')},
        'points': points,
        'selected_on_DS1': selected,
        'reading': reading,
        'decision_table_ASI_v3_section_2': [
            {'case': 'Only S2 + rho2 reaches both Pi conditions', 'holds_on_DS1': bool(selected['R2'] and not selected['C0c'])},
            {'case': 'S0c + noise (C0c) reaches both Pi conditions', 'holds_on_DS1': bool(selected['C0c'])},
            {'case': 'Neither configuration reaches them', 'holds_on_DS1': reading == 'neither'},
        ],
        'decision': SV1,
        'effort': EFFORT,
        'limitations': LIMITATIONS,
        'inputs': {
            f'{C}/receipt.json': PINNED[f'{C}/receipt.json'],
            f'{ABD}/receipt.json': PINNED[f'{ABD}/receipt.json'],
            f'{C}/results/part-c-result.json': copies[f'{C}/results/part-c-result.json'],
            f'{C}/results/utility.json': copies[f'{C}/results/utility.json'],
            f'{ABD}/results/part-b-result.json': receipt_abd['tracked_copies'][f'{ABD}/results/part-b-result.json'],
        },
    }


def num(x, d=3):
    return f'{x:.{d}f}'.replace('.', ',')


MODE_VI = {'consecutive': 'liên tiếp', 'scattered': 'rải rác'}
AGG_VI = {'hard': 'đa số', 'soft': 'mềm', 'mean': 'trung bình'}


def markdown(t):
    ref = t['noise_free_reference']
    lines = [
        '| Cấu hình | Mục tiêu | α_t | macro-F1 | Π (CI95) | Kẻ tấn công mạnh nhất (Π) | Π_k10 '
        '| Kẻ tấn công mạnh nhất (Π_k10) | Π_k10 liên tiếp / rải rác | Dựng lại NRMSE / Pearson | Đạt trên DS1 |',
        '|---|---|---|---|---|---|---|---|---|---|---|',
    ]
    for r in t['points']:
        bm, w = r['Pi_k10_by_mode'], r['Pi_k10_winner']
        lines.append(
            f"| {'S2 + ρ2 (R2)' if r['config'] == 'R2' else 'S0c + nhiễu (C0c)'} | {TARGET_LABEL[r['target']]} "
            f"| {num(r['alpha_t'], 4)} | {num(r['macro_f1'], 4)} "
            f"| {num(r['Pi'])} ({num(r['Pi_ci95']['low'])}–{num(r['Pi_ci95']['high'])}) | {r['Pi_winner']} "
            f"| {num(r['Pi_k10'])} | {w['attacker']}; {MODE_VI[w['mode']]}, {AGG_VI[w['aggregator']]} "
            f"| {num(bm['consecutive']['Pi_k'])} / {num(bm['scattered']['Pi_k'])} "
            f"| {num(r['reconstruction']['NRMSE_mean'])} / {num(r['reconstruction']['pearson_mean'])} "
            f"| {'Có' if r['pass_on_DS1'] else 'Không'} |")
    lines += [
        '',
        f"Mốc macro-F1 {num(t['criterion_declared_before_run']['gate'], 4)}; Π_min = 0,5. Không nhiễu (phần b, ρ0): "
        f"Π(s2) = {num(ref['s2']['Pi_v3'])}, Π(S0c) = {num(ref['s0c']['Pi_v3'])}.",
        '',
        '| Kết quả tại macro-F1 ≥ 0,5398 (bảng quyết định, Hướng xử lý ASI bản 3 mục 2) | Đúng trên DS1 |',
        '|---|---|',
    ]
    names = ['Chỉ S2 + ρ2 đạt Π ≥ 0,5 theo nhịp và khi gộp 10 nhịp', 'S0c + nhiễu đạt cùng hai điều kiện',
             'Không cấu hình nào đạt']
    for name, row in zip(names, t['decision_table_ASI_v3_section_2']):
        lines.append(f"| {name} | {'Có' if row['holds_on_DS1'] else 'Không'} |")
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true', help='compare with the files on disk and write nothing')
    args = ap.parse_args()
    table = build()
    outputs = {'h9_decision_table.json': json.dumps(table, ensure_ascii=False, indent=1) + '\n',
               'h9_decision_table.md': markdown(table)}
    names = ['h9_decision_table.json', 'h9_decision_table.md', 'make_h9_table.py']
    blobs = {n: outputs[n].encode('utf-8') for n in outputs}
    blobs['make_h9_table.py'] = (HERE / 'make_h9_table.py').read_bytes()
    sums = ''.join(f'{hashlib.sha256(blobs[n]).hexdigest()} *{n}\n' for n in names).encode('utf-8')
    blobs['SHA256SUMS.txt'] = sums
    if args.check:
        bad = [n for n, b in blobs.items() if not (HERE / n).is_file() or (HERE / n).read_bytes() != b]
        need(not bad, f'differs from the regenerated content: {", ".join(bad)}')
        print(f'H9 check OK: reading {table["reading"]}, {len(table["points"])} points')
        return
    for n, b in blobs.items():
        if n != 'make_h9_table.py':
            (HERE / n).write_bytes(b)
    print(f'H9 written: reading {table["reading"]}, {len(table["points"])} points')


if __name__ == '__main__':
    main()
