"""SV3 rows of the I3 v1 LUT on DS2 (contract I3 v1, locked 2026-12-22), for G5-final. Written before the DS2 privacy round.

A DRAFT document (schema asi-i3-lut/1) with only SV3's rows, row test_main (21 records, 202 left out):
- macro_F1: the DPU paths of s0-raw, s0-s0c and s1..s9 (SV2's files scored by SV3, SV2 confirms), the CPU paths of the quality round for
  comparison, FP32 for s10-fp32, and INT8_full for s10-int8 from the DS2 privacy round;
- payload_B of s0-s0c on DS2 (codec_ref): mean, p95, max;
- Pi (k = 1) and Pi_k10 of every action that sends data; at s1, s3, s6, s7 an upper bound. s10 has no Pi row (L11).
The quality numbers are pinned here. The numbers of the privacy round come from the committed receipts of ds2_privacy_receipt.py, so this
file is not changed after they are seen. Reads only committed files. No per-beat file is a source: they are listed in gaps.json.

    python -B ml/scripts/make_i3_ds2_rows.py --attack-receipt <run>/attack/receipt.json --s10-receipt <run>/s10-int8/receipt.json --output ml/results/i3-ds2-rows
    (--check compares; --without-s10 "<reason>" replaces --s10-receipt when item s10 was dropped)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_i3_ds1_rows_r1 as r1  # noqa: E402

ROOT, LUT_ID = r1.ROOT, 'sv3-ds2-rows-r0'
R1_SCRIPT = ('ml/scripts/make_i3_ds1_rows_r1.py', '17a459c0bdc4261a57cdd38264cdbacd4bf97c14c4bb9720539630781664746d')
PLAN = ('ml/configs/mitdb_m1_ds2_privacy_plan_v1.json', '86111f14cbbb1e8737855200cc5d74ce1b57b6f9f8f63b28364dfeabb81b52c1')
RECEIPT_TYPE = 'M1_DS2_PRIVACY_RECEIPT_REPORT_ONLY'
CPU, DPU, PARTB, PARTD, B17, K17, S10 = (f'sv3-ds2-{x}' for x in ('quality-cpu', 'quality-dpu', 'attack-partb', 'attack-partd', 'attack-b17-b', 'attack-b17-k', 's10-int8'))
QUALITY = {
    CPU: ('ml/provenance/ds2-quality-round-20261210/summary.json', '5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78',
          'Lượt DS2 chất lượng 10/12: macro-F1 theo đường CPU, s0c_payload'),
    DPU: ('ml/provenance/ds2-dpu-check-20261221/check_dpu_ds2.json', 'b41de04b6c8bd7c20c8bb892c738d0e6a2d7772fb9acbd4def3c321c9198bd94',
          'Chấm 11 tệp dự đoán DPU của SV2 trên DS2 (21/12), khớp T4')}
ATTACK_FILES = {PARTB: ('part-b-result.json', 'Lượt DS2 riêng tư, mục a: Π_v3 k = 1'), PARTD: ('part-d-result.json', 'Lượt DS2 riêng tư, mục a: bỏ phiếu k nhịp'),
                B17: ('b17-result.json', 'Lượt DS2 riêng tư, mục b17: 17 cặp B_composite từ s1, s3, s6, s7 (cận trên của Π)'),
                K17: ('k17-result.json', 'Lượt DS2 riêng tư, mục k17: bỏ phiếu k nhịp của 17 cặp (cận trên của Π_k)')}
BOUND = 'upper bound, no attacker trained at this split'
BOUND_NOTE = 'CẬN TRÊN: không có kẻ tấn công huấn luyện riêng tại điểm này, Π thật chỉ có thể thấp hơn hoặc bằng'
NO_SOFT_ON_DS1 = ('s0', 's2', 's4', 's5', 's8')
REMOVED = ('s0-s0c', 's1-int8', 's2-int8', 's3-int8')       # DPU path below the gate (SV1, 2026-12-21; protocol G5 v2 section 3.1)
CPU_PATHS = [x for x in r1.MACRO_F1_PATHS if x[:2] != ('s0-raw', 'FP32')]     # that row is the whole FP32 model, already at s10-fp32
N, BEATS = 21, 47552                    # row test_main of the quality numbers
ATTACK_TEST = (22919, 21)               # test beats and patients of the plan (data.counts)


def need(ok, msg):
    if not ok:
        raise SystemExit(f'make_i3_ds2_rows: {msg}')


def committed_json(path):
    """A committed JSON file whose bytes on disk are those of HEAD, and its SHA-256."""
    blob = r1.git('show', f'HEAD:{path}')
    need((ROOT/path).read_bytes().replace(b'\r\n', b'\n') == blob, f'{path} differs from its committed content')
    return json.loads(blob.decode('utf-8')), hashlib.sha256(blob).hexdigest()


def load_receipt(path, part):
    doc, digest = committed_json(path)
    need(doc['type'] == RECEIPT_TYPE and doc['part'] == part and doc['run']['exit_code'] == 0 and doc['scope']['DS2_opened'] is True, f'{path}: not a completed receipt of {part}')
    need((doc['bindings']['plan']['path'], doc['bindings']['plan']['sha256']) == PLAN, f'{path}: another plan')
    need(doc['second_computation']['status'] == 'ALL_EQUAL_WITHIN_1e-12', f'{path}: second computation')
    return doc, digest


def result_file(receipt, name):
    """(path, SHA-256, content) of one tracked copy of a receipt."""
    found = [(p, h) for p, h in receipt['tracked_copies'].items() if p.rsplit('/', 1)[1] == name]
    need(len(found) == 1, f'{name}: not one tracked copy')
    return (*found[0], json.loads(r1.pinned(*found[0]).decode('utf-8')))


# ---------- rows ----------

def f1_row(aid, path, report, protocol, source, what):
    ci = report['macro_f1_NSVF_fixed4_ci95']
    need(ci['method'] == 'patient bootstrap, percentile' and ci['patients'] == N and report['samples'] == BEATS, f'{aid} {path}: row or CI method')
    return r1.row(row_id=f'ds2-{aid}-{path.lower().replace("_", "-")}-macro-f1', action_id=aid, dataset='DS2', path=path, metric='macro_F1', unit='1', stat='estimate',
                  value=report['macro_f1_NSVF_fixed4'], ci95_low=ci['low'], ci95_high=ci['high'], ci_method='bootstrap', n=N, n_unit='patient', n_patients=N, n_beats=BEATS,
                  checkpoint_sha256=r1.CHECKPOINT_A, protocol_sha256=protocol, source_id=source,
                  note=(f'macro-F1 bốn lớp N, S, V, F (fixed4), DS2 dòng test_main (21 bản ghi, bỏ 202; {BEATS} nhịp); giá trị đúng {report["macro_f1_NSVF_fixed4_exact"]} '
                        f'(dùng cho ngưỡng Fraction); CI95 bootstrap theo bệnh nhân, percentile, {ci["resamples"]} lần, seed {ci["seed"]}; {what}'))


def quality_rows(cpu, dpu):
    need(cpu['test_main_equals_aux22_without_202'] is True and dpu['conditions']['met'] is True, 'quality sources')
    threshold, out = Fraction(cpu['gate']['threshold_exact']), []
    need(threshold == Fraction(19, 20)*Fraction(cpu['paths']['fp32_A']['rows']['test_main']['macro_f1_NSVF_fixed4_exact']), 'gate threshold')
    for key, aid in [(f'dpu_s{s}', 's0-raw' if s == 0 else f's{s}-int8') for s in range(10)] + [('dpu_s0c', 's0-s0c')]:
        x = dpu['reported_only'][key]
        report, passes = x['score']['rows']['test_main'], x['score']['gate']['passes']
        need(passes is (Fraction(report['macro_f1_NSVF_fixed4_exact']) >= threshold) and passes is (aid not in (*REMOVED, 's0-raw')), f'{key}: gate')
        verdict = 'qua cổng tiện ích 19/20' if passes else ('TRƯỢT cổng tiện ích 19/20 nhưng vẫn giữ theo protocol G5 v2 mục 3.1: mọi kết quả dùng hành động này (cả rice) phải đánh dấu'
                                                            if aid == 's0-raw' else 'TRƯỢT cổng tiện ích 19/20, bị loại khỏi tập hành động của G5-final')
        extra = f'; {x["xc_mismatch"]["beats"]} nhịp lệch x_c' if key == 'dpu_s0c' else ''
        out.append(f1_row(aid, 'DPU', report, r1.M1_V4_PROTOCOL[1], DPU, f'đường của G5-final, {key}: dự đoán của SV2 trên KV260, SV3 chấm{extra}; {verdict}'))
    for aid, path, key, what in CPU_PATHS:
        p = cpu['paths'][key]
        need(p['checkpoint_sha256'] == r1.CHECKPOINT_A, f'{key}: not checkpoint A')
        role = 'đường của G5-final' if aid == 's10-fp32' else 'đường CPU, chỉ để so với DPU'
        out.append(f1_row(aid, path, p['rows']['test_main'], r1.M1_V4_PROTOCOL[1], CPU, f'{role}; {what.replace(" (protocol §14.1, G5-early)", "")}'))
    pay = cpu['s0c_payload']['test_main']
    for stat in ('mean', 'p95', 'max'):
        need(pay['body_plus_fp16_scale_B'][stat] == pay['body_B'][stat] + 2 and pay['beats'] == BEATS, f'payload {stat}')
        out.append(r1.row(row_id=f'ds2-s0-s0c-codec-ref-payload-b-{stat}', action_id='s0-s0c', dataset='DS2', path='codec_ref', metric='payload_B', unit='B', stat=stat,
                          value=pay['body_plus_fp16_scale_B'][stat], n=BEATS, n_unit='beat', n_beats=BEATS, protocol_sha256=r1.S0C_REF[1], source_id=CPU,
                          note=(f'payload S0c = thân Rice + 2 B scale FP16, chưa gồm phần đầu khung I1 (khung của nhịp = payload_B + 74, C = 1); thân Rice: {pay["body_B"][stat]}; '
                                f'phân bố trên đủ {BEATS} nhịp DS2 test_main (không phải ước lượng nên không có CI); bộ mã tham chiếu s0c_v1_ref.py')))
    return out


def s10_row(run, cpu):
    need(run['path'] == 's10-int8' and run['DS2_opened'] is True and run['gate']['threshold_exact'] == cpu['gate']['threshold_exact'], 's10 INT8 result')
    report, passes = run['rows']['test_main'], run['gate']['passes']
    need(passes is (Fraction(report['macro_f1_NSVF_fixed4_exact']) >= Fraction(run['gate']['threshold_exact'])), 's10 INT8 gate')
    return f1_row('s10-int8', 'INT8_full', report, PLAN[1], S10, 'đường của G5-final: bản tham chiếu số nguyên s10_int8_ref.py của gói s10 INT8 v1, khớp dongle từng byte trên bộ golden ('
                  + run['s10_golden_evidence'] + '); ' + ('qua' if passes else 'TRƯỢT') + ' cổng tiện ích 19/20 trên DS2')


def pi_rows(partb, partd, b17, k17):
    out, (test, patients) = [], ATTACK_TEST
    need((b17['test_beats'], b17['n_identities']) == ATTACK_TEST, 'DS2 attack test size')
    for key, aid, path in r1.PI_SPLITS:
        bound = key in b17['Pi_upper']
        need(bound != (key in partb['Pi_v3']) and bound == (key in k17['rows']) and bound != (key in partd['rows']), f'{key}: not in exactly one of the two items')
        rec, vote = (b17['Pi_upper'][key], k17['rows'][key]) if bound else (partb['Pi_v3'][key], partd['rows'][key])
        need(not bound or rec['bound'] == vote['bound'] == BOUND, f'{key}: the upper bound label is missing')
        ci, k1, k10 = rec['ci95'], vote['k']['1'], vote['k']['10']
        value = rec['Pi_upper' if bound else 'Pi_v3']
        need(ci['block_beats'] == 10 and ci['resamples'] == 2000, f'{key}: CI')
        lead, letter = (BOUND_NOTE + '. ' if bound else ''), 'b17' if bound else 'a'
        low = ''
        if k1['Pi_k'] < value:
            w = k1['winner']
            low = f'; bỏ phiếu ở k = 1 cho {k1["Pi_k"]:.4f} ({w["mode"]}, {w["attacker"]}, {w["aggregator"]}), thấp hơn giá trị này'
        common = {'action_id': aid, 'dataset': 'DS2', 'path': path, 'unit': '1', 'stat': 'estimate', 'n_patients': patients, 'n_beats': test, 'checkpoint_sha256': r1.CHECKPOINT_A,
                  'protocol_sha256': PLAN[1]}
        stem = f'ds2-{aid}-{path.lower().replace("_", "-")}'
        out.append(r1.row(row_id=f'{stem}-pi', metric='Pi', value=value, ci95_low=ci['low'], ci95_high=ci['high'], ci_method='bootstrap_block', n=test, n_unit='beat',
                          attack=f'ds2-privacy-v1 k=1 strongest: {rec["winner"]}', source_id=B17 if bound else PARTB,
                          note=(f'{lead}Π = 1 − max Adv trên {len(rec["Adv_per_variant"])} biến thể tấn công (mục {letter} của plan DS2), k = 1, rho0; phần test DS2 của phép chia tấn công, '
                                f'{patients} bệnh nhân không có trong tập train của A; CI95 bootstrap khối 10 nhịp trong từng bệnh nhân, 2000 lần{low}'), **common))
        w, ci = k10['winner'], k10['ci95_winner']
        win = [r for r in k10['rows'] if (r['mode'], r['attacker'], r['aggregator']) == (w['mode'], w['attacker'], w['aggregator'])]
        need(len(win) == 1 and win[0]['ci95'] == ci and 1 - win[0]['Adv_mean'] == k10['Pi_k'], f'{key}: k = 10 winner row')
        if w['mode'] == 'scattered':
            need(ci['method'] == 'percentiles over draws' and ci['draws'] == 200, f'{key}: k = 10 CI')
            sampling = {'ci_method': 'percentile_draws', 'n': patients, 'n_unit': 'block', 'n_draws': ci['draws']}
            text = f'CI95 percentile trên {ci["draws"]} lần rút, mỗi lần {patients} khối (một khối mỗi bệnh nhân)'
        else:
            need(ci['method'] == 'within-patient block bootstrap' and ci['resamples'] == 2000, f'{key}: k = 10 CI')
            sampling = {'ci_method': 'bootstrap_block', 'n': win[0]['blocks'], 'n_unit': 'block'}
            text = f'CI95 bootstrap {ci["resamples"]} lần trên {win[0]["blocks"]} khối 10 nhịp liên tiếp, trong từng bệnh nhân'
        shared = ''
        if key in NO_SOFT_ON_DS1:
            like = 1 - max(r['Adv_mean'] for r in k10['rows'] if not (r['attacker'] == f'{key} B_naive' and r['aggregator'] == 'soft'))
            shared = f'; số so với DS1 (bỏ cách soft của {key} B_naive, DS1 không có) là {like:.4f}'
        out.append(r1.row(row_id=f'{stem}-pi-k10', metric='Pi_k10', value=k10['Pi_k'], ci95_low=ci['low'], ci95_high=ci['high'],
                          attack=f'ds2-privacy-v1 k=10 worst: {w["attacker"]}, {w["mode"]}, {w["aggregator"]}', source_id=K17 if bound else PARTD,
                          note=(f'{lead}Π_k10 = 1 − max Adv trên 2 chế độ chọn nhịp x 3 cách bỏ phiếu (hard, soft, mean) x {len(vote["attackers"])} biến thể, đủ mọi cách bỏ phiếu{shared}; '
                                f'k = 10, rho0, DS2; {text}; chỉ để thảo luận, không phải luật quyết định'), **sampling, **common))
    return out


# ---------- document ----------

def build(attack_receipt, s10_receipt=None, without_s10=None):
    need((s10_receipt is None) != (without_s10 is None), 'give --s10-receipt, or --without-s10 with the reason')
    r1.pinned(*R1_SCRIPT)
    for item in (PLAN, r1.M1_V4_PROTOCOL, r1.S0C_REF):
        r1.pinned(*item)
    cpu, dpu = (r1.load(*QUALITY[k][:2]) for k in (CPU, DPU))
    sources = {k: v for k, v in QUALITY.items()}
    receipt, digest = load_receipt(attack_receipt, 'attack')
    need(receipt['items'] == ['a', 'b17', 'k17'], 'Pi is needed for every action that sends data: items a, b17 and k17')
    built, data = {'attack': {'path': attack_receipt, 'sha256': digest}}, {}
    for sid, (name, text) in ATTACK_FILES.items():
        path, h, data[sid] = result_file(receipt, name)
        sources[sid] = (path, h, text)
    rows, end = quality_rows(cpu, dpu), receipt['run']['end_utc']
    if s10_receipt is not None:
        other, digest = load_receipt(s10_receipt, 's10-int8')
        path, h, run = result_file(other, 'run-result.json')
        sources[S10] = (path, h, 'Lượt DS2 riêng tư, mục s10: nhãn và macro-F1 của mạng s10 INT8')
        built['s10-int8'], end = {'path': s10_receipt, 'sha256': digest}, max(end, other['run']['end_utc'])
        rows.append(s10_row(run, cpu))
    rows += pi_rows(*(data[k] for k in (PARTB, PARTD, B17, K17)))
    need({r['source_id'] for r in rows} == set(sources), 'a source has no row')
    doc = {'schema': 'asi-i3-lut/1', 'lut_id': LUT_ID, 'status': 'DRAFT', 'created_utc': end, 'energy_reference': 'gross_5V_VBUS', 'protocol': r1.G5_PROTOCOL, 'confirmations': [],
           'actions': r1.build_actions(), 'radio_states': [], 'rows': rows,
           'sources': [{'source_id': sid, 'owner': 'SV3', 'kind': 'summary', 'path': path, 'sha256': h, 'commit': r1.last_commit(path), 'description': text}
                       for sid, (path, h, text) in sources.items()]}
    by_design = 'Π = 1 theo cấu tạo, không gửi dữ liệu'
    beats = {'ds2-m1-quality/predictions.csv': cpu['files_sha256']['predictions.csv'], 'ds2-m1-quality/s0c_stream.csv': cpu['files_sha256']['s0c_stream.csv'],
             **{f'ds2-dpu-kv260/{k}.csv': v['sha256'] for k, v in dpu['files'].items()}}
    if s10_receipt is not None:
        beats['s10-int8/predictions.csv'] = run['predictions']['sha256']
    gaps = {'lut_id': LUT_ID, 'built_from_receipts': built, 'pi_by_construction': {'s10-fp32': by_design, 's10-int8': by_design}, 'pi_not_measured': [],
            'pi_upper_bound_only': {f'{k}-int8': BOUND for k in data[B17]['Pi_upper']}, 's10_int8_without_ds2_row': without_s10,
            'below_the_utility_gate_on_dpu': {'kept_and_marked': ['s0-raw', 's0-rice'], 'removed_from_G5_final': list(REMOVED)},
            'per_beat_files_outside_git': beats,
            'notes': ['Các file từng nhịp không đưa lên GitHub, chỉ SV1 và SV3 giữ, nên không có trong `sources`; G5-final ghép macro-F1 thật từ các file này theo (record_id, r_peak_sample).',
                      'Dòng DPU: SV2 cấp tệp dự đoán, SV3 chấm và sinh dòng, SV2 xác nhận (I3 v1 mục 2).',
                      'Dòng FP32 của s0-raw không có: đó là cả mạng FP32, đã có ở s10-fp32.',
                      'Ở s1, s3, s6, s7, Π và Π_k10 chỉ là cận trên. Dưới Π_min = 0,5 thì cận trên đủ để nói điểm đó không đạt; không dùng cận trên để nói một điểm đạt.',
                      'Π_k10 trên DS2 dùng đủ mọi cách bỏ phiếu. Khi so với DS1 thì dùng số ở comparison-ds1-ds2.json, chỉ gồm các cách cả hai bên đều có.',
                      's0-rice: SV1 cấp hành động và payload_B; macro_F1, Pi, Pi_k10 tra dòng của s0-raw (I3 v1 mục 7), nên file này không có dòng.',
                      'Không số nào ở đây được dùng để chọn cấu hình, ngưỡng hay hành động (plan DS2, reading_declared_before_run).']}
    return doc, gaps


def outputs(*args, **kw):
    doc, gaps = build(*args, **kw)
    blobs = {'sv3_ds2_rows_r0.json': r1.canonical_bytes(doc), 'gaps.json': (json.dumps(gaps, ensure_ascii=False, indent=1) + '\n').encode('utf-8')}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return doc, gaps, blobs


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--attack-receipt', required=True, help='repository path of the committed receipt of items a, b17, k17')
    p.add_argument('--s10-receipt', help='repository path of the committed receipt of item s10')
    p.add_argument('--without-s10', help='reason, when item s10 was dropped')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    doc, _, blobs = outputs(a.attack_receipt, a.s10_receipt, a.without_s10)
    out = ROOT/a.output if not a.output.is_absolute() else a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print(f'make_i3_ds2_rows check OK ({len(doc["rows"])} rows, Python {sys.version.split()[0]})')
        return 0
    need(not out.exists(), 'the output directory exists')
    out.mkdir(parents=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f'written {len(doc["rows"])} rows, {len(doc["actions"])} actions, {len(doc["sources"])} sources')
    return 0


if __name__ == '__main__':
    sys.exit(main())
