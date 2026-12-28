"""ds2_privacy_receipt.py and make_i3_ds2_rows.py from launch to LUT rows, in a temporary Git repository with stub runners that hand over
synthetic outputs of the real runners. SV1's locked validator accepts the rows. Reads no MITDB file and starts no DS2 run."""
import contextlib
import copy
import hashlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ds2_privacy_receipt as d
import make_i3_ds2_rows as m
import recompute_ds2_privacy as r
from test_make_i3_ds1_rows_r1 import load_validator
from test_recompute_ds2_privacy import tiny_attack_run, tiny_s10_run
from week3_common import sha

ROOT, AUTH, OUT = d.ROOT, 'ml/provenance/m1-ds2-privacy-auth/authorization.json', 'ml/provenance/m1-ds2-privacy-run-test'
STUB = '''import json, shutil, subprocess, sys
from pathlib import Path
auth = sys.argv[sys.argv.index('--authorization') + 1]
src, dst, kind = Path({src!r}), Path({dst!r}), {kind!r}
print('stub', sys.argv[1])
if {fail}:
    dst.mkdir(parents=True)
    (dst/'part-a-summary.json').write_text('{{}}')
    sys.exit(3)
shutil.copytree(src, dst)
import hashlib
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
name = 'run-identity.json' if kind == 'attack' else 'run-result.json'
doc = json.loads((dst/name).read_text(encoding='utf-8'))
doc['source_head'] = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True).stdout.decode().strip()
doc['authorization_sha256'] = sha(auth)
(dst/name).write_text(json.dumps(doc), encoding='utf-8')
'''


def git(root, *args):
    out = subprocess.run(['git', '-c', 'user.name=test', '-c', 'user.email=test@localhost', '-c', 'core.autocrlf=false', *args], cwd=root, capture_output=True)
    if out.returncode:
        raise AssertionError(out.stderr.decode())
    return out.stdout.decode().strip()


