"""KA4: s10 INT8 package of checkpoint A for CMSIS-NN (plan ml/configs/s10_int8_ptq_plan_v1.json).

Modes (run from the repository root with the ml/.venv Python, always -B, never -I):
  smoke --out <new dir>          random beats only (no MITDB file is opened); exercises every step and times it
  build --authorization <file>   the single run on DS1 train (calibration, golden) and DS1 validation (quality, gate);
                                 refuses without an S10_INT8_PTQ_AUTHORIZATION that binds the locked plan, this script,
                                 the reference, the tests, the checkpoint lock and the locked protocol G5 v2
  check [--results <dir>]        re-verifies a written package without opening any MITDB file

The arithmetic is in s10_int8_ref.py (the standard for the device). This script only chooses the quantization
parameters (TFLite post-training conventions), writes them, and measures quality with the bound scoring code.
DS2 is never opened: every input path is checked against the plan before loading and test_* files are refused.
"""
from __future__ import annotations

import evaluate_ds2_quality_v2 as q  # noqa: I001  (imports attack_m1_v2 first, which sets CUBLAS_WORKSPACE_CONFIG)
import argparse  # noqa: E402
import hashlib  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from fractions import Fraction  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import torch  # noqa: E402

import evaluate_m1_v4_ds2 as base  # noqa: E402
import package_m1_v4_a as pkg  # noqa: E402
import s10_int8_ref as ref  # noqa: E402
from week3_common import need, read_json, sha, text, write_json  # noqa: E402

ROOT = pkg.ROOT
PLAN = 'ml/configs/s10_int8_ptq_plan_v1.json'
SCRIPT = 'ml/scripts/build_s10_int8.py'
REFERENCE = 'ml/scripts/s10_int8_ref.py'
TESTS = 'ml/scripts/test_s10_int8.py'
RESULTS = 'ml/results/s10-int8-v1'
DATA = 'ml/data/s10-int8-v1'
AUTH_TYPE = 'S10_INT8_PTQ_AUTHORIZATION'
SCHEMA = 's10-int8-package/1'
BATCH = 256
PERCENTILE_LOW, PERCENTILE_HIGH = 0.0001, 0.9999
GATE = Fraction(19, 20)
GATE_ROW = 'validation_all'
ROWS = ['validation_without_118', 'validation_all']
EXCLUDED = '118'
GOLDEN_PER_CLASS = 5
CLASS_NAMES = ('N', 'S', 'V', 'F')
TENSORS = ('input', 'conv1', 'conv2', 'conv3', 'conv4', 'conv5', 'conv6', 'conv7', 'conv8', 'fc1', 'fc2')
INT32_MAX = (1 << 31) - 1
PREFIX = 'sv3_s10i8'


def f32(v):
    return np.float32(v)


# ---------- plan and bindings ----------

def load_plan():
    plan = read_json(ROOT/PLAN)
    need(plan.get('type') == 'S10_INT8_PTQ_PLAN' and plan.get('version') == 'v1', 'Plan type or version differs')
    b = plan['bindings']
    for key in ('checkpoint_lock', 'model_source', 'processed_manifest', 'scoring_code', 'fp32_reference_run'):
        need(sha(ROOT/b[key]['path']) == b[key]['sha256'], f'Plan binding differs: {key}')
    need(pkg.LOCK == b['checkpoint_lock']['path'] and pkg.LOCK_SHA == b['checkpoint_lock']['sha256'], 'Package A lock binding differs')
    need(Path(q.__file__).resolve() == (ROOT/b['scoring_code']['path']).resolve(), 'Scoring code is not the bound file')
    return plan


def deployment_model():
    """Checkpoint A, identity-checked against the checkpoint lock (no data file is opened)."""
    base.configure('cpu')
    lock, entries = base.checkpoints()
    entry, config = entries[0]
    need(entry['role'] == 'deployment' and entry['sha256'] == 'fcf3f8469f0671871aa1a9bafe0aea5053d10ccd2b7f8b60f015738454171e2c',
         'Deployment checkpoint differs from plan')
    return pkg.load_model(entry, config), entry


def read_ds1(plan, split):
    """DS1 train or validation only, each file checked against the plan and the processed manifest."""
    need(split in ('train', 'val'), 'Only DS1 train and validation may be read')
    for suffix in ('_X.npy', '_y.npy', '_metadata.csv'):
        name = split + suffix
        need(not name.startswith('test'), 'DS2 file refused')
        need(sha(ROOT/pkg.ARRAYS/name) == plan['bindings']['arrays'][name], f'{name} differs from plan')
    return base.read_split(split)


# ---------- FP32 tensors and calibration ----------

