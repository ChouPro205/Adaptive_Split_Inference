"""Launch one part of the DS2 privacy round (KA6) with its logs, then write its receipt. Written before the round.

launch   checks that the authorization is committed and on the remote branch and that no tracked file differs, writes the logs
         (HEAD, status, GPU, start, end, exit code, stdout, stderr) and starts the bound runner once. The runner keeps its own gate: this
         file neither replaces nor relaxes it and is not one of the 14 bound files.
receipt  after the run: checks the logs, the authorization, every bound file, the identity, the counts of the plan and the completeness of
         the output; runs recompute_ds2_privacy.py in normal and -O mode; copies the aggregated JSON files; writes receipt.json with the
         SHA-256 of every output, and SHA256SUMS.txt. Per-beat files (npz, pt, csv) are hashed and stay local.

The two parts (attack = items a, b17, k17; s10-int8 = item s10) have separate directories and receipts, also when one authorization allows
both. A stopped run gets no receipt; the receipt of a later attempt lists what the earlier attempts left.

    python -B ml/scripts/ds2_privacy_receipt.py launch  --part attack --authorization <file> --output ml/provenance/m1-ds2-privacy-run-<date>
    python -B ml/scripts/ds2_privacy_receipt.py receipt --part attack --authorization <file> --output ml/provenance/m1-ds2-privacy-run-<date>
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = 'ml/configs/mitdb_m1_ds2_privacy_plan_v1.json'
RECOMPUTE = 'ml/scripts/recompute_ds2_privacy.py'
OUTPUT_ROOT = 'ml/data/ds2-m1-privacy'
REMOTE = 'origin/dev/ml-sv3'
PREFIX = 'ml/provenance/m1-ds2-privacy-run-'      # .gitattributes keeps the bytes of ml/provenance/m1-*
RUNNERS = {'attack': 'ml/scripts/attack_m1_v3_ds2.py', 's10-int8': 'ml/scripts/score_s10_int8_ds2.py'}
NAIVE = ('s0-rho0-base', 's0c-rho0', *(f's{s}-rho0' for s in (2, 4, 5, 8, 9, 10)))
JSON_FILES = {'attack': (*(f'{x}.json' for x in NAIVE), 'part-a-summary.json', 'part-b-result.json', 'part-d-result.json', 'b17-result.json', 'k17-result.json',
                         'comparison-ds1-ds2.json', 'run-identity.json', 'run-result.json'), 's10-int8': ('run-result.json',)}
LOGS = ('source-head.txt', 'source-status.txt', 'gpu-before.csv', 'run-start-utc.txt', 'run-end-utc.txt', 'run-exit-code.txt', 'run.stdout.txt', 'run.stderr.txt')
LONGEST_LIST = 500      # a longer list in a JSON file would be per-beat data (the smallest test part has 736 beats)
TYPE = 'M1_DS2_PRIVACY_RECEIPT_REPORT_ONLY'
S10_BEATS = 49687


def need(ok, message):
    if not ok:
        raise SystemExit(f'CHECK FAILED: {message}')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def git(*args):
    r = subprocess.run(['git', *args], cwd=ROOT, capture_output=True)
    return r.returncode, r.stdout.decode('utf-8').rstrip('\n')


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def relative(path):
    p = Path(path)
    p = (p if p.is_absolute() else ROOT/p).resolve()
    need(p.is_relative_to(ROOT), f'{path} is outside the repository')
    return p.relative_to(ROOT).as_posix()


def items_of(part, auth):
    return [i for i in ('a', 'b17', 'k17', 's10') if i in auth['allow_items'] and (i == 's10') == (part == 's10-int8')]


def committed(rel):
    return git('ls-files', '--error-unmatch', rel)[0] == 0 and git('diff', '--quiet', 'HEAD', '--', rel)[0] == 0


def command_of(part, authorization):
    return ['python', '-B', RUNNERS[part], 'run', '--authorization', authorization]


# ---------- launch ----------

def launch(part, authorization, output):
    auth_rel, out = relative(authorization), ROOT/relative(output)/part
    need(relative(output).startswith(PREFIX), f'the output directory must start with {PREFIX}')
    auth = read(ROOT/auth_rel)
    need(items_of(part, auth), f'the authorization allows no item of {part}')
    need(committed(auth_rel), 'the authorization is not committed as it is on disk')
    need(all(committed(f) for f in (relative(__file__), RECOMPUTE)), 'this script or the second computation is not committed')
    code, head = git('rev-parse', 'HEAD')
    need(code == 0 and git('merge-base', '--is-ancestor', head, REMOTE)[0] == 0, f'HEAD is not on {REMOTE}: push before the run')
    code, status = git('status', '--porcelain')
    need(code == 0 and all(line.startswith('?? ') for line in status.splitlines()), 'a tracked file differs from HEAD')
    need(not (out/'logs').exists(), f'{relative(out)}/logs exists: a new attempt needs a new output directory')
    logs = out/'logs'
    logs.mkdir(parents=True)
    put = lambda name, text: (logs/name).write_bytes((text + '\n').encode('utf-8'))  # noqa: E731
    put('source-head.txt', head)
    put('source-status.txt', status)
    try:
        gpu = subprocess.run(['nvidia-smi', '--query-gpu=name,driver_version,memory.used,memory.total,temperature.gpu', '--format=csv'], capture_output=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        gpu = b'nvidia-smi not available\n'
    (logs/'gpu-before.csv').write_bytes(gpu)
    put('run-start-utc.txt', now())
    with (logs/'run.stdout.txt').open('wb') as so, (logs/'run.stderr.txt').open('wb') as se:
        code = subprocess.run([sys.executable, *command_of(part, auth_rel)[1:]], cwd=ROOT, stdout=so, stderr=se).returncode
    put('run-end-utc.txt', now())
    put('run-exit-code.txt', str(code))
    print(f'{part}: exit {code}; logs in {relative(logs)}')
    return code


# ---------- receipt ----------

def longest_list(value):
    if isinstance(value, dict):
        return max(map(longest_list, value.values()), default=0)
    if isinstance(value, list):
        return max(len(value), max(map(longest_list, value), default=0))
    return 0


def check_attack(run, auth, plan):
    """Identity, checks before any number, counts, files and labels of items a, b17 and k17. Returns the part of the receipt they give."""
    ident, result = read(run/'run-identity.json'), read(run/'run-result.json')
    bound = {k: v['sha256'] for k, v in auth['bindings'].items()}
    need((ident['plan_sha256'], ident['plan_manifest_sha256'], ident['protocol_sha256']) == (bound['plan'], bound['plan_manifest'], bound['protocol']),
         'the identity binds another plan or protocol')
    need(ident['attempt'] == result['attempt'] == auth['attempt'] and ident['items'] == result['items'] == items_of('attack', auth) == ['a', 'b17', 'k17'], 'attempt or items')
    need(ident['cudnn_allow_tf32'] is False and ident['matmul_allow_tf32'] is False and ident['deterministic_algorithms'] is True, 'TF32 or determinism')
    need(ident['counts'] == plan['data']['counts'], 'counts differ from the plan')
    golden = ident['golden_check']['z_s']
    need(golden['bitwise_equal'] is True and golden['splits'] == list(range(11)) and golden['beats'] == 20, 'golden check')
    need(result['status'] == 'COMPLETED_REPORT_ONLY' and result['DS2_opened'] is ident['DS2_opened'] is True and result['approved_by'] == auth['approved_by'], 'result status')
    composites = [f'composite-{x}.npz' for x in (*plan['items']['a']['composites'], *plan['items']['b17']['pairs'])]
    want = {*JSON_FILES['attack'], *composites, *(f'{x}-arrays.npz' for x in NAIVE), *(f'{x}-attackers.pt' for x in NAIVE)}
    need({f.name for f in run.iterdir()} == want, f'output files differ from the expected {len(want)}')
    b, b17, k17 = read(run/'part-b-result.json'), read(run/'b17-result.json'), read(run/'k17-result.json')
    need(b['gate'] == {'targets': [2, 4, 5, 8, 9, 10], 'element_equal': True}, 'reproduction gate')
    need(all(b17['Pi_upper'][s]['bound'] == k17['rows'][s]['bound'] for s in ('s1', 's3', 's6', 's7')) and result['upper_bound_only'] == ['s1', 's3', 's6', 's7'], 'upper bound label')
    keys = ('device_name', 'torch', 'cuda', 'cudnn_allow_tf32', 'matmul_allow_tf32', 'deterministic_algorithms')
    return ident['source_head'], ident['authorization_sha256'], {
        'environment': {k: ident[k] for k in keys}, 'seconds': result['seconds'],
        'checks': {'golden_check': ident['golden_check'], 's0c_reference_check_DS2_beats': ident['s0c_reference_check_DS2_beats'], 'reproduction_gate': b['gate'], 'counts': ident['counts']},
        'result': {k: result[k] for k in ('Pi_DS2', 'Pi_k10_DS2')},
        'result_meaning': {'Pi_DS2': '1 - max Adv over B_naive and every composite, k = 1; an upper bound at s1, s3, s6, s7',
                           'Pi_k10_DS2': 'worst over attackers, vote rules (hard, soft, mean) and block modes, every variant of DS2; the value over the variants shared with DS1 is in '
                                         'comparison-ds1-ds2.json'},
        'attackers_trained': 24, 'DS2_files_read': ident['DS2_files_read']}


def check_s10(run, auth, plan):
    result = read(run/'run-result.json')
    bound = {k: v['sha256'] for k, v in auth['bindings'].items()}
    need((result['plan_sha256'], result['script_sha256'], result['package_manifest_sha256']) == (bound['plan'], bound['scorer'], bound['s10_int8_manifest']),
         'the result binds another plan, scorer or package')
    need(result['status'] == 'COMPLETED_REPORT_ONLY' and result['attempt'] == auth['attempt'] and result['approved_by'] == auth['approved_by']
         and result['s10_golden_evidence'] == auth['s10_golden_evidence'], 'result status, attempt or golden evidence')
    c = result['checks_before_DS2']
    need(c['golden20'] == {'beats': 20, 'layers': 15, 'bytes_equal': True} and c['ds1_validation'] == {'beats': 9523, 'equal_to_package': True}, 'checks before DS2')
    need({f.name for f in run.iterdir()} == {'run-result.json', 'predictions.csv'} and result['predictions']['rows'] == S10_BEATS
         and result['predictions']['sha256'] == sha(run/'predictions.csv') and result['two_passes_bytes_equal'] is True, 'predictions file')
    return result['source_head'], result['authorization_sha256'], {
        'checks': c, 'result': {'macro_f1_NSVF_fixed4_exact': {k: v['macro_f1_NSVF_fixed4_exact'] for k, v in result['rows'].items()}, 'gate': result['gate'],
                                'agreement_with_fp32_A': result['agreement_with_fp32_A']},
        'result_meaning': {'gate': 'condition (2) of protocol G5 v2 section 3.1 on DS2, row test_main', 'path': 'integer reference of the package; the labels of s10-int8 in G5-final'},
        's10_golden_evidence': result['s10_golden_evidence'], 'attackers_trained': 0, 'DS2_files_read': result['DS2_files_read']}


def second_computation(part, run, out):
    """recompute_ds2_privacy.py in normal and -O mode; both must exit 0 with the same line."""
    lines = []
    for mode, flags in (('normal', []), ('optimized', ['-O'])):
        r = subprocess.run([sys.executable, '-B', *flags, str(ROOT/RECOMPUTE), part, str(run)], cwd=ROOT, capture_output=True)
        need(r.returncode == 0, f'second computation ({mode}): {r.stderr.decode("utf-8", "replace").strip()[-400:]}')
        lines.append(r.stdout.replace(b'\r\n', b'\n'))
        (out/f'recompute-{mode}.json').write_bytes(lines[-1])
    need(lines[0] == lines[1] and json.loads(lines[0])['status'] == 'ALL_EQUAL_WITHIN_1e-12', 'the two modes of the second computation differ')
    return json.loads(lines[0])


def receipt(part, authorization, output):
    auth_rel, out_rel = relative(authorization), f'{relative(output)}/{part}'
    out, auth, plan = ROOT/out_rel, read(ROOT/auth_rel), read(ROOT/PLAN)
    logs, run_rel = out/'logs', f"{OUTPUT_ROOT}/attempt-{auth['attempt']}/{part}"
    run = ROOT/run_rel
    need({f.name for f in logs.iterdir()} == set(LOGS), 'log files')
    log = lambda name: (logs/name).read_text(encoding='utf-8').strip()  # noqa: E731
    need(log('run-exit-code.txt') == '0', f"the run did not exit 0: {log('run-exit-code.txt')}")
    need(all(line.startswith('?? ') for line in log('source-status.txt').splitlines()), 'a tracked file differed at the start')
    need(not (out/'receipt.json').exists() and not (out/'results').exists(), 'this part already has a receipt or results')
    need(all(sha(ROOT/v['path']) == v['sha256'] for v in auth['bindings'].values()), 'a bound file changed')
    need(auth['bindings']['plan']['path'] == PLAN, 'the authorization binds another plan')
    head, auth_sha, detail = (check_attack if part == 'attack' else check_s10)(run, auth, plan)
    need(head == log('source-head.txt') and git('merge-base', '--is-ancestor', head, 'HEAD')[0] == 0, 'source head')
    need(auth_sha == sha(ROOT/auth_rel) and git('cat-file', '-e', f'{head}:{auth_rel}')[0] == 0, 'the run used another authorization, or it was not committed')
    for name in JSON_FILES[part]:
        need(longest_list(read(run/name)) <= LONGEST_LIST, f'{name} holds a list as long as per-beat data; it is not copied')
    second = second_computation(part, run, out)
    (out/'results').mkdir()
    for name in JSON_FILES[part]:
        shutil.copyfile(run/name, out/'results'/name)
    files = {f'{run_rel}/{f.name}': sha(f) for f in sorted(run.iterdir())}
    copies = {f'{out_rel}/results/{name}': sha(out/'results'/name) for name in sorted(JSON_FILES[part])}
    need(all(files[f'{run_rel}/{Path(k).name}'] == v for k, v in copies.items()), 'a copy differs')
    earlier = {}
    for d in sorted((ROOT/OUTPUT_ROOT).glob(f'attempt-*/{part}')):
        if d != run:
            earlier[relative(d)] = {f.name: sha(f) for f in sorted(d.iterdir())}
    need(auth['attempt'] == 1 or auth.get('rerun_reason'), 'a rerun without its reason')
    doc = {'type': TYPE, 'part': part, 'prepared_by': 'SV3', 'items': items_of(part, auth),
           'authorization': {'path': auth_rel, 'sha256': auth_sha, 'approved_by': auth['approved_by'], 'date': auth['date'], 'attempt': auth['attempt'],
                             'rerun_reason': auth.get('rerun_reason')},
           'run': {'command': ' '.join(command_of(part, auth_rel)), 'source_head': head, 'tracked_files_clean': True,
                   'untracked_at_start': [line[3:] for line in log('source-status.txt').splitlines()], 'start_utc': log('run-start-utc.txt'), 'end_utc': log('run-end-utc.txt'),
                   'exit_code': 0, 'stderr_bytes': (logs/'run.stderr.txt').stat().st_size, 'output': run_rel},
           'bindings': auth['bindings'], 'plan_status_when_run': plan['status'], **detail, 'second_computation': second,
           'earlier_attempts_without_result': earlier, 'outputs_sha256': files, 'tracked_copies': copies,
           'per_beat_files': {'names': [f for f in files if not f.endswith('.json')], 'custody': 'SV1 and SV3 only, never on GitHub'},
           'logs_sha256': {f'{out_rel}/logs/{n}': sha(logs/n) for n in LOGS},
           'scope': {'data': 'DS2', 'DS2_opened': True, 'use': 'Report only (plan, reading_declared_before_run): no parameter, configuration, threshold or action is chosen from these numbers'}}
    with (out/'receipt.json').open('x', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
    names = sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())
    (out/'SHA256SUMS.txt').write_bytes(''.join(f'{sha(out/n)} *{n}\n' for n in names).encode())
    print(f'receipt {out_rel}/receipt.json sha256 {sha(out/"receipt.json")}')
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('mode', choices=['launch', 'receipt'])
    p.add_argument('--part', choices=sorted(RUNNERS), required=True)
    p.add_argument('--authorization', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    if a.mode == 'launch':
        return launch(a.part, a.authorization, a.output)
    receipt(a.part, a.authorization, a.output)
    return 0


if __name__ == '__main__':
    sys.exit(main())
