"""Per-layer cost table version 2: byte rules, agreement with version 1, the Hannun et al. shapes and counts, the
leave-one-out interpolation and the win rule. Uses only tracked repository files."""
import math
import unittest

import layer_cost_table_v1 as v1
import layer_cost_table_v2 as v2


class ByteRuleTests(unittest.TestCase):
    def test_main_rule(self):
        self.assertEqual(v2.sent_bytes((96, 96, 3), 'main'), 27648 + 6)      # image input, per channel
        self.assertEqual(v2.sent_bytes((640,), 'main'), 642)                 # FC vector, one scale
        self.assertEqual(v2.sent_bytes((1, 1, 256), 'main'), 258)            # globally pooled map, one scale
        self.assertEqual(v2.sent_bytes((16, 360), 'main'), 16*360 + 32)      # 1-D feature map, per channel
        self.assertEqual(v2.sent_bytes((32,), 'per_channel'), 96)           # C5 s9 as measured
        self.assertEqual(v2.sent_bytes((16, 360), 'per_tensor'), 16*360 + 2)

    def test_version1_models_agree_except_device_only(self):
        """With one scale per channel, every version 1 boundary is reproduced; only the device-only boundary changes
        (0 B sent, no send buffer)."""
        for name, f in v1.MODELS.items():
            old, new = v1.boundaries(f()), v2.boundaries(v2.MODELS[name](), 'per_channel')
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
        rows = v2.boundaries(v2.c5(), 'per_channel')
        self.assertEqual([r['bytes_sent'] for r in rows], [362, 5792, 2912, 5824, 2944, 4416, 2256, 3008, 1536, 96, 0])


class HannunTests(unittest.TestCase):
    def setUp(self):
        self.rows = v2.boundaries(v2.hannun2019(), 'main')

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
        self.assertAlmostEqual(v2.interp(rest, 10, 0, 0), 20.0)
        self.assertAlmostEqual(v2.interp(pts, 10, 0, 0), 10.0)
        self.assertAlmostEqual(v2.interp(pts, 25, 0, 2.0), 50.0)

    def test_c5_check_matches_version1(self):
        cal1, cal2 = v1.calibrate(), v2.calibrate()
        old = v1.c5_validation(v1.boundaries(v1.c5()), cal1)
        new = v2.c5_validation(v2.boundaries(v2.c5(), 'per_channel'), cal2)
        for a, b in zip(old, new):
            self.assertTrue(math.isclose(a['projected_E_cycle_uJ'], b['projected_E_cycle_uJ'], rel_tol=1e-12), a['split'])
        self.assertEqual(new[-1]['bytes'], 0)
        self.assertEqual(new[-1]['projected_loo_E_cycle_uJ'], new[-1]['projected_E_cycle_uJ'])

    def test_win_needs_both(self):
        cal = v2.calibrate()
        spec = v2.c5()
        rows = v2.boundaries(spec, 'per_channel')
        bases = [{'baseline': 'raw', 'bytes': 362, 'quant': True}]
        reg = v2.analyse('C5', spec, rows, cal, [7.4], bases)
        for x in reg:
            self.assertEqual(x['wins'], x['E_split_uJ'] < x['E_baseline_uJ'] and x['E_split_uJ'] < x['E_device_only_uJ'])

    def test_compressed_baseline_has_no_device_cost(self):
        cal = v2.calibrate()
        e_raw, _ = v2.offload(cal, 2500, 50.0, 0.0, 0.0)
        e_q, _ = v2.offload(cal, 2500, 50.0, *v2.head(cal, {'head_macs': 0, 'elements': 27648}, 1, True))
        self.assertGreater(e_q, e_raw)


if __name__ == '__main__':
    unittest.main(verbosity=2)
