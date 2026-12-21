"""Per-layer cost table version 2 revision 1: the 10 version 2 tests (byte rules, agreement with version 1, the Hannun
et al. shapes and counts, the leave-one-out interpolation and the win rule) run on revision 1, plus tests that
revision 1 changes only the rounding of float sums. Uses only tracked repository files."""
import functools
import json
import math
import operator
import re
import unittest

import layer_cost_table_v1 as v1
import layer_cost_table_v2 as v2
import layer_cost_table_v2_r1 as r1


class ByteRuleTests(unittest.TestCase):
    def test_main_rule(self):
        self.assertEqual(r1.sent_bytes((96, 96, 3), 'main'), 27648 + 6)      # image input, per channel
        self.assertEqual(r1.sent_bytes((640,), 'main'), 642)                 # FC vector, one scale
        self.assertEqual(r1.sent_bytes((1, 1, 256), 'main'), 258)            # globally pooled map, one scale
        self.assertEqual(r1.sent_bytes((16, 360), 'main'), 16*360 + 32)      # 1-D feature map, per channel
        self.assertEqual(r1.sent_bytes((32,), 'per_channel'), 96)           # C5 s9 as measured
        self.assertEqual(r1.sent_bytes((16, 360), 'per_tensor'), 16*360 + 2)

    def test_version1_models_agree_except_device_only(self):
        """With one scale per channel, every version 1 boundary is reproduced; only the device-only boundary changes
        (0 B sent, no send buffer)."""
        for name, f in v1.MODELS.items():
            old, new = v1.boundaries(f()), r1.boundaries(r1.MODELS[name](), 'per_channel')
            self.assertEqual(len(old), len(new), name)
            for a, b in zip(old[:-1], new[:-1]):
                for k in ('bytes_sent', 'i1_frame_bytes', 'ble_fragments', 'head_macs', 'head_weight_bytes_int8',
                          'head_peak_ram_fp32_bytes', 'head_peak_ram_int8_bytes'):
                    self.assertEqual(a[k], b[k], f'{name} {a["boundary"]} {k}')
            a, b = old[-1], new[-1]
            self.assertFalse(b['sends'])
            self.assertEqual((b['bytes_sent'], b['i1_frame_bytes'], b['ble_fragments']), (0, 0, 0))
            self.assertEqual(b['head_macs'], a['head_macs'])
            self.assertEqual(b['head_peak_ram_fp32_bytes'], a['head_peak_ram_fp32_bytes'] - a['bytes_sent'])

    def test_c5_measured_bytes(self):
        rows = r1.boundaries(r1.c5(), 'per_channel')
        self.assertEqual([r['bytes_sent'] for r in rows], [362, 5792, 2912, 5824, 2944, 4416, 2256, 3008, 1536, 96, 0])


class HannunTests(unittest.TestCase):
    def setUp(self):
        self.rows = r1.boundaries(r1.hannun2019(), 'main')

    def test_shapes(self):
        self.assertEqual(len(self.rows), 19)                       # input, stem, 16 blocks, device-only
        self.assertEqual(self.rows[1]['shape'], '32x5888')
        self.assertEqual(self.rows[17]['shape'], '256x23')         # 8 subsamplings: 5888 / 256 = 23 steps
        self.assertEqual(self.rows[-1]['shape'], '12x23')
        chans = [int(r['shape'].split('x')[0]) for r in self.rows[2:18]]
        self.assertEqual(chans, [32]*4 + [64]*4 + [128]*4 + [256]*4)

    def test_counts_by_hand(self):
        stem = 32*1*16*5888
        self.assertEqual(self.rows[1]['head_macs'], stem)
        # block 1: no pre-activation BN, stride 1, 32 -> 32
        b1 = 32*32*16*5888*2
        self.assertEqual(self.rows[2]['head_macs'], stem + b1)
        # block 2: BN on 32 x 5888, stride 2 -> 2944
        b2 = 32*5888 + 32*32*16*2944 + 32*32*16*2944
        self.assertEqual(self.rows[3]['head_macs'], stem + b1 + b2)
        w_stem, w_b1, w_b2 = 32*16 + 32, 2*(32*32*16 + 32), 2*32 + 2*(32*32*16 + 32)
        self.assertEqual(self.rows[3]['head_weight_bytes_int8'], w_stem + w_b1 + w_b2)
        # block 5 doubles the channels: 32 -> 64, stride 1 at length 1472
        r4, r5 = self.rows[5], self.rows[6]
        self.assertEqual(r5['head_macs'] - r4['head_macs'], 32*1472 + 64*32*16*1472 + 64*64*16*1472)

    def test_final_layers_and_bytes(self):
        before, last = self.rows[17], self.rows[-1]
        self.assertEqual(last['head_macs'] - before['head_macs'], 256*23 + 23*256*12)
        self.assertEqual(self.rows[0]['bytes_sent'], 5888 + 2)
        self.assertEqual(self.rows[17]['bytes_sent'], 256*23 + 2*256)
        self.assertFalse(last['sends'])


