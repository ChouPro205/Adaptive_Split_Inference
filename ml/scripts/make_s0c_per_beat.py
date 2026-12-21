"""Per-beat S0c body bytes on DS1 validation: the per_beat source of G5 v2 section 17 ("Byte S0c theo nhip").

SV1 message 2026-12-03 evening, part 4 (e): commit a small file (record_id, r_peak_sample, body_B) as the per_beat
source (contract I3 v1 section 4.3, kind per_beat), record the SHA-256 of the full s0c_stream.csv in the same commit,
and send the full file with that SHA to SV2, so that SV2 checks the H6 decoder on all 9,523 beats before the DS2 run.

Input: s0c_stream.csv of the DS2 quality dry run v2 on DS1 validation. The file stays under the ignored ml/data; its
SHA-256 is pinned here and in the committed summary.json of that run. No MITDB, no DS2, no model run.
Checks before writing: header and column formats, row_index 0..N-1, unique join key (record_id, r_peak_sample),
body_B equal to the length of body_hex, and every beat decoded again with the bound S0c v1 reference: the SHA-256 of
the decoded x_c (360 float32 little-endian) must equal the xc_sha256 column, which is the check SV2's H6 decoder runs.
The byte statistics must equal the dry run summary and the S0c v1 check of 2026-11-25. With --predictions, the
s0c_body_B column of the dry run predictions.csv (path s0c) must equal body_B on every beat.

    python -I -B ml/scripts/make_s0c_per_beat.py --stream ml/data/ds2q-v2-dryrun-20261203/s0c_stream.csv --output ml/results/s0c-per-beat-ds1val
    python -I -B ml/scripts/make_s0c_per_beat.py --stream ml/data/ds2q-v2-dryrun-20261203/s0c_stream.csv --output ml/results/s0c-per-beat-ds1val --check
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CREATED = '2026-12-03'   # build date; fixed so that --check reproduces the bytes
BASIS = ('ml/provenance/m1-sv1-evidence-20261203/tra_loi_Ky_Anh_tong_hop_va_so_H5_20261203.txt',
         '75cbb421b2c860cbd216d57fef71ac3bd497b69c349841b76a4bd52437f455b4')
DRY_SUMMARY = ('ml/provenance/ds2-quality-v2-dryrun-20261203/summary.json',
               '869c12bfd8a492773de1b9ca070d4762448d11e36d199d57f7c17157d34ba789')
DRY_RUN = ('ml/provenance/ds2-quality-v2-dryrun-20261203/run.txt',
           '4649c81148320b509cdee820d10fc4247e2959a1505194807a25375948a1785c')
DRY_SCRIPT = ('ml/scripts/evaluate_ds2_quality_v2.py', '013b86eb4278cd6e68409cd879b5fb6b7538b8af4137d065002fa92830ffc124')
S0C_REF = ('ml/provenance/s0c-v1/s0c_v1_ref.py', '323ffabaa255f80de9730279e7d0abee7571125bb61d1c36e871dc113bcaf0a0')
S0C_CHECK = ('ml/provenance/s0c-v1/s0c_v1_check_ds1val.json', 'a8d8121f0b5ef0fde8e5902b8df8d0f37f37e12fe809f06665e179ec316445dc')
STREAM = {'file': 's0c_stream.csv', 'sha256': '0b7a30131dd2188c853379edca99e5f30073b299cc64d68d4d80acf8937680fc',
          'bytes': 1596063, 'beats': 9523, 'kept_at': 'ml/data/ds2q-v2-dryrun-20261203/ (ignored by Git, not committed)'}
PREDICTIONS_SHA = 'd662cca53d12901803c2ca095dcb0c450c566df5f0ee3f626caa62c8854fa787'
STREAM_FIELDS = ['row_index', 'record_id', 'patient_id', 'r_peak_sample', 'body_B', 'body_hex', 'scale_fp16_le_hex', 'xc_sha256']
OUT_FIELDS = ['record_id', 'r_peak_sample', 'body_B']
SCALE_B = 2
PER_BEAT_FILE = 's0c_per_beat_ds1val.csv'
DIGITS = re.compile(r'^(0|[1-9][0-9]*)$')
HEX = re.compile(r'^(?:[0-9a-f]{2})+$')
HEX4 = re.compile(r'^[0-9a-f]{4}$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(path):
    """Content of the file in Git at HEAD (LF bytes)."""
    return subprocess.run(['git', '-C', str(ROOT), 'show', f'HEAD:{path}'], check=True, capture_output=True).stdout


def pinned(path, digest):
    blob = git_blob(path)
    need(sha256(blob) == digest, f'{path} differs from the pinned SHA-256')
    need((ROOT/path).read_bytes().replace(b'\r\n', b'\n') == blob, f'{path} differs from its committed content')
    return blob


def load_reference():
    """The bound numpy S0c v1 reference, executed from its pinned committed bytes."""
    module = {'__name__': 's0c_v1_ref'}
    exec(compile(pinned(*S0C_REF), S0C_REF[0], 'exec'), module)
    need(module.get('VERSION') == 'S0C-V1', 'S0c reference version')
    return module


# ---------- stream ----------

def parse_stream(data):
    """Rows of s0c_stream.csv as dicts; refuses anything but the format the dry run writes (UTF-8, LF, fixed header)."""
    need(b'\r' not in data, 'stream must use LF line endings')
    need(data.endswith(b'\n'), 'stream must end with one LF')
    reader = csv.reader(io.StringIO(data.decode('utf-8'), newline=''))
    header = next(reader, None)
    need(header == STREAM_FIELDS, f'stream header differs: {header}')
    rows, keys = [], set()
    for i, rec in enumerate(reader):
        need(len(rec) == len(STREAM_FIELDS), f'row {i}: {len(rec)} fields')
        r = dict(zip(STREAM_FIELDS, rec))
        for f in ('row_index', 'record_id', 'r_peak_sample', 'body_B'):
            need(bool(DIGITS.match(r[f])), f'row {i}: {f} is not a non-negative integer')
        need(int(r['row_index']) == i, f'row {i}: row_index {r["row_index"]} breaks 0..N-1')
        need(r['patient_id'] == f'P{r["record_id"]}', f'row {i}: patient_id {r["patient_id"]} does not match record {r["record_id"]}')
        need(bool(HEX.match(r['body_hex'])), f'row {i}: body_hex is not lowercase hex bytes')
        need(len(r['body_hex'])//2 == int(r['body_B']), f'row {i}: body_B {r["body_B"]} differs from the body_hex length')
        need(bool(HEX4.match(r['scale_fp16_le_hex'])), f'row {i}: scale_fp16_le_hex must be 2 bytes of lowercase hex')
        need(bool(HEX64.match(r['xc_sha256'])), f'row {i}: xc_sha256 must be 64 lowercase hex')
        key = (r['record_id'], r['r_peak_sample'])
        need(key not in keys, f'row {i}: join key (record_id, r_peak_sample) = {key} repeats')
        keys.add(key)
        rows.append(r)
    need(rows, 'stream has no beat')
    return rows


def decode_all(rows, ref):
    """Decode every beat as the edge does (S0c v1 steps 6-7); the decoded x_c hash must equal xc_sha256."""
    for i, r in enumerate(rows):
        scale = np.frombuffer(bytes.fromhex(r['scale_fp16_le_hex']), dtype='<f2')[0]
        _, xc = ref['decode'](bytes.fromhex(r['body_hex']), scale)
        xc = np.asarray(xc)
        need(xc.dtype == np.float32 and xc.shape == (360,), f'row {i}: decoded x_c must be float32 [360]')
        need(sha256(xc.astype('<f4').tobytes()) == r['xc_sha256'], f'row {i}: decoded x_c differs from xc_sha256')
    return len(rows)


def size_stats(sizes):
    """Same rule as the dry run (numpy mean of int64; p95 = numpy.percentile, linear)."""
    a = np.asarray(sizes, dtype=np.int64)
    return {'mean': float(a.mean()), 'p95': float(np.percentile(a, 95)), 'max': int(a.max())}


def per_beat_bytes(rows):
    lines = [','.join(OUT_FIELDS)] + [f'{r["record_id"]},{r["r_peak_sample"]},{r["body_B"]}' for r in rows]
    return ('\n'.join(lines) + '\n').encode('ascii')


def predictions_check(data, rows):
    """s0c_body_B of the s0c path rows of predictions.csv must equal body_B, beat by beat, in the same order."""
    need(sha256(data) == PREDICTIONS_SHA, 'predictions.csv differs from the dry run')
    s0c = [p for p in csv.DictReader(io.StringIO(data.decode('utf-8'), newline='')) if p['path'] == 's0c']
    need(len(s0c) == len(rows), f'predictions.csv has {len(s0c)} s0c rows, stream has {len(rows)}')
    for p, r in zip(s0c, rows):
        need((p['row_index'], p['record_id'], p['r_peak_sample'], p['s0c_body_B'])
             == (r['row_index'], r['record_id'], r['r_peak_sample'], r['body_B']),
             f'predictions.csv row_index {p["row_index"]}: s0c_body_B or join key differs')
    return len(s0c)


# ---------- build ----------

def build(stream_data):
    pinned(*BASIS)
    pinned(*DRY_RUN)
    pinned(*DRY_SCRIPT)
    summary = json.loads(pinned(*DRY_SUMMARY).decode('utf-8'))
    check = json.loads(pinned(*S0C_CHECK).decode('utf-8'))
    need(summary['dry_run']['DS2_opened'] is False and summary['script_version'] == 2, 'dry run summary')
    need(summary['files_sha256']['s0c_stream.csv'] == STREAM['sha256'], 'dry run summary pins another s0c_stream.csv')
    need(summary['files_sha256']['predictions.csv'] == PREDICTIONS_SHA, 'dry run summary pins another predictions.csv')
    meta = summary['s0c_stream']
    need(meta['columns'] == STREAM_FIELDS and meta['beats'] == STREAM['beats'] and meta['join_key_unique'] is True
         and meta['decoded_equals_s0c_path_input'] is True, 'dry run s0c_stream entry')
    need(meta['coder'] == {'path': S0C_REF[0], 'sha256': S0C_REF[1]}, 'dry run used another S0c coder')
    need(sha256(stream_data) == STREAM['sha256'] and len(stream_data) == STREAM['bytes'],
         'stream differs from the s0c_stream.csv of the dry run (SHA-256 or size)')

    rows = parse_stream(stream_data)
    need(len(rows) == STREAM['beats'], f'stream has {len(rows)} beats, expected {STREAM["beats"]}')
    decoded = decode_all(rows, load_reference())
    body = size_stats([int(r['body_B']) for r in rows])
    payload = size_stats([int(r['body_B']) + SCALE_B for r in rows])
    ref_all = summary['s0c_payload']['validation_all']
    need(ref_all['beats'] == len(rows) and ref_all['body_B'] == body and ref_all['body_plus_fp16_scale_B'] == payload,
         'byte statistics differ from the dry run summary (validation_all)')
    need((check['beats'], check['body_B_mean'], check['body_B_p95'], check['body_B_max'])
         == (len(rows), body['mean'], body['p95'], body['max']), 'byte statistics differ from the S0c v1 check of 2026-11-25')
    records = {}
    for r in rows:
        records[r['record_id']] = records.get(r['record_id'], 0) + 1

    table = per_beat_bytes(rows)
    manifest = {
        'schema': 'sv3-s0c-per-beat/1',
        'created': CREATED,
        'basis': f'SV1 message 2026-12-03 evening, part 4 (e) ({BASIS[0]}, sha256 {BASIS[1]})',
        'dataset': 'DS1_val',
        'beats': len(rows),
        'records': records,
        'per_beat': {
            'file': PER_BEAT_FILE, 'sha256': sha256(table), 'bytes': len(table),
            'kind': 'per_beat (contract I3 v1 section 4.3); G5 v2 section 17, Byte S0c theo nhip, DS1 val',
            'columns': OUT_FIELDS, 'join_key': ['record_id', 'r_peak_sample'],
            'order': 'row_index of s0c_stream.csv, which has the same rows and order as each path of predictions.csv',
            'body_B': 'Rice body bytes of S0c v1; payload_B = body_B + 2 B FP16 scale; I1 frame header and BLE not included',
        },
        'full_stream': dict(STREAM, columns=STREAM_FIELDS, committed=False,
                            scale=meta['scale'], xc_hash=meta['xc_hash'],
                            sent_to='SV2, with this SHA-256, to check the H6 decoder on every beat before the DS2 run of 2026-12-10'),
        'produced_by': {'run': {'path': DRY_RUN[0], 'sha256': DRY_RUN[1]},
                        'summary': {'path': DRY_SUMMARY[0], 'sha256': DRY_SUMMARY[1]},
                        'script': {'path': DRY_SCRIPT[0], 'sha256': DRY_SCRIPT[1]}},
        's0c_reference': {'path': S0C_REF[0], 'sha256': S0C_REF[1]},
        'stats': {'body_B': body, 'payload_B': payload},
        'checks': {'rows_parsed': len(rows), 'row_index_contiguous': True, 'join_key_unique': True,
                   'body_B_equals_body_hex_length': len(rows), 'decoded_xc_sha256_equal': decoded,
                   'stats_equal_dry_run_summary': True, 'stats_equal_s0c_v1_check_20261125': True},
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=True, sort_keys=True, indent=1) + '\n').encode('ascii')
    blobs = {PER_BEAT_FILE: table, 'manifest.json': manifest_bytes,
             f'{STREAM["file"]}.sha256': f'{STREAM["sha256"]} *{STREAM["file"]}\n'.encode('ascii')}
    blobs['SHA256SUMS.txt'] = ''.join(f'{sha256(b)} *{k}\n' for k, b in blobs.items()).encode('ascii')
    return rows, manifest, blobs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--stream', type=Path, required=True, help='s0c_stream.csv of the DS2 quality dry run v2')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--predictions', type=Path, help='predictions.csv of the same dry run (optional cross-check)')
    p.add_argument('--check', action='store_true', help='rebuild and compare with the files in --output')
    a = p.parse_args(argv)
    try:
        rows, manifest, blobs = build(a.stream.read_bytes())
        if a.predictions is not None:
            n = predictions_check(a.predictions.read_bytes(), rows)
            print(f'PASS predictions.csv: s0c_body_B and join key equal on {n} beats')
        if a.check:
            for name, data in blobs.items():
                have = (a.output/name).read_bytes() if (a.output/name).exists() else None
                need(have == data, f'{a.output/name} differs from the rebuild')
        else:
            a.output.mkdir(parents=True, exist_ok=True)
            for name, data in blobs.items():
                (a.output/name).write_bytes(data)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as e:
        print(f'FAIL {e}', file=sys.stderr)
        return 1
    s = manifest['stats']
    print(f'PASS {manifest["beats"]} beats, records {manifest["records"]}; decoded x_c SHA-256 equal on '
          f'{manifest["checks"]["decoded_xc_sha256_equal"]}; body_B mean {s["body_B"]["mean"]}, p95 {s["body_B"]["p95"]}, '
          f'max {s["body_B"]["max"]}')
    print(f'{"checked" if a.check else "wrote"} {a.output}: ' + ', '.join(f'{k} {sha256(v)}' for k, v in blobs.items()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