def fp32_tensors(model, x):
    """float32 [B, 360] -> dict of the tensors the plan quantizes per tensor (post-ReLU for conv and fc1)."""
    out = {'input': x}
    z = torch.from_numpy(np.ascontiguousarray(x)).reshape(-1, 1, 360)
    conv = 0
    with torch.no_grad():
        for module in model.features:
            z = module(z)
            if isinstance(module, torch.nn.ReLU):
                conv += 1
                out[f'conv{conv}'] = z.numpy()
        c = model.classifier
        need(isinstance(c[0], torch.nn.Flatten) and isinstance(c[2], torch.nn.Linear) and isinstance(c[3], torch.nn.ReLU)
             and isinstance(c[4], torch.nn.Linear), 'Classifier layout differs')
        hidden = c[3](c[2](c[1](c[0](z))))
        out['fc1'] = hidden.numpy()
        out['fc2'] = c[4](hidden).numpy()
    need(conv == 8, 'Expected eight conv + ReLU pairs')
    return out


def batches(x):
    for start in range(0, len(x), BATCH):
        yield x[start:start+BATCH]


def calibrate_minmax(model, x):
    lo = {t: np.float32(np.inf) for t in TENSORS}
    hi = {t: np.float32(-np.inf) for t in TENSORS}
    for xb in batches(x):
        for t, v in fp32_tensors(model, xb).items():
            lo[t] = min(lo[t], np.float32(v.min()))
            hi[t] = max(hi[t], np.float32(v.max()))
    return {t: (float(lo[t]), float(hi[t])) for t in TENSORS}


class Tails:
    """Exact low and high order statistics of a stream of n float32 values, keeping only the two tails."""

    def __init__(self, n, low=PERCENTILE_LOW, high=PERCENTILE_HIGH):
        need(type(n) is int and n >= 2, 'Tails need n >= 2')
        self.n, self.seen = n, 0
        self.h_low, self.h_high = (n - 1)*low, (n - 1)*high
        self.k_low, self.k_high = math.floor(self.h_low), math.floor(self.h_high)
        self.m_low = min(n, self.k_low + 2)               # ranks 0 .. k_low + 1
        self.m_high = min(n, n - self.k_high)             # ranks k_high .. n - 1
        self.small = np.empty(0, np.float32)
        self.large = np.empty(0, np.float32)

    def add(self, values):
        v = np.asarray(values, dtype=np.float32).ravel()
        self.seen += v.size
        s = np.concatenate([self.small, v])
        self.small = np.partition(s, self.m_low - 1)[:self.m_low] if s.size > self.m_low else s
        g = np.concatenate([self.large, v])
        self.large = np.partition(g, g.size - self.m_high)[g.size - self.m_high:] if g.size > self.m_high else g

    def _value(self, h, k, rank_of):
        a = float(rank_of(k))
        b = float(rank_of(min(k + 1, self.n - 1)))
        return float(np.float32(a + (h - k)*(b - a)))   # float64 interpolation, stored as float32

    def result(self):
        need(self.seen == self.n, 'Tails saw a different number of values')
        small, large = np.sort(self.small), np.sort(self.large)
        offset = self.n - self.m_high
        return (self._value(self.h_low, self.k_low, lambda r: small[r]),
                self._value(self.h_high, self.k_high, lambda r: large[r - offset]))


def calibrate_percentile(model, x):
    sizes = {t: int(np.prod(v.shape[1:])) for t, v in fp32_tensors(model, x[:1]).items()}
    tails = {t: Tails(len(x)*sizes[t]) for t in TENSORS}
    for xb in batches(x):
        for t, v in fp32_tensors(model, xb).items():
            tails[t].add(v)
    return {t: tails[t].result() for t in TENSORS}


# ---------- quantization parameters (TFLite post-training conventions) ----------

def choose_qparams(rmin, rmax):
    """TFLite GetAsymmetricQuantizationParams for int8, float32 arithmetic, zero point from the minimum."""
    rmin = min(f32(rmin), f32(0.0))
    rmax = max(f32(rmax), f32(0.0))
    scale = f32((rmax - rmin)/f32(255.0))
    need(np.isfinite(scale) and scale > 0, 'Degenerate activation range')
    zp_from_min = f32(f32(-128.0) - f32(rmin/scale))
    if zp_from_min < f32(-128.0):
        zp = -128
    elif zp_from_min > f32(127.0):
        zp = 127
    else:
        zp = int(ref.round_half_away(zp_from_min))
    return scale, zp


def quantize_weights(w):
    """Symmetric per output channel (axis 0): scale = max|w| / 127 (float32), q = round(w * (1/scale)) in [-127, 127]."""
    w = np.asarray(w, dtype=np.float32)
    flat = w.reshape(len(w), -1)
    scale = (np.abs(flat).max(axis=1).astype(np.float32)/f32(127.0)).astype(np.float32)
    need(bool((scale > 0).all()), 'A weight channel is all zero')
    inv = (f32(1.0)/scale).astype(np.float32)
    v = (flat*inv[:, None]).astype(np.float32)
    qw = np.clip(ref.round_half_away(v), -127, 127).astype(np.int8)
    return qw.reshape(w.shape), scale


