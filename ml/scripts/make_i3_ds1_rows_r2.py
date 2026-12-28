"""SV3 rows of the I3 v1 LUT on DS1, revision r2: r1 plus Pi and Pi_k10 at s1, s3, s6, s7 (appendix b17 of attack v3 r5).

The 31 rows, 13 actions and 5 sources of r1 are built by the unchanged r1 script (pinned by SHA-256) and copied as they are.
r2 adds two sources and eight rows, one Pi (k = 1) and one Pi_k10 for each of the four splits, from the single DS1 run of
2026-12-26. No attacker was trained at these splits, so every new value is an UPPER BOUND of Pi; the notes and gaps.json say so.
Reads only committed files, pinned by SHA-256 of their content in Git (LF). No MITDB, no DS2, no model run.

    python -I -B ml/scripts/make_i3_ds1_rows_r2.py --output ml/results/i3-ds1-rows-r2
    python -I -B ml/scripts/make_i3_ds1_rows_r2.py --output ml/results/i3-ds1-rows-r2 --check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_i3_ds1_rows_r1 as r1  # noqa: E402

ROOT = r1.ROOT
CREATED_UTC = '2026-12-28T00:00:00Z'   # build date; fixed so that --check reproduces the bytes
LUT_ID = 'sv3-ds1-rows-r2'
R1_SCRIPT = ('ml/scripts/make_i3_ds1_rows_r1.py', '17a459c0bdc4261a57cdd38264cdbacd4bf97c14c4bb9720539630781664746d')
R1_ROWS = ('ml/results/i3-ds1-rows-r1/sv3_ds1_rows_r1.json', 'cd8280eeac1435559d9113be88645d85f171bbded25bea89dcc208a398260a8e')
APPENDIX = ('ml/configs/mitdb_m1_attack_v3_r5_appendix_b17_v1.json', '13f0c15ae1d763f45bf837ce857e5e2c9b246bf9bcebe8c6b1db612887ca5a27')
AUTHORIZATION_SHA = 'a1fe2f309e072045b460dcd286a2ab24f5efaf0145a28fe9afd6bbd2e8de4e39'
RUN = 'ml/provenance/m1-attack-v3-b17-run-20261226/'
RECEIPT = (RUN + 'receipt.json', 'a88538093a9266420c4f53fc5ee5b74cd06db404c279f73af2f41865b0c3dc72')
B17, K17 = 'sv3-ds1-attack-v3-r5-b17-b', 'sv3-ds1-attack-v3-r5-b17-k'
SOURCES = {
    B17: (RUN + 'results/b17-result.json', '5120f8b7171fd3b5ffd8a42adab30348675a8664b07fe73f474d691a95d52e3e', 'summary',
          'Phụ lục b17 của attack v3 r5, mục b: 17 cặp B_composite từ s1, s3, s6, s7, DS1, k = 1 (cận trên của Π)'),
    K17: (RUN + 'results/k17-result.json', '3d68ca6f94e35aec15a90b50343a70e747f4b744667933677df048bc65447647', 'summary',
          'Phụ lục b17 của attack v3 r5, mục k: bỏ phiếu k nhịp trên cùng 17 cặp, DS1 (cận trên của Π_k)'),
}
SPLITS = [(f's{s}', f's{s}-int8') for s in (1, 3, 6, 7)]
BOUND = 'upper bound, no attacker trained at this split'
BOUND_NOTE = 'CẬN TRÊN: không có kẻ tấn công huấn luyện riêng tại điểm này, Π thật chỉ có thể thấp hơn hoặc bằng'


def need(ok, msg):
    if not ok:
        raise SystemExit(f'make_i3_ds1_rows_r2: {msg}')


def pi_rows(partb, partk, n_test):
    out = []
    need(sorted(partb['Pi_upper']) == sorted(partk['rows']) == [k for k, _ in SPLITS], 'the run does not hold exactly s1, s3, s6, s7')
    for key, aid in SPLITS:
        rec, vote = partb['Pi_upper'][key], partk['rows'][key]
        ci = rec['ci95']
        need(rec['bound'] == vote['bound'] == BOUND, f'{key}: the upper bound label is missing')
        need(ci['block_beats'] == 10 and ci['resamples'] == 2000, f'{key}: CI')
        k1 = vote['k']['1']
        extra = ''
        if k1['Pi_k'] < rec['Pi_upper']:
            w = k1['winner']
            extra = (f'; mục k ở k = 1 cho {k1["Pi_k"]:.4f} ({w["mode"]}, {w["attacker"]}, {w["aggregator"]}; 22 khối mỗi lần rút x 200 lần rút), '
                     'thấp hơn giá trị này')
        common = {'action_id': aid, 'dataset': 'DS1', 'path': 'INT8_ref', 'unit': '1', 'stat': 'estimate', 'n_patients': 22, 'n_beats': n_test,
                  'checkpoint_sha256': r1.CHECKPOINT_A, 'protocol_sha256': APPENDIX[1]}
        out.append(r1.row(
            row_id=f'ds1-{aid}-int8-ref-pi', metric='Pi', value=rec['Pi_upper'], ci95_low=ci['low'], ci95_high=ci['high'],
            ci_method='bootstrap_block', n=n_test, n_unit='beat', attack=f'attack-v3-r5-b17 k=1 strongest composite: {rec["winner"]}', source_id=B17,
            note=(f'{BOUND_NOTE}. Π = 1 − max Adv trên {len(rec["Adv_per_variant"])} cặp B_composite của phụ lục b17 (mục b), k = 1, rho0; phần test DS1 của phép '
                  'chia tấn công, 22 bệnh nhân đều có trong tập train của A, chỉ là cảnh báo sớm; CI95 bootstrap khối 10 nhịp trong từng bệnh nhân, '
                  '2000 lần' + extra), **common))
        k10 = vote['k']['10']
        w, ci = k10['winner'], k10['ci95_winner']
        win = [r for r in k10['rows'] if (r['mode'], r['attacker'], r['aggregator']) == (w['mode'], w['attacker'], w['aggregator'])]
        need(len(win) == 1 and ci['method'] == 'percentiles over draws' and ci['draws'] == 200, f'{key}: k = 10 winner row or CI')
        out.append(r1.row(
            row_id=f'ds1-{aid}-int8-ref-pi-k10', metric='Pi_k10', value=k10['Pi_k'], ci95_low=ci['low'], ci95_high=ci['high'],
            ci_method='percentile_draws', n=22, n_unit='block', n_draws=ci['draws'],
            attack=f'attack-v3-r5-b17 k=10 worst composite: {w["attacker"]}, {w["mode"]}, {w["aggregator"]}', source_id=K17,
            note=(f'{BOUND_NOTE}. Π_k10 = 1 − max Adv trên 2 chế độ chọn nhịp x 3 cách gộp x {len(vote["attackers"])} cặp B_composite (phụ lục b17, mục k), '
                  f'k = 10, rho0, DS1; CI95 percentile trên {ci["draws"]} lần rút, mỗi lần 22 khối (một khối mỗi bệnh nhân); trạng thái DISCUSSION_ONLY '
                  'như phần d của r5, không phải luật quyết định'), **common))
    return out


def build():
    r1.pinned(*R1_SCRIPT)
    base, _, blobs = r1.outputs()
    need(blobs['sv3_ds1_rows_r1.json'] == r1.pinned(*R1_ROWS), 'r1 does not rebuild to its committed bytes')
    r1.pinned(*APPENDIX)
    receipt = r1.load(*RECEIPT)
    need(receipt['authorization']['sha256'] == AUTHORIZATION_SHA and receipt['bindings']['appendix_sha256'] == APPENDIX[1]
         and receipt['scope']['DS2_opened'] is False and receipt['run']['exit_code'] == 0, 'receipt: authorization, appendix, DS2 or exit code')
    need(all(receipt['tracked_copies'][path] == digest for path, digest, _, _ in SOURCES.values()), 'receipt: result files')
    partb, partk = (r1.load(*SOURCES[k][:2]) for k in (B17, K17))
    need(partb['test_beats'] == 24475 and partb['n_identities'] == 22, 'DS1 attack test size')
    doc = dict(base)
    doc.update(lut_id=LUT_ID, created_utc=CREATED_UTC, rows=base['rows'] + pi_rows(partb, partk, partb['test_beats']),
               sources=base['sources'] + [{'source_id': sid, 'owner': 'SV3', 'kind': kind, 'path': path, 'sha256': digest,
                                           'commit': r1.last_commit(path), 'description': desc}
                                          for sid, (path, digest, kind, desc) in SOURCES.items()])
    return doc


def outputs():
    doc = build()
    by_design = 'Π = 1 theo cấu tạo, không gửi dữ liệu'
    gaps = {'lut_id': LUT_ID,
            'pi_by_construction': {'s10-fp32': by_design, 's10-int8': by_design},
            'pi_not_measured': [],
            'pi_upper_bound_only': {aid: BOUND for _, aid in SPLITS},
            'notes': ['Mọi hành động có gửi dữ liệu đều có dòng Π và Π_k10 trên DS1. Ở s1, s3, s6, s7 đó chỉ là cận trên: phụ lục b17 chỉ đo B_composite, không '
                      'huấn luyện kẻ tấn công tại các điểm này.',
                      'Mọi giá trị dưới Π_min = 0,5 thì cận trên đủ để nói điểm đó không đạt; không dùng cận trên để nói một điểm đạt.',
                      'Π của logits s10 (r5) là trường hợp giả định, chỉ ở bảng riêng tư của bài.',
                      's0-rice: SV1 cấp hành động và payload_B; macro_F1, Pi, Pi_k10 tra dòng của s0-raw (I3 v1 mục 7), nên file này không có dòng.',
                      'Đường DPU trên DS1_val không có dòng; G5-early dùng INT8_ref (s1–s9) hoặc FP32 (s0-raw).']}
    blobs = {'sv3_ds1_rows_r2.json': r1.canonical_bytes(doc),
             'gaps.json': (json.dumps(gaps, ensure_ascii=False, indent=1) + '\n').encode('utf-8')}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return doc, blobs


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    doc, blobs = outputs()
    out = ROOT/a.output if not a.output.is_absolute() else a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print(f'make_i3_ds1_rows_r2 check OK ({len(doc["rows"])} rows, Python {sys.version.split()[0]})')
        return 0
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f'written {len(doc["rows"])} rows, {len(doc["actions"])} actions, {len(doc["sources"])} sources')
    return 0


if __name__ == '__main__':
    sys.exit(main())
