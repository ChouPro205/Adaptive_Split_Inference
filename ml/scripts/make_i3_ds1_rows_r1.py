"""SV3 rows of the I3 v1 LUT on DS1, revision r1 (contract I3 v1, locked 2026-12-22 at commit 71346f8, section 9 item 1).

Builds a DRAFT LUT document (schema asi-i3-lut/1) that holds only SV3's DS1 rows, so that SV1's locked validator
(contracts/i3_ref/i3_lut_v1.py) accepts it and SV1 can merge the rows into lut.json without editing them by hand:
- macro_F1 on DS1_val for s0-raw (FP32 and INT8_ref), s0-s0c (FP32), s1..s9-int8 (INT8_ref) and s10-fp32 (FP32) from the
  DS2 quality dry run v2, and for s10-int8 (INT8_full) from the s10 INT8 package (row validation_all: 4 records, 9,523 beats);
- payload_B of s0-s0c on DS1_val (codec_ref): Rice body + 2 B FP16 scale, mean, p95, max, recomputed from the per_beat file;
- Pi (k = 1) and Pi_k10 on DS1 from attack v3 r5 parts b and d, for every split r5 measured. s10 has no Pi row (L11).
Version r0 (ml/scripts/make_i3_ds1_rows.py, made for draft 2 of the contract) is kept unchanged. No value of r0 changes.
Reads only committed files, pinned by SHA-256 of their content in Git (LF). No MITDB, no DS2, no model run.

    python -I -B ml/scripts/make_i3_ds1_rows_r1.py --output ml/results/i3-ds1-rows-r1
    python -I -B ml/scripts/make_i3_ds1_rows_r1.py --output ml/results/i3-ds1-rows-r1 --check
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
CREATED_UTC = '2026-12-24T00:00:00Z'   # build date; fixed so that --check reproduces the bytes
LUT_ID = 'sv3-ds1-rows-r1'
G5_PROTOCOL = {'id': 'ASI-G5-SIM-PROTOCOL v2', 'sha256': 'e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64'}
CHECKPOINT_A = 'fcf3f8469f0671871aa1a9bafe0aea5053d10ccd2b7f8b60f015738454171e2c'
M1_V4_PROTOCOL = ('ml/configs/mitdb_m1_baseline_protocol_v4.json', '7f9eb564176f1a14e521c91e464f4fb79eb77b792e6be69fd884374b8b471e18')
ATTACK_PROTOCOL = ('ml/configs/mitdb_m1_attack_protocol_v3_r5.json', '9235b795ec53b9d4c79e90cad4f1114c260e05b8070c67a62fc23be656ca82fb')
S10_INT8_PLAN = ('ml/configs/s10_int8_ptq_plan_v1.json', 'fe4a33f94357a160bd26b9e1ba715c0c9908e2ea75b0705c22270b4946d44480')
S0C_REF = ('ml/provenance/s0c-v1/s0c_v1_ref.py', '323ffabaa255f80de9730279e7d0abee7571125bb61d1c36e871dc113bcaf0a0')
S0C_CHECK = ('ml/provenance/s0c-v1/s0c_v1_check_ds1val.json', 'a8d8121f0b5ef0fde8e5902b8df8d0f37f37e12fe809f06665e179ec316445dc')
WEEK10 = ('results/week10/device/analysis/table_iii_week10.csv', 'b43f94bc7002a59fea9758d385602d8150c97697645f4e125d7862be9a128384')
S10_INT8_MANIFEST = ('ml/results/s10-int8-v1/manifest.json', '85320b92d09ff6511b7ee4649a036e0c3813a69bd1306e0bc85db968ae52913c')
ABD = 'ml/provenance/m1-attack-v3-abd-run-20261127/'
RECEIPT = (ABD + 'receipt.json', 'e3996a01b843ebbaca696b57f4cb167d600c6ee5e396a9ef13a8e428f0cc730c')
S10_LOGITS = (ABD + 'results/s10-rho0.json', 'c94de04f150db3ceead8ed86b4388e8f1e476660055040327d89b7b12225de03')
DRY, PARTB, PARTD, INT8, PER_BEAT = ('sv3-ds1val-quality-dryrun-v2', 'sv3-ds1-attack-v3-r5-partb', 'sv3-ds1-attack-v3-r5-partd',
                                     'sv3-ds1val-s10-int8-v1', 'sv3-ds1val-s0c-per-beat')
SOURCES = {  # source_id: (path, sha256 of the content in Git, kind, description)
    DRY: ('ml/provenance/ds2-quality-v2-dryrun-20261203/summary.json', '869c12bfd8a492773de1b9ca070d4762448d11e36d199d57f7c17157d34ba789',
          'summary', 'Dry run v2 của script DS2 chất lượng trên DS1 validation (03/12): macro-F1 theo đường, s0c_payload'),
    INT8: ('ml/results/s10-int8-v1/quality.json', 'cacd1c85b84da593e379b5b59a27f72f454a7be5691ff56c273c3ebfd97b4bc7',
           'summary', 'Gói s10 INT8 v1 (KA4, 24/12): macro-F1 của bản tham chiếu số nguyên trên DS1 validation'),
    PER_BEAT: ('ml/results/s0c-per-beat-ds1val/s0c_per_beat_ds1val.csv', '1c103431d2bbde0179fcbcb09a4899ad8ce014e08f5212377479cc28543b7a53',
               'per_beat', 'Số byte thân Rice S0c của từng nhịp DS1 validation (cột record_id, r_peak_sample, body_B); payload_B = body_B + 2, '
                           'khung của nhịp = payload_B + 74'),
    PARTB: (ABD + 'results/part-b-result.json', 'c3ffb3986c4c4aeb793bf8cee654c8b08416b62653f2cbf6a6820fe65e22c159',
            'summary', 'Π_v3 k = 1, DS1, attack v3 r5 phần b'),
    PARTD: (ABD + 'results/part-d-result.json', 'eb9465568d73bedf0ac67fa6bfd161e831afc23ee0f038006c9ccd024ec3c375',
            'summary', 'Π_k theo k, DS1, attack v3 r5 phần d'),
}
FRAME_FIXED_B, FRAME_PER_CHANNEL_B = 68, 6   # I1 v2: frame = payload_B + 68 + 6 C (payload_B holds the 2 B scale of each channel)
# macro-F1 rows of the dry run: (action_id, I3 path, dry-run path key, note)
MACRO_F1_PATHS = [('s0-raw', 'FP32', 'fp32_A', 'toàn mô hình FP32 (cùng số với s10-fp32); đường G5-early của s0 raw khi chưa có DPU (protocol §3.1)'),
                  ('s0-raw', 'INT8_ref', 'int8_s0', 'đầu vào lượng tử INT8 + scale FP16 (registry v2) như payload s0 raw, rồi FP32; chỉ để so với DPU'),
                  ('s0-s0c', 'FP32', 's0c', 'x_c do bộ giải tham chiếu S0c v1 dựng lại, mô hình FP32 trên CPU (protocol §14.1, G5-early)')]
MACRO_F1_PATHS += [(f's{s}-int8', 'INT8_ref', f'int8_s{s}', f'head FP32, biên s{s} INT8 + scale FP16 (registry v2), tail FP32 trên CPU')
                   for s in range(1, 10)]
MACRO_F1_PATHS += [('s10-fp32', 'FP32', 'fp32_A', 'toàn mô hình FP32 (fp32_A)')]
# Pi rows: (r5 split key, action_id, I3 path). Observed tensor of r5: registry v2 INT8 + FP16 scale of the FP32 head of A,
# dequantized; S0c: x_c of the reference decoder.
PI_SPLITS = [('s0', 's0-raw', 'INT8_ref'), ('s0c', 's0-s0c', 'FP32')] + [(f's{s}', f's{s}-int8', 'INT8_ref') for s in range(1, 10)]


def need(ok, msg):
    if not ok:
        raise SystemExit(f'make_i3_ds1_rows_r1: {msg}')


def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], check=True, capture_output=True).stdout


def last_commit(path):
    out = git('log', '-1', '--format=%H', '--', path).decode('ascii').strip()
    need(len(out) == 40, f'{path} has no commit')
    return out


def pinned(path, digest):
    """Content of the file in Git at HEAD (the LF bytes the contract hashes, section 4.3), checked against its pin and the disk."""
    blob = git('show', f'HEAD:{path}')
    need(hashlib.sha256(blob).hexdigest() == digest, f'{path} differs from the pinned SHA-256')
    need((ROOT/path).read_bytes().replace(b'\r\n', b'\n') == blob, f'{path} differs from its committed content')
    return blob


def load(path, digest):
    return json.loads(pinned(path, digest).decode('utf-8'))


def row(**kw):
    base = {'action_id': None, 'radio_id': None, 'ci95_low': None, 'ci95_high': None, 'ci_method': 'none', 'attack': None,
            'checkpoint_sha256': None}
    base.update(kw)
    return base


def build_actions():
    table = {int(r['split']): r for r in csv.DictReader(io.StringIO(pinned(*WEEK10).decode('utf-8')))}
    out = []
    for s in range(11):
        payload, c, length = (int(table[s][k]) for k in ('bytes_payload', 'channels', 'length'))
        if s == 10:   # nothing is sent; the week 10 table lists the 15 B of the logits, which r5 observed but G5 never sends
            out += [{'action_id': f's10-{h}', 's': 10, 'payload': 'none', 'head': h, 'rho': 'rho0', 'sends_data': False, 'payload_B': 0,
                     'frame_B': 0} for h in ('fp32', 'int8')]
            continue
        need(payload == c*length + 2*c, f's{s}: payload differs from C L + 2 C')
        frame = payload + FRAME_FIXED_B + FRAME_PER_CHANNEL_B*c
        out.append({'action_id': 's0-raw' if s == 0 else f's{s}-int8', 's': s, 'payload': 'raw' if s == 0 else 'tensor_int8', 'head': 'fp32',
                    'rho': 'rho0', 'sends_data': True, 'payload_B': payload, 'frame_B': frame})
        if s == 0:
            out.append({'action_id': 's0-s0c', 's': 0, 'payload': 's0c', 'head': 'fp32', 'rho': 'rho0', 'sends_data': True, 'payload_B': None,
                        'frame_B': None})
    return out


def macro_f1_row(aid, path, r, protocol, source, where, what):
    ci = r['macro_f1_NSVF_fixed4_ci95']
    need(ci['method'] == 'patient bootstrap, percentile' and ci['patients'] == 4 and r['samples'] == 9523, f'{aid} {path}: row or CI method')
    return row(
        row_id=f'ds1val-{aid}-{path.lower().replace("_", "-")}-macro-f1', action_id=aid, dataset='DS1_val', path=path, metric='macro_F1',
        unit='1', stat='estimate', value=r['macro_f1_NSVF_fixed4'], ci95_low=ci['low'], ci95_high=ci['high'], ci_method='bootstrap',
        n=ci['patients'], n_unit='patient', n_patients=ci['patients'], n_beats=r['samples'], checkpoint_sha256=CHECKPOINT_A,
        protocol_sha256=protocol, source_id=source,
        note=(f'macro-F1 bốn lớp N, S, V, F (fixed4), DS1 validation đủ 4 bản ghi ({r["samples"]} nhịp; dòng validation_all của {where}); '
              f'giá trị đúng {r["macro_f1_NSVF_fixed4_exact"]} (dùng cho ngưỡng Fraction); CI95 bootstrap theo bệnh nhân, percentile, '
              f'{ci["resamples"]} lần, seed {ci["seed"]}; chỉ 4 bệnh nhân nên khoảng rất thô; {what}'))


def macro_f1_rows(dry, int8):
    out = []
    for aid, path, key, what in MACRO_F1_PATHS:
        p = dry['paths'][key]
        need(p['checkpoint_sha256'] == CHECKPOINT_A, f'{key}: not checkpoint A')
        out.append(macro_f1_row(aid, path, p['rows']['validation_all'], M1_V4_PROTOCOL[1], DRY, f'dry run v2, đường {key}', what))
    run = int8['runs'][int8['delivered_method']]
    need(int8['plan']['sha256'] == S10_INT8_PLAN[1] and run['gate']['passes'] is True, 's10 INT8: plan or gate')
    need(run['rows']['fp32_A']['validation_all'] == dry['paths']['fp32_A']['rows']['validation_all'], 's10 INT8: FP32 reference differs from the dry run')
    out.append(macro_f1_row('s10-int8', 'INT8_full', run['rows']['int8_s10']['validation_all'], S10_INT8_PLAN[1], INT8, 'gói s10 INT8 v1',
                            f'cả mạng bằng số nguyên, lượng tử sau huấn luyện của checkpoint A (cách {int8["delivered_method"]}), bản tham chiếu '
                            's10_int8_ref.py; chưa phải kết quả chạy trên dongle'))
    return out


def percentile_95(values):
    """numpy.percentile(values, 95), linear interpolation, on integers."""
    v = sorted(values)
    pos = 95*(len(v) - 1)
    i, frac = divmod(pos, 100)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i])*frac/100


def payload_rows(dry, check, beats):
    pay = dry['s0c_payload']['validation_all']
    body, total = pay['body_B'], pay['body_plus_fp16_scale_B']
    need(pay['beats'] == check['beats'] == len(beats) and
         body == {'mean': check['body_B_mean'], 'p95': check['body_B_p95'], 'max': check['body_B_max']}, 'S0c bytes differ from the S0c v1 check')
    need(body == {'mean': sum(beats)/len(beats), 'p95': percentile_95(beats), 'max': max(beats)}, 'S0c bytes differ from the per_beat file')
    out = []
    for stat in ('mean', 'p95', 'max'):
        need(total[stat] == body[stat] + 2, f'payload {stat}: body + 2 B scale')
        out.append(row(
            row_id=f'ds1val-s0-s0c-codec-ref-payload-b-{stat}', action_id='s0-s0c', dataset='DS1_val', path='codec_ref',
            metric='payload_B', unit='B', stat=stat, value=total[stat], n=pay['beats'], n_unit='beat', n_beats=pay['beats'],
            protocol_sha256=S0C_REF[1], source_id=DRY,
            note=(f'payload S0c = thân Rice + 2 B scale FP16, chưa gồm phần đầu khung I1 (khung của nhịp = payload_B + 74, C = 1); thân Rice: '
                  f'{body[stat]}; phân bố trên đủ {pay["beats"]} nhịp DS1 validation (không phải ước lượng nên không có CI); tính lại từ nguồn '
                  f'per_beat {PER_BEAT} cho cùng số; bộ mã tham chiếu s0c_v1_ref.py')))
    return out


def pi_rows(partb, partd, n_test):
    out, missing = [], []
    for key, aid, path in PI_SPLITS:
        need((key in partb['Pi_v3']) == (key in partd['rows']), f'{key}: measured in only one of parts b and d')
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
            checkpoint_sha256=CHECKPOINT_A, protocol_sha256=ATTACK_PROTOCOL[1], source_id=PARTB,
            note=('Π_v3 = 1 − max Adv trên B_naive và B_composite (phần b), k = 1, rho0; phần test DS1 của phép chia tấn công, '
                  '22 bệnh nhân đều có trong tập train của A, chỉ là cảnh báo sớm; CI95 bootstrap khối 10 nhịp trong từng bệnh '
                  'nhân, 2000 lần' + extra)))
        k10 = partd['rows'][key]['k']['10']
        w, ci = k10['winner'], k10['ci95_winner']
        win = [r for r in k10['rows'] if (r['mode'], r['attacker'], r['aggregator']) == (w['mode'], w['attacker'], w['aggregator'])]
        need(len(win) == 1 and ci['method'] == 'percentiles over draws' and ci['draws'] == 200, f'{key}: k = 10 winner row or CI')
        out.append(row(
            row_id=f'ds1-{aid}-{path.lower().replace("_", "-")}-pi-k10', action_id=aid, dataset='DS1', path=path, metric='Pi_k10', unit='1',
            stat='estimate', value=k10['Pi_k'], ci95_low=ci['low'], ci95_high=ci['high'], ci_method='percentile_draws', n=22, n_unit='block',
            n_draws=ci['draws'], n_patients=22, n_beats=n_test, attack=f'attack-v3-r5 k=10 worst: {w["attacker"]}, {w["mode"]}, {w["aggregator"]}',
            checkpoint_sha256=CHECKPOINT_A, protocol_sha256=ATTACK_PROTOCOL[1], source_id=PARTD,
            note=('Π_k10 = 1 − max Adv trên 2 chế độ chọn nhịp x 3 cách gộp x mọi biến thể (r5), k = 10, rho0, DS1; '
                  f'CI95 percentile trên {ci["draws"]} lần rút, mỗi lần 22 khối (một khối mỗi bệnh nhân); '
                  'phần d của r5 ghi trạng thái DISCUSSION_ONLY, không phải luật quyết định')))
    return out, missing


def build():
    data = {sid: pinned(path, digest) for sid, (path, digest, _, _) in SOURCES.items()}
    dry, int8, partb, partd = (json.loads(data[k].decode('utf-8')) for k in (DRY, INT8, PARTB, PARTD))
    need(dry['dry_run']['DS2_opened'] is False and dry['script_version'] == 2, 'dry run summary')
    manifest = load(*S10_INT8_MANIFEST)
    need(manifest['ds2_opened'] is False and manifest['checkpoint']['sha256'] == CHECKPOINT_A
         and manifest['files']['quality.json'] == SOURCES[INT8][1], 's10 INT8 manifest')
    receipt = load(*RECEIPT)
    for item in (ATTACK_PROTOCOL, M1_V4_PROTOCOL, S10_INT8_PLAN, S0C_REF):
        pinned(*item)
    need(receipt['bindings']['protocol_sha256'] == ATTACK_PROTOCOL[1], 'receipt is bound to another attack protocol')
    n_test = load(*S10_LOGITS)['parts']['test']
    need(n_test == 24475, 'DS1 attack test size')
    per_beat = list(csv.DictReader(io.StringIO(data[PER_BEAT].decode('utf-8'))))
    need(len({(r['record_id'], r['r_peak_sample']) for r in per_beat}) == len(per_beat) == 9523, 'per_beat join key')

    pis, missing = pi_rows(partb, partd, n_test)
    rows = macro_f1_rows(dry, int8) + payload_rows(dry, load(*S0C_CHECK), [int(r['body_B']) for r in per_beat]) + pis
    sources = [{'source_id': sid, 'owner': 'SV3', 'kind': kind, 'path': path, 'sha256': digest, 'commit': last_commit(path), 'description': desc}
               for sid, (path, digest, kind, desc) in SOURCES.items()]
    need({s['source_id'] for s in sources if s['kind'] == 'summary'} == {r['source_id'] for r in rows}, 'a summary source has no row')
    doc = {'schema': 'asi-i3-lut/1', 'lut_id': LUT_ID, 'status': 'DRAFT', 'created_utc': CREATED_UTC,
           'energy_reference': 'gross_5V_VBUS', 'protocol': G5_PROTOCOL, 'confirmations': [], 'actions': build_actions(),
           'radio_states': [], 'sources': sources, 'rows': rows}
    return doc, missing


def canonical_bytes(doc):
    """Contract I3 L16: UTF-8, sort_keys, indent 1, LF, one final LF."""
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + '\n').encode('utf-8')


def outputs():
    doc, missing = build()
    by_design = 'Π = 1 theo cấu tạo, không gửi dữ liệu'
    gaps = {'lut_id': LUT_ID,
            'pi_by_construction': {'s10-fp32': by_design, 's10-int8': by_design},
            'pi_not_measured_by_attack_v3_r5': missing,
            'notes': ['Attack v3 r5 đo Π trên DS1 cho s0, s0c, s2, s4, s5, s8, s9; I3 v1 mục 5 cho phép dòng DS1 thiếu bốn hành động còn lại. '
                      'Phụ lục b17 (17 cặp B_composite) chưa chạy, chờ SV1 ký file cho phép.',
                      'Π của logits s10 (r5) là trường hợp giả định, chỉ ở bảng riêng tư của bài.',
                      's0-rice: SV1 cấp hành động và payload_B; macro_F1, Pi, Pi_k10 tra dòng của s0-raw (I3 v1 mục 7), nên file này không có dòng.',
                      'Đường DPU trên DS1_val không có dòng; G5-early dùng INT8_ref (s1–s9) hoặc FP32 (s0-raw).']}
    blobs = {'sv3_ds1_rows_r1.json': canonical_bytes(doc),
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
        print(f'make_i3_ds1_rows_r1 check OK ({len(doc["rows"])} rows, Python {sys.version.split()[0]})')
        return 0
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f'written {len(doc["rows"])} rows, {len(doc["actions"])} actions; Pi not measured by r5 for {", ".join(missing)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