def quantize_bias(b, scale_in, scale_w):
    """INT32 bias with scale scale_in * scale_w[c] (float32), TFLite SymmetricPerChannelBiasQuantize."""
    s = (f32(scale_in)*np.asarray(scale_w, np.float32)).astype(np.float32)
    inv = np.array([f32(1.0/float(v)) for v in s], np.float32)
    v = (np.asarray(b, np.float32)*inv).astype(np.float32)
    return np.clip(ref.round_half_away(v), -INT32_MAX, INT32_MAX).astype(np.int32)


def multipliers(scale_in, scale_w, scale_out):
    pairs = [ref.quantize_multiplier(float(scale_in)*float(sw)/float(scale_out)) for sw in scale_w]
    return np.array([m for m, _ in pairs], np.int32), np.array([s for _, s in pairs], np.int32)


def fc1_to_nhwc(w):
    """PyTorch fc1 [32, 64*22] (input index c*22 + l) -> [32, 22*64] (input index l*64 + c)."""
    need(w.shape == (32, 1408), 'fc1 weight shape differs')
    return np.ascontiguousarray(w.reshape(32, 64, 22).transpose(0, 2, 1).reshape(32, 1408))


def build_params(model, ranges):
    """Every integer constant of the network, keyed as s10_int8_ref.forward reads them."""
    p, info = {}, {'ranges': {t: list(ranges[t]) for t in TENSORS}, 'layers': {}}
    act = {t: choose_qparams(*ranges[t]) for t in TENSORS}
    in_scale, in_zp = act['input']
    p['input_scale'] = np.array(in_scale, np.float32)
    p['input_inv_scale'] = np.array(f32(1.0)/in_scale, np.float32)
    p['input_zero_point'] = np.array(in_zp, np.int32)
    convs = [m for m in model.features if isinstance(m, torch.nn.Conv1d)]
    fcs = [m for m in model.classifier if isinstance(m, torch.nn.Linear)]
    need(len(convs) == 8 and len(fcs) == 2, 'Layer count differs')
    prev = 'input'
    for i, conv in enumerate(convs, 1):
        name = f'conv{i}'
        need(conv.kernel_size == (5,) and conv.padding == (2,) and conv.stride == (1,), f'{name} geometry differs')
        w = conv.weight.detach().numpy().transpose(0, 2, 1)          # [C_out, K, C_in] = OHWI with H = 1
        add_weighted(p, info, name, w, conv.bias.detach().numpy(), act[prev], act[name], relu=True)
        prev = name
    w1 = fc1_to_nhwc(fcs[0].weight.detach().numpy())
    add_weighted(p, info, 'fc1', w1, fcs[0].bias.detach().numpy(), act['conv8'], act['fc1'], relu=True)
    add_weighted(p, info, 'fc2', fcs[1].weight.detach().numpy(), fcs[1].bias.detach().numpy(), act['fc1'], act['fc2'], relu=False)
    info['static_bounds'] = static_bounds(p)
    return p, info


def add_weighted(p, info, name, w, b, act_in, act_out, relu):
    scale_in, zp_in = act_in
    scale_out, zp_out = act_out
    qw, scale_w = quantize_weights(w)
    mult, shift = multipliers(scale_in, scale_w, scale_out)
    p[f'{name}_w'] = qw
    p[f'{name}_b'] = quantize_bias(b, scale_in, scale_w)
    p[f'{name}_mult'] = mult
    p[f'{name}_shift'] = shift
    p[f'{name}_wscale'] = scale_w
    p[f'{name}_in_scale'] = np.array(scale_in, np.float32)
    p[f'{name}_out_scale'] = np.array(scale_out, np.float32)
    p[f'{name}_zp_in'] = np.array(zp_in, np.int32)
    p[f'{name}_zp_out'] = np.array(zp_out, np.int32)
    p[f'{name}_act_min'] = np.array(max(-128, zp_out) if relu else -128, np.int32)
    info['layers'][name] = {'scale_in': float(scale_in), 'zp_in': int(zp_in), 'scale_out': float(scale_out), 'zp_out': int(zp_out),
                            'shift_min': int(shift.min()), 'shift_max': int(shift.max()), 'relu': relu}


def static_bounds(p):
    """Worst case over every possible int8 input: |acc| and |acc << left| stay inside int32 (plan check C6)."""
    out = {}
    for name in ref.WEIGHTED:
        w = p[f'{name}_w'].astype(np.int64).reshape(len(p[f'{name}_w']), -1)
        zp = int(ref.scalar(p, f'{name}_zp_in'))
        reach = max(127 - zp, zp + 128)                                   # max |q - zp|
        bound = np.abs(w).sum(axis=1)*reach + np.abs(p[f'{name}_b'].astype(np.int64))
        shifted = bound << np.maximum(p[f'{name}_shift'].astype(np.int64), 0)
        need(bool((shifted <= INT32_MAX).all()), f'{name}: an int32 accumulator can overflow')
        out[name] = {'max_abs_acc_bound': int(bound.max()), 'max_after_left_shift': int(shifted.max()),
                     'margin_bits': float(math.log2(INT32_MAX/max(1, int(shifted.max()))))}
    return out


# ---------- checks ----------

