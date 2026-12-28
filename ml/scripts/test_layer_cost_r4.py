"""Post hoc rule r4 of the layer cost table: memory of every form, the comparator, the label, and a second computation from the
committed CSV files of version 3 with separate code. Uses only tracked repository files."""
import csv
import json
import math
import unittest

import layer_cost_r4 as r4

R, V3 = r4.ROOT, r4.ROOT/'ml/results/layer-cost-v3'
HEADLINE = {'C5': 's0c_mean', 'MLPerfTiny-VWW-MobileNetV1-0.25': 'jpeg75_mean', 'MobileNetV2-0.35-96': 'jpeg75_mean'}
AE, MNV2, RES = 'MLPerfTiny-AD-FC-AE', 'MobileNetV2-0.35-96', 'MLPerfTiny-IC-ResNet8'


def read(name):
    with open(V3/name, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.criteria = json.loads((R/r4.CRITERIA[0]).read_text(encoding='utf-8'))
        cls.limits = cls.criteria['rule']['limits']
        cls.summary, cls.tables, cls.blobs = r4.outputs()
        cls.layers = {(x['model'], x['split']): x for x in cls.tables['layers.csv']}


class MemoryTests(Base):
    def test_c5_buffer_is_the_measured_one(self):
        """The firmware of 2026-12-26 uses 21,248 B more RAM with the parameters copied (conv8: 64 x 64 x 5 + 12 x 64)."""
        self.assertEqual(self.layers['C5', 10]['copy_buffer_bytes'], 21248)
        self.assertEqual([self.layers['C5', s]['copy_buffer_bytes'] for s in (0, 1, 2, 3)], [0, 80 + 192, 1280 + 192, 2560 + 384])

    def test_convolutions_cover_the_weights_of_version_2(self):
        """Convolution weights + one bias per channel give the weight bytes of version 2 for every unit without other parameters."""
        n = 0
        for make in r4.v2.MODELS.values():
            spec = make()
            shape = spec['input']
            for unit in spec['units']:
                after, _, weights, _ = r4.v2.apply(unit, shape)
                c = shape[-1] if len(shape) == 3 else shape[0]
                got = sum(w + ch for w, ch in r4.convolutions(unit, shape))
                if unit[1] in ('fc', 'tdfc', 'bn1d'):
                    self.assertEqual(got, 0)
                else:
                    self.assertEqual(got + (2*c if unit[1] == 'preres1d' and unit[2]['preact'] else 0), weights, unit[0])
                    n += 1
                shape = after
        self.assertGreater(n, 80)
        with self.assertRaises(SystemExit):
            r4.convolutions(('x', 'lstm', {}, True), (1, 8))

    def test_largest_convolution_of_mobilenet_v2(self):
        self.assertEqual(self.layers[MNV2, 19]['copy_buffer_bytes'], 112*1280 + 12*1280)
        self.assertEqual((self.layers[MNV2, 19]['fits_int8_ram_copy'], self.layers[MNV2, 19]['fits_int8_flash']), (False, True))
        self.assertTrue(self.layers[MNV2, 8]['fits_int8_ram_copy'])

    def test_limits_are_inclusive(self):
        row = {'head_weight_bytes_int8': 262144, 'head_peak_ram_fp32_bytes': 262144, 'head_peak_ram_int8_bytes': 262143, 'copy_buffer_bytes': 1}
        fp, ram, flash = r4.FP32, {'kappa': 2, 'copy': True}, {'kappa': 2, 'copy': False}
        for change, want in (({}, (True, True, True)), ({'copy_buffer_bytes': 2}, (True, False, True)), ({'head_peak_ram_fp32_bytes': 262145}, (False, True, True)),
                             ({'head_weight_bytes_int8': 262145}, (False, True, True)), ({'head_weight_bytes_int8': 1048577}, (False, False, False))):
            self.assertEqual(tuple(r4.fits({**row, **change}, f, self.limits) for f in (fp, ram, flash)), want, change)

    def test_same_flags_as_version_3(self):
        for x in read('layers.csv'):
            mine = self.layers[x['model'], int(x['split'])]
            for number, key in (('fp32', 'fits_fp32'), ('int8', 'fits_int8_flash')):
                self.assertEqual(mine[key], x[f'fits_ram_{number}'] == x[f'fits_flash_{number}'] == 'True', x['boundary'])


class RuleTests(Base):
    def test_verdict(self):
        #                    split base  device error
        for args, want in (((80, 100, 100, 8), r4.WIN), ((92, 100, 200, 8), r4.NEAR), ((91.9, 100, 200, 8), r4.WIN), ((80, 200, 85, 8), r4.NEAR), ((100, 100, None, 8), ''),
                           ((80, 100, 80, 8), ''), ((80, 100, None, 8), r4.WIN), ((95, 100, None, 8), r4.NEAR), ((120, 100, None, 8), ''),
                           ((75, 100, None, 25), r4.NEAR), ((75, 100, None, 24.9), r4.WIN)):
            self.assertEqual(r4.verdict(*args), want, args)

    def test_comparators(self):
        """The cheapest form that fits, for every model; none only for the two networks that do not fit in any form."""
        for x in self.tables['comparators.csv']:
            if x['model'] in (MNV2, 'Hannun2019-ECG-ResNet34'):
                self.assertEqual((x['device_only_form'], x['E_device_only_uJ']), ('none fits', ''))
            else:
                self.assertTrue(x['device_only_form'].startswith('INT8'), x)
                if x['int8_setting'] == 'measured':
                    self.assertEqual(x['device_only_form'], 'INT8 2.7848 cycles per MAC, ram_copy')

    def test_the_false_win_of_the_autoencoder_is_gone(self):
        """Judged alone, the FP32 autoencoder has no comparator and beats the raw input in all 14 states; under r4 it never does."""
        cal, spec = r4.v3.calibrate(), r4.v2.MODELS[AE]()
        rows = r4.v3.frames(r4.v2.boundaries(spec, 'main'))
        self.assertFalse(r4.fits({**rows[-1], 'copy_buffer_bytes': 0}, r4.FP32, self.limits))
        raw, states = r4.v3.baselines(AE, spec, rows, cal)[0], set()
        for name, st in cal['states'].items():
            e0 = r4.v3.baseline_energy(cal, st, raw, 7.4, None, 800.0)[0]
            if any(r4.split_energy(cal, st, r, None, 7.4, None, 800.0)[0] < e0 for r in rows[1:-1]):
                states.add(name)
        self.assertEqual(len(states), 14)
        self.assertEqual([x for x in self.tables['cheaper_splits.csv'] if x['model'] == AE], [])

    def test_flash_form_replaces_a_ram_copy_that_does_not_fit(self):
        """A whole network that fits only with its parameters in flash still gives a comparator, at the flash cost."""
        cal, spec = r4.v3.calibrate(), r4.v2.MODELS['C5']()
        rows = [{**r, 'copy_buffer_bytes': 0} for r in r4.v3.frames(r4.v2.boundaries(spec, 'per_channel'))]
        rows[-1]['copy_buffer_bytes'] = 262144
        errors = dict.fromkeys(cal['states'], 0.0)
        com = r4.evaluate(cal, 'C5', spec, rows, self.criteria['int8_cost']['settings'][0], self.limits, errors)[0]
        self.assertEqual({x['device_only_form'] for x in com}, {'INT8 3.521 cycles per MAC, flash'})
        self.assertEqual(r4.v3.device_only(cal, cal['states']['base'], 5258016, 3.521, 800.0)[0], com[0]['E_device_only_uJ'])
        rows[-1]['head_weight_bytes_int8'] = 2**21
        com = r4.evaluate(cal, 'C5', spec, rows, self.criteria['int8_cost']['settings'][0], self.limits, errors)[0]
        self.assertEqual({x['device_only_form'] for x in com}, {'none fits'})

    def test_fp32_is_the_comparator_when_it_is_cheaper(self):
        cal, spec = r4.v3.calibrate(), r4.v2.MODELS['C5']()
        rows = [{**x, 'copy_buffer_bytes': 0} for x in r4.v3.frames(r4.v2.boundaries(spec, 'per_channel'))]
        slow = {'id': 'slow', 'forms': [{'kappa': 6, 'parameters': 'flash'}]}
        com = r4.evaluate(cal, 'C5', spec, rows, slow, self.limits, dict.fromkeys(cal['states'], 0.0))[0]
        self.assertEqual({x['device_only_form'] for x in com}, {'FP32'})

    def test_a_split_whose_head_does_not_fit_is_not_listed(self):
        cal, spec = r4.v3.calibrate(), r4.v2.MODELS[MNV2]()
        rows = [{**x, 'copy_buffer_bytes': 0} for x in r4.v3.frames(r4.v2.boundaries(spec, 'main'))]
        setting, errors = self.criteria['int8_cost']['settings'][0], self.summary['interpolation_error_pct']
        listed = lambda: {x['split'] for x in r4.evaluate(cal, MNV2, spec, rows, setting, self.limits, errors)[1] if x['baseline'] == 'jpeg75_mean'}  # noqa: E731
        self.assertIn(8, listed())
        rows[8]['head_peak_ram_int8_bytes'] = 262145
        self.assertNotIn(8, listed())

    def test_settings(self):
        s = {x['id']: x for x in self.criteria['int8_cost']['settings']}
        self.assertEqual([x for x in s if s[x]['role'] == 'main'], ['measured'])
        for k, cycles in ((2.7848, 14642706.2), (3.5210, 18513601.2), (3.5868, 18859310.7)):
            self.assertEqual(round(cycles/5258016, 4), k)
            self.assertIn(k, [f['kappa'] for x in s.values() for f in x['forms']])


class SecondComputation(Base):
    """The headline result rebuilt from the CSV files of version 3; energies between 2 and 3 cycles per MAC are linear."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.v_layers = {(x['model'], int(x['split'])): x for x in read('layers.csv')}
        cls.last = {m: max(s for n, s in cls.v_layers if n == m) for m in {k[0] for k in cls.v_layers}}
        cls.v_splits = {(x['model'], x['state'], x['t_edge_ms'], x['head'], int(x['split'])): x for x in read('splits.csv')}
        cls.base = {(x['model'], x['state'], x['t_edge_ms'], x['head']): float(x['E_uJ']) for x in read('baselines.csv') if x['baseline'] == HEADLINE.get(x['model'], 'raw')}
        cls.error = {s: v['max_abs_error_pct'] for s, v in json.loads((V3/'summary.json').read_text(encoding='utf-8'))['interpolation_check'].items()}

    def fit(self, model, split, number):
        x = self.v_layers[model, split]
        return x[f'fits_ram_{number}'] == 'True' and x[f'fits_flash_{number}'] == 'True'

    def at(self, k, head, column, kappa):
        if head == 'FP32':
            return float(self.v_splits[(*k[:3], 'FP32', k[3])][column])
        two, three = (float(self.v_splits[(*k[:3], h, k[3])][column]) for h in ('INT8 k=2', 'INT8 k=3'))
        return two + (three - two)*(kappa - 2)

    def test_headline(self):
        for setting, kappa in (('measured', 2.7848), ('flash-low', 3.5210), ('flash-high', 3.5868), ('k=2', 2), ('k=3', 3)):
            want = {}
            for m, state, t, h, s in self.v_splits:
                if h == 'INT8 k=3':
                    continue
                head, number, k = ('FP32', 'fp32', (m, state, t, s)) if h == 'FP32' else ('INT8', 'int8', (m, state, t, s))
                device = [self.at((m, state, t, s), o, 'E_device_only_radio_off_uJ', kappa) for o, n in (('FP32', 'fp32'), ('INT8', 'int8')) if self.fit(m, self.last[m], n)]
                e, e0 = self.at(k, head, 'E_split_uJ', kappa), self.base[m, state, t, h]
                if self.fit(m, s, number) and e < min([e0] + device):
                    smallest = min(100*(1 - e/x) for x in [e0] + device)
                    want[m, state, head, t, s] = ('win' if smallest > self.error[state] else 'within_interpolation_error', e, e0)
            got = {(x['model'], x['state'], x['head'], x['t_edge_ms'], x['split']): x for x in self.tables['cheaper_splits.csv'] if x['int8_setting'] == setting}
            self.assertEqual(set(got), set(want), setting)
            for k, (label, e, e0) in want.items():
                self.assertEqual(got[k]['label'], label, (setting, k))
                self.assertTrue(math.isclose(got[k]['E_split_uJ'], e, rel_tol=1e-5) and math.isclose(got[k]['E_baseline_uJ'], e0, rel_tol=1e-5), (setting, k))
            self.assertGreater(len(want), 0)

    def test_r3_count_is_that_of_version_3(self):
        """The r3 side of the comparison, over every baseline, equals the wins of the committed version 3 table."""
        labelled = read('labelled.csv')
        cal, zero = r4.v3.calibrate(), dict.fromkeys(self.error, 0.0)
        for name in (MNV2, 'MLPerfTiny-VWW-MobileNetV1-0.25', AE):
            spec = r4.v2.MODELS[name]()
            rows = [{**r, 'copy_buffer_bytes': 0} for r in r4.v3.frames(r4.v2.boundaries(spec, 'main'))]
            for s in ('k=2', 'k=3'):
                setting = next(x for x in self.criteria['int8_cost']['settings'] if x['id'] == s)
                got = len(r4.evaluate(cal, name, spec, rows, setting, self.limits, zero)[2])
                self.assertEqual(got, sum(x['model'] == name and x['head'] in ('FP32', f'INT8 {s}') and x['label'] == 'win' for x in labelled), (name, s))


class OutputTests(Base):
    def test_result(self):
        """What the report says: MobileNetV2 with an INT8 head, in the two Coded states, and nothing else."""
        h = self.summary['headline']
        self.assertEqual({(s, m) for s in h for m in h[s] if h[s][m]['r4_wins'] or h[s][m]['r4_within_interpolation_error']}, {(s, MNV2) for s in h})
        self.assertEqual({x['r3_wins'] for s in h.values() for x in s.values()}, {0})
        self.assertEqual(self.summary['headline_wins_at_both_flash_values'], 0)
        rows = [x for x in self.tables['cheaper_splits.csv'] if x['int8_setting'] == 'measured']
        self.assertEqual({(x['head'], x['state']) for x in rows}, {('INT8', 'coded-k30'), ('INT8', 'coded-k30-len27')})
        self.assertFalse(any(x['exceeds_period'] or x['extrapolated'] for x in rows if x['label'] == 'win'))

    def test_kappa_limit(self):
        """At the limit the split costs exactly the baseline (or the baseline minus the error)."""
        cal, spec = r4.v3.calibrate(), r4.v2.MODELS[MNV2]()
        rows = r4.v3.frames(r4.v2.boundaries(spec, 'main'))
        base = next(b for b in r4.v3.baselines(MNV2, spec, rows, cal) if b['baseline'] == 'jpeg75_mean')
        n = 0
        for x in self.tables['kappa_limit.csv']:
            if x['model'] == MNV2:
                st, te = cal['states'][x['state']], float(x['t_edge_ms'])
                e0 = r4.v3.baseline_energy(cal, st, base, te, None, 800.0)[0]
                for key, target in (('cheaper', e0), ('win', e0*(1 - self.summary['interpolation_error_pct'][x['state']]/100))):
                    if x[f'kappa_{key}_below'] != 'none' and not x[f'exceeds_period_{key}']:
                        e = r4.split_energy(cal, st, rows[x[f'split_{key}']], x[f'kappa_{key}_below'], te, None, 800.0)[0]
                        self.assertTrue(math.isclose(e, target, rel_tol=1e-9), x)
                        n += 1
        self.assertGreater(n, 20)
        self.assertEqual({x['model'] for x in self.tables['kappa_limit.csv']}, {MNV2, 'Hannun2019-ECG-ResNet34'})

    def test_labels_say_post_hoc(self):
        self.assertTrue(self.criteria['status'].startswith('POST HOC') and self.summary['status'].startswith('POST_HOC'))
        self.assertTrue(self.blobs['table.md'].startswith(b'POST HOC rule r4'))
        self.assertEqual(self.criteria['revision_of']['sha256'], r4.v3.CRITERIA[1])

    def test_committed_output(self):
        out = R/'ml/results/layer-cost-v3-r4-posthoc'
        for name, blob in self.blobs.items():
            self.assertEqual((out/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=1)
