"""Tests of compare_ds2_t4.py on synthetic reports only. Run: python -B ml/scripts/test_compare_ds2_t4.py (and with -O)."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_ds2_t4 as c  # noqa: E402

SUMMARY = '5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78'
THRESHOLD = '19/50'
CM = [[50, 2, 1, 0, 0], [3, 10, 0, 0, 0], [1, 0, 20, 1, 0], [0, 0, 1, 4, 0], [0, 0, 0, 0, 0]]
RATES = {'Se_S': 10/13, 'P_S': 10/12, 'Se_V': 20/22, 'P_V': 20/22}
DROPS = {'Se_S': 0.001, 'P_S': -0.002, 'Se_V': 0.03, 'P_V': 0.01}


def make_pair():
    sv2 = {'inputs': {'cpu_zip_sha256': 'c'*64, 'dpu_zip_sha256': 'd'*64, 'script_sha256': 'e'*64},
           'threshold_exact': THRESHOLD, 'paths': {}}
    sv3 = {'cpu_round': {'sha256': {'summary.json': SUMMARY}}, 'files': {}, 'reported_only': {}}
    for i, name in enumerate(c.PATHS):
        comp = c.comparator(name)
        sha = f'{i:064x}'
        rows2, rows3 = {}, {}
        for row, n in (('test_main', 94), ('test_aux22', 94)):
            rows2[row] = {'samples': n, 'confusion_matrix': CM, 'correct': 84, 'accuracy': 84/n,
                          'macro_f1_NSVF_fixed4': 0.5, 'macro_f1_exact': '1/2', 'macro_f1_mismatches_wrong': 0.5,
                          'xc_mismatches': 0, 'reference': 's0c' if name == 'dpu_s0c' else 'fp32_A',
                          'tier1_difference': 3, 'tier1_pass': True, 'rates': dict(RATES),
                          'tier2_drops': dict(DROPS), 'tier2_pass': False, 'gate_19_20_pass': True,
                          'comparisons': {m: {'matched': 90 if row == 'test_main' else 91, 'agreement': 0.9,
                                              'max_abs_logit_error': 2.5 if row == 'test_main' else 3.0}
                                          for m in (comp, 'fp32_A')}}
            rows3[row] = {'samples': n, 'confusion_matrix': CM, 'accuracy': 84/n, 'macro_f1_NSVF_fixed4': 0.5,
                          'macro_f1_NSVF_fixed4_exact': '1/2', **RATES}
        sv2['paths'][name] = {'sha256': sha, **rows2}
        sv3['files'][name] = {'sha256': sha}
        sv3['reported_only'][name] = {
            'score': {'rows': rows3, 'gate': {'threshold_exact': THRESHOLD, 'passes': True}},
            'tier1': {'reference': rows2['test_main']['reference'], 'difference': 3, 'passes': True},
            'tier2': {'drop': {k: v + 1e-15 for k, v in DROPS.items()}, 'warnings': ['Se_V']},
            'agreement': {m: {'labels_equal_main': 90, 'labels_equal_all': 91, 'logit_abs_error': {'max': 3.0}}
                          for m in (comp, 'fp32_A')},
            **({'xc_mismatch': {'beats': 0}} if name == 'dpu_s0c' else {})}
    return sv2, sv3


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, sv2, sv3, *extra, sv2_bytes=None):
        p2, p3 = self.dir / 'sv2.json', self.dir / 'sv3.json'
        p2.write_bytes(sv2_bytes if sv2_bytes is not None else json.dumps(sv2, indent=2).encode())
        p3.write_text(json.dumps(sv3), encoding='utf-8')
        out = self.dir / f'out{len(list(self.dir.iterdir()))}.json'
        code = c.main(['--sv2', str(p2), '--sv3', str(p3), '--output', str(out), *extra])
        return code, (json.loads(out.read_text(encoding='utf-8')) if out.exists() else None)

    def test_identical_reports_agree(self):
        code, rep = self.run_main(*make_pair())
        self.assertEqual(code, 0)
        self.assertEqual(rep['differences'], [])
        # per path: 2 + test_main 22 + test_aux22 14 (+2 xc_match on dpu_s0c); plus the summary SHA
        self.assertEqual(rep['counts']['equal'], 10*38 + 40 + 1)

    def test_float_drop_within_tolerance_is_equal(self):
        sv2, sv3 = make_pair()
        sv3['reported_only']['dpu_s4']['tier2']['drop']['P_V'] += 1e-9
        code, rep = self.run_main(sv2, sv3)
        self.assertEqual(code, 1)
        self.assertEqual([(d['scope'], d['field']) for d in rep['differences']], [('dpu_s4/test_main', 'tier2 drop P_V')])

    def test_tier1_difference_is_reported(self):
        sv2, sv3 = make_pair()
        sv2['paths']['dpu_s3']['test_main']['tier1_difference'] = 4
        code, rep = self.run_main(sv2, sv3)
        self.assertEqual(code, 1)
        self.assertIn(('dpu_s3/test_main', 'tier1 difference'), [(d['scope'], d['field']) for d in rep['differences']])

    def test_aux22_gate_is_reported_only(self):
        sv2, sv3 = make_pair()
        sv2['paths']['dpu_s0']['test_aux22']['gate_19_20_pass'] = False
        code, rep = self.run_main(sv2, sv3)
        self.assertEqual(code, 0)
        self.assertTrue(any(i['status'] == 'only_sv2' and i['field'].startswith('gate_19_20_pass')
                            and i['scope'] == 'dpu_s0/test_aux22' for i in rep['items']))

    def test_tier2_warning_set_must_match(self):
        sv2, sv3 = make_pair()
        sv3['reported_only']['dpu_s9']['tier2']['warnings'] = []
        code, rep = self.run_main(sv2, sv3)
        self.assertEqual(code, 1)
        fields = {d['field'] for d in rep['differences']}
        self.assertEqual(fields, {'tier2 warnings (drop > 0.02)', 'SV2 tier2_pass == no SV3 warning'})

    def test_label_agreement_and_logit_error(self):
        sv2, sv3 = make_pair()
        sv2['paths']['dpu_s0c']['test_aux22']['comparisons']['s0c']['max_abs_logit_error'] = 3.5
        sv2['paths']['dpu_s1']['test_main']['comparisons']['int8_s1']['matched'] = 89
        code, rep = self.run_main(sv2, sv3)
        self.assertEqual(code, 1)
        self.assertEqual(sorted((d['scope'], d['field']) for d in rep['differences']),
                         [('dpu_s0c/test_aux22', 'max |logit error| vs s0c'),
                          ('dpu_s1/test_main', 'labels equal to int8_s1')])

    def test_expected_input_sha(self):
        sv2, sv3 = make_pair()
        code, rep = self.run_main(sv2, sv3, '--expect-script-sha256', 'f'*64, '--expect-dpu-zip-sha256', 'd'*64)
        self.assertEqual(code, 1)
        self.assertEqual([d['field'] for d in rep['differences']], ['script_sha256'])

    def test_rerun_equal_after_crlf(self):
        sv2, sv3 = make_pair()
        lf = json.dumps(sv2, indent=2).encode() + b'\n'
        rerun = self.dir / 'rerun.json'
        rerun.write_bytes(lf.replace(b'\n', b'\r\n'))
        code, rep = self.run_main(sv2, sv3, '--rerun', str(rerun), sv2_bytes=lf)
        self.assertEqual(code, 0)
        self.assertTrue(rep['rerun']['equal_after_crlf_to_lf'])
        rerun2 = self.dir / 'rerun2.json'
        rerun2.write_bytes(lf.replace(b'"1/2"', b'"1/3"'))
        code, rep = self.run_main(sv2, sv3, '--rerun', str(rerun2), sv2_bytes=lf)
        self.assertEqual(code, 1)
        self.assertFalse(rep['rerun']['equal_after_crlf_to_lf'])

    def test_unusable_inputs(self):
        sv2, sv3 = make_pair()
        del sv2['paths']['dpu_s7']
        self.assertEqual(self.run_main(sv2, sv3)[0], 2)
        sv2, sv3 = make_pair()
        del sv3['reported_only']['dpu_s2']['tier1']
        self.assertEqual(self.run_main(sv2, sv3)[0], 2)
        self.assertEqual(self.run_main(*make_pair(), sv2_bytes=b'\xff not json')[0], 2)

    def test_refuses_to_overwrite(self):
        sv2, sv3 = make_pair()
        (self.dir / 'sv2.json').write_text(json.dumps(sv2), encoding='utf-8')
        (self.dir / 'sv3.json').write_text(json.dumps(sv3), encoding='utf-8')
        out = self.dir / 'exists.json'
        out.write_text('{}', encoding='utf-8')
        code = c.main(['--sv2', str(self.dir / 'sv2.json'), '--sv3', str(self.dir / 'sv3.json'), '--output', str(out)])
        self.assertEqual(code, 2)
        self.assertEqual(out.read_text(encoding='utf-8'), '{}')

    def test_output_is_lf(self):
        code, _ = self.run_main(*make_pair())
        outs = sorted(self.dir.glob('out*.json'))
        self.assertEqual(code, 0)
        self.assertNotIn(b'\r\n', outs[-1].read_bytes())


if __name__ == '__main__':
    unittest.main()