def permutation_check(model, x):
    """C3: the FP32 model with fc1 columns in NHWC order gives the PyTorch fc1 output (max |diff|)."""
    t = torch.from_numpy(np.ascontiguousarray(x)).reshape(-1, 1, 360)
    with torch.no_grad():
        pooled = model.features(t)                                        # [B, 64, 22]
        fc1 = model.classifier[2]
        torch_out = fc1(torch.flatten(pooled, 1)).numpy().astype(np.float64)
        nhwc = pooled.permute(0, 2, 1).reshape(len(x), -1).numpy().astype(np.float64)
    w = fc1_to_nhwc(fc1.weight.detach().numpy()).astype(np.float64)
    mine = nhwc @ w.T + fc1.bias.detach().numpy().astype(np.float64)
    return float(np.abs(mine - torch_out).max())


def evaluate(p, model, x, y, rows):
    fp32_logits = base.predict(model, x, torch.device('cpu'))
    fp32_pred = fp32_logits.argmax(1)
    layers, int8_pred = ref.run(p, x)
    again, again_pred = ref.run(p, x)
    need(all(np.array_equal(layers[k], again[k]) for k in ref.LAYERS) and np.array_equal(int8_pred, again_pred),
         'Integer reference is not deterministic')
    deq = ref.dequantize_logits(p, layers['fc2'])
    report = {'fp32_A': q.rows_report(y, fp32_pred, rows, EXCLUDED, ROWS),
              'int8_s10': q.rows_report(y, int8_pred, rows, EXCLUDED, ROWS)}
    agreement = {'labels_equal': int((fp32_pred == int8_pred).sum()), 'beats': len(y),
                 'fraction': float((fp32_pred == int8_pred).mean()),
                 'dequantized_logit_abs_error': {'max': float(np.abs(deq - fp32_logits).max()),
                                                 'mean': float(np.abs(deq - fp32_logits).mean())}}
    return report, agreement, fp32_pred, int8_pred


def gate(report):
    ref_exact = Fraction(report['fp32_A'][GATE_ROW]['macro_f1_NSVF_fixed4_exact'])
    value = Fraction(report['int8_s10'][GATE_ROW]['macro_f1_NSVF_fixed4_exact'])
    threshold = GATE*ref_exact
    secondary_ref = Fraction(report['fp32_A'][ROWS[0]]['macro_f1_NSVF_fixed4_exact'])
    secondary = Fraction(report['int8_s10'][ROWS[0]]['macro_f1_NSVF_fixed4_exact'])
    return {'rule': f'macro_f1_NSVF_fixed4(int8_s10) >= 19/20 x macro_f1_NSVF_fixed4(fp32_A), exact fractions, row {GATE_ROW}',
            'fp32_exact': str(ref_exact), 'threshold_exact': str(threshold), 'threshold': float(threshold),
            'int8_exact': str(value), 'int8': float(value), 'passes': value >= threshold,
            'secondary_row': {'row': ROWS[0], 'threshold': float(GATE*secondary_ref), 'int8': float(secondary),
                              'passes_reported_only': secondary >= GATE*secondary_ref}}


def delivery(results):
    """Plan calibration.delivery_rule; results maps method -> gate dict (percentile only if it was run)."""
    if results['minmax']['passes']:
        return 'minmax', 'minmax_passes'
    if 'percentile' in results and results['percentile']['passes']:
        return 'percentile', 'minmax_fails_percentile_passes'
    return 'minmax', 'both_fail'


# ---------- golden ----------

def golden_indices(rows, y):
    """DS1 train rows sorted by numeric record_id, numeric r_peak_sample (then lead, row); first 5 of each N, S, V, F."""
    order = sorted(range(len(rows)), key=lambda i: (int(rows[i]['record_id']), int(rows[i]['r_peak_sample']), rows[i]['lead_name'], i))
    chosen = []
    for cls in range(len(CLASS_NAMES)):
        picked = [i for i in order if int(y[i]) == cls][:GOLDEN_PER_CLASS]
        need(len(picked) == GOLDEN_PER_CLASS, f'Not enough golden beats of class {CLASS_NAMES[cls]}')
        chosen.extend(picked)
    return chosen


