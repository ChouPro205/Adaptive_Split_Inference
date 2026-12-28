# Writes the receipt of the b17 run (17 B_composite pairs and their k-beat vote, DS1) once (open 'x'): run logs, source head =
# authorization commit with no tracked change, the authorization used, identity (TF32 off, determinism, golden check, r5
# reproduction gate, path check, DS2 not opened), the upper-bound label, every output file hashed, byte copies of the JSON
# outputs. Hashes and copies local files only; no model, no data. Run from the worktree root: python -B <this file>
import hashlib
import json
import shutil
from pathlib import Path

R = Path('ml/provenance/m1-attack-v3-b17-run-20261226'); L = R/'logs'
OUT = Path('ml/data/runs/attack-m1-v3-b17-20261226')
AUTH = Path('ml/provenance/m1-attack-v3-b17-auth-20261226/m1_attack_v3_b17_run_authorization.json')
AUTH_COMMIT = '54172c2be158666891af3f268305542f721f221e'
SOURCES = ('s1', 's3', 's6', 's7')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()  # noqa: E731
read = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))  # noqa: E731
text = lambda name: (L/name).read_text(encoding='utf-8')  # noqa: E731


def need(condition, message):
    if not condition:
        raise SystemExit(f'CHECK FAILED: {message}')


need(text('run-exit-code.txt').strip() == '0', 'run did not exit 0')
need(text('source-head.txt').strip() == AUTH_COMMIT, 'Run source head is not the authorization commit')
status = text('source-status.txt').splitlines()
need(all(line.startswith('?? ') for line in status), 'Tracked files differed from the authorization commit at run start')
auth, ident, result = read(AUTH), read(OUT/'run-identity.json'), read(OUT/'run-result.json')
bind = {k: v['sha256'] for k, v in auth['bindings'].items()}
need(all(sha(v['path']) == v['sha256'] for v in auth['bindings'].values()), 'A bound file changed after the run')
need(ident['authorization_sha256'] == sha(AUTH) and ident['source_head'] == AUTH_COMMIT and ident['appendix_sha256'] == bind['appendix']
     and ident['plan_manifest_sha256'] == bind['plan_manifest'] and ident['protocol_sha256'] == bind['protocol'], 'Run bindings differ from the authorization')
need(ident['items'] == ['b', 'k'] == auth['allow_items'] and auth['allow_DS2'] is False, 'Items or DS2 rule differ')
need(ident['cudnn_allow_tf32'] is False and ident['matmul_allow_tf32'] is False and ident['deterministic_algorithms'] is True, 'TF32 or determinism differs')
need(ident['golden_check']['bitwise_equal'] is True and ident['golden_check']['splits'] == [1, 3, 6, 7], 'Golden check differs')
need(ident['reproduction_gate'] == {'targets': [2, 4, 5, 8, 9, 10], 'element_equal': True}, 'Reproduction gate differs')
need(len(ident['path_check']) == 6 and all(v['predictions_equal'] is True for v in ident['path_check'].values()), 'Path check differs')
need(ident['DS2_opened'] is False and result['DS2_opened'] is False and result['status'] == 'COMPLETED_REPORT_ONLY', 'Result status or DS2 state differs')
b, k = read(OUT/'b17-result.json'), read(OUT/'k17-result.json')
need(len(b['composites']) == 17 and tuple(b['Pi_upper']) == SOURCES == tuple(k['rows']), 'Pairs or sources differ')
need(all(b['Pi_upper'][s]['bound'] == k['rows'][s]['bound'] == result['bound'] for s in SOURCES), 'Upper bound label is missing')
files = sorted(f for f in OUT.iterdir() if f.is_file())
need(len(files) == 21, 'Expected 17 composite files and 4 JSON files')
copies = R/'results'
copies.mkdir()
for f in files:
    if f.suffix == '.json':
        shutil.copyfile(f, copies/f.name)
        need(sha(copies/f.name) == sha(f), f'Copy differs: {f.name}')
receipt = {
    'type': 'M1_ATTACK_V3_R5_B17_DS1_RECEIPT_REPORT_ONLY', 'prepared_by': 'SV3',
    'authorization': {'path': AUTH.as_posix(), 'sha256': sha(AUTH), 'commit': AUTH_COMMIT},
    'run': {'command': f'python -B ml/scripts/attack_m1_v3_b17.py run --items bk --output {OUT.as_posix()} --authorization {AUTH.as_posix()}',
            'source_head': AUTH_COMMIT, 'tracked_files_clean': True, 'untracked_at_start': [line[3:] for line in status],
            'start_utc': text('run-start-utc.txt').strip(), 'end_utc': text('run-end-utc.txt').strip(), 'exit_code': 0,
            'stderr_bytes': len((L/'run.stderr.txt').read_bytes()), 'device_name': ident['device_name'], 'torch': ident['torch'], 'cuda': ident['cuda'],
            'cudnn_allow_tf32': False, 'matmul_allow_tf32': False, 'deterministic_algorithms': True},
    'bindings': {f'{key}_sha256': value for key, value in bind.items()},
    'checks': {key: ident[key] for key in ('golden_check', 'reproduction_gate', 'path_check', 'counts')},
    'result': {'b': result['b'], 'k': result['k']},
    'result_meaning': {'b': 'Pi_upper per source = 1 - max Adv over its B_composite pairs, k = 1', 'k': 'Pi_k10 per source, worst over pairs, aggregators and draw modes',
                       'bound': result['bound']},
    'outputs_sha256': {f.as_posix(): sha(f) for f in files},
    'tracked_copies': {(copies/f.name).as_posix(): sha(copies/f.name) for f in files if f.suffix == '.json'},
    'logs_sha256': {f.as_posix(): sha(f) for f in sorted(L.iterdir())},
    'scope': {'data': 'DS1 (N = 22) only', 'DS2_opened': False, 'items': ['b', 'k'], 'attackers_trained': 0,
              'use': 'Report only (appendix b17, reading_declared_before_run); no threshold, action, parameter or configuration is chosen from these numbers'},
    'status': 'B17_DS1_RECEIPT_REPORT_ONLY'}
with (R/'receipt.json').open('x', encoding='utf-8', newline='\n') as f:
    f.write(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
print('receipt', sha(R/'receipt.json'))
