#!/usr/bin/env python3
"""Offline SV2 batch build and XIR inspection; never executes a KV260 model.

Run inside the Vitis AI 2.5 pytorch environment. Each invocation needs a fresh
output directory. Source packages and previous builds are never overwritten.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import runpy
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edge.model_profiles import BATCH_CALIBRATION, CHECKPOINT_SHAS, PACKAGES, PACKAGE_A, PACKAGE_A_MANIFEST_SHA, REGISTRY_V2

ARCH = Path('/opt/vitis_ai/compiler/arch/DPUCZDX8G/KV260/arch.json')
PACKAGE = PACKAGES[REGISTRY_V2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def authenticate_package_a(package):
    manifest_path = package / 'manifest.json'
    if manifest_path.is_symlink() or sha(manifest_path) != PACKAGE_A_MANIFEST_SHA:
        raise ValueError('Package A manifest SHA-256 differs from the pinned release')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    files = {row['path']: row for row in manifest['files']}
    entries = list(package.rglob('*'))
    actual = {p.relative_to(package).as_posix() for p in entries if p.is_file() and p != manifest_path}
    if any(p.is_symlink() for p in entries) or actual != files.keys():
        raise ValueError('Package A file inventory differs from the pinned release')
    for name, row in files.items():
        path = package / name
        if path.stat().st_size != row['file_size_bytes'] or sha(path) != row['sha256']:
            raise ValueError(f'Package A file differs: {name}')
    return {
        'status': 'PACKAGE_A_INVENTORY_VERIFIED',
        'manifest_sha256': PACKAGE_A_MANIFEST_SHA,
        'checkpoint_sha256': CHECKPOINT_SHAS[PACKAGE_A],
        'files': len(files),
    }


def package_a_preflight(package, receipt):
    import numpy as np
    import torch
    from edge import quantize_tail as qt

    directory, source_split, count = BATCH_CALIBRATION[PACKAGE_A]
    rule = json.loads((package / directory / 'rule.json').read_text(encoding='utf-8'))
    if (rule['split'] != source_split or rule['count'] != count
            or rule['validation_used'] or rule['DS2_used']):
        raise ValueError('Package A calibration rule differs from the DS1 train profile')
    with (package / 'samples.csv').open(encoding='utf-8', newline='') as stream:
        samples = list(csv.DictReader(stream))
    if len(samples) != 20 or any(int(row['sample_index']) != i or row['split'] != 'train'
                                 for i, row in enumerate(samples)):
        raise ValueError('Expected 20 ordered Package A DS1 train golden IDs')
    logits_path = package / 'golden/reference_logits.npy'
    logits = np.load(logits_path, allow_pickle=False)
    if logits.shape != (20, 5) or logits.dtype != np.float32 or not np.isfinite(logits).all():
        raise ValueError('Invalid Package A reference logits')
    full = qt.load_full_model(package / 'model/checkpoint.pt', profile=PACKAGE_A)
    tolerance = 1e-3  # Same max-abs threshold as the existing Edge FP32 golden test.
    raw_inputs = np.load(package / 'golden/z_s0.npy', allow_pickle=False)
    splits = []
    for s, shape in qt.SHAPES.items():
        golden_path = package / f'golden/z_s{s}.npy'
        calibration_path = package / directory / f'z_s{s}.npy'
        golden = np.load(golden_path, allow_pickle=False)
        calibration = np.load(calibration_path, allow_pickle=False)
        for values, rows, path in ((golden, 20, golden_path), (calibration, count, calibration_path)):
            if values.shape != (rows, *shape[1:]) or values.dtype != np.float32 or not np.isfinite(values).all():
                raise ValueError(f'Invalid activation data: {path}')
        head, tail = qt.split_modules(full, s)
        with torch.no_grad():
            reconstructed = head(torch.from_numpy(raw_inputs)).numpy()
            actual = tail(torch.from_numpy(golden)).numpy()
        if reconstructed.shape != golden.shape or not np.isfinite(reconstructed).all():
            raise ValueError(f'Invalid FP32 head activations: s{s}')
        if actual.shape != logits.shape or not np.isfinite(actual).all():
            raise ValueError(f'Invalid FP32 tail logits: s{s}')
        errors = np.max(np.abs(actual.astype(np.float64) - logits), axis=1)
        head_errors = np.abs(reconstructed.astype(np.float64) - golden).reshape(len(samples), -1).max(axis=1)
        rows = [
            {'sample_id': row['sample_id'], 'max_abs_logit_error': float(error),
             'max_abs_activation_error': float(head_error),
             'argmax': int(label), 'reference_argmax': int(expected),
             'pass': bool(head_error < tolerance and error < tolerance and label == expected)}
            for row, head_error, error, label, expected
            in zip(samples, head_errors, errors, actual.argmax(1), logits.argmax(1))
        ]
        splits.append({'split': s, 'golden_sha256': sha(golden_path), 'calibration_sha256': sha(calibration_path),
                       'calibration_samples': count, 'max_abs_logit_error': float(errors.max()),
                       'max_abs_activation_error': float(head_errors.max()),
                       'failed_samples': sum(not row['pass'] for row in rows), 'samples': rows})
    failures = sum(split['failed_samples'] for split in splits)
    write_json(receipt, {
        'status': 'FAIL' if failures else 'PASS_FP32_CPU',
        'manifest_sha256': PACKAGE_A_MANIFEST_SHA, 'checkpoint_sha256': CHECKPOINT_SHAS[PACKAGE_A],
        'reference_logits_sha256': sha(logits_path), 'samples_csv_sha256': sha(package / 'samples.csv'),
        'max_abs_tolerance_exclusive': tolerance, 'failed_samples': failures,
        'torch_version': str(torch.__version__), 'calibration_split': 'DS1 train', 'splits': splits,
    })
    if failures:
        raise ValueError(f'Package A FP32 golden mismatch in {failures} cases; see {receipt}')
    print(f'PACKAGE_A_FP32_OK {len(samples) * len(splits)} pairs; receipt={receipt}')


def run_stage(command, log, cwd=ROOT):
    """Keep return code even on process startup failure; do not stop other splits."""
    with log.open('w', encoding='utf-8') as out:
        out.write('COMMAND ' + json.dumps([str(x) for x in command]) + '\n')
        out.flush()
        try:
            code = subprocess.run([str(x) for x in command], cwd=str(cwd),
                                  stdout=out, stderr=subprocess.STDOUT).returncode
        except OSError as error:
            out.write(repr(error) + '\n')
            code = 127
        out.write('\nEXIT_CODE=%d\n' % code)
    return code


def inspect_model(path, xir):
    graph = xir.Graph.deserialize(str(path))
    partitions = []

    def visit(node):
        partitions.append({'name': node.get_name(),
                           'device': str(node.get_attr('device')) if node.has_attr('device') else None})
        for child in node.toposort_child_subgraph():
            visit(child)

    visit(graph.get_root_subgraph())
    devices = {p['device'] for p in partitions}
    classification = ('HAS_DPU_AND_CPU' if 'DPU' in devices and 'CPU' in devices else
                      'DPU_PRESENT_REVIEW_OTHER_NODES' if 'DPU' in devices else 'NO_DPU_DETECTED')
    return {'graph': graph.get_name(), 'partitions': partitions,
            'operator_types': sorted({op.get_type() for op in graph.get_ops()}),
            'classification': classification, 'sha256': sha(path),
            'runtime': 'NOT_TESTED_NO_BOARD'}


def save_summary(output, rows):
    write_json(output / 'summary.json', rows)
    with (output / 'summary.csv').open('w', newline='', encoding='utf-8') as f:
        fields = ['split', 'status', 'failed_stage', 'classification', 'model_sha256', 'log']
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, '') for k in fields})
    passed = sum(row['status'] == 'PASS_HOST_ONLY' for row in rows)
    (output / 'summary.txt').write_text(
        'PASS_HOST_ONLY=%d FAIL=%d TOTAL=%d\nKV260_RUNTIME=NOT_TESTED_NO_BOARD\n' %
        (passed, len(rows) - passed, len(rows)), encoding='utf-8')


def build_all(output, package, arch, xir, profile=REGISTRY_V2):
    rows = []
    directory, source_split, count = BATCH_CALIBRATION[profile]
    for s in range(10):
        logs = output / 'logs' / ('s%d' % s)
        logs.mkdir(parents=True)
        qdir = output / 'quantized' / ('s%d' % s)
        compiled = output / 'compiled' / ('s%d' % s)
        compiled.mkdir(parents=True)
        row = {'split': s, 'status': 'FAIL', 'failed_stage': '',
               'log': 'logs/s%d/log_s%d.txt' % (s, s), 'stages': []}
        commands = []
        for mode in ('calib', 'test'):
            commands.append((mode, [sys.executable, '-B', ROOT / 'edge/quantize_tail.py',
                                    '-s', str(s), '--quant_mode', mode, '--profile', profile,
                                    '--checkpoint', package / 'model/checkpoint.pt',
                                    '--calib_data', package / directory / ('z_s%d.npy' % s),
                                    '--calib-data-split', source_split, '--calib-samples', str(count),
                                    '--output_dir', qdir]))
        commands.append(('compile', ['vai_c_xir', '-x', qdir / ('tail_%d_int.xmodel' % s),
                                      '-a', arch, '-o', compiled, '-n', 'tail_s%d' % s]))
        for name, command in commands:
            log = logs / (name + '.log')
            code = run_stage(command, log)
            row['stages'].append({'name': name, 'exit_code': code,
                                  'command': [str(x) for x in command]})
            if code:
                row['failed_stage'] = name
                break
        if not row['failed_stage']:
            try:
                model = compiled / ('tail_s%d.xmodel' % s)
                evidence = inspect_model(model, xir)
                write_json(output / ('graph_s%d.json' % s), evidence)
                row.update(status='PASS_HOST_ONLY', classification=evidence['classification'],
                           model_sha256=evidence['sha256'])
            except Exception as error:
                row.update(failed_stage='inspect', error=repr(error))
        with (logs / ('log_s%d.txt' % s)).open('w', encoding='utf-8') as combined:
            for name, _ in commands:
                log = logs / (name + '.log')
                if log.exists():
                    combined.write('\n=== %s ===\n' % name)
                    combined.write(log.read_text(encoding='utf-8', errors='replace'))
            combined.write('\nRESULT ' + json.dumps(row) + '\n')
        rows.append(row)
        save_summary(output, rows)
        print('s=%d %s failed_stage=%s' % (s, row['status'], row['failed_stage']), flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['audit', 'build', 'preflight'])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--models', type=Path, help='Existing compiled folder; required for audit')
    parser.add_argument('--profile', choices=PACKAGES, default=REGISTRY_V2)
    parser.add_argument('--package', type=Path, help='Override the location of the selected profile package')
    parser.add_argument('--arch', type=Path, default=ARCH)
    args = parser.parse_args()
    args.package = (args.package or PACKAGES[args.profile]).resolve()
    args.output = args.output.resolve()
    args.arch = args.arch.resolve()
    if args.mode == 'preflight' and args.profile != PACKAGE_A:
        parser.error('preflight requires --profile package-a')
    if args.mode == 'audit' and not args.models:
        parser.error('audit requires --models')
    if args.output.exists():
        parser.error('Output already exists; use a NEW directory, no overwrite is allowed')
    if args.mode == 'build' and (not args.arch.is_file() or not shutil.which('vai_c_xir')):
        parser.error('Compiler or KV260 arch missing; activate Vitis AI 2.5 pytorch conda')
    if args.mode != 'preflight':
        import xir
    if args.profile == PACKAGE_A:
        authenticate = authenticate_package_a
    else:
        authenticate = runpy.run_path(str(ROOT / 'ml/scripts/authenticate_week3_sv2_package.py'))['authenticate']
    authentication = authenticate(args.package)
    try:
        args.output.mkdir(parents=True)
    except PermissionError:
        parser.error('Cannot write output: %s. Check ownership of the parent folder; '
                     'run Docker with the host UID/GID. This is not a model validation failure.' % args.output)
    evidence = args.output / 'provenance'
    evidence.mkdir()
    write_json(evidence / 'handoff_authentication.json', authentication)
    write_json(evidence / 'source_environment.json', {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'python': sys.version, 'platform': platform.platform(),
        'source_sha256': {name: sha(ROOT / name) for name in
                          ('edge/build_and_audit_models.py', 'edge/quantize_tail.py',
                           'edge/model_profiles.py', 'ml/src/mitdb_baseline_model.py')},
        'model_profile': args.profile,
        'scope': ('1000 authenticated DS1 train activations per split' if args.profile == PACKAGE_A else
                  '20 authenticated golden validation activations; user-approved package-only scope'),
        'runtime': 'NOT_TESTED_NO_BOARD'})
    if args.profile == PACKAGE_A and args.mode in ('preflight', 'build'):
        package_a_preflight(args.package, evidence / 'fp32_preflight.json')
    if args.mode == 'preflight':
        return 0
    if args.arch.is_file():
        shutil.copyfile(args.arch, evidence / 'arch.json')
    run_stage(['conda', 'list'], evidence / 'conda_packages.log')
    if args.mode == 'build':
        rows = build_all(args.output, args.package, args.arch, xir, args.profile)
    else:
        rows = []
        for s in range(10):
            row = {'split': s, 'status': 'FAIL', 'failed_stage': 'inspect'}
            try:
                model = args.models / ('tail_s%d.xmodel' % s)
                if not model.is_file():
                    model = args.models / ('s%d' % s) / ('tail_s%d.xmodel' % s)
                detail = inspect_model(model, xir)
                write_json(args.output / ('graph_s%d.json' % s), detail)
                row.update(status='PASS_HOST_ONLY', failed_stage='',
                           classification=detail['classification'], model_sha256=detail['sha256'],
                           model_path=str(model.resolve()))
            except Exception as error:
                row['error'] = repr(error)
            rows.append(row)
        save_summary(args.output, rows)
    write_json(evidence / 'handoff_authentication_after.json', authenticate(args.package))
    print((args.output / 'summary.txt').read_text(), end='')
    print('REPORT_DIR=' + str(args.output.resolve()))
    return 0 if all(row['status'] == 'PASS_HOST_ONLY' for row in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