def golden(p, model, x, y, rows, indices):
    gx = np.ascontiguousarray(x[indices])
    layers, labels = ref.run(p, gx)
    fp32 = base.predict(model, gx, torch.device('cpu')).argmax(1)
    beats = []
    for k, i in enumerate(indices):
        beats.append({'index': k, 'train_row_index': int(i), 'record_id': rows[i]['record_id'],
                      'r_peak_sample': int(rows[i]['r_peak_sample']), 'lead_name': rows[i]['lead_name'],
                      'class': CLASS_NAMES[int(y[i])], 'fp32_label': CLASS_NAMES_5[int(fp32[k])],
                      'int8_label': CLASS_NAMES_5[int(labels[k])],
                      'x_float32_le_sha256': hashlib.sha256(gx[k].astype('<f4').tobytes()).hexdigest(),
                      'q_in_hex': layers['q_in'][k].tobytes().hex(), 'logits_int8': layers['fc2'][k].tolist(),
                      'layer_sha256': {name: ref.layer_sha256(layers[name][k]) for name in ref.LAYERS},
                      'layer_bytes': {name: int(layers[name][k].size) for name in ref.LAYERS}})
    arrays = {'x': gx, 'label': labels.astype(np.int64), **{name: layers[name] for name in ref.LAYERS}}
    doc = {'version': ref.VERSION, 'count': len(indices),
           'rule': 'DS1 train rows sorted by numeric record_id, numeric r_peak_sample, lead_name, row; first 5 of each class N, S, V, F',
           'layer_order': list(ref.LAYERS), 'layout': 'every layer output is int8, NHWC with H = 1 ([length][channels]), C order',
           'sha_rule': 'layer_sha256 = SHA-256 of the int8 bytes of one beat and one layer in that order',
           'array_sha256': {k: hashlib.sha256(np.ascontiguousarray(v).tobytes()).hexdigest() for k, v in arrays.items()},
           'beats': beats}
    return arrays, doc


CLASS_NAMES_5 = ('N', 'S', 'V', 'F', 'Q')


# ---------- C header ----------

def c_int(v):
    v = int(v)
    return '(-2147483647 - 1)' if v == -(1 << 31) else str(v)


def c_array(ctype, name, values, per_line=16):
    vals = [c_int(v) for v in np.asarray(values).ravel()]
    lines = [', '.join(vals[i:i+per_line]) for i in range(0, len(vals), per_line)]
    return f'static const {ctype} {name}[{len(vals)}] = {{\n    ' + ',\n    '.join(lines) + ',\n};\n'


def float_bits(v):
    return int(np.array(v, np.float32).reshape(()).view(np.uint32))


def header(p, meta):
    lines = ['/*',
             ' * s10 INT8 network of checkpoint A for CMSIS-NN (KA4). Generated by ml/scripts/build_s10_int8.py; do not edit.',
             f" * plan sha256 {meta['plan_sha256']}; params sha256 {meta['params_sha256']}; method {meta['method']}.",
             ' * Reference: s10_int8_ref.py. Layouts: activations [length][channels]; conv weights OHWI [C_out][5][C_in];',
             ' * fc weights [out][in], fc1 input index l*64 + c. Per-channel multiplier and shift (CMSIS-NN convention:',
             ' * shift > 0 is a left shift). Offsets follow CMSIS-NN: input_offset = -zero_point_in, output_offset = zero_point_out.',
             ' * CMSIS-NN takes non-const pointers for multiplier and shift; it does not write them.',
             ' */',
             '#ifndef SV3_S10_INT8_PARAMETERS_H', '#define SV3_S10_INT8_PARAMETERS_H', '', '#include <stdint.h>', '',
             '#define SV3_S10I8_INPUT_LENGTH (360)',
             f"#define SV3_S10I8_INPUT_ZERO_POINT ({int(ref.scalar(p, 'input_zero_point'))})",
             f"#define SV3_S10I8_INPUT_INV_SCALE_BITS (0x{float_bits(p['input_inv_scale']):08x}u) "
             f"/* float32 {float(ref.scalar(p, 'input_inv_scale')).hex()}: q = clamp(roundf(x * inv_scale) + zp, -128, 127) */",
             f"#define SV3_S10I8_FC2_OUTPUT_SCALE_BITS (0x{float_bits(p['fc2_out_scale']):08x}u) /* float32, logits only */",
             f"#define SV3_S10I8_FC2_OUTPUT_ZERO_POINT ({int(ref.scalar(p, 'fc2_zp_out'))})", '']
    for name in ref.WEIGHTED:
        up = name.upper()
        w = p[f'{name}_w']
        shape = ref.SHAPES[name]
        lines += [f'/* {name}: weights {list(w.shape)}, output {list(shape)} */',
                  f'#define SV3_S10I8_{up}_C_OUT ({w.shape[0]})',
                  f'#define SV3_S10I8_{up}_C_IN ({w.shape[-1]})',
                  f'#define SV3_S10I8_{up}_LENGTH ({shape[0] if len(shape) == 2 else 1})',
                  f"#define SV3_S10I8_{up}_INPUT_OFFSET ({-int(ref.scalar(p, f'{name}_zp_in'))})",
                  f"#define SV3_S10I8_{up}_OUTPUT_OFFSET ({int(ref.scalar(p, f'{name}_zp_out'))})",
                  f"#define SV3_S10I8_{up}_ACT_MIN ({int(ref.scalar(p, f'{name}_act_min'))})",
                  f'#define SV3_S10I8_{up}_ACT_MAX (127)',
                  c_array('int8_t', f'{PREFIX}_{name}_weights', w),
                  c_array('int32_t', f'{PREFIX}_{name}_bias', p[f'{name}_b']),
                  c_array('int32_t', f'{PREFIX}_{name}_multiplier', p[f'{name}_mult']),
                  c_array('int32_t', f'{PREFIX}_{name}_shift', p[f'{name}_shift'])]
    lines += ['#endif /* SV3_S10_INT8_PARAMETERS_H */', '']
    return '\n'.join(lines)


