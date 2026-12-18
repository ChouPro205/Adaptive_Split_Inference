"""Integer-only reference of the s10 INT8 network of checkpoint A (KA4, plan ml/configs/s10_int8_ptq_plan_v1.json).

This file is the standard for the device: the CMSIS-NN head on the nRF52840 must give the same bytes, layer by layer.
It needs numpy only and reads the parameters from s10_int8_params.npz (written by build_s10_int8.py).

Arithmetic (TensorFlow Lite int8 reference kernels, which CMSIS-NN reproduces with CMSIS_NN_USE_SINGLE_ROUNDING undefined):
- input: q = clamp(roundf(float32(x * inv_scale_in)) + zero_point_in, -128, 127), roundf = round half away from zero;
- conv (Conv1d as H = 1, kernel 5, padding 2 with real zeros) and fully connected:
  acc = bias + sum((q_in - zero_point_in) * w)  (int32 range, checked),
  out = clamp(MultiplyByQuantizedMultiplier(acc, multiplier[c], shift[c]) + zero_point_out, act_min, 127),
  MultiplyByQuantizedMultiplier = SaturatingRoundingDoublingHighMul after a left shift, then RoundingDivideByPOT;
- max pool 2/2 keeps scale and zero point; an odd length drops its last sample (as PyTorch);
- label = first index of the largest of the 5 INT8 logits.
Layouts: activations NHWC with H = 1, i.e. [length][channels]; conv weights OHWI [C_out][K][C_in]; fc weights [out][in]
with fc1 input index l*64 + c (NHWC flatten).
"""
from __future__ import annotations

import hashlib
import math

import numpy as np

VERSION = 'S10-INT8-REF-V1'
QMIN, QMAX = -128, 127
KERNEL, PAD = 5, 2
INPUT_LENGTH = 360
CONV_CHANNELS = (16, 16, 32, 32, 48, 48, 64, 64)
# (name, kind): conv layers are followed by ReLU; a pool follows every second conv.
LAYERS = ('q_in', 'conv1', 'conv2', 'pool1', 'conv3', 'conv4', 'pool2', 'conv5', 'conv6', 'pool3',
          'conv7', 'conv8', 'pool4', 'fc1', 'fc2')
SHAPES = {'q_in': (360, 1), 'conv1': (360, 16), 'conv2': (360, 16), 'pool1': (180, 16), 'conv3': (180, 32),
          'conv4': (180, 32), 'pool2': (90, 32), 'conv5': (90, 48), 'conv6': (90, 48), 'pool3': (45, 48),
          'conv7': (45, 64), 'conv8': (45, 64), 'pool4': (22, 64), 'fc1': (32,), 'fc2': (5,)}
WEIGHTED = ('conv1', 'conv2', 'conv3', 'conv4', 'conv5', 'conv6', 'conv7', 'conv8', 'fc1', 'fc2')
INT32_MIN, INT32_MAX = -(1 << 31), (1 << 31) - 1


