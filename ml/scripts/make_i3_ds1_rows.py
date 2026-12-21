"""SV3 rows of the I3 v1 LUT on DS1 (contract I3 v1-draft2, SV1 commit 9e27d91, section 9 item 1).

Builds a DRAFT LUT document (schema asi-i3-lut/1) that holds only SV3's DS1 rows, so that SV1's validator
(contracts/i3_ref/i3_lut_v1.py) can check it and SV1 can merge the rows into lut.json:
- macro_F1 on DS1_val for s0-raw (FP32 and INT8_ref), s0-s0c (FP32), s1..s9-int8 (INT8_ref) and s10 (FP32),
  from the DS2 quality dry run v2 (row validation_all: 4 records, 9,523 beats);
- payload_B of s0-s0c on DS1_val (codec_ref): Rice body + 2 B FP16 scale, mean, p95, max;
- Pi (k = 1) and Pi_k10 on DS1 from attack v3 r5 parts b and d, for every split r5 measured.
Reads only committed files, pinned by SHA-256 of their content in Git (LF). No MITDB, no DS2, no model run.

    python -I -B ml/scripts/make_i3_ds1_rows.py --output ml/results/i3-ds1-rows
    python -I -B ml/scripts/make_i3_ds1_rows.py --output ml/results/i3-ds1-rows --check
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CREATED_UTC = '2026-12-03T00:00:00Z'   # build date; fixed so that --check reproduces the bytes
LUT_ID = 'sv3-ds1-rows-r0'
G5_PROTOCOL = {'id': 'g5-sim-protocol-v2-draft3 (experiments/g5_sim/protocol_v2.md, dev/device-sv1 9e27d91)',
               'sha256': '0c8c34d80e8b0db75a32c5514a39b58dbc43952cc7c88af0aa5f930ad6d533b6'}
CHECKPOINT_A = 'fcf3f8469f0671871aa1a9bafe0aea5053d10ccd2b7f8b60f015738454171e2c'
M1_V4_PROTOCOL = ('ml/configs/mitdb_m1_baseline_protocol_v4.json', '7f9eb564176f1a14e521c91e464f4fb79eb77b792e6be69fd884374b8b471e18')
ATTACK_PROTOCOL = ('ml/configs/mitdb_m1_attack_protocol_v3_r5.json', '9235b795ec53b9d4c79e90cad4f1114c260e05b8070c67a62fc23be656ca82fb')
S0C_REF = ('ml/provenance/s0c-v1/s0c_v1_ref.py', '323ffabaa255f80de9730279e7d0abee7571125bb61d1c36e871dc113bcaf0a0')
WEEK10 = ('results/week10/device/analysis/table_iii_week10.csv', 'b43f94bc7002a59fea9758d385602d8150c97697645f4e125d7862be9a128384')
ABD = 'ml/provenance/m1-attack-v3-abd-run-20261127/'
SOURCES = {  # source_id: (path, sha256 of the content in Git, description)
    'sv3-ds1val-quality-dryrun-v2': ('ml/provenance/ds2-quality-v2-dryrun-20261203/summary.json',
                                     '869c12bfd8a492773de1b9ca070d4762448d11e36d199d57f7c17157d34ba789',
                                     'Dry run v2 của script DS2 chất lượng trên DS1 validation (03/12): macro-F1 theo đường, s0c_payload'),
    'sv3-ds1-attack-v3-r5-partb': (ABD + 'results/part-b-result.json', None, 'Π_v3 k = 1, DS1, attack v3 r5 phần b'),
    'sv3-ds1-attack-v3-r5-partd': (ABD + 'results/part-d-result.json', None, 'Π_k theo k, DS1, attack v3 r5 phần d'),
    'sv3-ds1-attack-v3-r5-s10': (ABD + 'results/s10-rho0.json', None, 'Π trên logits s10, DS1, attack v3 r5 phần a'),
    'sv3-ds1-attack-v3-r5-receipt': (ABD + 'receipt.json', None, 'Receipt lượt a, b, d: SHA protocol r5 và plan'),
}
# macro-F1 rows: (action_id, I3 path, dry-run path key, note)
MACRO_F1_PATHS = [('s0-raw', 'FP32', 'fp32_A', 'toàn mô hình FP32 (cùng số với s10); đường G5-early của s0 raw khi chưa có DPU (protocol §3.1)'),
                  ('s0-raw', 'INT8_ref', 'int8_s0', 'đầu vào lượng tử INT8 + scale FP16 (registry v2) như payload s0 raw, rồi FP32; chỉ để so với DPU'),
                  ('s0-s0c', 'FP32', 's0c', 'x_c do bộ giải tham chiếu S0c v1 dựng lại, mô hình FP32 trên CPU (protocol §14.1, G5-early)')]
MACRO_F1_PATHS += [(f's{s}-int8', 'INT8_ref', f'int8_s{s}', f'head FP32, biên s{s} INT8 + scale FP16 (registry v2), tail FP32 trên CPU')
                   for s in range(1, 10)]
MACRO_F1_PATHS += [('s10', 'FP32', 'fp32_A', 'toàn mô hình FP32 (fp32_A)')]
# Pi rows: (r5 split key, action_id, I3 path). Observed tensor of r5: registry v2 INT8 + FP16 scale of the FP32 head of A,
# dequantized; S0c: x_c of the reference decoder; s10: FP32 logits quantized like every split (r5 logits_definition).
PI_SPLITS = [('s0', 's0-raw', 'INT8_ref'), ('s0c', 's0-s0c', 'FP32')] + [(f's{s}', f's{s}-int8', 'INT8_ref') for s in range(1, 10)]


def need(ok, msg):
    if not ok:
        raise SystemExit(f'make_i3_ds1_rows: {msg}')


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], check=True, capture_output=True).stdout


def git_blob(path):
    """Content of the file in Git at HEAD (the LF bytes the contract hashes, section 4.3)."""
    return git('show', f'HEAD:{path}')


def last_commit(path):
    out = git('log', '-1', '--format=%H', '--', path).decode('ascii').strip()
    need(len(out) == 40, f'{path} has no commit')
    return out


def pinned(path, digest):
    blob = git_blob(path)
    need(digest is None or hashlib.sha256(blob).hexdigest() == digest, f'{path} differs from the pinned SHA-256')
    need((ROOT/path).read_bytes().replace(b'\r\n', b'\n') == blob, f'{path} differs from its committed content')
    return blob


def row(**kw):
    base = {'action_id': None, 'radio_id': None, 'ci95_low': None, 'ci95_high': None, 'ci_method': 'none', 'attack': None,
            'checkpoint_sha256': None}
    base.update(kw)
    return base


def macro_f1_rows(dry):
    paths = dry['paths']
    out = []
    for aid, path, key, what in MACRO_F1_PATHS:
        p = paths[key]
        need(p['checkpoint_sha256'] == CHECKPOINT_A, f'{key}: not checkpoint A')
        r = p['rows']['validation_all']
        ci = r['macro_f1_NSVF_fixed4_ci95']
        need(ci['method'] == 'patient bootstrap, percentile' and ci['patients'] == 4, f'{key}: CI method')
        out.append(row(
            row_id=f'ds1val-{aid}-{path.lower().replace("_", "-")}-macro-f1', action_id=aid, dataset='DS1_val', path=path,
            metric='macro_F1', unit='1', stat='estimate', value=r['macro_f1_NSVF_fixed4'], ci95_low=ci['low'], ci95_high=ci['high'],
            ci_method='bootstrap', n=ci['patients'], n_unit='patient', n_patients=ci['patients'], n_beats=r['samples'],
            checkpoint_sha256=CHECKPOINT_A, protocol_sha256=M1_V4_PROTOCOL[1], source_id='sv3-ds1val-quality-dryrun-v2',
            note=(f'macro-F1 bốn lớp N, S, V, F (fixed4), DS1 validation đủ 4 bản ghi ({r["samples"]} nhịp; dòng validation_all '
                  f'của dry run v2, đường {key}); giá trị đúng {r["macro_f1_NSVF_fixed4_exact"]} (dùng cho ngưỡng Fraction); '
                  f'CI95 bootstrap theo bệnh nhân, percentile, {ci["resamples"]} lần, seed {ci["seed"]}; chỉ 4 bệnh nhân nên '
                  f'khoảng rất thô; {what}')))
    return out


def payload_rows(dry, check_json):
    pay = dry['s0c_payload']['validation_all']
    body, total = pay['body_B'], pay['body_plus_fp16_scale_B']
    need(pay['beats'] == check_json['beats'] and body == {'mean': check_json['body_B_mean'], 'p95': check_json['body_B_p95'],
                                                          'max': check_json['body_B_max']}, 'S0c bytes differ from the S0c v1 check')
    out = []
    for stat in ('mean', 'p95', 'max'):
        need(total[stat] == body[stat] + 2, f'payload {stat}: body + 2 B scale')
        out.append(row(
            row_id=f'ds1val-s0-s0c-codec-ref-payload-b-{stat}', action_id='s0-s0c', dataset='DS1_val', path='codec_ref',
            metric='payload_B', unit='B', stat=stat, value=total[stat], n=pay['beats'], n_unit='beat', n_beats=pay['beats'],
            protocol_sha256=S0C_REF[1], source_id='sv3-ds1val-quality-dryrun-v2',
            note=(f'payload S0c = thân Rice + 2 B scale FP16, chưa gồm phần đầu khung I1; thân Rice: {body[stat]}; '
                  f'phân bố trên đủ {pay["beats"]} nhịp DS1 validation (không phải ước lượng nên không có CI); trùng '
                  f'ml/provenance/s0c-v1/s0c_v1_check_ds1val.json; bộ mã tham chiếu s0c_v1_ref.py')))
    return out


def pi_rows(partb, partd, s10, n_test, protocol):
    out, missing = [], []
    for key, aid, path in PI_SPLITS:
        if key not in partb['Pi_v3']:
            missing.append(aid)
            continue
        rec = partb['Pi_v3'][key]
        ci = rec['ci95']
        need(ci['block_beats'] == 10 and ci['resamples'] == 2000, f'{key}: CI')
        k1 = partd['rows'][key]['k']['1']
        extra = ''
        if k1['Pi_k'] < rec['Pi_v3']:
            w = k1['winner']
            extra = (f'; phần d ở k = 1 cho {k1["Pi_k"]:.4f} ({w["mode"]}, {w["attacker"]}, {w["aggregator"]}; '
                     f'22 khối mỗi lần rút x 200 lần rút), thấp hơn Π_v3')
        out.append(row(
            row_id=f'ds1-{aid}-{path.lower().replace("_", "-")}-pi', action_id=aid, dataset='DS1', path=path, metric='Pi', unit='1',
            stat='estimate', value=rec['Pi_v3'], ci95_low=ci['low'], ci95_high=ci['high'], ci_method='bootstrap_block',
            n=n_test, n_unit='beat', n_patients=22, n_beats=n_test, attack=f'attack-v3-r5 k=1 strongest: {rec["winner"]}',
            checkpoint_sha256=CHECKPOINT_A, protocol_sha256=protocol, source_id='sv3-ds1-attack-v3-r5-partb',
            note=('Π_v3 = 1 − max Adv trên B_naive và B_composite (phần b), k = 1, rho0; phần test DS1 của phép chia tấn công, '
                  '22 bệnh nhân đều có trong tập train của A, chỉ là cảnh báo sớm; CI95 bootstrap khối 10 nhịp trong từng bệnh '
                  'nhân, 2000 lần' + extra)))
    b = s10['B_naive']
    out.append(row(
        row_id='ds1-s10-int8-ref-pi-logits', action_id='s10', dataset='DS1', path='INT8_ref', metric='Pi', unit='1', stat='estimate',
        value=b['Pi'], ci95_low=b['ci95']['low'], ci95_high=b['ci95']['high'], ci_method='bootstrap_block', n=n_test, n_unit='beat',
        n_patients=22, n_beats=n_test, attack='attack-v3-r5 k=1: s10 B_naive on logits', checkpoint_sha256=CHECKPOINT_A,
        protocol_sha256=protocol, source_id='sv3-ds1-attack-v3-r5-s10',
        note='Π nếu logits s10 bị gửi đi (logits FP32 lượng tử như mọi điểm cắt, 15 B). Ở G5, s10 không gửi gì nên protocol dùng Π(s10) = 1; dòng này chỉ để báo'))
    for key, aid, path in PI_SPLITS + [('s10', 's10', 'INT8_ref')]:
        if key not in partd['rows']:
            continue
        k10 = partd['rows'][key]['k']['10']
        w, ci = k10['winner'], k10['ci95_winner']
        win = [r for r in k10['rows'] if (r['mode'], r['attacker'], r['aggregator']) == (w['mode'], w['attacker'], w['aggregator'])]
        need(len(win) == 1, f'{key}: k = 10 winner row')
        if ci['method'] == 'percentiles over draws':
            method, how = 'percentile_draws', (f'CI95 percentile trên {ci["draws"]} lần rút, mỗi lần 22 khối (một khối mỗi bệnh nhân); '
                                               f'I3 chưa có n_unit cho lần rút nên n = số khối đã chấm ({ci["draws"]} x 22)')
        else:
            method, how = 'bootstrap_block', f'CI95 {ci["method"]}, {ci["resamples"]} lần'
        out.append(row(
            row_id=f'ds1-{aid}-{path.lower().replace("_", "-")}-pi-k10' + ('-logits' if aid == 's10' else ''), action_id=aid, dataset='DS1',
            path=path, metric='Pi_k10', unit='1', stat='estimate', value=k10['Pi_k'], ci95_low=ci['low'], ci95_high=ci['high'],
            ci_method=method, n=win[0]['blocks'], n_unit='block', n_patients=22, n_beats=n_test,
            attack=f'attack-v3-r5 k=10 worst: {w["attacker"]}, {w["mode"]}, {w["aggregator"]}', checkpoint_sha256=CHECKPOINT_A,
            protocol_sha256=protocol, source_id='sv3-ds1-attack-v3-r5-partd',
            note=('Π_k10 = 1 − max Adv trên 2 chế độ chọn nhịp x 3 cách gộp x mọi biến thể (r5), k = 10, rho0, DS1; ' + how
                  + '; phần d của r5 ghi trạng thái DISCUSSION_ONLY, không phải luật quyết định'
                  + ('; logits s10 chỉ để báo, G5 dùng Π(s10) = 1' if aid == 's10' else ''))))
    return out, missing


def build():
    dry = json.loads(pinned(*SOURCES['sv3-ds1val-quality-dryrun-v2'][:2]).decode('utf-8'))
    need(dry['dry_run']['DS2_opened'] is False and dry['script_version'] == 2, 'dry run summary')
    check_json = json.loads(pinned('ml/provenance/s0c-v1/s0c_v1_check_ds1val.json',
                                   'a8d8121f0b5ef0fde8e5902b8df8d0f37f37e12fe809f06665e179ec316445dc').decode('utf-8'))
    receipt = json.loads(pinned(SOURCES['sv3-ds1-attack-v3-r5-receipt'][0], None).decode('utf-8'))
    pinned(*ATTACK_PROTOCOL)
    pinned(*M1_V4_PROTOCOL)
    pinned(*S0C_REF)
    need(receipt['bindings']['protocol_sha256'] == ATTACK_PROTOCOL[1], 'receipt is bound to another attack protocol')
    partb = json.loads(pinned(SOURCES['sv3-ds1-attack-v3-r5-partb'][0], None).decode('utf-8'))
    partd = json.loads(pinned(SOURCES['sv3-ds1-attack-v3-r5-partd'][0], None).decode('utf-8'))
    s10 = json.loads(pinned(SOURCES['sv3-ds1-attack-v3-r5-s10'][0], None).decode('utf-8'))
    n_test = s10['parts']['test']
    need(n_test == 24475, 'DS1 attack test size')
    table = {int(r['split']): int(r['bytes_payload']) for r in csv.DictReader(io.StringIO(pinned(*WEEK10).decode('utf-8')))}

    actions = [{'action_id': 's0-raw', 's': 0, 'payload': 'raw', 'rho': 'rho0', 'sends_data': True, 'payload_B': table[0]},
               {'action_id': 's0-s0c', 's': 0, 'payload': 's0c', 'rho': 'rho0', 'sends_data': True, 'payload_B': None}]
    actions += [{'action_id': f's{s}-int8', 's': s, 'payload': 'tensor_int8', 'rho': 'rho0', 'sends_data': True, 'payload_B': table[s]}
                for s in range(1, 10)]
    actions += [{'action_id': 's10', 's': 10, 'payload': 'none', 'rho': 'rho0', 'sends_data': False, 'payload_B': 0}]

    sources = []
    for sid, (path, _, desc) in SOURCES.items():
        sources.append({'source_id': sid, 'owner': 'SV3', 'kind': 'summary', 'path': path,
                        'sha256': hashlib.sha256(git_blob(path)).hexdigest(), 'commit': last_commit(path), 'description': desc})
    rows = macro_f1_rows(dry) + payload_rows(dry, check_json)
    pis, missing = pi_rows(partb, partd, s10, n_test, ATTACK_PROTOCOL[1])
    rows += pis
    used = {r['source_id'] for r in rows}
    sources = [s for s in sources if s['source_id'] in used]
    doc = {'schema': 'asi-i3-lut/1', 'lut_id': LUT_ID, 'status': 'DRAFT', 'created_utc': CREATED_UTC,
           'energy_reference': 'gross_5V_VBUS', 'protocol': G5_PROTOCOL, 'confirmations': [], 'actions': actions,
           'radio_states': [], 'sources': sources, 'rows': rows}
    return doc, missing


def canonical_bytes(doc):
    """Contract I3 L16: UTF-8, sort_keys, indent 1, LF, one final LF."""
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8')


def outputs():
    doc, missing = build()
    gaps = {'pi_not_measured_by_attack_v3_r5': missing,
            'note': 'Attack v3 r5 measured Pi on DS1 for s0, s0c, s2, s4, s5, s8, s9 and s10 logits only; no row is made for the others.'}
    blobs = {'sv3_ds1_rows.json': canonical_bytes(doc),
             'gaps.json': (json.dumps(gaps, ensure_ascii=False, indent=1) + '\n').encode('utf-8')}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return doc, missing, blobs


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    doc, missing, blobs = outputs()
    out = ROOT/a.output if not a.output.is_absolute() else a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print(f'make_i3_ds1_rows check OK ({len(doc["rows"])} rows, Python {sys.version.split()[0]})')
        return 0
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f'written {len(doc["rows"])} rows; Pi not measured by r5 for {", ".join(missing)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