def parse_header(source):
    """C5: header text -> arrays and defines, to compare with the parameters byte for byte."""
    arrays = {}
    for ctype, name, count, body in re.findall(r'static const (int8_t|int32_t) (\w+)\[(\d+)\] = \{([^}]*)\};', source):
        values = [-(1 << 31) if v.strip() == '(-2147483647 - 1)' else int(v) for v in body.replace('\n', ' ').split(',') if v.strip()]
        need(len(values) == int(count), f'Header array length differs: {name}')
        arrays[name] = np.array(values, np.int8 if ctype == 'int8_t' else np.int32)
    defines = {k: int(v, 0) for k, v in re.findall(r'#define (SV3_S10I8_\w+) \((-?(?:0x)?[0-9a-fA-F]+)u?\)', source)}
    return arrays, defines


def header_matches(p, source):
    arrays, defines = parse_header(source)
    ok = defines['SV3_S10I8_INPUT_ZERO_POINT'] == int(ref.scalar(p, 'input_zero_point'))
    ok &= defines['SV3_S10I8_INPUT_INV_SCALE_BITS'] == float_bits(p['input_inv_scale'])
    for name in ref.WEIGHTED:
        up = name.upper()
        ok &= np.array_equal(arrays[f'{PREFIX}_{name}_weights'], p[f'{name}_w'].ravel())
        ok &= np.array_equal(arrays[f'{PREFIX}_{name}_bias'], p[f'{name}_b'])
        ok &= np.array_equal(arrays[f'{PREFIX}_{name}_multiplier'], p[f'{name}_mult'])
        ok &= np.array_equal(arrays[f'{PREFIX}_{name}_shift'], p[f'{name}_shift'])
        ok &= defines[f'SV3_S10I8_{up}_INPUT_OFFSET'] == -int(ref.scalar(p, f'{name}_zp_in'))
        ok &= defines[f'SV3_S10I8_{up}_OUTPUT_OFFSET'] == int(ref.scalar(p, f'{name}_zp_out'))
        ok &= defines[f'SV3_S10I8_{up}_ACT_MIN'] == int(ref.scalar(p, f'{name}_act_min'))
    return bool(ok)


# ---------- package ----------

def npz_bytes(arrays):
    import io
    buffer = io.BytesIO()
    np.savez(buffer, **arrays)
    return buffer.getvalue()


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def quantize_and_measure(model, method, cal_x, eval_x, eval_y, eval_rows, timings):
    t0 = time.perf_counter()
    ranges = calibrate_minmax(model, cal_x) if method == 'minmax' else calibrate_percentile(model, cal_x)
    timings[f'calibration_{method}_s'] = time.perf_counter() - t0
    p, info = build_params(model, ranges)
    t0 = time.perf_counter()
    report, agreement, fp32_pred, int8_pred = evaluate(p, model, eval_x, eval_y, eval_rows)
    timings[f'evaluation_{method}_s'] = time.perf_counter() - t0
    return {'params': p, 'info': info, 'report': report, 'agreement': agreement, 'gate': gate(report),
            'fp32_pred': fp32_pred, 'int8_pred': int8_pred}


def make_package(model, plan, cal, ev, results_dir, data_dir, status, fp32_expected=None):
    """cal = (x, y, rows) of the calibration and golden split; ev = (x, y, rows) of the evaluation split."""
    results_dir, data_dir = Path(results_dir), Path(data_dir)
    need(not results_dir.exists() and not data_dir.exists(), 'Output directories must not exist')
    timings, runs = {}, {}
    cal_x, cal_y, cal_rows = cal
    ev_x, ev_y, ev_rows = ev
    runs['minmax'] = quantize_and_measure(model, 'minmax', cal_x, ev_x, ev_y, ev_rows, timings)
    if fp32_expected is not None:
        for row in ROWS:
            need(runs['minmax']['report']['fp32_A'][row]['macro_f1_NSVF_fixed4_exact'] == fp32_expected[row],
                 f'FP32 macro-F1 of A differs from the 03/12 dry run on {row} (plan check C2)')
    if not runs['minmax']['gate']['passes']:
        runs['percentile'] = quantize_and_measure(model, 'percentile', cal_x, ev_x, ev_y, ev_rows, timings)
    method, outcome = delivery({k: v['gate'] for k, v in runs.items()})
    chosen = runs[method]
    p = chosen['params']
    perm = permutation_check(model, ev_x[:BATCH])
    need(perm <= 1e-5, f'fc1 NHWC permutation changes the FP32 output by {perm}')
    t0 = time.perf_counter()
    g_arrays, g_doc = golden(p, model, cal_x, cal_y, cal_rows, golden_indices(cal_rows, cal_y))
    timings['golden_s'] = time.perf_counter() - t0
    params_blob = npz_bytes(p)
    params_sha = hashlib.sha256(params_blob).hexdigest()
    plan_sha = file_sha(ROOT/PLAN)
    head = header(p, {'plan_sha256': plan_sha, 'params_sha256': params_sha, 'method': method})
    need(header_matches(p, head), 'Header parsed back differs from the parameters (plan check C5)')
    results_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    (results_dir/'s10_int8_params.npz').write_bytes(params_blob)
    text(results_dir/'head_int8_parameters.h', head)
    (results_dir/'s10_int8_golden20.npz').write_bytes(npz_bytes(g_arrays))
    write_json(results_dir/'s10_int8_golden20.json', g_doc)
    text(results_dir/'s10_int8_ref.py', (ROOT/REFERENCE).read_text(encoding='utf-8'))
    for name, run in runs.items():
        (data_dir/f'params_{name}.npz').write_bytes(npz_bytes(run['params']))
        np.save(data_dir/f'predictions_{name}.npy', np.stack([run['fp32_pred'], run['int8_pred']]).astype(np.int64))
    quality = {'status': status, 'plan': {'path': PLAN, 'sha256': plan_sha}, 'delivered_method': method,
               'delivery_rule_outcome': outcome, 'evaluation_beats': len(ev_y), 'gate_row': GATE_ROW,
               'runs': {name: {'gate': run['gate'], 'rows': run['report'], 'agreement': run['agreement'],
                               'calibration_ranges': run['info']['ranges'], 'layers': run['info']['layers'],
                               'static_bounds': run['info']['static_bounds']} for name, run in runs.items()},
               'checks': {'C3_fc1_permutation_max_abs_diff': perm, 'C4_reference_deterministic': True,
                          'C5_header_matches_params': True, 'C6_static_int32_bounds': True},
               'timings_s': timings}
    write_json(results_dir/'quality.json', quality)
    return quality, params_sha