class ReferenceError(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise ReferenceError(message)


# ---------- rounding and multipliers ----------

def round_half_away(v):
    """Round half away from zero (C roundf/round, TfLiteRound), exact for float64 values; returns float64."""
    v = np.asarray(v, dtype=np.float64)
    t = np.trunc(v)
    return t + np.sign(v)*(np.abs(v - t) >= 0.5)


def quantize_multiplier(m):
    """TFLite QuantizeMultiplier: m > 0 in float64 -> (Q31 multiplier, shift), m = multiplier * 2^(shift - 31)."""
    m = float(m)
    need(math.isfinite(m) and m >= 0.0, 'Multiplier must be finite and non-negative')
    if m == 0.0:
        return 0, 0
    fraction, shift = math.frexp(m)
    q = int(round_half_away(fraction*(1 << 31)))
    if q == (1 << 31):
        q //= 2
        shift += 1
    if shift < -31:
        return 0, 0
    if shift > 30:
        return INT32_MAX, 30
    need(0 < q <= INT32_MAX, 'Q31 multiplier out of range')
    return q, shift


def requantize(acc, multiplier, shift):
    """MultiplyByQuantizedMultiplier of TFLite on int64 arrays (broadcast over the last axis = channels)."""
    acc = np.asarray(acc, dtype=np.int64)
    multiplier = np.asarray(multiplier, dtype=np.int64)
    shift = np.asarray(shift, dtype=np.int64)
    left = np.maximum(shift, 0)
    right = np.maximum(-shift, 0)
    x = acc << left
    need(bool(((x >= INT32_MIN) & (x <= INT32_MAX)).all()), 'Accumulator overflows int32 after the left shift')
    product = x*multiplier                                       # |product| < 2^62
    nudged = product + np.where(product >= 0, 1 << 30, 1 - (1 << 30))
    high = np.where(nudged >= 0, nudged >> 31, -((-nudged) >> 31))  # C division truncates toward zero
    mask = (np.int64(1) << right) - 1
    remainder = high & mask
    threshold = (mask >> 1) + (high < 0)
    return (high >> right) + (remainder > threshold)


# ---------- layers (batched, int64 arithmetic) ----------

def quantize_input(x, inv_scale, zero_point):
    """x float32 [B, 360] -> q_in int8 [B, 360, 1]."""
    x = np.asarray(x)
    need(x.dtype == np.float32 and x.ndim == 2 and x.shape[1] == INPUT_LENGTH, 'Input must be float32 [B, 360]')
    need(bool(np.isfinite(x).all()), 'Input contains NaN/Inf')
    v = (x*np.float32(inv_scale)).astype(np.float32)             # one float32 multiply
    q = round_half_away(v) + int(zero_point)
    return np.clip(q, QMIN, QMAX).astype(np.int8)[..., None]


def conv1d(q, w, bias, multiplier, shift, zp_in, zp_out, act_min, act_max=QMAX, return_acc=False):
    """q int8 [B, L, C_in]; w int8 [C_out, K, C_in]; same-length output, padding 2 with real zeros."""
    need(q.dtype == np.int8 and w.dtype == np.int8 and q.ndim == 3 and w.ndim == 3, 'conv1d: dtypes or ranks differ')
    batch, length, c_in = q.shape
    c_out, kernel, w_in = w.shape
    need(kernel == KERNEL and w_in == c_in, 'conv1d: weight shape differs')
    x = np.pad(q.astype(np.int64) - int(zp_in), ((0, 0), (PAD, PAD), (0, 0)))
    windows = np.lib.stride_tricks.sliding_window_view(x, KERNEL, axis=1)     # [B, L, C_in, K]
    windows = np.ascontiguousarray(windows.transpose(0, 1, 3, 2)).reshape(batch, length, KERNEL*c_in)
    acc = windows @ w.reshape(c_out, KERNEL*c_in).astype(np.int64).T + np.asarray(bias, dtype=np.int64)
    need(bool(((acc >= INT32_MIN) & (acc <= INT32_MAX)).all()), 'conv1d accumulator overflows int32')
    out = np.clip(requantize(acc, multiplier, shift) + int(zp_out), int(act_min), int(act_max)).astype(np.int8)
    return (out, acc) if return_acc else out


def max_pool(q):
    """int8 [B, L, C] -> [B, L // 2, C]."""
    batch, length, channels = q.shape
    half = length // 2
    return q[:, :2*half].reshape(batch, half, 2, channels).max(axis=2)


def fully_connected(q, w, bias, multiplier, shift, zp_in, zp_out, act_min, act_max=QMAX, return_acc=False):
    """q int8 [B, N]; w int8 [C_out, N]."""
    need(q.dtype == np.int8 and w.dtype == np.int8 and q.ndim == 2 and w.ndim == 2 and q.shape[1] == w.shape[1],
         'fully_connected: dtypes or shapes differ')
    acc = (q.astype(np.int64) - int(zp_in)) @ w.astype(np.int64).T + np.asarray(bias, dtype=np.int64)
    need(bool(((acc >= INT32_MIN) & (acc <= INT32_MAX)).all()), 'fully_connected accumulator overflows int32')
    out = np.clip(requantize(acc, multiplier, shift) + int(zp_out), int(act_min), int(act_max)).astype(np.int8)
    return (out, acc) if return_acc else out


# ---------- whole network ----------

def load_params(path):
    with np.load(path, allow_pickle=False) as data:
        return {k: data[k] for k in data.files}


def scalar(p, key):
    return p[key].reshape(()).item()


def run(p, x, batch=512):
    """float32 [B, 360] -> (dict layer -> int8 array [B, *SHAPES[layer]], label int64 [B])."""
    x = np.asarray(x)
    need(x.ndim == 2 and x.shape[1] == INPUT_LENGTH, 'Input must be [B, 360]')
    outputs = {name: [] for name in LAYERS}
    for start in range(0, len(x), batch):
        layer = forward(p, x[start:start+batch])
        for name in LAYERS:
            outputs[name].append(layer[name])
    out = {name: np.concatenate(v) for name, v in outputs.items()}
    label = out['fc2'].argmax(axis=1).astype(np.int64)            # first index of the maximum
    return out, label


def forward(p, x):
    out = {'q_in': quantize_input(x, scalar(p, 'input_inv_scale'), scalar(p, 'input_zero_point'))}
    z = out['q_in']
    conv = 0
    for name in LAYERS[1:13]:
        if name.startswith('conv'):
            conv += 1
            z = conv1d(z, p[f'{name}_w'], p[f'{name}_b'], p[f'{name}_mult'], p[f'{name}_shift'],
                       scalar(p, f'{name}_zp_in'), scalar(p, f'{name}_zp_out'), scalar(p, f'{name}_act_min'))
        else:
            z = max_pool(z)
        out[name] = z
    flat = z.reshape(len(z), -1)                                   # NHWC flatten: index l*64 + c
    for name in ('fc1', 'fc2'):
        flat = fully_connected(flat, p[f'{name}_w'], p[f'{name}_b'], p[f'{name}_mult'], p[f'{name}_shift'],
                               scalar(p, f'{name}_zp_in'), scalar(p, f'{name}_zp_out'), scalar(p, f'{name}_act_min'))
        out[name] = flat
    for name in LAYERS:
        need(out[name].shape[1:] == SHAPES[name] and out[name].dtype == np.int8, f'Layer shape differs: {name}')
    return out


def layer_sha256(array):
    """SHA-256 of the INT8 bytes of one beat's layer output, NHWC order (C-contiguous)."""
    a = np.ascontiguousarray(array)
    need(a.dtype == np.int8, 'Layer output must be int8')
    return hashlib.sha256(a.tobytes()).hexdigest()


def dequantize_logits(p, logits):
    return (logits.astype(np.float64) - scalar(p, 'fc2_zp_out'))*float(scalar(p, 'fc2_out_scale'))
