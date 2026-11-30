"""Per-layer cost table, version 1 (break-even map; guidance weeks 11-24, 5.3b; criteria ml/configs/layer_cost_model_criteria_v1.json).

A projection with bands, not a measurement. For every split boundary of every included model: bytes sent (INT8 plus one
FP16 scale per channel), I1 frame and BLE fragments, cumulative head MACs and weights, peak head RAM, and the projected
energy per inference of split inference against offloading the input and running the whole model on the device, at
PHY 2M, interval 15 ms, latency 0, empty edge queue (week 10 conditions). For C5 the same formulas are compared with
the 11 measured cycle energies of week 10. Reads only tracked repository files; no MITDB, no DS2.

    python -I -B ml/scripts/layer_cost_table_v1.py --output ml/results/layer-cost-v1
    python -I -B ml/scripts/layer_cost_table_v1.py --output ml/results/layer-cost-v1 --check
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
CRITERIA = ('ml/configs/layer_cost_model_criteria_v1.json', '026543dc967092593ece2a6c8157ddf858b0271975058a269d11c2700cb23c18')
WEEK10 = ('results/week10/device/analysis/table_iii_week10.csv', 'b43f94bc7002a59fea9758d385602d8150c97697645f4e125d7862be9a128384')
TC5 = ('results/week11/device/tc5_etx-20261127/summary.json', '4953e5694d416ae6215164d6fe15029b9dff9037aaaf116c89e6f671044ddbec')
UPSTREAM = {  # Read on 2026-11-30 from raw.githubusercontent.com/mlcommons/tiny/master/benchmark/<path>; SHA-256 of the bytes read.
    'training/keyword_spotting/keras_model.py': '0e0a1309cd179b5c235beb31c63c168ac74196fa378de0ed8aba7197826c697d',
    'training/visual_wake_words/vww_model.py': '4d2889b23701c723536279cb77ea1c9ef92a437d61c1ea331028e2b0a1e3c652',
    'training/image_classification/keras_model.py': '52a7564de25828abba7aa4aa785f1355513ad86079bad1ef9f26167073791f45',
    'training/anomaly_detection/keras_model.py': '261eb19019522a0aed6bde1a9528165e0cb69395625b4073544a30878b8563a4',
}

# Measured constants (week 10 unless stated); every one is listed in the summary.
E_MAC_NJ = 1.21          # FP32 head energy per MAC with radio on (guidance 5.3b)
INT8_FACTORS = (2, 4)    # INT8 head cheaper by 2 to 4 times (guidance 5.3b), applied to the MAC term and to S10
P_CONN_MW = 1.58         # Connection keeping at 15 ms, latency 0
E_WAIT_SLOPE = 1.70      # uJ per ms of waiting
E_WAIT_INTERCEPT = 115.0
T_BEAT_MS = 800.0        # One ECG beat at 75 beats per minute; also the period used for the other models
INTERVAL_MS = 15.0
I1_HEADER = 74           # contracts/i1_device_edge_packet_v2.md
FRAGMENT_DATA = 247 - 11  # contracts/i1_ble_binding_v1.md: ATT_MTU - 3 - 8
RAM_BYTES = 256*1024
FLASH_BYTES = 1024*1024
T_EDGE_BAND_MS = (7.4, 99.5)  # Measured C5 tail times, week 10 (min s9, max s1); band for models without a measurement


def need(ok, msg):
    if not ok:
        raise SystemExit(f'layer cost table: {msg}')


def pinned(path_sha):
    path, digest = path_sha
    got = hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
    need(got == digest, f'{path} differs from the pinned SHA-256')
    return ROOT/path


# ---------- model description ----------
# A model is a list of units. Each unit: (name, kind, params, cut). A split boundary follows every unit with cut=True.
# Shapes: 1-D as (C, L); 2-D as (H, W, C); vectors as (C,). Kinds: conv1d, pool1d, conv2d, dw2d, avgpool2d, flatten, fc,
# res2d (ResNet basic block), ir2d (MobileNetV2 inverted residual).

def same(n, stride):
    return -(-n//stride)


def apply(unit, shape):
    """Output shape, MACs, weights and the largest in+out activation (elements) inside the unit."""
    name, kind, p, _ = unit
    if kind == 'conv1d':
        c, l = shape
        lo = same(l, p.get('stride', 1))
        return (p['out'], lo), p['out']*c*p['k']*lo, p['out']*c*p['k'] + p['out'], c*l + p['out']*lo
    if kind == 'pool1d':
        c, l = shape
        lo = (l - p['k'])//p['stride'] + 1
        return (c, lo), 0, 0, c*l + c*lo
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
    if kind == 'res2d':  # conv kxk stride s, conv kxk, shortcut 1x1 stride s when shape changes, add
        h, w, c = shape
        s, f = p['stride'], p['out']
        ho, wo = same(h, s), same(w, s)
        macs = f*c*9*ho*wo + f*f*9*ho*wo + (f*c*ho*wo if (s != 1 or c != f) else 0)
        weights = f*c*9 + f + f*f*9 + f + ((f*c + f) if (s != 1 or c != f) else 0)
        live = h*w*c + max(h*w*c + ho*wo*f, 2*ho*wo*f)  # block input kept for the shortcut
        return (ho, wo, f), macs, weights, live
    if kind == 'ir2d':  # 1x1 expand (t > 1), 3x3 depthwise stride s, 1x1 project, add when s = 1 and c = out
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
    """ml/src/mitdb_baseline_model.py: 8 Conv1d k5 pad 2, ReLU, MaxPool 2 after every second, FC 1408-32-5.
    Boundaries reproduce the 11 project split points s0-s10 (week3_sv2_common.CUTS)."""
    u = []
    for i, ch in enumerate((16, 16, 32, 32, 48, 48, 64, 64), start=1):
        u.append(C(f'conv{i}', 'conv1d', cut=(i % 2 == 1), out=ch, k=5))
        if i % 2 == 0:
            u.append(C(f'pool{i//2}', 'pool1d', k=2, stride=2))
    u += [C('flatten', 'flatten', cut=False), C('fc1', 'fc', out=32), C('fc2', 'fc', out=5)]
    return {'input': (1, 360), 'units': u, 'source': 'ml/src/mitdb_baseline_model.py', 'task': 'ECG beat, 5 AAMI classes'}


def ds_cnn():
    """MLPerf Tiny KWS ds_cnn: input 49 x 10 x 1 (1 s, 30 ms window, 20 ms stride, 10 MFCC), Conv 64 (10,4) s2 same,
    4 x (DW 3x3 + PW 64), AveragePooling (24, 5), Dense 12. BN and ReLU are folded."""
    u = [C('conv', 'conv2d', out=64, kh=10, kw=4, stride=2)]
    for i in range(1, 5):
        u += [C(f'dw{i}', 'dw2d', k=3), C(f'pw{i}', 'conv2d', out=64, kh=1, kw=1)]
    u += [C('avgpool', 'avgpool2d', pool=(24, 5)), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=12)]
    return {'input': (49, 10, 1), 'units': u, 'source': 'mlcommons/tiny training/keyword_spotting/keras_model.py', 'task': 'keyword spotting, 12 classes'}


def vww_mobilenet_v1():
    """MLPerf Tiny VWW: MobileNetV1 alpha 0.25, input 96 x 96 x 3, Conv 8 s2, 13 DW-PW pairs, global average pool, Dense 2."""
    u = [C('conv', 'conv2d', out=8, kh=3, kw=3, stride=2)]
    plan = [(1, 16), (2, 32), (1, 32), (2, 64), (1, 64), (2, 128)] + [(1, 128)]*5 + [(2, 256), (1, 256)]
    for i, (s, f) in enumerate(plan, start=1):
        u += [C(f'dw{i}', 'dw2d', k=3, stride=s), C(f'pw{i}', 'conv2d', out=f, kh=1, kw=1)]
    u += [C('avgpool', 'avgpool2d'), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=2)]
    return {'input': (96, 96, 3), 'units': u, 'source': 'mlcommons/tiny training/visual_wake_words/vww_model.py', 'task': 'visual wake words, 2 classes'}


def resnet8():
    """MLPerf Tiny IC: resnet_v1_eembc with conv_filters=26 as called by the official train.py (master, 2026-11-30):
    Conv 26 3x3, three residual stacks (26 s1, 52 s2, 104 s2), global average pool, Dense 10."""
    u = [C('conv', 'conv2d', out=26, kh=3, kw=3), C('block1', 'res2d', out=26, stride=1), C('block2', 'res2d', out=52, stride=2),
         C('block3', 'res2d', out=104, stride=2), C('avgpool', 'avgpool2d'), C('flatten', 'flatten', cut=False), C('fc', 'fc', out=10)]
    return {'input': (32, 32, 3), 'units': u, 'source': 'mlcommons/tiny training/image_classification/keras_model.py',
            'task': 'CIFAR-10, 10 classes', 'assumption': 'conv_filters = 26 from the official train.py; the v1.0 paper describes 16'}


def fc_autoencoder():
    """MLPerf Tiny AD: Dense autoencoder 640-128x4-8-128x4-640 (5 frames x 128 mel bins, baseline.yaml)."""
    u = [C(f'fc{i}', 'fc', out=o) for i, o in enumerate((128, 128, 128, 128, 8, 128, 128, 128, 128, 640), start=1)]
    return {'input': (640,), 'units': u, 'source': 'mlcommons/tiny training/anomaly_detection/keras_model.py', 'task': 'anomaly detection (reconstruction)'}


def mobilenet_v2_035():
    """Sandler et al. 2018, Table 2, width 0.35 (channels rounded to multiples of 8, last conv kept at 1280), input 96 x 96 x 3,
    ImageNet head (1000). Split points at block outputs only."""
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
    return {'input': (96, 96, 3), 'units': u, 'source': 'Sandler et al., CVPR 2018, Table 2', 'task': 'ImageNet, 1000 classes'}


MODELS = {'C5': c5, 'MLPerfTiny-KWS-DSCNN': ds_cnn, 'MLPerfTiny-VWW-MobileNetV1-0.25': vww_mobilenet_v1,
          'MLPerfTiny-IC-ResNet8': resnet8, 'MLPerfTiny-AD-FC-AE': fc_autoencoder, 'MobileNetV2-0.35-96': mobilenet_v2_035}
NOT_INCLUDED = {
    'Kiranyaz et al., IEEE TBME 2016 (10.1109/TBME.2015.2468589)': 'Full text not accessible on 2026-11-30 (no open version found); not read',
    'Acharya et al., Comput. Biol. Med. 2017 (10.1016/j.compbiomed.2017.08.022)': 'Full text not accessible on 2026-11-30; not read',
    'Kachuee et al., IEEE ICHI 2018 (arXiv 1805.00794)': 'Read: I1 fails, two items missing (fixed input length not stated; "13 weight layers" does not match five residual blocks, two FC 32 and softmax with a first-block skip from one channel)',
    'Yildirim et al., Comput. Biol. Med. 2018 (10.1016/j.compbiomed.2018.09.009)': 'Full text not accessible on 2026-11-30; not read',
    'Hannun et al., Nat. Med. 2019 (10.1038/s41591-018-0268-3)': 'Paper not readable on 2026-11-30 (Europe PMC 503); the official code (github awni/ecg) takes variable-length input, so I2 cannot be checked without the paper',
}


def channels(shape):
    return shape[-1] if len(shape) == 3 else shape[0]


def boundaries(spec, per_tensor_scale=False):
    """Rows for the input boundary and every unit with cut=True. Main rule: one FP16 scale per channel (as C5);
    sensitivity rule: one FP16 scale per tensor."""
    shape, macs, weights, peak, idx, rows = spec['input'], 0, 0, 0, 0, []
    def row(name):
        n = math.prod(shape)
        b = n + 2*(1 if per_tensor_scale else channels(shape))
        return {'split': idx, 'boundary': name, 'shape': 'x'.join(map(str, shape)), 'elements': n, 'bytes_sent': b,
                'i1_frame_bytes': b + I1_HEADER, 'ble_fragments': -(-(b + I1_HEADER)//FRAGMENT_DATA), 'head_macs': macs,
                'head_weight_bytes_int8': weights, 'head_peak_ram_fp32_bytes': 4*peak + b, 'head_peak_ram_int8_bytes': peak + b}
    rows.append(row('input'))
    for unit in spec['units']:
        shape, m, w, live = apply(unit, shape)
        macs, weights, peak = macs + m, weights + w, max(peak, live)
        if unit[3]:
            idx += 1
            rows.append(row(unit[0]))
    for r in rows:
        r['fits_ram_fp32'] = r['head_peak_ram_fp32_bytes'] <= RAM_BYTES
        r['fits_flash_fp32'] = 4*r['head_weight_bytes_int8'] <= FLASH_BYTES
    return rows


# ---------- energy ----------

def calibrate():
    week10 = {int(r['split']): r for r in csv.DictReader(pinned(WEEK10).open(encoding='utf-8'))}
    tc5 = json.loads(pinned(TC5).read_text(encoding='utf-8'))['per_split']
    pts = [(tc5[s]['bytes'], tc5[s]['n_ev_mean']) for s in tc5]
    n = len(pts)
    mb, mn = sum(b for b, _ in pts)/n, sum(e for _, e in pts)/n
    slope = sum((b - mb)*(e - mn) for b, e in pts)/sum((b - mb)**2 for b, _ in pts)
    single = min(e for b, e in pts if b <= 362)
    last_event = sum(tc5[s]['E_after_marker_uJ_mean'] for s in tc5)/n
    s0 = week10[0]
    burst = sorted((tc5[s]['bytes'], tc5[s]['E_burst_uJ_mean']) for s in tc5)
    ttx = sorted((int(week10[s]['bytes_payload']), float(week10[s]['t_tx_ms_mean'])) for s in range(10))
    return {'week10': week10, 'burst_points': burst, 't_tx_points': ttx,
            'burst_rule': 'E_tx = TC5 burst energy interpolated linearly in payload bytes between the 10 measured split means; '
                          'below 96 B and above 5824 B extended with the TC5 slopes 0.026 uJ/B (one event) and 0.236 uJ/B (OLS burst)',
            'n_ev': {'slope_per_B': slope, 'intercept': mn - slope*mb, 'floor_single_event': single, 'fit_bytes_range': [min(b for b, _ in pts), max(b for b, _ in pts)]},
            'bytes_per_event': 1/slope,
            'E_wait_rest_intercept_uJ': E_WAIT_INTERCEPT - last_event, 'last_event_mean_uJ': last_event,
            'e_quant_nJ_per_element': 1000*float(s0['E_dev_uJ_mean'])/360, 't_quant_us_per_element': 1000*float(s0['t_dev_ms_mean'])/360,
            't_MAC_ns': 1e6*(float(week10[10]['t_dev_ms_mean']) - float(s0['t_dev_ms_mean']))/5258016,
            't_wait_minus_t_edge_ms': sum(float(week10[s]['t_wait_ms_mean']) - float(week10[s]['t_edge_ms_mean']) for s in range(10))/10}


def n_events(cal, b):
    e = cal['n_ev']
    return max(e['floor_single_event'], e['intercept'] + e['slope_per_B']*b)


def interp(points, b, low_slope, high_slope):
    """Linear interpolation through measured (bytes, value) means; outside the range, extend with the given slopes."""
    if b <= points[0][0]:
        return points[0][1] + low_slope*(b - points[0][0])
    if b >= points[-1][0]:
        return points[-1][1] + high_slope*(b - points[-1][0])
    for (b0, v0), (b1, v1) in zip(points, points[1:]):
        if b0 <= b <= b1:
            return v0 if b1 == b0 else v0 + (v1 - v0)*(b - b0)/(b1 - b0)
    raise SystemExit('interpolation range error')


def cycle(cal, r, t_edge, factor=1, offload=True):
    """Projected cycle energy (uJ) and time (ms) of one inference that ends at boundary r; factor > 1 is the INT8 band."""
    e_dev = E_MAC_NJ*r['head_macs']/1000/factor + (cal['e_quant_nJ_per_element']*r['elements']/1000 if offload else 0)
    t_dev = cal['t_MAC_ns']*r['head_macs']/1e6 + (cal['t_quant_us_per_element']*r['elements']/1000 if offload else 0)
    if not offload:
        return e_dev, t_dev
    e_tx = interp(cal['burst_points'], r['bytes_sent'], 0.026, 0.236)
    t_tx = interp(cal['t_tx_points'], r['bytes_sent'], 0.0, INTERVAL_MS/cal['bytes_per_event'])
    t_wait = t_edge + cal['t_wait_minus_t_edge_ms']
    e_wait = cal['E_wait_rest_intercept_uJ'] + E_WAIT_SLOPE*t_wait
    return e_dev + e_tx + e_wait, t_dev + t_tx + t_wait


def per_inference(e_cycle, t_cycle):
    period = max(T_BEAT_MS, t_cycle)
    return e_cycle + P_CONN_MW*(period - t_cycle)


def analyse(name, rows, cal, t_edges):
    last = rows[-1]
    out = []
    for factor in (1, *INT8_FACTORS):
        e10, t10 = cycle(cal, last, 0, factor, offload=False)
        s10 = per_inference(e10, t10)
        for t_edge in t_edges:
            e0 = per_inference(*cycle(cal, rows[0], t_edge if not isinstance(t_edge, dict) else t_edge[0], factor))
            for r in rows[1:-1]:
                te = t_edge if not isinstance(t_edge, dict) else t_edge[r['split']]
                e = per_inference(*cycle(cal, r, te, factor))
                out.append({'model': name, 'split': r['split'], 'boundary': r['boundary'], 'head': 'FP32' if factor == 1 else f'INT8/{factor}',
                            't_edge_ms': 'measured' if isinstance(t_edge, dict) else t_edge, 'E_split_uJ': e, 'E_offload_input_uJ': e0,
                            'E_device_only_uJ': s10, 'wins': e < e0 and e < s10, 'fits_ram_fp32': r['fits_ram_fp32']})
    return out


def c5_validation(rows, cal):
    out = []
    w = cal['week10']
    for r in rows:
        s = r['split']
        measured = float(w[s]['E_cycle_uJ_mean'])
        if s == 10:
            pred, _ = cycle(cal, r, 0, offload=False)
        else:
            pred, _ = cycle(cal, r, float(w[s]['t_edge_ms_mean']))
        out.append({'split': s, 'bytes': r['bytes_sent'], 'measured_E_cycle_uJ': measured, 'projected_E_cycle_uJ': pred,
                    'error_pct': 100*(pred - measured)/measured})
    return out


# ---------- outputs ----------

def build():
    criteria = json.loads(pinned(CRITERIA).read_text(encoding='utf-8'))
    cal = calibrate()
    all_rows, regions, summary_models = [], [], {}
    for name, f in MODELS.items():
        spec = f()
        rows = boundaries(spec)
        if name == 'C5':
            need([r['bytes_sent'] for r in rows] == [int(cal['week10'][s]['bytes_payload']) if s < 10 else 15 for s in range(11)],
                 'C5 bytes differ from the week 10 table')
            need(rows[-1]['head_weight_bytes_int8'] == 109653, 'C5 parameter count differs from the model (109,653)')
            measured = {s: float(cal['week10'][s]['t_edge_ms_mean']) for s in range(10)}
            reg = analyse(name, rows, cal, [measured, *T_EDGE_BAND_MS])
        else:
            reg = analyse(name, rows, cal, list(T_EDGE_BAND_MS))
        for r in rows:
            all_rows.append({'model': name, **r})
        regions += reg
        winners = sorted({(x['split'], x['boundary']) for x in reg if x['wins']})
        winners_ram = sorted({(x['split'], x['boundary']) for x in reg if x['wins'] and x['fits_ram_fp32']})
        alt_rows = boundaries(spec, per_tensor_scale=True)
        alt = analyse(name, alt_rows, cal, [measured, *T_EDGE_BAND_MS] if name == 'C5' else list(T_EDGE_BAND_MS))
        winners_alt = sorted({(x['split'], x['boundary']) for x in alt if x['wins']})
        summary_models[name] = {'task': spec['task'], 'source': spec['source'], 'assumption': spec.get('assumption'),
                                'splits_with_region_head_fits_ram_fp32': [f'{s} ({b})' for s, b in winners_ram],
                                'sensitivity_one_scale_per_tensor_splits_with_region': [f'{s} ({b})' for s, b in winners_alt],
                                'splits': len(rows), 'total_macs': rows[-1]['head_macs'], 'weights_bytes_int8': rows[-1]['head_weight_bytes_int8'],
                                'input_bytes_sent': rows[0]['bytes_sent'], 'min_bytes_sent_inner': min(r['bytes_sent'] for r in rows[1:-1]),
                                'splits_with_region': [f'{s} ({b})' for s, b in winners],
                                'device_only_fits_ram_fp32': rows[-1]['fits_ram_fp32'], 'device_only_fits_flash_fp32': rows[-1]['fits_flash_fp32']}
    val = c5_validation([r for r in all_rows if r['model'] == 'C5'], cal)
    summary = {'type': 'LAYER_COST_TABLE_V1', 'prepared_by': 'SV3', 'date': '2026-11-30', 'status': 'PROJECTION_WITH_BANDS_NOT_MEASUREMENT',
               'criteria': {'path': CRITERIA[0], 'sha256': CRITERIA[1], 'id': criteria['id']},
               'inputs': {WEEK10[0]: WEEK10[1], TC5[0]: TC5[1]}, 'upstream_model_code_sha256': UPSTREAM,
               'radio_state': 'PHY 2M, interval 15 ms, latency 0, q = 0 (week 10)',
               'constants': {'E_MAC_nJ_fp32_radio_on': E_MAC_NJ, 'INT8_factors': INT8_FACTORS, 'P_conn_mW': P_CONN_MW,
                             'E_wait_slope_uJ_per_ms': E_WAIT_SLOPE, 'E_wait_intercept_uJ': E_WAIT_INTERCEPT, 'T_period_ms': T_BEAT_MS,
                             'I1_header_B': I1_HEADER, 'fragment_data_B': FRAGMENT_DATA, 't_edge_band_ms': T_EDGE_BAND_MS},
               'calibration': {k: v for k, v in cal.items() if k != 'week10'},
               'notes': ['E_tx is the TC5 connection-event burst (interpolated per payload, see calibration.burst_rule); the last data event '
                         'inside the E_wait intercept is removed (E_wait_rest). For C5 the E_tx part of the validation is therefore not '
                         'independent of the data it is checked against; E_dev and E_wait are',
                         't_tx is interpolated from the week 10 marker times; above 5824 B one event (15 ms) per TC5 bytes-per-event',
                         'E_dev adds a per-element quantization term taken from C5 s0 (the only split without MACs) to the 1.21 nJ/MAC term',
                         'Event counts above 5824 B are extrapolated from the TC5 fit; values beyond that range are flagged in the CSV',
                         'Per-inference energy adds P_conn over the rest of the period; the period is 800 ms or the cycle if longer',
                         'Other models use the measured C5 tail-time band for t_edge; no DPU latency was measured for them'],
               'models': summary_models, 'not_included': NOT_INCLUDED, 'c5_validation': val,
               'c5_validation_max_abs_error_pct': max(abs(v['error_pct']) for v in val)}
    return all_rows, regions, summary


def to_csv(rows):
    out = io.StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    for r in rows:
        w.writerow({k: (f'{v:.6g}' if isinstance(v, float) else v) for k, v in r.items()})
    return out.getvalue()


def markdown(summary, regions):
    lines = ['| Model | Splits | Total MACs | Weights (B, INT8) | Input sent (B) | Smallest inner tensor (B) | Device-only fits 256 KB (FP32) '
             '| Splits with a winning region | Of those, head fits 256 KB (FP32) | Sensitivity: one scale per tensor |',
             '|---|---|---|---|---|---|---|---|---|---|']
    short = lambda xs: ', '.join(x.split(' ')[0] for x in xs) or 'none'  # noqa: E731
    for name, m in summary['models'].items():
        lines.append(f"| {name} | {m['splits']} | {m['total_macs']:,} | {m['weights_bytes_int8']:,} | {m['input_bytes_sent']:,} | "
                     f"{m['min_bytes_sent_inner']:,} | {'yes' if m['device_only_fits_ram_fp32'] else 'no'} | {short(m['splits_with_region'])} | "
                     f"{short(m['splits_with_region_head_fits_ram_fp32'])} | {short(m['sensitivity_one_scale_per_tensor_splits_with_region'])} |")
    lines += ['', '| C5 split | Bytes | Measured E_cycle (uJ) | Projected (uJ) | Error (%) |', '|---|---|---|---|---|']
    for v in summary['c5_validation']:
        lines.append(f"| {v['split']} | {v['bytes']} | {v['measured_E_cycle_uJ']:.1f} | {v['projected_E_cycle_uJ']:.1f} | {v['error_pct']:+.1f} |")
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    rows, regions, summary = build()
    for r in rows:
        r['events_extrapolated'] = r['bytes_sent'] > 5824
    files = {'layers.csv': to_csv(rows), 'regions.csv': to_csv(regions), 'summary.json': json.dumps(summary, indent=1) + '\n',
             'table.md': markdown(summary, regions)}
    blobs = {k: v.encode('utf-8') for k, v in files.items()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    out = ROOT/a.output if not a.output.is_absolute() else a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print('layer cost table check OK')
        return
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f"written {len(rows)} boundaries, C5 max |error| {summary['c5_validation_max_abs_error_pct']:.1f} %")


if __name__ == '__main__':
    sys.exit(main())