def write_manifest(results_dir, data_dir, status, extra):
    results_dir, data_dir = Path(results_dir), Path(data_dir)
    files = {f.name: file_sha(f) for f in sorted(results_dir.iterdir()) if f.name not in ('manifest.json', 'SHA256SUMS.txt')}
    data_files = {f.name: file_sha(f) for f in sorted(data_dir.iterdir())}
    manifest = {'schema': SCHEMA, 'status': status,
                'plan': {'path': PLAN, 'sha256': file_sha(ROOT/PLAN)},
                'scripts': {p: file_sha(ROOT/p) for p in (SCRIPT, REFERENCE, TESTS)},
                'files': files, 'data_files_not_committed': data_files,
                'environment': {'python': sys.version.split()[0], 'torch': torch.__version__, 'numpy': np.__version__},
                'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'), **extra}
    write_json(results_dir/'manifest.json', manifest)
    sums = {f.name: file_sha(f) for f in sorted(results_dir.iterdir()) if f.name != 'SHA256SUMS.txt'}
    text(results_dir/'SHA256SUMS.txt', ''.join(f'{v} *{k}\n' for k, v in sums.items()))


# ---------- authorization ----------

def relative(path):
    """Repository-relative path when inside the repository, else the file name only (no personal absolute path)."""
    p = Path(path).resolve()
    return p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.name


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=False)


def verify_authorization(path, plan):
    a = read_json(path)
    need(a.get('type') == AUTH_TYPE, 'Not an S10_INT8_PTQ_AUTHORIZATION')
    need(a.get('allow_DS2') is False, 'allow_DS2 must be false')
    need(isinstance(a.get('approved_by'), str) and a['approved_by'] and isinstance(a.get('date'), str) and a['date'],
         'approved_by and date are required')
    need(str(plan.get('status', '')).startswith('LOCKED'), 'The plan is not locked')
    b = a.get('bindings') or {}
    required = {'plan': PLAN, 'build_script': SCRIPT, 'reference': REFERENCE, 'tests': TESTS, 'checkpoint_lock': pkg.LOCK}
    for key, rel in required.items():
        entry = b.get(key) or {}
        need(entry.get('path') == rel, f'Authorization binding path differs: {key}')
        need(entry.get('sha256') == file_sha(ROOT/rel), f'Authorization binding SHA-256 differs: {key}')
        need(git('ls-files', '--error-unmatch', rel).returncode == 0 and git('diff', '--quiet', 'HEAD', '--', rel).returncode == 0,
             f'{rel} must be committed and unchanged')
    proto = b.get('protocol_g5_v2') or {}
    need(all(isinstance(proto.get(k), str) and proto[k] for k in ('path', 'sha256', 'commit')), 'Protocol binding incomplete')
    shown = git('show', f"{proto['commit']}:{proto['path']}")
    need(shown.returncode == 0, 'Protocol commit not available locally (git fetch first)')
    need(hashlib.sha256(shown.stdout).hexdigest() == proto['sha256'], 'Protocol SHA-256 differs from its commit')
    return a


# ---------- modes ----------

