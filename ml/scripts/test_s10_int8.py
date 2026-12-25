"""Tests of s10_int8_ref.py and build_s10_int8.py (KA4) on random data only: no MITDB file is opened.
Run from the repository root, in normal and -O mode (not -I: the sibling modules are imported from ml/scripts):

    python -B ml/scripts/test_s10_int8.py
    python -B -O ml/scripts/test_s10_int8.py
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_s10_int8 as b  # noqa: E402
import s10_int8_ref as ref  # noqa: E402

INT32_MIN, INT32_MAX = -(1 << 31), (1 << 31) - 1


# ---------- independent scalar oracles (gemmlowp / TFLite definitions, Python integers) ----------

def oracle_round(value):
    """Round half away from zero on an exact rational."""
    f = Fraction(value)
    n = math.floor(abs(f) + Fraction(1, 2))
    return n if f >= 0 else -n


def oracle_requantize(acc, multiplier, shift):
    x = acc*(1 << max(shift, 0))
    ab = x*multiplier
    nudge = (1 << 30) if ab >= 0 else 1 - (1 << 30)
    s = ab + nudge
    high = abs(s) // (1 << 31)*(1 if s >= 0 else -1)          # truncation toward zero
    right = max(-shift, 0)
    mask = (1 << right) - 1
    remainder = high & mask
    threshold = (mask >> 1) + (1 if high < 0 else 0)
    return (high >> right) + (1 if remainder > threshold else 0)


def oracle_conv(q, w, bias, mult, shift, zp_in, zp_out, act_min):
    length, c_in = q.shape
    c_out = w.shape[0]
    out = np.zeros((length, c_out), np.int8)
    for t in range(length):
        for o in range(c_out):
            acc = int(bias[o])
            for k in range(5):
                pos = t + k - 2
                if 0 <= pos < length:
                    for i in range(c_in):
                        acc += (int(q[pos, i]) - zp_in)*int(w[o, k, i])
            out[t, o] = max(act_min, min(127, oracle_requantize(acc, int(mult[o]), int(shift[o])) + zp_out))
    return out


def random_model(seed=7):
    torch.manual_seed(seed)
    from mitdb_baseline_model import MitdbBaselineCNN
    return MitdbBaselineCNN().eval()


sys.path.insert(0, str(b.ROOT/'ml/src'))


class Rounding(unittest.TestCase):
    def test_round_half_away_matches_rational_rule(self):
        values = [0.5, -0.5, 1.5, -1.5, 2.5, -2.5, 0.49999997, -0.49999997, 0.49999999999999994, 1e9 + 0.5, -3.0, 0.0]
        got = ref.round_half_away(np.array(values))
        self.assertEqual(got.tolist(), [float(oracle_round(v)) for v in values])

    def test_float32_values(self):
        rng = np.random.default_rng(1)
        v = (rng.integers(-2000, 2000, 5000)/4.0).astype(np.float32)          # many exact halves
        self.assertEqual(ref.round_half_away(v).tolist(), [float(oracle_round(float(x))) for x in v])


class Multipliers(unittest.TestCase):
    def test_known_cases(self):
        self.assertEqual(ref.quantize_multiplier(0.5), (1 << 30, 0))
        self.assertEqual(ref.quantize_multiplier(1.0), (1 << 30, 1))
        self.assertEqual(ref.quantize_multiplier(0.75), (1610612736, 0))
        self.assertEqual(ref.quantize_multiplier(1 - 2.0**-33), (1 << 30, 1))  # carry of 2^31 into the shift
        self.assertEqual(ref.quantize_multiplier(0.0), (0, 0))

    def test_matches_sv1_host_formula(self):
        rng = np.random.default_rng(2)
        for m in 2.0**rng.uniform(-20, 3, 2000):
            fraction, exponent = math.frexp(float(m))
            qq = math.floor(fraction*2**31 + 0.5)
            want = (qq // 2, exponent + 1) if qq == 2**31 else (qq, exponent)
            self.assertEqual(ref.quantize_multiplier(m), want)
            mult, shift = want
            self.assertLess(abs(mult*2.0**(shift - 31) - m), m*2.0**-30)


class Requantize(unittest.TestCase):
    def test_against_oracle(self):
        rng = np.random.default_rng(3)
        for _ in range(40):
            shift = int(rng.integers(-31, 4))
            mult = int(1 << 30) if rng.random() < 0.3 else int(rng.integers(1 << 30, (1 << 31) - 1))
            limit = (1 << 31) >> max(shift, 0)
            acc = rng.integers(-limit + 1, limit - 1, 300).astype(np.int64)
            got = ref.requantize(acc, mult, shift)
            self.assertEqual(got.tolist(), [oracle_requantize(int(a), mult, shift) for a in acc])

    def test_exact_ties(self):
        acc = np.arange(-64, 65, dtype=np.int64)
        for shift in (-1, -2, -3, -6):
            got = ref.requantize(acc, 1 << 30, shift)
            self.assertEqual(got.tolist(), [oracle_requantize(int(a), 1 << 30, shift) for a in acc])

    def test_overflow_refused(self):
        with self.assertRaises(ref.ReferenceError):
            ref.requantize(np.array([1 << 30]), 1 << 30, 2)


class Layers(unittest.TestCase):
    def test_conv_against_oracle(self):
        rng = np.random.default_rng(4)
        for c_in, c_out, length, zp_in in ((1, 4, 11, -7), (3, 5, 9, -128), (4, 2, 6, 25)):
            q = rng.integers(-128, 128, (length, c_in)).astype(np.int8)
            w = rng.integers(-127, 128, (c_out, 5, c_in)).astype(np.int8)
            bias = rng.integers(-5000, 5000, c_out).astype(np.int32)
            pairs = [ref.quantize_multiplier(float(v)) for v in 2.0**rng.uniform(-12, -4, c_out)]
            mult = np.array([m for m, _ in pairs], np.int32)
            shift = np.array([s for _, s in pairs], np.int32)
            got = ref.conv1d(q[None], w, bias, mult, shift, zp_in, -128, -128)[0]
            self.assertTrue(np.array_equal(got, oracle_conv(q, w, bias, mult, shift, zp_in, -128, -128)))

    def test_fully_connected_and_pool(self):
        rng = np.random.default_rng(5)
        q = rng.integers(-128, 128, (3, 40)).astype(np.int8)
        w = rng.integers(-127, 128, (6, 40)).astype(np.int8)
        bias = rng.integers(-999, 999, 6).astype(np.int32)
        pairs = [ref.quantize_multiplier(float(v)) for v in 2.0**rng.uniform(-12, -8, 6)]
        mult = np.array([m for m, _ in pairs], np.int32)
        shift = np.array([s for _, s in pairs], np.int32)
        got = ref.fully_connected(q, w, bias, mult, shift, -128, 17, -128)
        for n in range(3):
            for o in range(6):
                acc = int(bias[o]) + sum((int(q[n, i]) + 128)*int(w[o, i]) for i in range(40))
                self.assertEqual(int(got[n, o]), max(-128, min(127, oracle_requantize(acc, int(mult[o]), int(shift[o])) + 17)))
        x = rng.integers(-128, 128, (2, 45, 3)).astype(np.int8)
        pooled = ref.max_pool(x)
        self.assertEqual(pooled.shape, (2, 22, 3))
        self.assertTrue(np.array_equal(pooled, np.maximum(x[:, 0:44:2], x[:, 1:44:2])))

    def test_quantize_input(self):
        x = np.array([[0.25, -0.25, 0.75, -0.75, 100.0, -100.0] + [0.0]*354], np.float32)
        q = ref.quantize_input(x, np.float32(2.0), 3)[0, :6, 0]
        self.assertEqual(q.tolist(), [1 + 3, -1 + 3, 2 + 3, -2 + 3, 127, -128])   # halves away from zero, then clamp
        with self.assertRaises(ref.ReferenceError):
            ref.quantize_input(x.astype(np.float64), 2.0, 0)


class QuantizationParameters(unittest.TestCase):
    def test_choose_qparams(self):
        scale, zp = b.choose_qparams(0.0, 6.0)
        self.assertEqual(zp, -128)
        self.assertEqual(scale, np.float32(np.float32(6.0)/np.float32(255.0)))
        scale, zp = b.choose_qparams(-3.0, 5.0)
        self.assertEqual(scale, np.float32(np.float32(8.0)/np.float32(255.0)))
        self.assertEqual(zp, int(ref.round_half_away(np.float32(np.float32(-128.0) - np.float32(np.float32(-3.0)/scale)))))
        scale, zp = b.choose_qparams(2.0, 5.0)                                   # range widened to include 0
        self.assertEqual(zp, -128)
        with self.assertRaises(ValueError):
            b.choose_qparams(0.0, 0.0)

    def test_weights_and_bias(self):
        rng = np.random.default_rng(6)
        w = rng.normal(0, 0.2, (8, 5, 3)).astype(np.float32)
        qw, scale = b.quantize_weights(w)
        self.assertEqual(qw.dtype, np.int8)
        self.assertTrue((np.abs(qw.reshape(8, -1)).max(axis=1) == 127).all())
        self.assertGreaterEqual(int(qw.min()), -127)
        self.assertLess(float(np.abs(qw*scale[:, None, None] - w).max()), float(scale.max()))
        bias = b.quantize_bias(rng.normal(0, 1, 8).astype(np.float32), np.float32(0.02), scale)
        self.assertEqual(bias.dtype, np.int32)

    def test_fc1_permutation(self):
        model = random_model()
        x = np.random.default_rng(8).normal(0, 1, (16, 360)).astype(np.float32)
        self.assertLessEqual(b.permutation_check(model, x), 1e-5)
        w = np.arange(32*1408).reshape(32, 1408)
        self.assertEqual(int(b.fc1_to_nhwc(w)[0, 1*64 + 5]), int(w[0, 5*22 + 1]))   # l = 1, c = 5

    def test_end_to_end_random_model(self):
        model = random_model(9)
        rng = np.random.default_rng(9)
        cal = rng.normal(0, 1, (256, 360)).astype(np.float32)
        p, info = b.build_params(model, b.calibrate_minmax(model, cal))
        self.assertEqual(set(info['static_bounds']), set(ref.WEIGHTED))
        x = rng.normal(0, 1, (64, 360)).astype(np.float32)
        layers, labels = ref.run(p, x)
        fp32 = b.fp32_tensors(model, x)['fc2'].astype(np.float64)
        deq = ref.dequantize_logits(p, layers['fc2'])
        self.assertGreater(float(np.corrcoef(deq.ravel(), fp32.ravel())[0, 1]), 0.98)
        self.assertEqual(labels.shape, (64,))
        again, labels2 = ref.run(p, x, batch=7)                                   # batching does not change bytes
        self.assertTrue(all(np.array_equal(layers[k], again[k]) for k in ref.LAYERS) and np.array_equal(labels, labels2))


class HeaderAndGolden(unittest.TestCase):
    def setUp(self):
        model = random_model(10)
        cal = np.random.default_rng(10).normal(0, 1, (128, 360)).astype(np.float32)
        self.p, _ = b.build_params(model, b.calibrate_minmax(model, cal))

    def test_header_round_trip(self):
        source = b.header(self.p, {'plan_sha256': '0'*64, 'params_sha256': '1'*64, 'method': 'minmax'})
        self.assertTrue(b.header_matches(self.p, source))
        changed = dict(self.p)
        changed['conv3_w'] = self.p['conv3_w'].copy()
        changed['conv3_w'].flat[7] = np.int8(-changed['conv3_w'].flat[7] or 1)
        self.assertFalse(b.header_matches(changed, source))
        arrays, defines = b.parse_header(source)
        self.assertEqual(arrays['sv3_s10i8_conv1_weights'].size, 16*5*1)
        self.assertEqual(defines['SV3_S10I8_FC1_C_IN'], 1408)

    def test_golden_indices(self):
        rows = [{'record_id': str(100 + i % 7), 'r_peak_sample': str(1000 - i), 'lead_name': 'MLII'} for i in range(80)]
        y = np.array([i % 4 for i in range(80)])
        chosen = b.golden_indices(rows, y)
        self.assertEqual(len(chosen), 20)
        self.assertEqual([int(y[i]) for i in chosen], [0]*5 + [1]*5 + [2]*5 + [3]*5)
        order = sorted(range(80), key=lambda i: (int(rows[i]['record_id']), int(rows[i]['r_peak_sample'])))
        self.assertEqual(chosen[:5], [i for i in order if y[i] == 0][:5])
        with self.assertRaises(ValueError):
            b.golden_indices(rows[:10], y[:10])


class Calibration(unittest.TestCase):
    def test_tails_exact(self):
        rng = np.random.default_rng(11)
        values = rng.standard_cauchy(200003).astype(np.float32)
        tails = b.Tails(values.size)
        for chunk in np.array_split(values, 37):
            tails.add(chunk)
        low, high = tails.result()
        s = np.sort(values).astype(np.float64)

        def exact(qq):
            h = (s.size - 1)*qq
            k = math.floor(h)
            return float(np.float32(s[k] + (h - k)*(s[min(k + 1, s.size - 1)] - s[k])))
        self.assertEqual((low, high), (exact(b.PERCENTILE_LOW), exact(b.PERCENTILE_HIGH)))
        self.assertAlmostEqual(high, float(np.percentile(values, 99.99)), places=3)

    def test_delivery_rule(self):
        self.assertEqual(b.delivery({'minmax': {'passes': True}}), ('minmax', 'minmax_passes'))
        self.assertEqual(b.delivery({'minmax': {'passes': False}, 'percentile': {'passes': True}}),
                         ('percentile', 'minmax_fails_percentile_passes'))
        self.assertEqual(b.delivery({'minmax': {'passes': False}, 'percentile': {'passes': False}}), ('minmax', 'both_fail'))


class Guards(unittest.TestCase):
    def test_ds2_refused_before_any_read(self):
        with self.assertRaises(ValueError):
            b.read_ds1({'bindings': {'arrays': {}}}, 'test_main')
        with self.assertRaises(ValueError):
            b.read_ds1({'bindings': {'arrays': {}}}, 'test_aux22')

    def test_authorization_refusals(self):
        locked = {'status': 'LOCKED 2026-12-20'}
        cases = [({'type': 'OTHER', 'allow_DS2': False}, locked, 'Not an'),
                 ({'type': b.AUTH_TYPE, 'allow_DS2': True, 'approved_by': 'x', 'date': 'd'}, locked, 'allow_DS2'),
                 ({'type': b.AUTH_TYPE, 'allow_DS2': False}, locked, 'approved_by'),
                 ({'type': b.AUTH_TYPE, 'allow_DS2': False, 'approved_by': 'x', 'date': 'd'}, {'status': 'DRAFT'}, 'not locked'),
                 ({'type': b.AUTH_TYPE, 'allow_DS2': False, 'approved_by': 'x', 'date': 'd',
                   'bindings': {'plan': {'path': b.PLAN, 'sha256': '0'*64}}}, locked, 'SHA-256 differs: plan')]
        with tempfile.TemporaryDirectory() as tmp:
            for k, (auth, plan, message) in enumerate(cases):
                path = Path(tmp)/f'a{k}.json'
                path.write_text(json.dumps(auth), encoding='utf-8')
                with self.assertRaises(ValueError) as ctx:
                    b.verify_authorization(path, plan)
                self.assertIn(message, str(ctx.exception))


class PackageWithCheckpointA(unittest.TestCase):
    """Whole pipeline with checkpoint A weights on random beats (no MITDB), then the check mode."""

    def test_package_and_check(self):
        plan = b.load_plan()
        model, _ = b.deployment_model()
        rng = np.random.default_rng(12)

        def fake(n, records):
            x = rng.normal(0, 1, (n, 360)).astype(np.float32)
            y = np.resize(np.arange(4), n).astype(np.int64)
            rows = [{'record_id': records[i % len(records)], 'patient_id': 'p' + records[i % len(records)],
                     'r_peak_sample': str(10*i), 'lead_name': 'MLII'} for i in range(n)]
            return x, y, rows
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            quality, _ = b.make_package(model, plan, fake(64, ['9001']), fake(96, ['118', '9002', '9003']),
                                        out/'results', out/'data', 'TEST_RANDOM_DATA')
            b.write_manifest(out/'results', out/'data', 'TEST_RANDOM_DATA', {})
            self.assertIn(quality['delivery_rule_outcome'], ('minmax_passes', 'minmax_fails_percentile_passes', 'both_fail'))
            self.assertEqual(b.check(out/'results')['status'], 'CHECK_OK')
            golden = json.loads((out/'results/s10_int8_golden20.json').read_text(encoding='utf-8'))
            self.assertEqual(len(golden['beats']), 20)
            self.assertEqual(set(golden['beats'][0]['layer_sha256']), set(ref.LAYERS))
            with self.assertRaises(ValueError):                                      # outputs are never overwritten
                b.make_package(model, plan, fake(64, ['9001']), fake(96, ['118', '9002']), out/'results', out/'data2', 'X')
            (out/'results/head_int8_parameters.h').write_text('tampered', encoding='utf-8')
            with self.assertRaises(ValueError):
                b.check(out/'results')


if __name__ == '__main__':
    unittest.main(verbosity=1)
