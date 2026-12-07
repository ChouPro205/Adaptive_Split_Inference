"""SV3 DS1 rows for I3 v1: SV1's validator (copy of contracts/i3_ref/i3_lut_v1.py at 9e27d91) accepts the file, every
value equals its committed source, and the gaps are the splits attack v3 r5 did not measure. Uses only tracked files."""
import hashlib
import importlib.util
import json
import unittest
from fractions import Fraction

import make_i3_ds1_rows as m

VALIDATOR = 'ml/provenance/i3-ds1-rows-20261203/i3_lut_v1_sv1_9e27d91.py'
VALIDATOR_SHA = '1f16c4bb2cf5b8472ade2943f8bd55efcc18f7dfaa6d61ca1236916ef66f6519'


def load_validator():
    path = m.ROOT/VALIDATOR
    if hashlib.sha256(path.read_bytes()).hexdigest() != VALIDATOR_SHA:   # not an assert: the tests also run with -O
        raise AssertionError(f'{VALIDATOR} differs from the copy of SV1 commit 9e27d91')
    spec = importlib.util.spec_from_file_location('i3_lut_v1_sv1', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.missing, cls.blobs = m.outputs()
        cls.rows = cls.doc['rows']
        cls.dry = json.loads((m.ROOT/m.SOURCES['sv3-ds1val-quality-dryrun-v2'][0]).read_text(encoding='utf-8'))
        res = m.ROOT/'ml/provenance/m1-attack-v3-abd-run-20261127/results'
        cls.partb = json.loads((res/'part-b-result.json').read_text(encoding='utf-8'))
        cls.partd = json.loads((res/'part-d-result.json').read_text(encoding='utf-8'))

    def pick(self, **kw):
        out = [r for r in self.rows if all(r[k] == v for k, v in kw.items())]
        self.assertEqual(len(out), 1, kw)
        return out[0]

    def test_sv1_validator_accepts(self):
        lut = load_validator()
        self.assertEqual(lut.check(self.doc), [])
        self.assertEqual(lut.canonical_bytes(self.doc), self.blobs['sv3_ds1_rows.json'])

    def test_sv1_validator_rejects_a_changed_row(self):
        lut = load_validator()
        bad = json.loads(self.blobs['sv3_ds1_rows.json'])
        bad['rows'][0]['ci95_high'] = bad['rows'][0]['value'] - 0.01
        self.assertTrue(any(e.startswith('L12') for e in lut.check(bad)))

    def test_macro_f1_every_action(self):
        f1 = [r for r in self.rows if r['metric'] == 'macro_F1']
        self.assertEqual({r['action_id'] for r in f1}, {a['action_id'] for a in self.doc['actions']})
        self.assertEqual(len(f1), 13)
        for aid, path, key, _ in m.MACRO_F1_PATHS:
            r = self.pick(metric='macro_F1', action_id=aid, path=path)
            src = self.dry['paths'][key]['rows']['validation_all']
            self.assertEqual(r['value'], src['macro_f1_NSVF_fixed4'])
            self.assertEqual((r['n'], r['n_unit'], r['n_beats']), (4, 'patient', 9523))
            self.assertIn(src['macro_f1_NSVF_fixed4_exact'], r['note'])

    def test_threshold_matches_sv1(self):
        """SV1 B2: 19/20 x macro-F1_DS1val(A, FP32) as a Fraction; 0.5398 is its rounded value."""
        exact = Fraction(self.dry['paths']['fp32_A']['rows']['validation_all']['macro_f1_NSVF_fixed4_exact'])
        self.assertEqual(round(float(Fraction(19, 20)*exact), 4), 0.5398)
        a = self.pick(metric='macro_F1', action_id='s0-raw', path='FP32')
        self.assertEqual(a['value'], self.pick(metric='macro_F1', action_id='s10', path='FP32')['value'])

    def test_payload_is_body_plus_scale(self):
        check = json.loads((m.ROOT/'ml/provenance/s0c-v1/s0c_v1_check_ds1val.json').read_text(encoding='utf-8'))
        for stat in ('mean', 'p95', 'max'):
            r = self.pick(metric='payload_B', stat=stat)
            self.assertEqual(r['value'], check[f'body_B_{stat}'] + 2)
            self.assertEqual((r['action_id'], r['path'], r['dataset']), ('s0-s0c', 'codec_ref', 'DS1_val'))

    def test_pi_rows_and_gaps(self):
        self.assertEqual(self.missing, ['s1-int8', 's3-int8', 's6-int8', 's7-int8'])
        pi = [r for r in self.rows if r['metric'] == 'Pi']
        k10 = [r for r in self.rows if r['metric'] == 'Pi_k10']
        self.assertEqual(len(pi), 8)
        self.assertEqual(len(k10), 8)
        for key, aid, path in m.PI_SPLITS:
            if aid in self.missing:
                self.assertFalse([r for r in pi + k10 if r['action_id'] == aid])
                continue
            self.assertEqual(self.pick(metric='Pi', action_id=aid)['value'], self.partb['Pi_v3'][key]['Pi_v3'])
            self.assertEqual(self.pick(metric='Pi_k10', action_id=aid)['value'], self.partd['rows'][key]['k']['10']['Pi_k'])
        for r in pi + k10:
            self.assertEqual(r['protocol_sha256'], m.ATTACK_PROTOCOL[1])
            self.assertTrue(r['attack'])

    def test_pinned_input_is_enforced(self):
        old = m.SOURCES['sv3-ds1val-quality-dryrun-v2']
        m.SOURCES['sv3-ds1val-quality-dryrun-v2'] = (old[0], '0'*64, old[2])
        try:
            with self.assertRaises(SystemExit):
                m.build()
        finally:
            m.SOURCES['sv3-ds1val-quality-dryrun-v2'] = old

    def test_committed_output(self):
        out = m.ROOT/'ml/results/i3-ds1-rows'
        for name, blob in self.blobs.items():
            self.assertEqual((out/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