class EnergyTests(unittest.TestCase):
    def test_loo_interpolation(self):
        pts = [(0, 0.0), (10, 10.0), (20, 40.0)]
        rest = [p for p in pts if p[0] != 10]
        self.assertAlmostEqual(r1.interp(rest, 10, 0, 0), 20.0)
        self.assertAlmostEqual(r1.interp(pts, 10, 0, 0), 10.0)
        self.assertAlmostEqual(r1.interp(pts, 25, 0, 2.0), 50.0)

    def test_c5_check_matches_version1(self):
        cal1, cal2 = v1.calibrate(), r1.calibrate()
        old = v1.c5_validation(v1.boundaries(v1.c5()), cal1)
        new = r1.c5_validation(r1.boundaries(r1.c5(), 'per_channel'), cal2)
        for a, b in zip(old, new):
            self.assertTrue(math.isclose(a['projected_E_cycle_uJ'], b['projected_E_cycle_uJ'], rel_tol=1e-12), a['split'])
        self.assertEqual(new[-1]['bytes'], 0)
        self.assertEqual(new[-1]['projected_loo_E_cycle_uJ'], new[-1]['projected_E_cycle_uJ'])

    def test_win_needs_both(self):
        cal = r1.calibrate()
        spec = r1.c5()
        rows = r1.boundaries(spec, 'per_channel')
        bases = [{'baseline': 'raw', 'bytes': 362, 'quant': True}]
        reg = r1.analyse('C5', spec, rows, cal, [7.4], bases)
        for x in reg:
            self.assertEqual(x['wins'], x['E_split_uJ'] < x['E_baseline_uJ'] and x['E_split_uJ'] < x['E_device_only_uJ'])

    def test_compressed_baseline_has_no_device_cost(self):
        cal = r1.calibrate()
        e_raw, _ = r1.offload(cal, 2500, 50.0, 0.0, 0.0)
        e_q, _ = r1.offload(cal, 2500, 50.0, *r1.head(cal, {'head_macs': 0, 'elements': 27648}, 1, True))
        self.assertGreater(e_q, e_raw)



class RevisionTests(unittest.TestCase):
    """Revision 1: float sums use math.fsum; everything else is version 2."""

    @classmethod
    def setUpClass(cls):
        cls.rows, cls.regions, cls.summary, cls.blobs = r1.outputs()
        cls.v2_dir = r1.ROOT/'ml/results/layer-cost-v2'

    def test_calibration_has_no_plain_float_sum(self):
        import inspect
        src = inspect.getsource(r1.calibrate)
        self.assertIsNone(re.search(r'(?<![\w.])sum\(', src))
        self.assertGreaterEqual(src.count('math.fsum('), 6)

    def test_cause_on_the_pinned_data(self):
        """The version 2 output (Python 3.11.9) holds the left-to-right float sum; revision 1 holds the correctly
        rounded one. Both are computed here without sum(), so the test means the same on every Python version."""
        tc5 = json.loads((r1.ROOT/r1.TC5[0]).read_text(encoding='utf-8'))['per_split']
        values = [tc5[s]['E_after_marker_uJ_mean'] for s in tc5]
        naive = functools.reduce(operator.add, values, 0)/len(values)
        exact = math.fsum(values)/len(values)
        self.assertNotEqual(naive, exact)
        old = json.loads((self.v2_dir/'summary.json').read_text(encoding='utf-8'))['calibration']
        new = self.summary['calibration']
        self.assertEqual(old['last_event_mean_uJ'], naive)
        self.assertEqual(new['last_event_mean_uJ'], exact)
        self.assertEqual(new['E_wait_rest_intercept_uJ'], r1.E_WAIT_INTERCEPT - exact)

    def test_only_rounding_changes(self):
        """layers.csv, regions.csv and table.md equal version 2 byte for byte; summary.json differs only by the
        revision entry and the last digits of four numbers."""
        for name in ('layers.csv', 'regions.csv', 'table.md'):
            self.assertEqual(self.blobs[name], (self.v2_dir/name).read_bytes(), name)
        old = json.loads((self.v2_dir/'summary.json').read_text(encoding='utf-8'))
        new = json.loads(self.blobs['summary.json'].decode('utf-8'))
        self.assertEqual(new.pop('revision'), r1.REVISION)
        changed = []

        def walk(a, b, path):
            self.assertIs(type(a), type(b), path)
            if isinstance(a, dict):
                self.assertEqual(list(a), list(b), path)
                for k in a:
                    walk(a[k], b[k], f'{path}/{k}')
            elif isinstance(a, list):
                self.assertEqual(len(a), len(b), path)
                for i, (x, y) in enumerate(zip(a, b)):
                    walk(x, y, f'{path}/{i}')
            elif isinstance(a, float) and a != b:
                self.assertTrue(math.isclose(a, b, rel_tol=1e-14), path)
                changed.append(path)
            else:
                self.assertEqual(a, b, path)
        walk(old, new, '')
        self.assertEqual(changed, ['/calibration/E_wait_rest_intercept_uJ', '/calibration/last_event_mean_uJ',
                                   '/c5_validation/9/projected_E_cycle_uJ', '/c5_validation/9/error_pct'])

    def test_committed_output(self):
        out = r1.ROOT/'ml/results/layer-cost-v2-r1'
        for name, blob in self.blobs.items():
            self.assertEqual((out/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
