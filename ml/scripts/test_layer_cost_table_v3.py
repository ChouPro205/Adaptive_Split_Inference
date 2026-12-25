"""Per-layer cost table version 3: frame lengths, energies recomputed here from the measurement files, the win rule and its
labels, the beta axis, the JPEG threshold, the break-even cycles per MAC, the checks and the committed output. Uses only
tracked repository files."""
import csv
import json
import math
import unittest

import layer_cost_table_v3 as v3

R = v3.ROOT
H5 = R/v3.H5


def read(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cal = v3.calibrate()
        cls.summary, cls.tables, cls.blobs = v3.outputs()

    def find(self, table, **kw):
        got = [x for x in self.tables[table] if all(x[k] == v for k, v in kw.items())]
        self.assertEqual(len(got), 1, kw)
        return got[0]


class FrameTests(Base):
    def test_c5_frames_are_those_of_the_contract(self):
        got = [r['i1_frame_bytes'] for r in self.tables['layers.csv'] if r['model'] == 'C5']
        self.assertEqual(got, [436, 5956, 3076, 6084, 3204, 4772, 2612, 3460, 1988, 356, 0])

    def test_scales(self):
        self.assertEqual(self.find('layers.csv', model='MLPerfTiny-VWW-MobileNetV1-0.25', split=0)['i1_frame_bytes'], 96*96*3 + 6 + 68 + 18)
        self.assertEqual(self.find('layers.csv', model='MLPerfTiny-AD-FC-AE', split=0)['i1_frame_bytes'], 640 + 2 + 68 + 6)
        self.assertEqual(self.find('baselines.csv', model='C5', state='base', head='FP32', t_edge_ms='7.4', baseline='s0c_mean')['frame_B'],
                         self.cal['c5_codecs']['s0_rice_46']['body_B_mean'] + 2 + 74)


class EnergyTests(Base):
    """Three rows recomputed from the CSV files with separate code."""

    def cell(self, state, size, col):
        return next(float(r[col]) for r in read(H5/'echo_cells.csv') if r['state'] == state and r['flags'] == '1' and r['B'] == str(size))

    def between(self, state, frame, lo, hi, col):
        a, b = self.cell(state, lo, col), self.cell(state, hi, col)
        return a + (b - a)*(frame - lo)/(hi - lo)

    def p_conn(self, state):
        return next(float(r['P_conn_gross_mW']) for r in read(H5/'p_conn.csv') if r['state'] == state)

    def rho(self, state):
        w = read(R/'results/week10/device/analysis/table_iii_week10.csv')[10]
        r = float(w['E_dev_off_week9_uJ'])/float(w['E_dev_uJ_mean'])
        return r + (1 - r)*(self.p_conn(state) - 0.127)/(self.p_conn('base') - 0.127)

    def quant(self):
        w = read(R/'results/week10/device/analysis/table_iii_week10.csv')[0]
        return float(w['E_dev_uJ_mean'])/360, float(w['t_dev_ms_mean'])/360

    def kappa_fp32(self):
        w = read(R/'results/week10/device/analysis/table_iii_week10.csv')
        return (float(w[10]['t_dev_ms_mean']) - float(w[0]['t_dev_ms_mean']))/5258016*64000

    def test_c5_split_int8_coded(self):
        """C5 s2 (2,880 elements, 489,600 MACs, frame 3,076 B), INT8 at 3 cycles per MAC, coded-k30, t_edge 99.5 ms."""
        eq, tq = self.quant()
        e_head = self.rho('coded-k30')*1.21e-3*3/self.kappa_fp32()*489600 + eq*2880
        t_head = 489600*3/64000 + tq*2880
        x = self.between('coded-k30', 3076, 2048, 4096, 'E_op_marg_uJ_mean') + 0.125*99.5
        t = t_head + self.between('coded-k30', 3076, 2048, 4096, 't_op_ms_mean') + 99.5
        want = e_head + x + self.p_conn('coded-k30')*(max(800, t) - t_head)
        got = self.find('splits.csv', model='C5', state='coded-k30', head='INT8 k=3', t_edge_ms='99.5', split=2)
        self.assertTrue(math.isclose(got['E_split_uJ'], want, rel_tol=1e-12))
        self.assertEqual(got['exceeds_period'], t > 800)

    def test_device_only(self):
        got = self.find('splits.csv', model='C5', state='L9', head='INT8 k=2', t_edge_ms='7.4', split=1)
        mac, t = 1.21e-3*2/self.kappa_fp32()*5258016, 5258016*2/64000
        w = read(R/'results/week10/device/analysis/table_iii_week10.csv')[10]
        r = float(w['E_dev_off_week9_uJ'])/float(w['E_dev_uJ_mean'])
        self.assertTrue(math.isclose(got['E_device_only_radio_off_uJ'], r*mac + 0.127*(800 - t), rel_tol=1e-12))
        self.assertTrue(math.isclose(got['E_device_only_connected_uJ'], self.rho('L9')*mac + self.p_conn('L9')*(800 - t), rel_tol=1e-12))

    def test_jpeg_baseline_with_latency(self):
        """JPEG 75 at the mean payload (frame 2,621.03 B) in state L4, encoding at 0 and 200 cycles per pixel."""
        got = self.find('baselines.csv', model='MobileNetV2-0.35-96', state='L4', head='FP32', t_edge_ms='7.4', baseline='jpeg75_mean')
        f = 2547.03 + 74
        x, p = self.between('L4', f, 2048, 4096, 'E_op_marg_uJ_mean') + 0.125*7.4, self.p_conn('L4')
        self.assertTrue(math.isclose(got['E_uJ'], x + p*800, rel_tol=1e-12))
        e, t = 200*9216*1.21e-3*self.rho('L4')/self.kappa_fp32(), 200*9216/64000
        self.assertLess(t + self.between('L4', f, 2048, 4096, 't_op_ms_mean') + 4*15 + 7.4, 800)
        self.assertTrue(math.isclose(got['E_uJ_at_200_cycles_per_pixel'], e + x + p*(800 - t), rel_tol=1e-12))

    def test_measured_c5_link_energy_at_c_ref(self):
        """With eps the link energy of s1 to s9 at c_ref is the week 10 measurement."""
        s = json.loads((R/v3.WEEK10_JSON).read_text(encoding='utf-8'))['w10_d4_alls']['P_conn_gross_mW_sessions']
        p = math.fsum(s.values())/len(s)
        for w in read(R/'results/week10/device/analysis/table_iii_week10.csv')[1:10]:
            want = float(w['E_tx_uJ_mean']) + float(w['E_wait_uJ_mean']) - p*(float(w['t_tx_ms_mean']) + float(w['t_wait_ms_mean']))
            got = self.find('splits.csv', model='C5', state='base', head='FP32', t_edge_ms='measured', split=int(w['split']))
            self.assertTrue(math.isclose(got['X_link_uJ'], want, rel_tol=1e-9), w['split'])

    def test_tc5_level_at_c_ref_is_version_2(self):
        """At c_ref the sensitivity row tc5_level keeps the version 2 sending and waiting energy and time."""
        cal, st = self.cal, self.cal['states']['base']
        for b, f in ((38.4, 112.4), (362, 436), (2912, 3076), (27654, 27740)):
            x, t = v3.link(cal, st, b, f, 50.0, None, 'tc5_level')
            e2, t2 = v3.v2.offload(cal['old'], b, 50.0, 0.0, 0.0)
            self.assertTrue(math.isclose(x + st['P_conn']*t, e2, rel_tol=1e-12))
            self.assertTrue(math.isclose(t, t2, rel_tol=1e-12))

    def test_extrapolation(self):
        pts = {10: 1.0, 20: 3.0, 40: 5.0}
        self.assertEqual(v3.line(pts, 15), 2.0)
        self.assertEqual(v3.line(pts, 50), 6.0)
        self.assertEqual(v3.line(pts, 50, 0.5), 10.0)
        with self.assertRaises(SystemExit):
            v3.line(pts, 9)


class WinRuleTests(Base):
    def test_label(self):
        #                    split base  at200  off  connected
        for args, want in (((5, 6, 6, 7, 9), v3.WIN), ((8, 9, 9, 7, 9), v3.CONN), ((5, 4, 6, 7, 9), v3.JPEG), ((8, 7, 9, 7, 9), v3.BOTH),
                           ((5, 4, 4, 7, 9), ''), ((9, 10, 10, 7, 9), ''), ((7, 8, 8, 7, 7), ''), ((5, 5, 5, 7, 9), '')):
            self.assertEqual(v3.label(*args), want, args)

    def test_radio_off_is_never_dearer(self):
        for x in self.tables['splits.csv']:
            self.assertLess(x['E_device_only_radio_off_uJ'], x['E_device_only_connected_uJ'])

    def test_every_combination(self):
        """Labels rebuilt from the split and baseline rows: every combination is there once, and none is missing."""
        got = {(x['model'], x['state'], x['head'], x['t_edge_ms'], x['split'], x['baseline']): x['label'] for x in self.tables['labelled.csv']}
        self.assertEqual(len(got), len(self.tables['labelled.csv']))
        base, want, n = {}, {}, 0
        for b in self.tables['baselines.csv']:
            base.setdefault((b['model'], b['state'], b['head'], b['t_edge_ms']), []).append(b)
        for x in self.tables['splits.csv']:
            k = (x['model'], x['state'], x['head'], x['t_edge_ms'])
            for b in base[k]:
                n += 1
                e, e0 = x['E_split_uJ'], b['E_uJ']
                e1 = b['E_uJ_at_200_cycles_per_pixel'] if b['baseline'].startswith('jpeg') else e0
                need_conn, need_jpeg = e >= x['E_device_only_radio_off_uJ'], e >= e0
                if e < x['E_device_only_connected_uJ'] and e < max(e0, e1):
                    want[(*k, x['split'], b['baseline'])] = {(False, False): v3.WIN, (True, False): v3.CONN, (False, True): v3.JPEG, (True, True): v3.BOTH}[need_conn, need_jpeg]
        self.assertEqual(got, want)
        self.assertEqual(n, sum(m['combinations_per_baseline']*len(base[name, 'base', 'FP32', '7.4']) for name, m in self.summary['models'].items()))


class AxisTests(Base):
    def test_interval_on_a_grid(self):
        ref = 0.25
        for e, f, eb, fb, dev in ((100, 200, 130, 400, 150), (100, 400, 130, 200, 150), (100, 200, 90, 400, 150), (100, 200, 130, 200, 150),
                                  (130, 200, 130, 200, 150), (200, 200, 230, 400, 150), (100, 200, 40, 400, 101)):
            got = v3.interval(e, f, eb, fb, dev, ref)
            for i in range(4000):
                b = i*0.001 + 0.00037
                wins = e + (b - ref)*f < eb + (b - ref)*fb and e + (b - ref)*f < dev
                self.assertEqual(wins, got is not None and got[0] < b < got[1], (e, f, eb, fb, dev, b))

    def test_axis_reproduces_the_projection_at_c_ref(self):
        self.assertEqual([x for x in self.summary['axis_against_projection']['rows'] if x['state'] == 'base'], [])


class ThresholdTests(Base):
    def test_jpeg_threshold(self):
        """At the threshold the JPEG baseline costs exactly the energy of the split that gives it."""
        spec = v3.v2.MODELS['MLPerfTiny-VWW-MobileNetV1-0.25']()
        rows = v3.frames(v3.v2.boundaries(spec, 'main'))
        bases = {b['baseline']: b for b in v3.baselines('MLPerfTiny-VWW-MobileNetV1-0.25', spec, rows, self.cal)}
        n = 0
        for x in self.tables['jpeg_threshold.csv']:
            if x['model'] == 'MLPerfTiny-VWW-MobileNetV1-0.25' and x['split'] != 'none' and not x['period_exceeded_at_threshold']:
                e, over = v3.baseline_energy(self.cal, self.cal['states'][x['state']], bases[x['baseline']], float(x['t_edge_ms']), None, 800.0, x['X_cycles_per_pixel'])
                s = self.find('splits.csv', model=x['model'], state=x['state'], head=x['head'], t_edge_ms=x['t_edge_ms'], split=x['split'])
                if not over:
                    self.assertTrue(math.isclose(e, s['E_split_uJ'], rel_tol=1e-9))
                    self.assertLess(s['E_split_uJ'], s['E_device_only_radio_off_uJ'])
                    n += 1
        self.assertGreater(n, 100)

    def test_kappa_star(self):
        """At kappa* device-only costs exactly the baseline, for both forms, when the period is not exceeded."""
        n = 0
        for x in self.tables['kappa_star.csv']:
            m = self.summary['models'][x['model']]
            for i, kind in enumerate(('radio_off', 'connected')):
                k = x[f'kappa_star_{kind}']
                if k > 0 and not x[f'exceeds_period_{kind}']:
                    e = v3.device_only(self.cal, self.cal['states'][x['state']], m['total_macs'], k, m['period_ms'])[i]
                    self.assertTrue(math.isclose(e, x['E_baseline_uJ'], rel_tol=1e-9), x)
                    n += 1
        self.assertGreater(n, 200)


class OutputTests(Base):
    def test_checks_cover_every_state(self):
        self.assertEqual(len(self.summary['interpolation_check']), 14)
        self.assertTrue(all(len(v['points']) == 10 for v in self.summary['interpolation_check'].values()))
        self.assertEqual([x['split'] for x in self.summary['c5_check']], list(range(11)))

    def test_pins(self):
        c = json.loads((R/v3.CRITERIA[0]).read_text(encoding='utf-8'))
        self.assertEqual(self.summary['inputs'], c['changes']['D2_radio_states']['pinned_inputs'])
        self.assertIn('E(s) < E(device-only, radio off)', c['changes']['D2_radio_states']['projection'])

    def test_committed_output(self):
        out = R/'ml/results/layer-cost-v3'
        for name, blob in self.blobs.items():
            self.assertEqual((out/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
