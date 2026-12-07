"""Per-layer cost table, version 2 revision 1 (break-even map; guidance weeks 11-24, 5.3b; criteria ml/configs/layer_cost_model_criteria_v2.json).

Revision 1 (2026-12-03) changes only the arithmetic: every float sum uses math.fsum, which is correctly rounded, so the
output no longer depends on the Python version. Python 3.12 changed sum() of floats to a compensated sum, and the
version 2 check failed on Python 3.12 and 3.13 in the last digits of four numbers of summary.json. Models, constants,
rules and inputs are those of version 2 (ml/scripts/layer_cost_table_v2.py, kept unchanged with its output in
ml/results/layer-cost-v2/, made with Python 3.11.9). summary.json gains a "revision" entry.

Version 2: a projection with bands, not a measurement. Version 1 (ml/scripts/layer_cost_table_v1.py, kept unchanged) plus SV1's
review of 2026-12-01, item 7: scale rule per channel for feature maps and per tensor for vectors (C1); compressed input
baselines, PNG and JPEG for the 96 x 96 image models and S0c for C5 (C2); a leave-one-out check of the C5 E_tx
interpolation (C3); the count of wins that depend on extrapolation (C4); device-only boundaries send 0 B (C5); the
depthwise limitation (C6); Hannun et al. 2019 with one stated input-length assumption (C7). Radio state as in version 1
(PHY 2M, 15 ms, latency 0, empty edge queue). Reads only tracked repository files; no MITDB, no DS2.

    python -I -B ml/scripts/layer_cost_table_v2_r1.py --output ml/results/layer-cost-v2-r1
    python -I -B ml/scripts/layer_cost_table_v2_r1.py --output ml/results/layer-cost-v2-r1 --check
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRITERIA = ('ml/configs/layer_cost_model_criteria_v2.json', 'b55c07f110f782c511a6c891d2de12931e361de20487a0dff4b451f13c72c0e5')
WEEK10 = ('results/week10/device/analysis/table_iii_week10.csv', 'b43f94bc7002a59fea9758d385602d8150c97697645f4e125d7862be9a128384')
TC5 = ('results/week11/device/tc5_etx-20261127/summary.json', '4953e5694d416ae6215164d6fe15029b9dff9037aaaf116c89e6f671044ddbec')
S0C_PROBE = ('results/week11/device/analysis/compression-20261120/codec_results.json', '65185afe4be3b0db73eee5b16510dba478fccbd9cfbc2e80bb48390729c0ea7b')
IMAGE_CODECS = ('ml/results/layer-cost-v2/image-codecs/image_codecs.json', '3181d62a46870b359d954bc91283e1567eb9f467edb7ef0dfdc2d987f51c5290')
REVISION = {'id': 'r1', 'date': '2026-12-03', 'of': 'ml/scripts/layer_cost_table_v2.py',
            'change': 'float sums use math.fsum (correctly rounded), so the output does not depend on the Python version; '
                      'models, constants, rules and inputs unchanged'}
UPSTREAM = {  # SHA-256 of the bytes read; MLPerf Tiny on 2026-11-30 (version 1), awni/ecg at fc2d0e26 on 2026-12-01.
    'mlcommons/tiny training/keyword_spotting/keras_model.py': '0e0a1309cd179b5c235beb31c63c168ac74196fa378de0ed8aba7197826c697d',
    'mlcommons/tiny training/visual_wake_words/vww_model.py': '4d2889b23701c723536279cb77ea1c9ef92a437d61c1ea331028e2b0a1e3c652',
    'mlcommons/tiny training/image_classification/keras_model.py': '52a7564de25828abba7aa4aa785f1355513ad86079bad1ef9f26167073791f45',
    'mlcommons/tiny training/anomaly_detection/keras_model.py': '261eb19019522a0aed6bde1a9528165e0cb69395625b4073544a30878b8563a4',
    'awni/ecg ecg/network.py': '22e5e0d607b4192f7d24c00de16804617528caf0a6b6a82fb2e0e6b4bca0f743',
    'awni/ecg examples/irhythm/config.json': '2cc51899856bac5ea98fb634dbc11a3766e8a2e896b4f79ed199bf8543302d0d',
}
HANNUN_PDF_SHA = '3e53051d29eb5f972f7157f74b857cfac142343ec54385aed10ea7c7ea55d1cd'  # local copy, not in Git

# Measured constants (week 10 unless stated), unchanged from version 1.
E_MAC_NJ = 1.21
INT8_FACTORS = (2, 4)
P_CONN_MW = 1.58
E_WAIT_SLOPE = 1.70
E_WAIT_INTERCEPT = 115.0
T_BEAT_MS = 800.0
INTERVAL_MS = 15.0
I1_HEADER = 74
FRAGMENT_DATA = 247 - 11
RAM_BYTES = 256*1024
FLASH_BYTES = 1024*1024
T_EDGE_BAND_MS = (7.4, 99.5)
TC5_RANGE_B = (96, 5824)   # smallest and largest measured TC5 payload
LOW_SLOPE, HIGH_SLOPE = 0.026, 0.236


def need(ok, msg):
    if not ok:
        raise SystemExit(f'layer cost table v2 r1: {msg}')


def pinned(path_sha):
    path, digest = path_sha
    got = hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
    need(got == digest, f'{path} differs from the pinned SHA-256')
    return ROOT/path


# ---------- model description (version 1 kinds plus three 1-D kinds for Hannun et al.) ----------

def same(n, stride):
    return -(-n//stride)


def apply(unit, shape):
    """Output shape, MACs, weights and the largest live activation (elements) inside the unit."""
    name, kind, p, _ = unit
    if kind == 'conv1d':
        c, l = shape
        lo = same(l, p.get('stride', 1))
        return (p['out'], lo), p['out']*c*p['k']*lo, p['out']*c*p['k'] + p['out'], c*l + p['out']*lo
    if kind == 'pool1d':
        c, l = shape
        lo = (l - p['k'])//p['stride'] + 1
        return (c, lo), 0, 0, c*l + c*lo
    if kind == 'preres1d':  # Hannun et al.: [BN, ReLU] (not foldable, i > 0), conv k stride s, BN (folded), ReLU, conv k; shortcut maxpool s + channel zero pad
        c, l = shape
        f, s, k = p['out'], p['stride'], p['k']
        need(f in (c, 2*c), f'{name}: channel change other than zero-pad doubling')
        need(l % s == 0, f'{name}: max pool and strided conv lengths differ')
        lo = same(l, s)
        bn = c*l if p['preact'] else 0
        macs = bn + f*c*k*lo + f*f*k*lo
        weights = (2*c if p['preact'] else 0) + f*c*k + f + f*f*k + f
        live = c*l + max(c*l + f*lo, 2*f*lo)  # block input kept for the shortcut
        return (f, lo), macs, weights, live
    if kind == 'bn1d':  # normalization that cannot be folded: 1 MAC per element, 2 parameters per channel (criteria v2, I2)
        c, l = shape
        return (c, l), c*l, 2*c, 2*c*l
    if kind == 'tdfc':  # TimeDistributed dense over the steps
        c, l = shape
        return (p['out'], l), l*c*p['out'], c*p['out'] + p['out'], c*l + p['out']*l
    if kind == 'conv2d':
        h, w, c = shape
        ho, wo = same(h, p.get('stride', 1)), same(w, p.get('stride', 1))
        return (ho, wo, p['out']), p['out']*c*p['kh']*p['kw']*ho*wo, p['out']*c*p['kh']*p['kw'] + p['out'], h*w*c + ho*wo*p['out']
    if kind == 'dw2d':
        h, w, c = shape
        ho, wo = same(h, p.get('stride', 1)), same(w, p.get('stride', 1))
        return (ho, wo, c), c*p['k']*p['k']*ho*wo, c*p['k']*p['k'] + c, h*w*c + ho*wo*c
    if kind == 'avgpool2d':
        h, w, c = shape
        ph, pw = p.get('pool', (h, w))
        ho, wo = (h - ph)//ph + 1, (w - pw)//pw + 1
        return (ho, wo, c), 0, 0, h*w*c + ho*wo*c
    if kind == 'flatten':
        n = math.prod(shape)
        return (n,), 0, 0, 2*n
    if kind == 'fc':
        (n,) = shape
        return (p['out'],), n*p['out'], n*p['out'] + p['out'], n + p['out']
    if kind == 'res2d':
        h, w, c = shape
        s, f = p['stride'], p['out']
        ho, wo = same(h, s), same(w, s)
        macs = f*c*9*ho*wo + f*f*9*ho*wo + (f*c*ho*wo if (s != 1 or c != f) else 0)
        weights = f*c*9 + f + f*f*9 + f + ((f*c + f) if (s != 1 or c != f) else 0)
        live = h*w*c + max(h*w*c + ho*wo*f, 2*ho*wo*f)
        return (ho, wo, f), macs, weights, live
    if kind == 'ir2d':
        h, w, c = shape
        t, s, f = p['t'], p['stride'], p['out']
        e = c*t
        ho, wo = same(h, s), same(w, s)
        macs = (c*e*h*w if t != 1 else 0) + e*9*ho*wo + e*f*ho*wo
        weights = (c*e + e if t != 1 else 0) + e*9 + e + e*f + f
        live = h*w*c + max(h*w*e + h*w*c if t != 1 else 0, h*w*e + ho*wo*e, ho*wo*e + ho*wo*f)
        return (ho, wo, f), macs, weights, live
    raise SystemExit(f'Unknown unit kind {kind} in {name}')


def C(name, kind, cut=True, **p):
    return (name, kind, p, cut)


def c5():
    u = []
    for i, ch in enumerate((16, 16, 32, 32, 48, 48, 64, 64), start=1):
        u.append(C(f'conv{i}', 'conv1d', cut=(i % 2 == 1), out=ch, k=5))
        if i % 2 == 0:
            u.append(C(f'pool{i//2}', 'pool1d', k=2, stride=2))
    u += [C('flatten', 'flatten', cut=False), C('fc1', 'fc', out=32), C('fc2', 'fc', out=5)]
    return {'input': (1, 360), 'units': u, 'source': 'ml/src/mitdb_baseline_model.py', 'task': 'ECG beat, 5 AAMI classes',
            'byte_rule': 'per_channel', 'byte_rule_note': 'measured registry v2 bytes (criteria v2, C1 exception)'}


def ds_cnn():
    u = [C('conv', 'conv2d', out=64, kh=10, kw=4, stride=2)]
    for i in range(1, 5):
        u += [C(f'dw{i}', 'dw2d', k=3), C(f'pw{i}', 'conv2d', out=64, kh=1, kw=1)]
    u += [C('avgpool', 'avgpool2d', pool=(24, 5)), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=12)]
    return {'input': (49, 10, 1), 'units': u, 'source': 'mlcommons/tiny training/keyword_spotting/keras_model.py', 'task': 'keyword spotting, 12 classes',
            'input_note': 'MFCC extraction comes before s0 and is common to every split; it is not counted'}


def vww_mobilenet_v1():
    u = [C('conv', 'conv2d', out=8, kh=3, kw=3, stride=2)]
    plan = [(1, 16), (2, 32), (1, 32), (2, 64), (1, 64), (2, 128)] + [(1, 128)]*5 + [(2, 256), (1, 256)]
    for i, (s, f) in enumerate(plan, start=1):
        u += [C(f'dw{i}', 'dw2d', k=3, stride=s), C(f'pw{i}', 'conv2d', out=f, kh=1, kw=1)]
    u += [C('avgpool', 'avgpool2d'), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=2)]
    return {'input': (96, 96, 3), 'units': u, 'source': 'mlcommons/tiny training/visual_wake_words/vww_model.py', 'task': 'visual wake words, 2 classes',
            'image_input': True}


def resnet8():
    u = [C('conv', 'conv2d', out=26, kh=3, kw=3), C('block1', 'res2d', out=26, stride=1), C('block2', 'res2d', out=52, stride=2),
         C('block3', 'res2d', out=104, stride=2), C('avgpool', 'avgpool2d'), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=10)]
    return {'input': (32, 32, 3), 'units': u, 'source': 'mlcommons/tiny training/image_classification/keras_model.py',
            'task': 'CIFAR-10, 10 classes', 'assumption': 'conv_filters = 26 from the official train.py; the v1.0 paper describes 16',
            'input_note': 'No compressed baseline: no winning region against the raw input, and a cheaper baseline can only remove regions'}


def fc_autoencoder():
    u = [C(f'fc{i}', 'fc', out=o) for i, o in enumerate((128, 128, 128, 128, 8, 128, 128, 128, 128, 640), start=1)]
    return {'input': (640,), 'units': u, 'source': 'mlcommons/tiny training/anomaly_detection/keras_model.py', 'task': 'anomaly detection (reconstruction)'}


def mobilenet_v2_035():
    def r8(v):
        n = max(8, int(v + 4)//8*8)
        return n + 8 if n < 0.9*v else n
    u = [C('conv', 'conv2d', out=r8(32*0.35), kh=3, kw=3, stride=2)]
    k = 0
    for t, c, n, s in [(1, 16, 1, 1), (6, 24, 2, 2), (6, 32, 3, 2), (6, 64, 4, 2), (6, 96, 3, 1), (6, 160, 3, 2), (6, 320, 1, 1)]:
        for i in range(n):
            k += 1
            u.append(C(f'block{k}', 'ir2d', t=t, out=r8(c*0.35), stride=s if i == 0 else 1))
    u += [C('conv_last', 'conv2d', out=1280, kh=1, kw=1), C('avgpool', 'avgpool2d'), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=1000)]
    return {'input': (96, 96, 3), 'units': u, 'source': 'Sandler et al., CVPR 2018, Table 2', 'task': 'ImageNet, 1000 classes', 'image_input': True}


def hannun2019():
    """Hannun et al., Nat. Med. 2019, with the official code (awni/ecg network.py, examples/irhythm/config.json): stem Conv1D
    32 x 16 'same' + BN + ReLU, 16 pre-activation residual blocks (filters 32 x 2^(i//4), odd blocks stride 2, shortcut
    max pool + channel zero pad), final BN + ReLU, TimeDistributed Dense 12. Input 5,888 samples (criteria v2, C7)."""
    u = [C('stem', 'conv1d', out=32, k=16)]
    for i in range(16):
        u.append(C(f'block{i + 1}', 'preres1d', out=32*2**(i//4), stride=2 if i % 2 == 1 else 1, k=16, preact=i > 0))
    u += [C('bn_final', 'bn1d', cut=False), C('dense', 'tdfc', out=12)]
    return {'input': (1, 5888), 'units': u, 'source': 'Hannun et al., Nat. Med. 2019 (10.1038/s41591-018-0268-3) and awni/ecg',
            'task': 'ECG rhythm, 12 classes, one output per 256 samples (200 Hz)', 'period_ms': 5888/200*1000,
            'assumption': 'input length 5,888 samples: 30 s records truncated to a multiple of 256 (23 output steps), criteria v2 C7',
            'E3': 'unverified: DPU support of Conv1D width 16 and the zero-padded shortcut to be confirmed by SV2'}


MODELS = {'C5': c5, 'MLPerfTiny-KWS-DSCNN': ds_cnn, 'MLPerfTiny-VWW-MobileNetV1-0.25': vww_mobilenet_v1,
          'MLPerfTiny-IC-ResNet8': resnet8, 'MLPerfTiny-AD-FC-AE': fc_autoencoder, 'MobileNetV2-0.35-96': mobilenet_v2_035,
          'Hannun2019-ECG-ResNet34': hannun2019}
NOT_INCLUDED = {
    'Kiranyaz et al., IEEE TBME 2016 (10.1109/TBME.2015.2468589)': 'Full text not accessible on 2026-12-01; SV1 is trying the university library (before 2026-12-04); not read',
    'Acharya et al., Comput. Biol. Med. 2017 (10.1016/j.compbiomed.2017.08.022)': 'As above',
    'Kachuee et al., IEEE ICHI 2018 (arXiv 1805.00794)': 'Read on 2026-11-30: I1 fails, two items missing (fixed input length; "13 weight layers" does not match the described blocks)',
    'Yildirim et al., Comput. Biol. Med. 2018 (10.1016/j.compbiomed.2018.09.009)': 'As Kiranyaz et al.',
}


def channels(shape):
    return shape[-1] if len(shape) == 3 else shape[0]


def sent_bytes(shape, rule):
    """C1: per channel when every channel holds at least two elements, else one scale for the tensor (main);
    'per_channel' and 'per_tensor' are the two version 1 rules."""
    n, ch = math.prod(shape), channels(shape)
    if rule == 'per_channel' or (rule == 'main' and n//ch >= 2):
        return n + 2*ch
    return n + 2


def boundaries(spec, rule):
    shape, macs, weights, peak, idx, rows = spec['input'], 0, 0, 0, 0, []
    def row(name, sends=True):
        n = math.prod(shape)
        b = sent_bytes(shape, rule) if sends else 0
        return {'split': idx, 'boundary': name if sends else f'{name} (device-only)', 'shape': 'x'.join(map(str, shape)), 'elements': n,
                'sends': sends, 'bytes_sent': b, 'i1_frame_bytes': b + I1_HEADER if sends else 0,
                'ble_fragments': -(-(b + I1_HEADER)//FRAGMENT_DATA) if sends else 0, 'head_macs': macs,
                'head_weight_bytes_int8': weights, 'head_peak_ram_fp32_bytes': 4*peak + b, 'head_peak_ram_int8_bytes': peak + b}
    rows.append(row('input'))
    cuts = [u for u in spec['units'] if u[3]]
    for unit in spec['units']:
        shape, m, w, live = apply(unit, shape)
        macs, weights, peak = macs + m, weights + w, max(peak, live)
        if unit[3]:
            idx += 1
            rows.append(row(unit[0], sends=unit is not cuts[-1]))
    for r in rows:
        r['fits_ram_fp32'] = r['head_peak_ram_fp32_bytes'] <= RAM_BYTES
        r['fits_ram_int8'] = r['head_peak_ram_int8_bytes'] <= RAM_BYTES
        r['fits_flash_fp32'] = 4*r['head_weight_bytes_int8'] <= FLASH_BYTES
        r['fits_flash_int8'] = r['head_weight_bytes_int8'] <= FLASH_BYTES
        r['bytes_above_tc5_range'] = r['bytes_sent'] > TC5_RANGE_B[1]
    return rows


# ---------- energy ----------

def calibrate():
    week10 = {int(r['split']): r for r in csv.DictReader(io.StringIO(pinned(WEEK10).read_text(encoding='utf-8')))}
    tc5 = json.loads(pinned(TC5).read_text(encoding='utf-8'))['per_split']
    last_event = math.fsum(tc5[s]['E_after_marker_uJ_mean'] for s in tc5)/len(tc5)
    pts = [(tc5[s]['bytes'], tc5[s]['n_ev_mean']) for s in tc5]
    mb, mn = math.fsum(b for b, _ in pts)/len(pts), math.fsum(e for _, e in pts)/len(pts)
    slope = math.fsum((b - mb)*(e - mn) for b, e in pts)/math.fsum((b - mb)**2 for b, _ in pts)
    s0 = week10[0]
    return {'week10': week10,
            'burst_by_split': {int(s): (tc5[s]['bytes'], tc5[s]['E_burst_uJ_mean']) for s in tc5},
            'burst_points': sorted((tc5[s]['bytes'], tc5[s]['E_burst_uJ_mean']) for s in tc5),
            't_tx_points': sorted((int(week10[s]['bytes_payload']), float(week10[s]['t_tx_ms_mean'])) for s in range(10)),
            'burst_rule': f'E_tx = TC5 burst energy interpolated linearly in payload bytes between the 10 measured split means; '
                          f'below {TC5_RANGE_B[0]} B and above {TC5_RANGE_B[1]} B extended with {LOW_SLOPE} uJ/B (one event) and {HIGH_SLOPE} uJ/B (OLS burst)',
            'bytes_per_event': 1/slope,
            'E_wait_rest_intercept_uJ': E_WAIT_INTERCEPT - last_event, 'last_event_mean_uJ': last_event,
            'e_quant_nJ_per_element': 1000*float(s0['E_dev_uJ_mean'])/360, 't_quant_us_per_element': 1000*float(s0['t_dev_ms_mean'])/360,
            't_MAC_ns': 1e6*(float(week10[10]['t_dev_ms_mean']) - float(s0['t_dev_ms_mean']))/5258016,
            't_wait_minus_t_edge_ms': math.fsum(float(week10[s]['t_wait_ms_mean']) - float(week10[s]['t_edge_ms_mean']) for s in range(10))/10}


def interp(points, b, low_slope, high_slope):
    if b <= points[0][0]:
        return points[0][1] + low_slope*(b - points[0][0])
    if b >= points[-1][0]:
        return points[-1][1] + high_slope*(b - points[-1][0])
    for (b0, v0), (b1, v1) in zip(points, points[1:]):
        if b0 <= b <= b1:
            return v0 if b1 == b0 else v0 + (v1 - v0)*(b - b0)/(b1 - b0)
    raise SystemExit('interpolation range error')


def head(cal, r, factor, quant):
    """Head energy (uJ) and time (ms): MAC term (INT8 band divides the energy) plus the per-element quantization term."""
    e = E_MAC_NJ*r['head_macs']/1000/factor + (cal['e_quant_nJ_per_element']*r['elements']/1000 if quant else 0)
    t = cal['t_MAC_ns']*r['head_macs']/1e6 + (cal['t_quant_us_per_element']*r['elements']/1000 if quant else 0)
    return e, t


def offload(cal, payload_b, t_edge, e_dev, t_dev, burst=None):
    e_tx = interp(burst or cal['burst_points'], payload_b, LOW_SLOPE, HIGH_SLOPE)
    t_tx = interp(cal['t_tx_points'], payload_b, 0.0, INTERVAL_MS/cal['bytes_per_event'])
    t_wait = t_edge + cal['t_wait_minus_t_edge_ms']
    e_wait = cal['E_wait_rest_intercept_uJ'] + E_WAIT_SLOPE*t_wait
    return e_dev + e_tx + e_wait, t_dev + t_tx + t_wait


def per_inference(e_cycle, t_cycle, period):
    return e_cycle + P_CONN_MW*(max(period, t_cycle) - t_cycle)


def baselines_for(name, spec, rows, cal, codecs, probe):
    """Input baselines: the raw input (version 1, with its quantization term) and the compressed ones of C2 (no device
    cost). Each entry: name, payload bytes, whether the device pays the input quantization."""
    out = [{'baseline': 'raw', 'bytes': rows[0]['bytes_sent'], 'quant': True}]
    if spec.get('image_input'):
        for enc, st in codecs['stats'].items():
            out += [{'baseline': f'{enc}_mean', 'bytes': st['mean_B'], 'quant': False}, {'baseline': f'{enc}_p95', 'bytes': st['p95_B'], 'quant': False}]
    if name == 'C5':
        out += [{'baseline': 's0c_mean', 'bytes': probe['body_B_mean'] + 2, 'quant': False}, {'baseline': 's0c_p95', 'bytes': probe['body_B_p95'] + 2, 'quant': False}]
    return out


def headline_of(name, spec, codecs):
    if spec.get('image_input'):
        return f"{codecs['headline_encoder']}_mean"
    return 's0c_mean' if name == 'C5' else 'raw'


def analyse(name, spec, rows, cal, t_edges, bases):
    period = spec.get('period_ms', T_BEAT_MS)
    last, out = rows[-1], []
    for factor in (1, *INT8_FACTORS):
        s10 = per_inference(*head(cal, last, factor, quant=False), period)
        for t_edge in t_edges:
            te0 = t_edge[0] if isinstance(t_edge, dict) else t_edge
            base_e = {b['baseline']: per_inference(*offload(cal, b['bytes'], te0, *(head(cal, rows[0], factor, True) if b['quant'] else (0.0, 0.0))), period)
                      for b in bases}
            for r in rows[1:-1]:
                te = t_edge[r['split']] if isinstance(t_edge, dict) else t_edge
                e = per_inference(*offload(cal, r['bytes_sent'], te, *head(cal, r, factor, True)), period)
                for b in bases:
                    wins = e < base_e[b['baseline']] and e < s10
                    out.append({'model': name, 'split': r['split'], 'boundary': r['boundary'], 'head': 'FP32' if factor == 1 else f'INT8/{factor}',
                                't_edge_ms': 'measured' if isinstance(t_edge, dict) else t_edge, 'baseline': b['baseline'],
                                'split_bytes': r['bytes_sent'], 'baseline_bytes': b['bytes'], 'E_split_uJ': e,
                                'E_baseline_uJ': base_e[b['baseline']], 'E_device_only_uJ': s10, 'wins': wins,
                                'extrapolated_above': r['bytes_sent'] > TC5_RANGE_B[1] or b['bytes'] > TC5_RANGE_B[1],
                                'extrapolated_below': r['bytes_sent'] < TC5_RANGE_B[0] or b['bytes'] < TC5_RANGE_B[0],
                                'fits_ram_fp32': r['fits_ram_fp32'], 'fits_ram_int8': r['fits_ram_int8']})
    return out


def winners(regions, baseline, extra=lambda x: True):
    return sorted({(x['split'], x['boundary']) for x in regions if x['baseline'] == baseline and x['wins'] and extra(x)})


def c5_validation(rows, cal):
    out, w = [], cal['week10']
    for r in rows:
        s = r['split']
        measured = float(w[s]['E_cycle_uJ_mean'])
        if s == 10:
            pred, _ = head(cal, r, 1, quant=False)
            loo = pred
        else:
            te = float(w[s]['t_edge_ms_mean'])
            pred, _ = offload(cal, r['bytes_sent'], te, *head(cal, r, 1, True))
            rest = sorted(v for k, v in cal['burst_by_split'].items() if k != s)
            loo, _ = offload(cal, r['bytes_sent'], te, *head(cal, r, 1, True), burst=rest)
        out.append({'split': s, 'bytes': r['bytes_sent'], 'measured_E_cycle_uJ': measured, 'projected_E_cycle_uJ': pred,
                    'error_pct': 100*(pred - measured)/measured, 'projected_loo_E_cycle_uJ': loo, 'error_loo_pct': 100*(loo - measured)/measured})
    return out


# ---------- outputs ----------

def build():
    criteria = json.loads(pinned(CRITERIA).read_text(encoding='utf-8'))
    codecs = json.loads(pinned(IMAGE_CODECS).read_text(encoding='utf-8'))
    need(codecs['criteria']['sha256'] == CRITERIA[1], 'image codecs were made under other criteria')
    probe = json.loads(pinned(S0C_PROBE).read_text(encoding='utf-8'))['methods']['s0_rice_46']
    cal = calibrate()
    all_rows, regions, models, extrap = [], [], {}, {}
    for name, f in MODELS.items():
        spec = f()
        rule = spec.get('byte_rule', 'main')
        rows = boundaries(spec, rule)
        if name == 'C5':
            need([r['bytes_sent'] for r in rows] == [int(cal['week10'][s]['bytes_payload']) if s < 10 else 0 for s in range(11)],
                 'C5 bytes differ from the week 10 table')
            need(rows[-1]['head_weight_bytes_int8'] == 109653, 'C5 parameter count differs from the model (109,653)')
            t_edges = [{s: float(cal['week10'][s]['t_edge_ms_mean']) for s in range(10)}, *T_EDGE_BAND_MS]
        else:
            t_edges = list(T_EDGE_BAND_MS)
        bases = baselines_for(name, spec, rows, cal, codecs, probe)
        reg = analyse(name, spec, rows, cal, t_edges, bases)
        all_rows += [{'model': name, **r} for r in rows]
        regions += reg
        hl = headline_of(name, spec, codecs)
        m = {'task': spec['task'], 'source': spec['source'], 'assumption': spec.get('assumption'), 'input_note': spec.get('input_note'),
             'E3': spec.get('E3'), 'byte_rule': rule, 'period_ms': spec.get('period_ms', T_BEAT_MS),
             'splits': len(rows), 'total_macs': rows[-1]['head_macs'], 'weights_bytes_int8': rows[-1]['head_weight_bytes_int8'],
             'input_bytes_sent': rows[0]['bytes_sent'], 'min_bytes_sent_inner': min(r['bytes_sent'] for r in rows[1:-1]),
             'device_only_fits_ram_fp32': rows[-1]['fits_ram_fp32'], 'device_only_fits_flash_fp32': rows[-1]['fits_flash_fp32'],
             'device_only_fits_flash_int8': rows[-1]['fits_flash_int8'],
             'headline_baseline': hl,
             'winning_splits_by_baseline': {b['baseline']: [f'{s} ({n})' for s, n in winners(reg, b['baseline'])] for b in bases},
             'winning_splits_headline_head_fits_ram_fp32': [f'{s} ({n})' for s, n in winners(reg, hl, lambda x: x['fits_ram_fp32'])],
             'winning_splits_headline_head_fits_ram_int8': [f'{s} ({n})' for s, n in winners(reg, hl, lambda x: x['fits_ram_int8'])]}
        if name != 'C5':
            sens = {}
            for alt in ('per_channel', 'per_tensor'):
                alt_rows = boundaries(spec, alt)
                alt_bases = baselines_for(name, spec, alt_rows, cal, codecs, probe)
                alt_reg = analyse(name, spec, alt_rows, cal, t_edges, alt_bases)
                sens[alt] = {b: [f'{s} ({n})' for s, n in winners(alt_reg, b)] for b in sorted({'raw', hl})}
            m['sensitivity_byte_rule'] = sens
        win = [x for x in reg if x['wins']]
        extrap[name] = {'winning_combinations': len(win),
                        'of_which_extrapolated_above': sum(x['extrapolated_above'] for x in win),
                        'of_which_extrapolated_below': sum(x['extrapolated_below'] for x in win),
                        'by_baseline': {b['baseline']: {'payload_B': b['bytes'], 'combinations': sum(1 for x in win if x['baseline'] == b['baseline']),
                                                        'extrapolated_above': sum(1 for x in win if x['baseline'] == b['baseline'] and x['extrapolated_above']),
                                                        'splits': len(winners(reg, b['baseline'])),
                                                        'splits_only_with_extrapolation_above': len(set(winners(reg, b['baseline'])) - set(winners(reg, b['baseline'], lambda x: not x['extrapolated_above'])))}
                                        for b in bases}}
        models[name] = m
    val = c5_validation([r for r in all_rows if r['model'] == 'C5'], cal)
    summary = {'type': 'LAYER_COST_TABLE_V2', 'prepared_by': 'SV3', 'date': '2026-12-01', 'status': 'PROJECTION_WITH_BANDS_NOT_MEASUREMENT',
               'revision': REVISION,
               'criteria': {'path': CRITERIA[0], 'sha256': CRITERIA[1], 'id': criteria['id']},
               'inputs': {WEEK10[0]: WEEK10[1], TC5[0]: TC5[1], S0C_PROBE[0]: S0C_PROBE[1], IMAGE_CODECS[0]: IMAGE_CODECS[1]},
               'upstream_model_code_sha256': UPSTREAM, 'hannun_pdf_sha256_local': HANNUN_PDF_SHA,
               'radio_state': 'PHY 2M, interval 15 ms, latency 0, q = 0 (week 10); lab H5 numbers move to version 3',
               'constants': {'E_MAC_nJ_fp32_radio_on': E_MAC_NJ, 'INT8_factors': INT8_FACTORS, 'P_conn_mW': P_CONN_MW,
                             'E_wait_slope_uJ_per_ms': E_WAIT_SLOPE, 'E_wait_intercept_uJ': E_WAIT_INTERCEPT, 'T_period_ms_default': T_BEAT_MS,
                             'I1_header_B': I1_HEADER, 'fragment_data_B': FRAGMENT_DATA, 't_edge_band_ms': T_EDGE_BAND_MS, 'tc5_range_B': TC5_RANGE_B},
               'calibration': {k: v for k, v in cal.items() if k not in ('week10', 'burst_by_split')},
               'image_codecs': {'images': codecs['images'], 'stats': codecs['stats'], 'headline_encoder': codecs['headline_encoder']},
               's0c_probe': {'body_B_mean': probe['body_B_mean'], 'body_B_p95': probe['body_B_p95'], 'scale_B': 2, 'records': 'DS1 validation'},
               'notes': ['Version 1 notes hold: E_tx is the TC5 burst interpolated per payload; the last data event inside the E_wait intercept is removed; '
                         't_tx above 5,824 B is one 15 ms event per TC5 bytes-per-event; per-inference energy adds P_conn over the rest of the period',
                         'Compressed baselines (PNG, JPEG, S0c) cost 0 energy and 0 time on the device and drop the input quantization term; '
                         'the decoded-input accuracy is assumed unchanged; edge decoding is inside the t_edge band',
                         'The leave-one-out check removes only the TC5 burst point of the checked split; E_wait_rest (mean last event over all 10 splits), '
                         'the quantization term (from s0) and t_MAC (from s0 and s10) still use the week 10 data of every split',
                         '1.21 nJ per MAC is measured on the FP32 1-D convolutions of C5; depthwise convolutions, which dominate MobileNet, may cost a different amount per MAC',
                         'Hannun et al.: normalization after each residual add is costed as 1 MAC per element (criteria v2, I2); element-wise adds are not '
                         'counted for any model, as in version 1; one inference per 29.44 s input window'],
               'models': models, 'extrapolation': extrap, 'not_included': NOT_INCLUDED, 'c5_validation': val,
               'c5_validation_max_abs_error_pct': max(abs(v['error_pct']) for v in val),
               'c5_validation_loo_max_abs_error_pct': max(abs(v['error_loo_pct']) for v in val)}
    return all_rows, regions, summary


def to_csv(rows):
    out = io.StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    for r in rows:
        w.writerow({k: (f'{v:.6g}' if isinstance(v, float) else v) for k, v in r.items()})
    return out.getvalue()


def markdown(summary):
    short = lambda xs: ', '.join(x.split(' ')[0] for x in xs) or 'none'  # noqa: E731
    lines = ['| Model | Splits | Total MACs | Weights (B, INT8) | Input sent (B) | Smallest inner tensor (B) | Device-only fits 256 KB RAM / 1 MB flash (FP32) '
             '| Headline baseline | Winning splits vs raw | Winning splits vs headline | Of those, head fits 256 KB (FP32 / INT8) |',
             '|---|---|---|---|---|---|---|---|---|---|---|']
    for name, m in summary['models'].items():
        wb = m['winning_splits_by_baseline']
        lines.append(f"| {name} | {m['splits']} | {m['total_macs']:,} | {m['weights_bytes_int8']:,} | {m['input_bytes_sent']:,} | "
                     f"{m['min_bytes_sent_inner']:,} | {'yes' if m['device_only_fits_ram_fp32'] else 'no'} / {'yes' if m['device_only_fits_flash_fp32'] else 'no'} | "
                     f"{m['headline_baseline']} | {short(wb['raw'])} | {short(wb[m['headline_baseline']])} | "
                     f"{short(m['winning_splits_headline_head_fits_ram_fp32'])} / {short(m['winning_splits_headline_head_fits_ram_int8'])} |")
    lines += ['', '| Model | Baseline | Payload (B) | Winning splits | Winning combinations | Of those, extrapolated above 5,824 B | Splits that win only with extrapolation |',
              '|---|---|---|---|---|---|---|']
    for name, e in summary['extrapolation'].items():
        for b, v in e['by_baseline'].items():
            if len(e['by_baseline']) > 1 or v['combinations']:
                lines.append(f"| {name} | {b} | {v['payload_B']:,.0f} | {v['splits']} | {v['combinations']} | {v['extrapolated_above']} | {v['splits_only_with_extrapolation_above']} |")
    lines += ['', '| C5 split | Bytes | Measured E_cycle (uJ) | Projected (uJ) | Error (%) | Leave-one-out projected (uJ) | Leave-one-out error (%) |',
              '|---|---|---|---|---|---|---|']
    for v in summary['c5_validation']:
        lines.append(f"| {v['split']} | {v['bytes']} | {v['measured_E_cycle_uJ']:.1f} | {v['projected_E_cycle_uJ']:.1f} | {v['error_pct']:+.1f} | "
                     f"{v['projected_loo_E_cycle_uJ']:.1f} | {v['error_loo_pct']:+.1f} |")
    return '\n'.join(lines) + '\n'


def outputs():
    """Rows, regions, summary and the bytes of every output file."""
    rows, regions, summary = build()
    files = {'layers.csv': to_csv(rows), 'regions.csv': to_csv(regions), 'summary.json': json.dumps(summary, indent=1) + '\n',
             'table.md': markdown(summary)}
    blobs = {k: v.encode('utf-8') for k, v in files.items()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return rows, regions, summary, blobs


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    rows, regions, summary, blobs = outputs()
    out = ROOT/a.output if not a.output.is_absolute() else a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print(f'layer cost table v2 r1 check OK (Python {sys.version.split()[0]})')
        return
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f"written {len(rows)} boundaries, {len(regions)} region rows, C5 max |error| {summary['c5_validation_max_abs_error_pct']:.1f} %, "
          f"leave-one-out {summary['c5_validation_loo_max_abs_error_pct']:.1f} %")


if __name__ == '__main__':
    sys.exit(main())