class World:
    """The temporary repository: committed inputs, plan with the counts of the synthetic run, authorization, stub runners."""
    def __init__(self, base, attack, s10, attempt=1, reason=None, items=('a', 'b17', 'k17', 's10')):
        self.root = (Path(base)/'repo').resolve()
        run, counts, self.settings = attack
        s10_dir, self.quality, self.summary, self.beats = s10
        plan = json.loads((ROOT/d.PLAN).read_text(encoding='utf-8'))
        plan['data']['counts'] = counts
        keep = [m.R1_SCRIPT, m.r1.M1_V4_PROTOCOL, m.r1.S0C_REF, m.r1.WEEK10, *(v[:2] for v in m.QUALITY.values())]
        for rel in (*(k[0] for k in keep), d.RECOMPUTE, 'ml/scripts/ds2_privacy_receipt.py'):
            self.put(rel, m.r1.git('show', f'HEAD:{rel}') if rel in {k[0] for k in keep} else (ROOT/rel).read_bytes())
        self.put(d.PLAN, json.dumps(plan).encode())
        self.put('.gitignore', b'ml/data/\n')
        self.s10_dir = Path(base)/'s10-src'
        shutil.copytree(s10_dir, self.s10_dir)
        bound = {'plan': d.PLAN, 'plan_manifest': 'x/plan_manifest', 'protocol': 'x/protocol', 'scorer': d.RUNNERS['s10-int8'], 's10_int8_manifest': 'x/s10', 'runner': d.RUNNERS['attack']}
        for rel in ('x/plan_manifest', 'x/protocol', 'x/s10'):
            self.put(rel, rel.encode())
        self.stub('attack', run, attempt)
        self.stub('s10-int8', self.s10_dir, attempt)
        self.bind = {k: {'path': rel, 'sha256': sha(self.root/rel)} for k, rel in bound.items()}
        self.auth = {'type': 'M1_DS2_PRIVACY_AUTHORIZATION', 'status': 'ISSUED by a test', 'approved_by': 'test', 'date': '2027-01-03', 'allow_DS2': True, 'allow_items': list(items),
                     'attempt': attempt, 's10_golden_evidence': 'golden evidence of the test', 'bindings': self.bind, **({'rerun_reason': reason} if reason else {})}
        self.put(AUTH, json.dumps(self.auth).encode())
        self.run = Path(base)/'attack-src'
        shutil.copytree(run, self.run)
        self.edit(self.run/'run-identity.json', plan_sha256=self.bind['plan']['sha256'], plan_manifest_sha256=self.bind['plan_manifest']['sha256'],
                  protocol_sha256=self.bind['protocol']['sha256'], attempt=attempt)
        self.edit(self.run/'run-result.json', attempt=attempt)
        self.edit(self.s10_dir/'run-result.json', status='COMPLETED_REPORT_ONLY', path='s10-int8', approved_by='test', attempt=attempt, DS2_opened=True, DS2_files_read=['x'],
                  s10_golden_evidence=self.auth['s10_golden_evidence'], plan_sha256=self.bind['plan']['sha256'], script_sha256=self.bind['scorer']['sha256'],
                  package_manifest_sha256=self.bind['s10_int8_manifest']['sha256'],
                  checks_before_DS2={'golden20': {'beats': 20, 'layers': 15, 'bytes_equal': True}, 'ds1_validation': {'beats': 9523, 'equal_to_package': True}})
        git(Path(base), 'init', '-q', str(self.root))
        self.commit()

    def put(self, rel, data):
        path = self.root/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def stub(self, part, src, attempt, fail=False):
        source = Path(src) if part == 's10-int8' else Path(self.root).parent/'attack-src'
        self.put(d.RUNNERS[part], STUB.format(src=str(source), dst=f'{d.OUTPUT_ROOT}/attempt-{attempt}/{part}', kind=part, fail=fail).encode())

    @staticmethod
    def edit(path, /, **change):
        doc = json.loads(path.read_text(encoding='utf-8'))
        doc.update(change)
        path.write_text(json.dumps(doc), encoding='utf-8')

    def commit(self, push=True):
        git(self.root, 'add', '-A')
        git(self.root, 'commit', '-q', '--allow-empty', '-m', 'x')
        if push:
            git(self.root, 'update-ref', f'refs/remotes/{d.REMOTE}', 'HEAD')

    def second(self, part, run, out):
        """The second computation in this process with the settings of the synthetic run."""
        got = r.attack(run, self.settings, workers=0) if part == 'attack' else r.s10(run, self.quality, self.summary, self.beats)
        for mode in ('normal', 'optimized'):
            (out/f'recompute-{mode}.json').write_bytes((json.dumps(got) + '\n').encode())
        return got

    @contextlib.contextmanager
    def patched(self):
        plan = (d.PLAN, sha(self.root/d.PLAN))
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(d, 'ROOT', self.root), mock.patch.object(d, '__file__', str(self.root/'ml/scripts/ds2_privacy_receipt.py')), \
                mock.patch.object(d, 'second_computation', self.second), mock.patch.object(d, 'S10_BEATS', self.beats), mock.patch.object(m, 'ROOT', self.root), \
                mock.patch.object(m.r1, 'ROOT', self.root), mock.patch.object(m, 'PLAN', plan), mock.patch.object(m, 'ATTACK_TEST', (self.settings['test'], self.settings['n'])):
            yield


TMP = None


def setUpModule():
    """One synthetic run of the attack runner and one of the scorer serve every test; each test works on a copy."""
    global TMP
    TMP = tempfile.TemporaryDirectory()
    Synthetic.attack, Synthetic.s10 = tiny_attack_run(TMP.name), tiny_s10_run(TMP.name)


def tearDownModule():
    TMP.cleanup()


class Synthetic(unittest.TestCase):
    attack = s10 = None

    @contextlib.contextmanager
    def world(self, **kw):
        with tempfile.TemporaryDirectory() as t:
            w = World(t, self.attack, self.s10, **kw)
            with w.patched():
                yield w


