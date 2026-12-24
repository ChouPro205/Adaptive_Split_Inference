"""SV3 DS1 rows r1 for I3 v1: SV1's locked validator (copy of contracts/i3_ref/i3_lut_v1.py at 71346f8) accepts the file, every
value equals its committed source, no r0 value changes, and the gaps are declared. Uses only tracked files and the new r1 files."""
import copy
import hashlib
import importlib.util
import json
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_i3_ds1_rows_r1 as m  # noqa: E402

VALIDATOR = 'ml/provenance/i3-ds1-rows-r1-20261224/i3_lut_v1_sv1_71346f8.py'
VALIDATOR_SHA = '5ca40aecc1d93e3945d4a66858df71019625598f407abb4941d3af3a2efa34cb'
R0 = ('ml/results/i3-ds1-rows/sv3_ds1_rows.json', '35ccbd46e1ee5b60492cc682b950d13486e037ff189c36e1fb37c4ca2167b525')
FRAMES = {'s0-raw': 436, 's0-s0c': None, 's1-int8': 5956, 's2-int8': 3076, 's3-int8': 6084, 's4-int8': 3204, 's5-int8': 4772,
          's6-int8': 2612, 's7-int8': 3460, 's8-int8': 1988, 's9-int8': 356, 's10-fp32': 0, 's10-int8': 0}


