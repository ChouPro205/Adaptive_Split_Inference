"""make_i3_ds2_rows.py without a DS2 privacy result: the quality rows against their committed sources, and the Pi rows built from the DS1
result files, which must give the values of the DS1 LUT rows r2 that SV1 accepted. Uses only tracked files."""
import copy
import json
import unittest
from fractions import Fraction
from unittest import mock

import make_i3_ds2_rows as m

READ = lambda p: json.loads((m.ROOT/p).read_text(encoding='utf-8'))  # noqa: E731
DS1 = {'partb': 'ml/provenance/m1-attack-v3-abd-run-20261127/results/part-b-result.json', 'partd': 'ml/provenance/m1-attack-v3-abd-run-20261127/results/part-d-result.json',
       'b17': 'ml/provenance/m1-attack-v3-b17-run-20261226/results/b17-result.json', 'k17': 'ml/provenance/m1-attack-v3-b17-run-20261226/results/k17-result.json'}


class QualityRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cpu, cls.dpu = (READ(m.QUALITY[k][0]) for k in (m.CPU, m.DPU))
        cls.rows = m.quality_rows(cls.cpu, cls.dpu)

    def test_rows(self):
        f1 = {(r['action_id'], r['path']): r for r in self.rows if r['metric'] == 'macro_F1'}
        self.assertEqual((len(self.rows), len(f1)), (11 + 12 + 3, 23))
        for s in range(10):
            aid = 's0-raw' if s == 0 else f's{s}-int8'
            for path, src in (('DPU', self.dpu['reported_only'][f'dpu_s{s}']['score']['rows']), ('INT8_ref', self.cpu['paths'][f'int8_s{s}']['rows'])):
                r, x = f1[aid, path], src['test_main']
                self.assertEqual((r['value'], r['ci95_low'], r['ci95_high']), (x['macro_f1_NSVF_fixed4'], x['macro_f1_NSVF_fixed4_ci95']['low'], x['macro_f1_NSVF_fixed4_ci95']['high']))
                self.assertIn(x['macro_f1_NSVF_fixed4_exact'], r['note'])
        self.assertEqual(f1['s10-fp32', 'FP32']['value'], self.cpu['paths']['fp32_A']['rows']['test_main']['macro_f1_NSVF_fixed4'])
        self.assertNotIn(('s0-raw', 'FP32'), f1)
        self.assertEqual({(r['dataset'], r['n_patients'] if r['metric'] == 'macro_F1' else 21) for r in self.rows}, {('DS2', 21)})

    def test_gate_marks(self):
        """SV1, 2026-12-21: s0-raw below the gate is kept and marked; s1, s2, s3 and s0c are removed; s4 to s9 pass."""
        threshold = Fraction(19, 20)*Fraction(self.cpu['paths']['fp32_A']['rows']['test_main']['macro_f1_NSVF_fixed4_exact'])
        for r in self.rows:
            if r['path'] == 'DPU':
                below = Fraction(r['note'].split('giá trị đúng ')[1].split(' ')[0]) < threshold
                self.assertEqual('TRƯỢT' in r['note'], below)
                self.assertEqual('vẫn giữ' in r['note'], r['action_id'] == 's0-raw')
                self.assertEqual('bị loại' in r['note'], r['action_id'] in m.REMOVED)
            else:
                self.assertNotIn('TRƯỢT', r['note'])

    def test_changed_sources_are_refused(self):
        for change in (lambda c, d: d['reported_only']['dpu_s4']['score']['gate'].update(passes=False), lambda c, d: d['conditions'].update(met=False),
                       lambda c, d: c['gate'].update(threshold_exact='1/3'), lambda c, d: c['paths']['int8_s3'].update(checkpoint_sha256='0'*64),
                       lambda c, d: c['s0c_payload']['test_main']['body_B'].update(max=1), lambda c, d: c['paths']['int8_s3']['rows']['test_main'].update(samples=1)):
            c, d = copy.deepcopy(self.cpu), copy.deepcopy(self.dpu)
            change(c, d)
            with self.assertRaises(SystemExit):
                m.quality_rows(c, d)

    def test_s10_row(self):
        report = self.cpu['paths']['fp32_A']['rows']['test_main']
        run = {'path': 's10-int8', 'DS2_opened': True, 'rows': {'test_main': report}, 's10_golden_evidence': 'here', 'gate': {'threshold_exact': self.cpu['gate']['threshold_exact'], 'passes': True}}
        r = m.s10_row(run, self.cpu)
        self.assertEqual((r['action_id'], r['path'], r['protocol_sha256'], r['value']), ('s10-int8', 'INT8_full', m.PLAN[1], report['macro_f1_NSVF_fixed4']))
        self.assertTrue('golden (here)' in r['note'] and r['note'].endswith('qua cổng tiện ích 19/20 trên DS2'))
        for change in ({'gate': {**run['gate'], 'passes': False}}, {'gate': {**run['gate'], 'threshold_exact': '1/3'}}, {'DS2_opened': False}):
            with self.assertRaises(SystemExit):
                m.s10_row({**run, **change}, self.cpu)


class PiRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {k: READ(p) for k, p in DS1.items()}
        cls.old = {(r['action_id'], r['metric']): r for r in READ('ml/results/i3-ds1-rows-r2/sv3_ds1_rows_r2.json')['rows'] if r['metric'].startswith('Pi')}

    def rows(self, data=None):
        with mock.patch.object(m, 'ATTACK_TEST', (24475, 22)):
            return m.pi_rows(*(data or self.data).values())

    def test_ds1_files_give_the_accepted_ds1_rows(self):
        got = {(r['action_id'], r['metric']): r for r in self.rows()}
        self.assertEqual(set(got), set(self.old))
        for k, r in got.items():
            for f in ('value', 'ci95_low', 'ci95_high', 'ci_method', 'n', 'n_unit', 'n_patients', 'n_beats', 'path', 'unit', 'stat', 'checkpoint_sha256'):
                self.assertEqual(r[f], self.old[k][f], (k, f))
            self.assertEqual(r.get('n_draws'), self.old[k].get('n_draws'))
            self.assertEqual(r['note'].startswith('CẬN TRÊN'), k[0] in ('s1-int8', 's3-int8', 's6-int8', 's7-int8'))

    def test_a_consecutive_winner_gets_the_other_interval(self):
        data = copy.deepcopy(self.data)
        k10 = data['partd']['rows']['s9']['k']['10']
        row = next(x for x in k10['rows'] if x['mode'] == 'consecutive')
        row['Adv_mean'] = 0.9999
        row['ci95'].update(low=0.0, high=0.01)
        k10.update(Pi_k=1 - 0.9999, winner={x: row[x] for x in ('mode', 'attacker', 'aggregator')}, ci95_winner=row['ci95'])
        r = next(x for x in self.rows(data) if (x['action_id'], x['metric']) == ('s9-int8', 'Pi_k10'))
        self.assertEqual((r['ci_method'], r['n'], r['n_unit'], 'n_draws' in r), ('bootstrap_block', row['blocks'], 'block', False))

    def test_a_soft_vote_ds1_lacks_is_named_apart(self):
        """The strongest row is the soft vote of s2 B_naive: the value uses it, the note gives the value without it."""
        data, before = copy.deepcopy(self.data), self.old['s2-int8', 'Pi_k10']['value']
        k10 = data['partd']['rows']['s2']['k']['10']
        row = {**copy.deepcopy(next(x for x in k10['rows'] if x['mode'] == 'scattered')), 'attacker': 's2 B_naive', 'aggregator': 'soft', 'Adv_mean': 0.9999}
        row['ci95'].update(low=0.0, high=0.01)
        k10['rows'].append(row)
        k10.update(Pi_k=1 - 0.9999, winner={x: row[x] for x in ('mode', 'attacker', 'aggregator')}, ci95_winner=row['ci95'])
        r = next(x for x in self.rows(data) if (x['action_id'], x['metric']) == ('s2-int8', 'Pi_k10'))
        self.assertEqual(r['value'], 1 - 0.9999)
        self.assertIn(f'số so với DS1 (bỏ cách soft của s2 B_naive, DS1 không có) là {before:.4f}', r['note'])

    def test_wrong_input_is_refused(self):
        for change in (lambda d: d['b17']['Pi_upper']['s3'].update(bound='Pi'), lambda d: d['k17']['rows']['s3'].update(bound='Pi'), lambda d: d['partb']['Pi_v3'].pop('s9'),
                       lambda d: d['b17'].update(test_beats=1), lambda d: d['partd']['rows']['s2']['k']['10'].update(Pi_k=0.5),
                       lambda d: d['partb']['Pi_v3']['s2']['ci95'].update(resamples=30)):
            data = copy.deepcopy(self.data)
            change(data)
            with self.assertRaises(SystemExit):
                self.rows(data)

    def test_constants_are_those_of_the_plan(self):
        p = READ(m.PLAN[0])
        c = p['data']['counts']['ds2']
        self.assertEqual((m.ATTACK_TEST, m.BEATS), ((c['test'], c['n_identities']), c['beats']))
        m.r1.pinned(*m.PLAN)


if __name__ == '__main__':
    unittest.main(verbosity=1)