def smoke(out, n_cal, n_eval, seed):
    """Random beats and labels only; the timings are what the build will scale."""
    plan = load_plan()
    model, _ = deployment_model()
    rng = np.random.default_rng(seed)
    out = Path(out)

    def fake(n, records):
        x = rng.normal(0.0, 1.0, (n, 360)).astype(np.float32)
        y = np.resize(np.arange(4), n).astype(np.int64)
        rng.shuffle(y)
        rows = [{'record_id': records[i % len(records)], 'patient_id': 'p' + records[i % len(records)],
                 'r_peak_sample': str(1000 + 7*i), 'lead_name': 'MLII'} for i in range(n)]
        return x, y, rows

    status = 'SMOKE_RANDOM_DATA_NOT_A_RESULT'
    quality, params_sha = make_package(model, plan, fake(n_cal, ['9001', '9002']), fake(n_eval, ['118', '9003', '9004', '9005']),
                                       out/'results', out/'data', status)
    write_manifest(out/'results', out/'data', status, {'smoke': {'seed': seed, 'n_calibration': n_cal, 'n_evaluation': n_eval,
                                                                  'mitdb_opened': False}})
    return quality, params_sha


def build(authorization):
    plan = load_plan()
    auth = verify_authorization(authorization, plan)
    need(not (ROOT/RESULTS).exists() and not (ROOT/DATA).exists(), 'Outputs exist; the build runs once')
    model, entry = deployment_model()
    expected = {'validation_all': plan['bindings']['fp32_reference_run']['fp32_A_validation_all_exact'],
                'validation_without_118': plan['bindings']['fp32_reference_run']['fp32_A_validation_without_118_exact']}
    train = read_ds1(plan, 'train')
    val = read_ds1(plan, 'val')
    need(len(train[0]) == 41472 and len(val[0]) == 9523, 'DS1 sizes differ from the plan')
    status = 'BUILT_ON_DS1_DS2_NOT_OPENED'
    quality, params_sha = make_package(model, plan, train, val, ROOT/RESULTS, ROOT/DATA, status, fp32_expected=expected)
    head = git('rev-parse', 'HEAD').stdout.decode().strip()
    write_manifest(ROOT/RESULTS, ROOT/DATA, status, {
        'authorization': {'path': relative(authorization), 'sha256': file_sha(authorization),
                          'approved_by': auth['approved_by'], 'protocol_g5_v2': auth['bindings']['protocol_g5_v2']},
        'checkpoint': {'path': entry['path'], 'sha256': entry['sha256']},
        'arrays': {k: v for k, v in plan['bindings']['arrays'].items()}, 'ds2_opened': False, 'source_commit': head})
    return quality, params_sha


def check(results):
    """Re-verify a package: sums, header vs parameters, golden reproduced by the bundled reference."""
    results = Path(results)
    for line in (results/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        digest, name = line.split(' *', 1)
        need(file_sha(results/name) == digest, f'SHA-256 differs: {name}')
    p = ref.load_params(results/'s10_int8_params.npz')
    need(header_matches(p, (results/'head_int8_parameters.h').read_text(encoding='utf-8')), 'Header differs from parameters')
    with np.load(results/'s10_int8_golden20.npz', allow_pickle=False) as g:
        golden_arrays = {k: g[k] for k in g.files}
    layers, labels = ref.run(p, golden_arrays['x'])
    need(all(np.array_equal(layers[k], golden_arrays[k]) for k in ref.LAYERS) and np.array_equal(labels, golden_arrays['label']),
         'Golden is not reproduced by the reference')
    doc = read_json(results/'s10_int8_golden20.json')
    for beat in doc['beats']:
        k = beat['index']
        need(all(beat['layer_sha256'][n] == ref.layer_sha256(layers[n][k]) for n in ref.LAYERS), f'Golden SHA differs: beat {k}')
    need(file_sha(results/'s10_int8_ref.py') == file_sha(ROOT/REFERENCE), 'Bundled reference differs from the repository copy')
    return {'status': 'CHECK_OK', 'golden_beats': len(doc['beats']), 'layers': len(ref.LAYERS)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='mode', required=True)
    s = sub.add_parser('smoke')
    s.add_argument('--out', required=True)
    s.add_argument('--calibration', type=int, default=2048)
    s.add_argument('--evaluation', type=int, default=1024)
    s.add_argument('--seed', type=int, default=20261218)
    b = sub.add_parser('build')
    b.add_argument('--authorization', required=True)
    c = sub.add_parser('check')
    c.add_argument('--results', default=str(ROOT/RESULTS))
    a = parser.parse_args(argv)
    t0 = time.perf_counter()
    if a.mode == 'smoke':
        quality, params_sha = smoke(a.out, a.calibration, a.evaluation, a.seed)
        print({'status': quality['status'], 'method': quality['delivered_method'], 'params_sha256': params_sha,
               'timings_s': quality['timings_s'], 'total_s': round(time.perf_counter() - t0, 1)})
    elif a.mode == 'build':
        quality, params_sha = build(a.authorization)
        print({'status': quality['status'], 'method': quality['delivered_method'], 'outcome': quality['delivery_rule_outcome'],
               'gate': quality['runs'][quality['delivered_method']]['gate'], 'params_sha256': params_sha})
    else:
        print(check(a.results))
    return 0


if __name__ == '__main__':
    sys.exit(main())