class ChainTests(Synthetic):
    """Launch, receipt, commit, rows for both parts, once; then checks on what was written."""
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.w = World(cls.dir.name, cls.attack, cls.s10)
        with cls.w.patched():
            cls.codes = [d.launch(p, AUTH, OUT) for p in ('attack', 's10-int8')]
            cls.receipts = [d.receipt(p, AUTH, OUT) for p in ('attack', 's10-int8')]
            cls.w.commit()
            cls.paths = [f'{OUT}/{p}/receipt.json' for p in ('attack', 's10-int8')]
            # The gate of the synthetic scorer run uses the threshold of its own stand-in; the rows need the one of the quality round.
            cls.cpu = m.r1.load(*m.QUALITY[m.CPU][:2])
            cls.rows_error = None
            try:
                m.build(*cls.paths)
            except SystemExit as e:
                cls.rows_error = str(e)
            cls.doc, cls.gaps, cls.blobs = m.outputs(cls.paths[0], without_s10='not in this test')

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_logs_and_receipt(self):
        self.assertEqual(self.codes, [0, 0])
        for part, doc in zip(('attack', 's10-int8'), self.receipts):
            out = self.w.root/OUT/part
            self.assertEqual(doc, json.loads((out/'receipt.json').read_text(encoding='utf-8')))
            self.assertEqual((doc['type'], doc['part'], doc['run']['exit_code'], doc['authorization']['sha256']), (d.TYPE, part, 0, sha(self.w.root/AUTH)))
            self.assertEqual({f.name for f in (out/'logs').iterdir()}, set(d.LOGS))
            self.assertIn(b'stub run', (out/'logs/run.stdout.txt').read_bytes())
            for name, h in {**doc['outputs_sha256'], **doc['tracked_copies'], **doc['logs_sha256']}.items():
                self.assertEqual(sha(self.w.root/name), h)
            sums = dict(reversed(line.split(' *')) for line in (out/'SHA256SUMS.txt').read_text().splitlines())
            self.assertEqual(sums, {p.relative_to(out).as_posix(): sha(p) for p in out.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt'})
        self.assertEqual(self.receipts[0]['items'], ['a', 'b17', 'k17'])
        self.assertEqual(self.receipts[1]['items'], ['s10'])
        self.assertEqual(len(self.receipts[0]['outputs_sha256']), 52 + 8 + 16)

    def test_no_per_beat_file_is_copied(self):
        for part in ('attack', 's10-int8'):
            names = [p.name for p in (self.w.root/OUT/part).rglob('*') if p.is_file()]
            self.assertFalse([n for n in names if n.endswith(('.npz', '.pt')) or n == 'predictions.csv'])
        self.assertEqual(len(self.receipts[0]['per_beat_files']['names']), 60)
        self.assertEqual([n.rsplit('/', 1)[1] for n in self.receipts[1]['per_beat_files']['names']], ['predictions.csv'])
        self.assertEqual(git(self.w.root, 'ls-files', 'ml/data'), '')

    def test_receipt_is_written_once(self):
        with self.w.patched(), self.assertRaisesRegex(SystemExit, 'already has a receipt'):
            d.receipt('attack', AUTH, OUT)
        with self.w.patched(), self.assertRaisesRegex(SystemExit, 'logs exists'):
            d.launch('attack', AUTH, OUT)

    def test_locked_validator_accepts_the_rows(self):
        lut = load_validator()
        self.assertEqual(lut.check(self.doc), [])
        self.assertEqual(lut.canonical_bytes(self.doc), self.blobs['sv3_ds2_rows_r0.json'])

    def test_rows_equal_the_run(self):
        read = lambda n: json.loads((self.w.run/n).read_text(encoding='utf-8'))  # noqa: E731
        b, dd, b17, k17 = read('part-b-result.json')['Pi_v3'], read('part-d-result.json')['rows'], read('b17-result.json')['Pi_upper'], read('k17-result.json')['rows']
        table = read('comparison-ds1-ds2.json')['rows']
        name = {'s0-raw': 's0', 's0-s0c': 's0c'}
        pis = [x for x in self.doc['rows'] if x['metric'].startswith('Pi')]
        sending = {a['action_id'] for a in self.doc['actions'] if a['sends_data']}
        self.assertEqual({(x['action_id'], x['metric']) for x in pis}, {(a, k) for a in sending for k in ('Pi', 'Pi_k10')})
        for x in pis:
            s = name.get(x['action_id'], x['action_id'].split('-')[0])
            bound = s in b17
            if x['metric'] == 'Pi':
                src = b17[s] if bound else b[s]
                self.assertEqual((x['value'], x['ci95_low'], x['ci95_high']), (src['Pi_upper' if bound else 'Pi_v3'], src['ci95']['low'], src['ci95']['high']))
                self.assertEqual((x['value'], x['n'], x['n_unit']), (table[s]['DS2']['Pi'], self.w.settings['test'], 'beat'))
            else:
                src = (k17 if bound else dd)[s]['k']['10']
                self.assertEqual((x['value'], x['ci95_low'], x['ci95_high']), (src['Pi_k'], src['ci95_winner']['low'], src['ci95_winner']['high']))
                self.assertIn('đủ mọi cách bỏ phiếu', x['note'])
                if s in m.NO_SOFT_ON_DS1:
                    self.assertIn(f"là {table[s]['DS2']['Pi_k_variants_of_DS1']:.4f}", x['note'])
            self.assertEqual(x['note'].startswith('CẬN TRÊN: '), bound)
            self.assertEqual((x['dataset'], x['protocol_sha256'], x['n_patients']), ('DS2', self.w.bind['plan']['sha256'], 3))

    def test_sources_and_gaps(self):
        for s in self.doc['sources']:
            self.assertEqual(hashlib.sha256(subprocess.run(['git', 'show', f"HEAD:{s['path']}"], cwd=self.w.root, capture_output=True).stdout).hexdigest(), s['sha256'])
            self.assertEqual(s['kind'], 'summary')
        self.assertEqual(self.doc['created_utc'], self.receipts[0]['run']['end_utc'])
        self.assertEqual(self.gaps['built_from_receipts']['attack']['sha256'], sha(self.w.root/self.paths[0]))
        self.assertEqual(set(self.gaps['pi_upper_bound_only']), {'s1-int8', 's3-int8', 's6-int8', 's7-int8'})
        self.assertEqual(self.gaps['s10_int8_without_ds2_row'], 'not in this test')
        self.assertEqual(len(self.gaps['per_beat_files_outside_git']), 13)

    def test_all_rows_with_both_parts(self):
        """A stand-in of the real s10 result, with the DS2 rows of fp32_A as its report, goes through receipt and rows: 49 rows."""
        fp32, base = self.cpu['paths']['fp32_A']['rows'], f'{OUT}/stand-in'
        run = {'path': 's10-int8', 'DS2_opened': True, 'rows': fp32, 's10_golden_evidence': 'here', 'predictions': {'sha256': 'a'*64},
               'gate': {'threshold_exact': self.cpu['gate']['threshold_exact'], 'passes': True}}
        with tempfile.TemporaryDirectory() as t:
            w = copy.copy(self.w)
            w.root = Path(shutil.copytree(self.w.root, Path(t)/'repo')).resolve()
            w.put(f'{base}/results/run-result.json', json.dumps(run).encode())
            doc = {**self.receipts[1], 'tracked_copies': {f'{base}/results/run-result.json': sha(w.root/base/'results/run-result.json')}}
            doc['run'] = {**doc['run'], 'end_utc': '2099-01-01T00:00:00Z'}
            w.put(f'{base}/receipt.json', json.dumps(doc).encode())
            w.commit()
            with w.patched():
                lut, gaps = m.build(self.paths[0], f'{base}/receipt.json')
        self.assertEqual(load_validator().check(lut), [])
        self.assertEqual((len(lut['rows']), len(lut['sources']), lut['created_utc']), (49, 7, '2099-01-01T00:00:00Z'))
        row = next(x for x in lut['rows'] if x['action_id'] == 's10-int8')
        self.assertEqual((row['path'], row['value'], row['source_id']), ('INT8_full', fp32['test_main']['macro_f1_NSVF_fixed4'], m.S10))
        self.assertEqual((gaps['s10_int8_without_ds2_row'], gaps['per_beat_files_outside_git']['s10-int8/predictions.csv']), (None, 'a'*64))
        self.assertEqual({x['action_id'] for x in lut['rows'] if x['metric'] == 'macro_F1'}, {a['action_id'] for a in lut['actions']})

    def test_rows_refuse_another_gate_threshold(self):
        self.assertEqual(self.rows_error, 'make_i3_ds2_rows: s10 INT8 result')

    def test_rows_refuse_changed_files(self):
        path = self.w.root/f'{OUT}/attack/results/k17-result.json'
        keep = path.read_bytes()
        with self.w.patched():
            path.write_bytes(keep.replace(b'101', b'102', 1))
            try:
                with self.assertRaisesRegex(SystemExit, 'differs from its committed content'):
                    m.build(self.paths[0], without_s10='x')
            finally:
                path.write_bytes(keep)
            path = self.w.root/self.paths[0]
            keep = path.read_bytes()
            path.write_bytes(keep.replace(b'"approved_by": "test"', b'"approved_by": "other"', 1))
            try:
                with self.assertRaisesRegex(SystemExit, 'receipt.json differs from its committed content'):
                    m.build(self.paths[0], without_s10='x')
            finally:
                path.write_bytes(keep)
            for kw in ({}, {'s10_receipt': self.paths[1], 'without_s10': 'x'}):
                with self.assertRaisesRegex(SystemExit, 'give --s10-receipt'):
                    m.build(self.paths[0], **kw)
            with self.assertRaisesRegex(SystemExit, 'not a completed receipt'):
                m.build(self.paths[1], without_s10='x')


class LaunchTests(Synthetic):
    def refused(self, w, text, part='attack'):
        with self.assertRaisesRegex(SystemExit, text):
            d.launch(part, AUTH, OUT)
        self.assertFalse((w.root/OUT).exists() or (w.root/d.OUTPUT_ROOT).exists())

    def test_refusals_start_nothing(self):
        with self.world() as w:
            w.put('x/s10', b'changed')
            self.refused(w, 'a tracked file differs')
            w.commit(push=False)
            self.refused(w, 'push before the run')
            w.commit()
            w.put(AUTH, json.dumps({**w.auth, 'attempt': 2}).encode())
            self.refused(w, 'authorization is not committed')
        with self.world(items=('s10',)) as w:
            self.refused(w, 'allows no item of attack')
            with self.assertRaisesRegex(SystemExit, 'must start with'):
                d.launch('s10-int8', AUTH, 'ml/provenance/other')

    def test_a_failed_run_keeps_its_logs_and_gets_no_receipt(self):
        with self.world() as w:
            w.stub('attack', None, 1, fail=True)
            w.commit()
            self.assertEqual(d.launch('attack', AUTH, OUT), 3)
            self.assertEqual((w.root/OUT/'attack/logs/run-exit-code.txt').read_text().strip(), '3')
            with self.assertRaisesRegex(SystemExit, 'did not exit 0: 3'):
                d.receipt('attack', AUTH, OUT)

    def test_the_receipt_of_a_rerun_lists_the_stopped_attempt(self):
        with self.world(attempt=2, reason='power cut') as w:
            old = w.root/d.OUTPUT_ROOT/'attempt-1/attack'
            old.mkdir(parents=True)
            (old/'part-a-summary.json').write_text('{}')
            self.assertEqual(d.launch('attack', AUTH, OUT), 0)
            doc = d.receipt('attack', AUTH, OUT)
        self.assertEqual((doc['authorization']['attempt'], doc['authorization']['rerun_reason']), (2, 'power cut'))
        self.assertEqual(doc['earlier_attempts_without_result'], {f'{d.OUTPUT_ROOT}/attempt-1/attack': {'part-a-summary.json': hashlib.sha256(b'{}').hexdigest()}})


class ReceiptTests(Synthetic):
    @staticmethod
    def other_head(w, run):
        """A later commit is an ancestor of HEAD, but not the one the log names."""
        w.commit()
        w.edit(run/'run-identity.json', source_head=git(w.root, 'rev-parse', 'HEAD'))

    def test_changed_output_is_refused(self):
        def edit(name, **change):
            return lambda w, run: w.edit(run/name, **change)
        with self.world() as w:
            self.assertEqual(d.launch('attack', AUTH, OUT), 0)
            run = w.root/d.OUTPUT_ROOT/'attempt-1/attack'
            counts = copy.deepcopy(self.attack[1])
            counts['ds2']['test'] += 1
            cases = [(edit('run-identity.json', counts=counts), 'counts differ'), (edit('run-identity.json', plan_sha256='0'), 'another plan'),
                     (edit('run-identity.json', source_head='0'*40), 'source head'), (self.other_head, 'source head'), (edit('run-identity.json', authorization_sha256='0'), 'another authorization'),
                     (edit('run-identity.json', cudnn_allow_tf32=True), 'TF32'), (edit('run-identity.json', items=['a']), 'attempt or items'),
                     (edit('run-result.json', status='x'), 'result status'), (edit('run-result.json', upper_bound_only=[]), 'upper bound label'),
                     (edit('part-b-result.json', gate={}), 'reproduction gate'), (edit('part-a-summary.json', beats=[0]*501), 'as long as per-beat data'),
                     (lambda w, run: (run/'extra.txt').write_text('x'), 'output files differ'), (lambda w, run: (run/'s2-rho0-attackers.pt').unlink(), 'output files differ'),
                     (lambda w, run: w.put('x/protocol', b'y'), 'a bound file changed'), (lambda w, run: (w.root/OUT/'attack/logs/gpu-before.csv').unlink(), 'log files'),
                     (lambda w, run: (w.root/OUT/'attack/logs/source-status.txt').write_text(' M x\n'), 'tracked file differed')]
            keep = Path(shutil.copytree(w.root, w.root.parent/'keep', ignore=shutil.ignore_patterns('.git')))
            for change, text in cases:
                change(w, run)
                with self.subTest(text=text), self.assertRaisesRegex(SystemExit, text):
                    d.receipt('attack', AUTH, OUT)
                self.assertFalse((w.root/OUT/'attack/results').exists())
                for part in ('ml', 'x'):
                    shutil.rmtree(w.root/part)
                    shutil.copytree(keep/part, w.root/part)
            d.receipt('attack', AUTH, OUT)

    def test_changed_s10_output_is_refused(self):
        with self.world() as w:
            self.assertEqual(d.launch('s10-int8', AUTH, OUT), 0)
            path = w.root/d.OUTPUT_ROOT/'attempt-1/s10-int8/run-result.json'
            keep = path.read_bytes()
            for change, text in (({'script_sha256': '0'}, 'another plan, scorer'), ({'s10_golden_evidence': 'x'}, 'golden evidence'), ({'two_passes_bytes_equal': False}, 'predictions file'),
                                 ({'checks_before_DS2': {'golden20': {}, 'ds1_validation': {}}}, 'checks before DS2')):
                w.edit(path, **change)
                with self.assertRaisesRegex(SystemExit, text):
                    d.receipt('s10-int8', AUTH, OUT)
                path.write_bytes(keep)
            d.receipt('s10-int8', AUTH, OUT)

    def test_second_computation_runs_in_both_modes(self):
        real = d.second_computation
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for body, text in (("print(json.dumps({'status': 'ALL_EQUAL_WITHIN_1e-12', 'part': sys.argv[1]}))", None), ("sys.exit('DIFFERS s2 Pi')", 'DIFFERS s2 Pi'),
                               ("print(json.dumps({'status': 'ALL_EQUAL_WITHIN_1e-12', 'debug': __debug__}))", 'two modes'), ("print(json.dumps({'status': 'x'}))", 'two modes')):
                (t/'stub.py').write_text('import json, sys\n' + body + '\n')
                with mock.patch.object(d, 'ROOT', t), mock.patch.object(d, 'RECOMPUTE', 'stub.py'):
                    if text is None:
                        self.assertEqual(real('attack', t, t)['part'], 'attack')
                        self.assertEqual((t/'recompute-normal.json').read_bytes(), (t/'recompute-optimized.json').read_bytes())
                    else:
                        with self.assertRaisesRegex(SystemExit, text):
                            real('attack', t, t)


if __name__ == '__main__':
    unittest.main(verbosity=1)