def load_validator():
    path = m.ROOT/VALIDATOR
    if hashlib.sha256(path.read_bytes()).hexdigest() != VALIDATOR_SHA:   # not an assert: the tests also run with -O
        raise AssertionError(f'{VALIDATOR} differs from the locked validator')
    spec = importlib.util.spec_from_file_location('i3_lut_v1_locked', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lut = load_validator()
        cls.doc, cls.missing, cls.blobs = m.outputs()
        cls.rows = cls.doc['rows']
        read = lambda p: json.loads((m.ROOT/p).read_text(encoding='utf-8'))  # noqa: E731
        cls.dry, cls.int8, cls.partb, cls.partd = (read(m.SOURCES[k][0]) for k in (m.DRY, m.INT8, m.PARTB, m.PARTD))
        cls.r0 = json.loads(m.pinned(*R0).decode('utf-8'))

    def pick(self, **kw):
        out = [r for r in self.rows if all(r[k] == v for k, v in kw.items())]
        self.assertEqual(len(out), 1, kw)
        return out[0]

    def broken(self, rule, change):
        bad = copy.deepcopy(self.doc)
        change(bad)
        self.assertTrue(any(e.startswith(rule + ':') for e in self.lut.check(bad)), rule)

    def test_locked_validator_accepts(self):
        self.assertEqual(self.lut.check(self.doc), [])
        self.assertEqual(self.lut.canonical_bytes(self.doc), self.blobs['sv3_ds1_rows_r1.json'])
        self.assertEqual(self.doc['protocol']['sha256'], 'e3a3295331f4ab6ca2fa6e948f42a529afbed745c3f9baa1c59b41479012ae64')

    def test_locked_validator_rejects_r0_and_broken_rows(self):
        self.assertTrue(self.lut.check(self.r0))   # r0 was made for draft 2 of the contract
        index = {r['row_id']: i for i, r in enumerate(self.rows)}
        k10 = index['ds1-s0-raw-int8-ref-pi-k10']
        f1 = index['ds1val-s10-int8-int8-full-macro-f1']
        self.broken('L12', lambda d: d['rows'][0].update(ci95_high=d['rows'][0]['value'] - 0.01))
        self.broken('L13', lambda d: d['rows'][k10].pop('n_draws'))
        self.broken('L9', lambda d: d['rows'][f1].update(path='FP32'))
        self.broken('L11', lambda d: d['rows'][k10].update(action_id='s10-fp32'))
        self.broken('L3', lambda d: d['actions'][0].update(frame_B=437))
        self.broken('L5', lambda d: d['sources'][0].pop('kind'))

    def test_actions_and_frame_length(self):
        self.assertEqual({a['action_id']: a['frame_B'] for a in self.doc['actions']}, FRAMES)
        for a in self.doc['actions']:
            self.assertEqual(a['head'], 'int8' if a['action_id'] == 's10-int8' else 'fp32')
            self.assertEqual(a['sends_data'], a['s'] != 10)

    def test_no_r0_value_changes(self):
        """Every r0 row except the two s10 logits Pi rows is in r1 with the same numbers; s10 becomes s10-fp32."""
        keys = ('value', 'ci95_low', 'ci95_high', 'ci_method', 'attack', 'checkpoint_sha256', 'protocol_sha256', 'source_id', 'unit', 'n_beats')
        kept = 0
        for old in self.r0['rows']:
            if old['action_id'] == 's10' and old['metric'] != 'macro_F1':
                continue
            new = self.pick(action_id='s10-fp32' if old['action_id'] == 's10' else old['action_id'], metric=old['metric'], path=old['path'],
                            stat=old['stat'], dataset=old['dataset'])
            self.assertEqual({k: new.get(k) for k in keys}, {k: old.get(k) for k in keys}, old['row_id'])
            kept += 1
        self.assertEqual((len(self.r0['rows']), kept, len(self.rows)), (32, 30, 31))

    def test_macro_f1_every_action(self):
        f1 = [r for r in self.rows if r['metric'] == 'macro_F1']
        self.assertEqual({r['action_id'] for r in f1}, {a['action_id'] for a in self.doc['actions']})
        self.assertEqual(len(f1), 14)
        for aid, path, key, _ in m.MACRO_F1_PATHS:
            r, src = self.pick(metric='macro_F1', action_id=aid, path=path), self.dry['paths'][key]['rows']['validation_all']
            self.assertEqual(r['value'], src['macro_f1_NSVF_fixed4'])
            self.assertEqual((r['n'], r['n_unit'], r['n_beats']), (4, 'patient', 9523))
            self.assertIn(src['macro_f1_NSVF_fixed4_exact'], r['note'])

    def test_s10_int8_row(self):
        r, src = self.pick(action_id='s10-int8'), self.int8['runs']['minmax']['rows']['int8_s10']['validation_all']
        cm = src['confusion_matrix']
        f1 = sum(Fraction(2*cm[c][c], sum(cm[c]) + sum(x[c] for x in cm)) for c in range(4))/4   # classes N, S, V, F
        self.assertEqual(f1, Fraction(src['macro_f1_NSVF_fixed4_exact']))
        self.assertEqual((r['metric'], r['path'], r['value']), ('macro_F1', 'INT8_full', float(f1)))
        self.assertEqual(r['protocol_sha256'], m.S10_INT8_PLAN[1])
        self.assertGreaterEqual(f1, Fraction(19, 20)*Fraction(self.dry['paths']['fp32_A']['rows']['validation_all']['macro_f1_NSVF_fixed4_exact']))

    def test_payload_and_per_beat_source(self):
        src = [s for s in self.doc['sources'] if s['kind'] == 'per_beat']
        self.assertEqual([s['source_id'] for s in src], [m.PER_BEAT])
        self.assertEqual(src[0]['commit'], '4a1f313' + src[0]['commit'][7:])
        lines = (m.ROOT/src[0]['path']).read_text(encoding='utf-8').splitlines()
        self.assertEqual(lines[0].split(',')[:2], ['record_id', 'r_peak_sample'])
        body = [int(x.split(',')[2]) for x in lines[1:]]
        self.assertEqual(self.pick(metric='payload_B', stat='mean')['value'], sum(body)/len(body) + 2)
        self.assertEqual(self.pick(metric='payload_B', stat='max')['value'], max(body) + 2)
        self.assertEqual(self.pick(metric='payload_B', stat='p95')['value'], 43.0)

    def test_pi_rows_and_gaps(self):
        self.assertEqual(self.missing, ['s1-int8', 's3-int8', 's6-int8', 's7-int8'])
        pi = [r for r in self.rows if r['metric'] in ('Pi', 'Pi_k10')]
        self.assertEqual(len(pi), 14)
        self.assertFalse([r for r in pi if r['action_id'].startswith('s10')])
        for key, aid, _ in m.PI_SPLITS:
            if aid in self.missing:
                self.assertFalse([r for r in pi if r['action_id'] == aid])
                continue
            self.assertEqual(self.pick(metric='Pi', action_id=aid)['value'], self.partb['Pi_v3'][key]['Pi_v3'])
            k10 = self.pick(metric='Pi_k10', action_id=aid)
            self.assertEqual(k10['value'], self.partd['rows'][key]['k']['10']['Pi_k'])
            self.assertEqual((k10['n'], k10['n_unit'], k10['n_draws'], k10['ci_method']), (22, 'block', 200, 'percentile_draws'))
        gaps = json.loads(self.blobs['gaps.json'])
        self.assertEqual(set(gaps['pi_by_construction'].values()), {'Π = 1 theo cấu tạo, không gửi dữ liệu'})
        self.assertEqual(set(gaps['pi_by_construction']), {'s10-fp32', 's10-int8'})

    def test_pinned_input_is_enforced(self):
        old = m.SOURCES[m.INT8]
        m.SOURCES[m.INT8] = (old[0], '0'*64, *old[2:])
        try:
            with self.assertRaises(SystemExit):
                m.build()
        finally:
            m.SOURCES[m.INT8] = old

    def test_committed_output(self):
        for name, blob in self.blobs.items():
            self.assertEqual((m.ROOT/'ml/results/i3-ds1-rows-r1'/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
