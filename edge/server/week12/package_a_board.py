"""KV260 T6 profiling and T7 offline I1 service parity for sealed Package A."""
import argparse
import csv
from functools import partial
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'edge/server/week10'))
from backend import CacheBackend
from bench import packet_data, single_baseline
from evidence import package, save, seal, sha, verify
from service import Receiver, i1

sys.path.insert(0, str(ROOT / 'edge/runtime'))
from profile_tail_models import LOAD, TIMED, environment, stats, validate


def read(path):
    return json.loads(path.read_text())


def verify_models(deploy, config):
    verify(deploy, 'sha256sum_bundle.txt')
    if sha(deploy / 'sha256sum_bundle.txt') != config['bundle_sha256']:
        raise ValueError('Bundle inventory SHA-256 differs from config')
    models = {str(s): sha(deploy / f'release/models/tail_s{s}.xmodel') for s in range(10)}
    if models != config['models']:
        raise ValueError('Model SHA-256 differs from D.8 lock')
    return models


def profile(a):
    baseline = read(a.deploy / 'baseline/profile_edge.json')
    cfg = baseline['configuration']
    old = {row['split']: row for row in baseline['splits']}
    env = os.environ.copy()
    env['LD_LIBRARY_PATH'] = str(a.cpu_ops) + ':' + env.get('LD_LIBRARY_PATH', '')
    comparisons = []
    for s in range(10):
        records, samples = [], []
        for load in range(cfg['loads']):
            prefix = a.output / f's{s}_load_{load+1}'
            raw = prefix.with_suffix('.json')
            cmd = [str(a.runner), '--model', str(a.deploy / f'release/models/tail_s{s}.xmodel'),
                   '--input', str(a.deploy / f'golden/z_s{s}.npy'), '--split', str(s),
                   '--warmup', str(cfg['warmup']), '--repeats', str(cfg['repeats']), '--output', str(raw)]
            save(prefix.with_suffix('.command.json'), cmd)
            print(f'T6 s{s} load {load+1}/{cfg["loads"]}', flush=True)
            with prefix.with_suffix('.log').open('x') as log:
                subprocess.run(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=cfg['timeout_s'], check=True)
            record = read(raw)
            samples.extend(validate(record, s, cfg['warmup'], cfg['repeats']))
            records.append(record)
        for phase, source, names in (
            ('loading', records, LOAD),
            ('first_inference', [r['first_inference'] for r in records], TIMED),
            ('steady', samples, TIMED),
        ):
            for metric in names:
                before = old[s][phase][metric]
                after = stats([r[metric] for r in source])
                comparisons.append(dict(split=s, phase=phase, metric=metric, n=after['n'],
                                        old_mean_ms=before['mean_ms'], new_mean_ms=after['mean_ms'],
                                        delta_mean_ms=after['mean_ms']-before['mean_ms'],
                                        old_p95_ms=before['p95_ms'], new_p95_ms=after['p95_ms']))
    with (a.output / 'comparison.csv').open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=comparisons[0].keys())
        writer.writeheader()
        writer.writerows(comparisons)
    return {'splits': 10, 'measured_iterations': cfg['loads']*cfg['repeats']*10,
            'baseline_sha256': sha(a.deploy / 'baseline/profile_edge.json'),
            'comparison_scope': 'Same profiler settings; original Week 6 inputs and Package A golden differ'}


def service(a, model_check):
    folder = a.session / 'inputs/packets'
    vectors = package(folder)
    i1_profile = i1.load_profile(ROOT / 'contracts/sv3_week5_approved_registry_v2.json')
    baseline = single_baseline(a, folder, vectors, i1_profile)
    worker = CacheBackend(a.runner, a.deploy, a.cpu_ops, a.deploy / 'backend.json',
                          a.output / 'worker.log', verify_models=model_check)
    mismatches = []
    try:
        save(a.output / 'backend.json', worker.metadata)
        receiver = Receiver(worker)
        with (a.output / 'requests.jsonl').open('x') as log:
            for rid, vector in enumerate(vectors, 1):
                _, req, q, _ = packet_data(folder, vector, i1_profile)
                frame = i1.encode_request(rid, req.model_profile_id, req.split.split_id,
                                         req.split.channels, req.split.length, req.scales, q)
                _, row = receiver.handle('OFFLINE_PACKAGE_A', frame, 0.0)
                index = vector['vector_index']
                match = (row['result'] == 'OK' and row['split_s'] == baseline[str(index)]['split_s']
                         and row['logits_hex_le'] == baseline[str(index)]['logits_hex_le']
                         and not row['response_cache_hit'])
                log.write(json.dumps(dict(row, vector_index=index, parity_match=match), allow_nan=False) + '\n')
                log.flush()
                if not match:
                    mismatches.append(index)
    finally:
        worker.close()
    rc = worker.transport.process.returncode
    if mismatches or rc or set(worker.contexts) != set(range(10)):
        raise ValueError(f'T7 parity mismatch={mismatches}, worker exit={rc}, contexts={sorted(worker.contexts)}')
    return {'vectors': len(vectors), 'model_contexts': len(worker.contexts), 'transport': 'offline I1 P0',
            'parity': 'bit-exact versus Package A single-input runner', 'worker_exit': rc}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('profile', 'service'))
    for name in ('deploy', 'runner', 'cpu-op-dir', 'output', 'session', 'single-runner'):
        p.add_argument('--' + name, type=lambda value: Path(value).resolve(),
                       required=name in ('deploy', 'runner', 'cpu-op-dir', 'output'))
    a = p.parse_args()
    a.cpu_ops = a.cpu_op_dir
    if platform.system() != 'Linux' or platform.machine() != 'aarch64':
        p.error('Requires KV260 Linux aarch64')
    if a.mode == 'service' and (a.session is None or a.single_runner is None):
        p.error('Service requires --session and --single-runner')
    a.output.mkdir()
    config = read(a.deploy / 'backend.json')
    model_check = partial(verify_models, config=config)
    try:
        hashes = model_check(a.deploy)
        plugins = {path.name: sha(path) for path in a.cpu_ops.glob('libvart_op_imp_*.so')}
        if plugins != config['plugins']:
            raise ValueError('CPU plugin SHA-256 differs from known deployment')
        save(a.output / 'run.json', dict(mode=a.mode, model_sha256=hashes, plugins=plugins,
                                        runner_sha256=sha(a.runner), bundle_sha256=config['bundle_sha256'],
                                        environment=environment()))
        detail = profile(a) if a.mode == 'profile' else service(a, model_check)
        save(a.output / 'status.json', dict(status='PASS', **detail))
    except Exception as error:
        save(a.output / 'status.json', dict(status='FAIL', error=str(error)))
        raise
    finally:
        seal(a.output)
    print(a.output / 'status.json')


if __name__ == '__main__':
    main()
