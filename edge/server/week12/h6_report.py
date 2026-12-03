"""Verify and summarize H6 timing and FP32 versus KV260 label parity."""
import argparse
import csv
from pathlib import Path

import numpy as np

from h6_replay import PATHS, read, save, seal, sha
from evidence import verify

WEEK10_MS = {'S0c':57.4, 'S1':99.5}
TIMINGS = ('decode_ms','tail_ms','native_tail_ms','total_ms','overhead_ms')


def rows(folder):
    verify(folder,'SHA256SUMS')
    if read(folder/'status.json')['status'] != 'PASS_EXECUTION':
        raise ValueError(f'Board execution failed: {folder}')
    with (folder/'requests.csv').open() as stream:
        data = list(csv.DictReader(stream))
    if len({row['request_id'] for row in data}) != len(data):
        raise ValueError('Duplicate request ID')
    return data


def timing(folder):
    raw = rows(folder)
    report = {}
    for path in PATHS:
        cases = [r for r in raw if r['path']==path and r['status']=='OK' and r['eligible']=='1'
                 and r['q']=='0' and r['response_cache_hit']=='False']
        if len(cases)<200:
            raise ValueError(f'{path}: fewer than 200 valid requests')
        for row in cases:
            times = [int(row[k]) for k in ('rx_ns','decode_start_ns','decode_end_ns',
                                           'tail_start_ns','tail_end_ns','label_ns')]
            if times != sorted(times):
                raise ValueError('Non-monotonic timing')
        stats = {}
        for phase in TIMINGS:
            values = np.array([float(r[phase]) for r in cases])
            if not np.isfinite(values).all() or np.any(values < -1e-12):
                raise ValueError(f'Invalid timing: {path} {phase}')
            p50,p95 = np.percentile(values,[50,95])
            stats[phase] = dict(mean=float(values.mean()),p50=float(p50),p95=float(p95))
        report[path] = dict(n=len(cases), week10_mean_ms=WEEK10_MS[path], **stats)
    return report


def parity(board, reference, output):
    verify(reference,'SHA256SUMS')
    if read(board/'run.json')['samples_sha256'] != sha(reference/'samples.json'):
        raise ValueError('Board used a different payload inventory')
    expected = {(path,row['sample_id']):row for path, cases in read(reference/'samples.json').items() for row in cases}
    selected = read(reference/'selection.json')
    report = {}
    result = []
    for row in rows(board):
        sample = expected.pop((row['path'],row['sample_id']))
        if (row['dataset'] != sample['dataset'] or row['record_id'] != sample['record_id']
            or row['r_peak_sample'] != str(sample['r_peak_sample'])
            or row['payload_sha256'] != sample['payload_sha256']
            or row['status'] != 'OK'):
            raise ValueError(f'Payload or sample mismatched: {row["sample_id"]}')
        label_board = int(row['label'])
        match = label_board == sample['label_python']
        tensor_match = row['decoded_sha256'] == sample['decoded_sha256']
        result.append(dict(path=row['path'],dataset=row['dataset'],sample_id=row['sample_id'],
            record_id=row['record_id'],r_peak_sample=row['r_peak_sample'],request_id=row['request_id'],
            label_python=sample['label_python'],label_board=label_board,match=match,
            payload_sha256=row['payload_sha256'],model_sha256=row['model_sha256'],
            decoder_bytes_match=tensor_match,decoded_sha256_board=row['decoded_sha256'],
            decoded_sha256_python=sample['decoded_sha256'],logits_board=row['logits'],
            logits_python=sample['logits_python']))
        stats = report.setdefault(row['path'],{}).setdefault(row['dataset'],dict(n=0,match=0,tensor_match=0))
        stats['n'] += 1
        stats['match'] += match
        stats['tensor_match'] += tensor_match
    if expected:
        raise ValueError('Missing label comparison records')
    for path in PATHS:
        if report[path]['golden20']['n'] != 20 or report[path]['ds1_val']['n'] != len(selected['sample_index']):
            raise ValueError('Invalid label comparison scope')
    with (output/'label_parity.csv').open('x',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=result[0])
        writer.writeheader()
        writer.writerows(result)
    return report, [r for r in result if not r['match'] or not r['decoder_bytes_match']]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('timing','labels','reference','output'):
        parser.add_argument(name,type=Path)
    a = parser.parse_args()
    a.output.mkdir()
    performance = timing(a.timing)
    matches, deviations = parity(a.labels,a.reference,a.output)
    save(a.output/'deviations.json',deviations)
    save(a.output/'summary.json',dict(status='REVIEW_LABEL_DEVIATIONS' if deviations else 'PASS_MEASURED',
        scope='Offline full H2 draft frame replay on KV260 with Package A',
        previous_measurement_scope='Week 10 original uncompressed S0 and S1; timing boundaries differ',
        timing=performance,labels=matches,
        raw_manifests={k:sha(getattr(a,k)/'SHA256SUMS') for k in ('timing','labels','reference')}))
    seal(a.output,'SHA256SUMS')


if __name__ == '__main__':
    main()
