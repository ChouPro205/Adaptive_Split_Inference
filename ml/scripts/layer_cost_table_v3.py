"""Per-layer cost table, version 3 (break-even map after lab H5; criteria ml/configs/layer_cost_model_criteria_v3_r3.json).

A projection with bands, not a measurement. Models, shapes, MAC counts and byte rules are those of version 2 revision 1, whose
script is loaded unchanged (pinned by SHA-256). New in version 3: the I1 v2 frame length, 68 + 6 n beyond the payload; the
energy of sending and waiting above connection keeping from the H5 ECHO cells, per radio state and frame length (G5 protocol
v2, section 5.2); 14 radio states; INT8 heads at 2 and 3 cycles per MAC; head energy per state; the S0c encoding cost; the
break-even JPEG encoding cost in cycles per pixel. A split wins only when it costs less than the input baseline and less than
device-only with the radio off. Reads only tracked repository files; no MITDB, no DS2.

    python -I -B ml/scripts/layer_cost_table_v3.py --output ml/results/layer-cost-v3
    python -I -B ml/scripts/layer_cost_table_v3.py --output ml/results/layer-cost-v3 --check
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRITERIA = ('ml/configs/layer_cost_model_criteria_v3_r3.json', '0a59cddcf6693b233825a3d0c555421638f15cf35de7fbdbce4484ce419ac361')
V2_SCRIPT = ('ml/scripts/layer_cost_table_v2_r1.py', 'eab09ebe35d019a507df27f626233a36766293d8901b4a5aaacc6ca8b3f17c69')
H5 = 'results/week12/device/summary/summary-h5-20261203/'
WEEK10_JSON = 'results/week10/device/analysis/week10_analysis.json'
CODECS = 'ml/results/layer-cost-v2/image-codecs/image_codecs.json'
CODEC_C5 = 'results/week11/device/analysis/compression-20261120/codec_results.json'

LENGTHS = (64, 104, 112, 128, 130, 233, 256, 436, 512, 1024, 2048, 4096)
TEACHER7 = (64, 128, 256, 512, 1024, 2048, 4096)
E_MAC = 1.21                       # nJ per MAC, FP32, radio on, state base
CLOCK = 64.0                       # MHz
P_OFF = 25.4*5/1000                # mW
DELTA_W = 0.125                    # mW
KAPPAS = (2, 3)                    # cycles per MAC of the INT8 head rows
CPP_END = 200                      # cycles per pixel, illustration only
PIXELS = 96*96
FRAGMENT_DATA = 247 - 11
I1_MAX_FRAME, I1_MAX_CHANNELS = 6380, 64
HEADS = {'FP32': None, 'INT8 k=2': 2, 'INT8 k=3': 3}
WIN, CONN, JPEG, BOTH = 'win', 'depends_on_connection', 'depends_on_jpeg_cost', 'depends_on_both'
VARIANTS = ('tc5_level', 'sv1_payload_form', 'eps_for_split', 'eps_against_split', 'int8_no_quant')


def need(ok, msg):
    if not ok:
        raise SystemExit(f'layer cost table v3: {msg}')


def pinned(path, digest):
    b = (ROOT/path).read_bytes().replace(b'\r\n', b'\n')
    need(hashlib.sha256(b).hexdigest() == digest, f'{path} differs from the pinned SHA-256')
    return b


def load_v2():
    pinned(*V2_SCRIPT)
    spec = importlib.util.spec_from_file_location('layer_cost_table_v2_r1', ROOT/V2_SCRIPT[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v2 = load_v2()


def ols(xy):
    mx, my = math.fsum(x for x, _ in xy)/len(xy), math.fsum(y for _, y in xy)/len(xy)
    return math.fsum((x - mx)*(y - my) for x, y in xy)/math.fsum((x - mx)**2 for x, _ in xy)


def line(points, x, above=None):
    """Linear between neighbouring points; above the last one the last segment, or the slope given; below the first an error."""
    xs = sorted(points)
    need(x >= xs[0], f'frame of {x} B below the measured range')
    if x > xs[-1]:
        g = (points[xs[-1]] - points[xs[-2]])/(xs[-1] - xs[-2]) if above is None else above
        return points[xs[-1]] + g*(x - xs[-1])
    for lo, hi in zip(xs, xs[1:]):
        if x <= hi:
            return points[lo] + (points[hi] - points[lo])*(x - lo)/(hi - lo)


# ---------- calibration ----------

def calibrate():
    criteria = json.loads(pinned(*CRITERIA))
    pins = criteria['changes']['D2_radio_states']['pinned_inputs']
    text = {p: pinned(p, d).decode('utf-8') for p, d in pins.items()}
    table = lambda name: list(csv.DictReader(io.StringIO(text[H5 + name])))  # noqa: E731
    old = v2.calibrate()
    w10 = old['week10']
    fits, pconn = {r['state']: r for r in table('etx_fits.csv')}, {r['state']: r for r in table('p_conn.csv')}
    p_base = float(pconn['base']['P_conn_gross_mW'])
    r_off = float(w10[10]['E_dev_off_week9_uJ'])/float(w10[10]['E_dev_uJ_mean'])
    states = {}
    for name, f in fits.items():
        p, q = float(pconn[name]['P_conn_gross_mW']), pconn[name]
        states[name] = {'phy': q['phy'], 'interval_ms': float(q['interval_ms']), 'latency': int(q['latency']), 'P_conn': p,
                        'rho': 1 + (1 - r_off)*(p - p_base)/(p_base - P_OFF), 'beta_prime': float(f['beta_prime_uJ_per_B']),
                        'alpha_full': float(f['alpha_full_uJ']), 'beta_full': float(f['beta_full_uJ_per_B']), 'M': {}, 't_op': {}, 't_tx': {}}
    for r in table('echo_cells.csv'):
        if r['flags'] == '1':
            need(r['usable'] == 'True', f"ECHO cell {r['state']} {r['B']} B not usable")
            s, b = states[r['state']], int(r['B'])
            s['M'][b], s['t_op'][b], s['t_tx'][b] = float(r['E_op_marg_uJ_mean']), float(r['t_op_ms_mean']), float(r['t_tx_ms_mean'])
    need(len(states) == 14 and all(tuple(sorted(s['M'])) == LENGTHS for s in states.values()), 'ECHO cells: 14 states with 12 lengths expected')
    slope = {n: ols([(b, s['t_op'][b]) for b in TEACHER7]) for n, s in states.items()}
    for n, s in states.items():
        s['t_op_slope_above'] = max(slope[n], slope['base'])
        s['t_edge_extra_ms'] = s['latency']*s['interval_ms']
        need(s['P_conn'] > P_OFF, f'P_conn of {n} below P_off')
    sessions = json.loads(text[WEEK10_JSON])['w10_d4_alls']['P_conn_gross_mW_sessions']
    p10 = math.fsum(sessions.values())/len(sessions)
    s0c, codecs, c5 = json.loads(text[H5 + 'summary.json'])['s0c'], json.loads(text[CODECS]), json.loads(text[CODEC_C5])['methods']
    cal = {'criteria_id': criteria['id'], 'pins': pins, 'old': old, 'w10': w10, 'states': states, 'r_off': r_off, 'P_conn_w10': p10,
           'kappa_fp32': old['t_MAC_ns']*CLOCK/1000, 'e_quant': old['e_quant_nJ_per_element']/1000, 't_quant': old['t_quant_us_per_element']/1000,
           'E_s0c': s0c['E_encode_uJ']['mean'], 't_s0c': s0c['t_encode_ms']['mean'], 'codecs': codecs, 'c5_codecs': c5,
           'beta_ref': states['base']['beta_prime']}
    eps = {}
    for s in range(10):
        g = lambda k: float(w10[s][k])  # noqa: E731
        frame = int(g('bytes_payload')) + 68 + 6*int(g('channels'))
        eps[s] = g('E_tx_uJ_mean') + g('E_wait_uJ_mean') - p10*(g('t_tx_ms_mean') + g('t_wait_ms_mean')) - line(states['base']['M'], frame)
    return {**cal, 'eps': eps}


# ---------- boundaries and baselines ----------

def frames(rows):
    """Version 2 boundaries with the I1 v2 frame length F = b + 68 + 6 n (n scales of 2 B each)."""
    out = []
    for r in rows:
        r = {k: v for k, v in r.items() if k != 'bytes_above_tc5_range'}
        n = (r['bytes_sent'] - r['elements'])//2 if r['sends'] else 0
        r['i1_frame_bytes'] = r['bytes_sent'] + 68 + 6*n if r['sends'] else 0
        r['ble_fragments'] = -(-r['i1_frame_bytes']//FRAGMENT_DATA)
        out.append({**r, 'scales': n, 'echo_extrapolated': r['i1_frame_bytes'] > LENGTHS[-1],
                    'beyond_i1_profile': r['i1_frame_bytes'] > I1_MAX_FRAME or n > I1_MAX_CHANNELS})
    return out


def baselines(name, spec, rows, cal):
    raw = rows[0]
    out = [{'baseline': 'raw', 'b': raw['bytes_sent'], 'F': raw['i1_frame_bytes'], 'elements': raw['elements'], 'enc': None}]
    if spec.get('image_input'):
        for enc, st in cal['codecs']['stats'].items():
            out += [{'baseline': f'{enc}_{k}', 'b': st[f'{k}_B'], 'F': st[f'{k}_B'] + 74, 'elements': 0, 'enc': 'jpeg' if enc.startswith('jpeg') else None}
                    for k in ('mean', 'p95')]
    if name == 'C5':
        m = cal['c5_codecs']['s0_rice_46']
        out += [{'baseline': f's0c_{k}', 'b': m[f'body_B_{k}'] + 2, 'F': m[f'body_B_{k}'] + 76, 'elements': 0, 'enc': 's0c'} for k in ('mean', 'p95')]
    return out


def headline(name, spec, cal):
    if spec.get('image_input'):
        return f"{cal['codecs']['headline_encoder']}_mean"
    return 's0c_mean' if name == 'C5' else 'raw'


def t_edges(name, cal):
    band = [(f'{t}', t, None) for t in v2.T_EDGE_BAND_MS]
    if name != 'C5':
        return band
    return [('measured', {s: float(cal['w10'][s]['t_edge_ms_mean']) for s in range(10)}, cal['eps'])] + band


# ---------- energy (uJ, ms, mW) ----------

def e_mac(cal, kappa):
    return E_MAC if kappa is None else E_MAC*kappa/cal['kappa_fp32']


def t_mac(cal, kappa):
    """ms per MAC."""
    return (cal['kappa_fp32'] if kappa is None else kappa)/CLOCK/1000


def head(cal, st, macs, elements, kappa, quant=True):
    e = st['rho']*e_mac(cal, kappa)*macs/1000 + (cal['e_quant']*elements if quant else 0)
    return e, t_mac(cal, kappa)*macs + (cal['t_quant']*elements if quant else 0)


def device_only(cal, st, macs, kappa, period):
    """Whole network on the device: with the radio off (baseline of the win rule) and with the connection kept."""
    t = t_mac(cal, kappa)*macs
    rest, e = max(period, t) - t, e_mac(cal, kappa)*macs/1000
    return cal['r_off']*e + P_OFF*rest, st['rho']*e + st['P_conn']*rest, t


def link(cal, st, b, frame, t_edge, eps, variant='main', role='split'):
    """X (uJ above connection keeping) and the time from the start of sending to the parsed result."""
    if variant in ('tc5_level', 'sv1_payload_form'):
        old, ref = cal['old'], cal['states']['base']
        e_tx = (v2.interp(old['burst_points'], b, v2.LOW_SLOPE, v2.HIGH_SLOPE) + st['alpha_full'] - ref['alpha_full']
                + (st['beta_full'] - ref['beta_full'])*(frame if variant == 'tc5_level' else b))
        t_tx = v2.interp(old['t_tx_points'], b, 0.0, v2.INTERVAL_MS/old['bytes_per_event']) + line(st['t_tx'], frame) - line(ref['t_tx'], frame)
        t_wait = t_edge + old['t_wait_minus_t_edge_ms']
        return e_tx + old['E_wait_rest_intercept_uJ'] + v2.E_WAIT_SLOPE*t_wait - st['P_conn']*(t_tx + t_wait), t_tx + t_wait
    x = line(st['M'], frame)
    if eps is not None:
        x += eps
    else:
        x += DELTA_W*t_edge
        if variant in ('eps_for_split', 'eps_against_split'):
            x += (min if (role == 'split') == (variant == 'eps_for_split') else max)(cal['eps'].values())
    return x, line(st['t_op'], frame, st['t_op_slope_above']) + st['t_edge_extra_ms'] + t_edge


def cycle(st, e_head, t_head, e_enc, t_enc, x, t_link, period):
    t = t_head + t_enc + t_link
    return e_head + e_enc + x + st['P_conn']*(max(period, t) - t_head - t_enc), t > period


def jpeg_cost(cal, st, cpp):
    """Encoding energy (uJ) and time (ms) of one 96 x 96 image at cpp cycles per pixel, at the power of the FP32 head."""
    return cpp*PIXELS*E_MAC*st['rho']/cal['kappa_fp32']/1000, cpp*PIXELS/CLOCK/1000


def baseline_energy(cal, st, b, te, eps, period, cpp=0, variant='main', quant=True):
    e_h, t_h = (cal['e_quant']*b['elements'], cal['t_quant']*b['elements']) if quant else (0.0, 0.0)
    e_e, t_e = {'jpeg': jpeg_cost(cal, st, cpp), 's0c': (cal['E_s0c'], cal['t_s0c']), None: (0.0, 0.0)}[b['enc']]
    x, t_link = link(cal, st, b['b'], b['F'], te, eps, variant, 'baseline')
    return cycle(st, e_h, t_h, e_e, t_e, x, t_link, period)


def label(e, e0, e_end, off, conn):
    """Label of one split against one baseline: e0 at encoding cost 0, e_end at the illustrative JPEG cost (= e0 otherwise)."""
    if e < e0 and e < off:
        return WIN
    if e < e0 and e < conn:
        return CONN
    if e < e_end and e < off:
        return JPEG
    return BOTH if e < e_end and e < conn else ''


def project(cal, name, spec, rows, variant='main', keep=None):
    """Split rows, baseline rows and labelled combinations of one model. keep: names of the baselines to use."""
    period, last = spec.get('period_ms', v2.T_BEAT_MS), rows[-1]
    bases = [b for b in baselines(name, spec, rows, cal) if keep is None or b['baseline'] in keep]
    splits, base_rows, combos = [], [], []
    for sname, st in cal['states'].items():
        for hname, kappa in HEADS.items():
            quant = not (variant == 'int8_no_quant' and kappa is not None)
            off, conn, t_dev = device_only(cal, st, last['head_macs'], kappa, period)
            for tname, te, eps in t_edges(name, cal):
                at = {'model': name, 'state': sname, 'head': hname, 't_edge_ms': tname}
                te0, eps0 = (te[0], eps[0]) if eps else (te, None)
                energies = []
                for b in bases:
                    e0, x0 = baseline_energy(cal, st, b, te0, eps0, period, 0, variant, quant)
                    e1, x1 = baseline_energy(cal, st, b, te0, eps0, period, CPP_END, variant, quant) if b['enc'] == 'jpeg' else (e0, x0)
                    energies.append((b, e0, e1))
                    base_rows.append({**at, 'baseline': b['baseline'], 'payload_B': b['b'], 'frame_B': b['F'], 'E_uJ': e0,
                                      'E_uJ_at_200_cycles_per_pixel': e1 if b['enc'] == 'jpeg' else '', 'echo_extrapolated': b['F'] > LENGTHS[-1],
                                      'exceeds_period': x0, 'exceeds_period_at_200': x1 if b['enc'] == 'jpeg' else ''})
                for r in rows[1:-1]:
                    s = r['split']
                    x, t_link = link(cal, st, r['bytes_sent'], r['i1_frame_bytes'], te[s] if eps else te, eps[s] if eps else None, variant, 'split')
                    e_h, t_h = head(cal, st, r['head_macs'], r['elements'], kappa, quant)
                    e, over = cycle(st, e_h, t_h, 0.0, 0.0, x, t_link, period)
                    fits = r['fits_ram_fp32'] if kappa is None else r['fits_ram_int8']
                    splits.append({**at, 'split': s, 'boundary': r['boundary'], 'frame_B': r['i1_frame_bytes'], 'E_split_uJ': e, 'E_head_uJ': e_h,
                                   'X_link_uJ': x, 'E_device_only_radio_off_uJ': off, 'E_device_only_connected_uJ': conn, 'head_fits_ram': fits,
                                   'echo_extrapolated': r['echo_extrapolated'], 'beyond_i1_profile': r['beyond_i1_profile'], 'exceeds_period': over,
                                   'device_only_exceeds_period': t_dev > period})
                    for b, e0, e1 in energies:
                        lab = label(e, e0, e1, off, conn)
                        if lab:
                            combos.append({**at, 'split': s, 'boundary': r['boundary'], 'baseline': b['baseline'], 'label': lab, 'E_split_uJ': e, 'E_baseline_uJ': e0,
                                           'E_device_only_radio_off_uJ': off, 'E_device_only_connected_uJ': conn, 'head_fits_ram': fits,
                                           'extrapolated': r['echo_extrapolated'] or b['F'] > LENGTHS[-1]})
    return splits, base_rows, combos


# ---------- D3: axis of the sending energy per byte ----------

def interval(e, f, e_base, f_base, e_dev, beta_ref):
    """Open interval of beta >= 0 where E_s < E_baseline and E_s < e_dev, or None."""
    lo, hi = 0.0, beta_ref + (e_dev - e)/f
    if f == f_base:
        if not e < e_base:
            return None
    else:
        x = beta_ref + (e_base - e)/(f - f_base)
        lo, hi = (max(lo, x), hi) if f < f_base else (lo, min(hi, x))
    return (lo, hi) if lo < hi else None


def union(parts):
    out = []
    for lo, hi in sorted(parts):
        if out and lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return out


def beta_axis(cal, name, hl, splits, base_rows, bases):
    """Winning intervals at c_ref for the raw and the headline baseline, and the splits that win at the beta of each state."""
    out, places, ref = [], [], cal['beta_ref']
    frame = {b['baseline']: b['F'] for b in bases}
    for (h, t) in dict.fromkeys((x['head'], x['t_edge_ms']) for x in splits):
        own = [x for x in splits if x['state'] == 'base' and x['head'] == h and x['t_edge_ms'] == t]
        for b in dict.fromkeys(('raw', hl)):
            row = next(x for x in base_rows if x['state'] == 'base' and x['head'] == h and x['t_edge_ms'] == t and x['baseline'] == b)
            for cpp, e_base in ((0, row['E_uJ']), (CPP_END, row['E_uJ_at_200_cycles_per_pixel'])):
                if e_base == '':
                    continue
                iv = {(kind, x['split']): interval(x['E_split_uJ'], x['frame_B'], e_base, frame[b], x[key], ref)
                      for x in own for kind, key in (('off', 'E_device_only_radio_off_uJ'), ('conn', 'E_device_only_connected_uJ'))}
                fit = {x['split'] for x in own if x['head_fits_ram']}
                got = {s: v for (k, s), v in iv.items() if k == 'off' and v}
                first = min(got.items(), key=lambda kv: (kv[1][0], kv[0])) if got else None
                mac = e_mac(cal, HEADS[h])/1000
                conn = union(v for (k, _), v in iv.items() if k == 'conn' and v)
                fmt = lambda u: '; '.join(f'{lo:.6g}-{hi:.6g}' for lo, hi in u) or 'none'  # noqa: E731
                out.append({'model': name, 'head': h, 't_edge_ms': t, 'baseline': b, 'jpeg_cycles_per_pixel': cpp if row['E_uJ_at_200_cycles_per_pixel'] != '' else '',
                            'beta_star_uJ_per_B': first[1][0] if first else '', 'beta_star_split': first[0] if first else '',
                            'beta_star_mac_per_B': first[1][0]/mac if first else '', 'winning_beta': fmt(union(got.values())),
                            'winning_beta_head_fits_ram': fmt(union(v for s, v in got.items() if s in fit)),
                            'winning_mac_per_B': fmt([(lo/mac, hi/mac) for lo, hi in union(got.values())]),
                            'winning_beta_against_connected_device_only': fmt(conn)})
                if cpp == 0:
                    for c, st in cal['states'].items():
                        places.append({'model': name, 'head': h, 't_edge_ms': t, 'baseline': b, 'state': c,
                                       'axis': sorted(s for s, (lo, hi) in got.items() if lo < st['beta_prime'] < hi)})
    return out, places


# ---------- D4: break-even JPEG encoding cost ----------

def jpeg_thresholds(cal, name, splits, base_rows):
    out = []
    groups = {}
    for x in splits:
        groups.setdefault((x['state'], x['head'], x['t_edge_ms']), []).append(x)
    for b in base_rows:
        if not b['baseline'].startswith('jpeg'):
            continue
        st, own = cal['states'][b['state']], groups[(b['state'], b['head'], b['t_edge_ms'])]
        net = PIXELS*(E_MAC*st['rho']/cal['kappa_fp32'] - st['P_conn']/CLOCK)/1000   # uJ per cycle per pixel
        for ram in (False, True):
            pool = [x for x in own if x['head_fits_ram'] or not ram]
            row = {'model': name, 'state': b['state'], 'head': b['head'], 't_edge_ms': b['t_edge_ms'], 'baseline': b['baseline'], 'head_must_fit_ram': ram}
            for kind, ok in (('', lambda x: x['E_split_uJ'] < x['E_device_only_radio_off_uJ']),
                             ('connection_only_', lambda x: x['E_device_only_radio_off_uJ'] <= x['E_split_uJ'] < x['E_device_only_connected_uJ'])):
                best = min((x for x in pool if ok(x)), key=lambda x: (x['E_split_uJ'], x['split']), default=None)
                gap = best['E_split_uJ'] - b['E_uJ'] if best else None
                cpp = gap/net if best else None
                row |= {f'{kind}split': best['split'] if best else 'none', f'{kind}boundary': best['boundary'] if best else 'none',
                        f'{kind}X_uJ': gap if best else 'none', f'{kind}X_cycles_per_pixel': cpp if best else 'none'}
                if not kind:
                    e, t = jpeg_cost(cal, st, cpp) if best else (0, 0)
                    period = v2.T_BEAT_MS
                    row['encoding_ms_at_threshold'] = t if best else 'none'
                    row['period_exceeded_at_threshold'] = bool(best) and t > period
            out.append(row)
    return out


def threshold_range(jpeg):
    """Smallest and largest X_cpp over the states and the t_edge band; states without a value are named."""
    out = []
    for key in dict.fromkeys((x['model'], x['head'], x['baseline'], x['head_must_fit_ram']) for x in jpeg):
        own = [x for x in jpeg if (x['model'], x['head'], x['baseline'], x['head_must_fit_ram']) == key]
        val = [x['X_cycles_per_pixel'] for x in own if x['X_cycles_per_pixel'] != 'none']
        with_value = {x['state'] for x in own if x['X_cycles_per_pixel'] != 'none'}
        out.append({**dict(zip(('model', 'head', 'baseline', 'head_must_fit_ram'), key)), 'smallest': min(val) if val else 'none', 'largest': max(val) if val else 'none',
                    'states_without_a_split_below_device_only': [s for s in dict.fromkeys(x['state'] for x in own) if s not in with_value]})
    return out


# ---------- D5 checks, D8 ----------

def checks(cal, rows):
    old = {r['split']: r for r in v2.c5_validation(v2.boundaries(v2.c5(), 'per_channel'), cal['old'])}
    base, out = cal['states']['base'], []
    for r in rows:
        s, w = r['split'], cal['w10'][r['split']]
        g = lambda k: float(w[k])  # noqa: E731
        e_h, _ = head(cal, base, r['head_macs'], r['elements'], None, quant=s < 10)
        e = e_h + (line(base['M'], r['i1_frame_bytes']) + base['P_conn']*(g('t_tx_ms_mean') + g('t_wait_ms_mean')) if s < 10 else 0)
        m = g('E_cycle_uJ_mean')
        out.append({'split': s, 'frame_B': r['i1_frame_bytes'], 'measured_E_cycle_uJ': m, 'model_E_cycle_uJ': e, 'error_pct': 100*(e - m)/m,
                    'version2_error_pct': old[s]['error_pct'], 'E_ctrl_not_modelled_uJ': m - g('E_dev_uJ_mean') - (g('E_tx_uJ_mean') + g('E_wait_uJ_mean') if s < 10 else 0),
                    'eps_uJ': cal['eps'].get(s, '')})
    loo = {}
    for c, st in cal['states'].items():
        errs = []
        for f in LENGTHS[1:-1]:
            p = line({k: v for k, v in st['M'].items() if k != f}, f)
            errs.append({'frame_B': f, 'measured_uJ': st['M'][f], 'error_uJ': p - st['M'][f], 'error_pct': 100*(p - st['M'][f])/st['M'][f]})
        w = max(errs, key=lambda x: abs(x['error_pct']))
        loo[c] = {'max_abs_error_pct': abs(w['error_pct']), 'at_frame_B': w['frame_B'], 'error_uJ_there': w['error_uJ'],
                  'max_abs_error_uJ': max(abs(x['error_uJ']) for x in errs), 'points': errs}
    return out, loo


def kappa_star(cal, name, spec, rows):
    """Cycles per MAC at which device-only costs the same as sending the input (period not exceeded)."""
    period, macs, hl = spec.get('period_ms', v2.T_BEAT_MS), rows[-1]['head_macs'], headline(name, spec, cal)
    bases = {b['baseline']: b for b in baselines(name, spec, rows, cal)}
    use = [('raw', bases['raw'], 0)]
    if hl != 'raw':
        use.append((hl, bases[hl], 0))
    if bases[hl]['enc'] == 'jpeg':
        use.append((f'{hl} at {CPP_END} cycles per pixel', bases[hl], CPP_END))
    if name == 'C5':
        body = cal['c5_codecs']['s0_rice']['body_B_mean']
        use.append(('s0_rice_mean (encoding cost not measured, taken as 0)', {'baseline': 's0_rice_mean', 'b': body + 2, 'F': body + 76, 'elements': 0, 'enc': None}, 0))
    out = []
    for c, st in cal['states'].items():
        for tname, te, eps in t_edges(name, cal):
            te0, eps0 = (te[0], eps[0]) if eps else (te, None)
            for bname, b, cpp in use:
                e, _ = baseline_energy(cal, st, b, te0, eps0, period, cpp)
                row = {'model': name, 'state': c, 't_edge_ms': tname, 'baseline': bname, 'E_baseline_uJ': e}
                for kind, scale, p in (('radio_off', cal['r_off'], P_OFF), ('connected', st['rho'], st['P_conn'])):
                    k = (e - p*period)/(macs*(scale*E_MAC/cal['kappa_fp32'] - p/CLOCK)/1000)
                    row |= {f'kappa_star_{kind}': k, f'exceeds_period_{kind}': k*macs/CLOCK/1000 > period}
                out.append(row)
    return out


# ---------- outputs ----------

def tally(combos, *keys):
    c = Counter(tuple(x[k] for k in keys) for x in combos)
    return [{**dict(zip(keys, k)), 'combinations': n} for k, n in sorted(c.items(), key=lambda kv: tuple(map(str, kv[0])))]


def build():
    cal = calibrate()
    layers, splits, bases_all, combos, axis, places, jpeg, kstar, models, sens = [], [], [], [], [], [], [], [], {}, []
    for name, f in v2.MODELS.items():
        spec = f()
        rule = spec.get('byte_rule', 'main')
        rows, hl = frames(v2.boundaries(spec, rule)), headline(name, spec, cal)
        bases = baselines(name, spec, rows, cal)
        sp, ba, co = project(cal, name, spec, rows)
        layers += [{'model': name, **r} for r in rows]
        ax, pl = beta_axis(cal, name, hl, sp, ba, bases)
        won = {}
        for x in co:
            if x['label'] == WIN:
                won.setdefault((x['head'], x['t_edge_ms'], x['baseline'], x['state']), []).append(x['split'])
        for p in pl:
            p['projection'] = sorted(won.get((p['head'], p['t_edge_ms'], p['baseline'], p['state']), []))
        if spec.get('image_input'):
            jpeg += jpeg_thresholds(cal, name, sp, ba)
        kstar += kappa_star(cal, name, spec, rows)
        main = {(x['state'], x['head'], x['t_edge_ms'], x['split'], x['baseline']): x['label'] for x in co}
        runs = [(v, rows, None) for v in VARIANTS]
        if name != 'C5':
            runs += [(f'byte_rule_{r}', frames(v2.boundaries(spec, r)), {'raw', hl}) for r in ('per_channel', 'per_tensor')]
        for v, vr, keep in runs:
            _, _, alt = project(cal, name, spec, vr, v if v in VARIANTS else 'main', keep)
            alt = {(x['state'], x['head'], x['t_edge_ms'], x['split'], x['baseline']): x['label'] for x in alt}
            for k in sorted(set(main) | set(alt), key=str):
                a, b = main.get(k, 'no win'), alt.get(k, 'no win')
                if a != b and (keep is None or k[4] in keep):
                    sens.append({'sensitivity': v, 'model': name, 'state': k[0], 'head': k[1], 't_edge_ms': k[2], 'split': k[3], 'baseline': k[4], 'main': a, 'changed_to': b,
                                 'headline': k[4] == hl})
        models[name] = {'task': spec['task'], 'source': spec['source'], 'assumption': spec.get('assumption'), 'input_note': spec.get('input_note'), 'E3': spec.get('E3'),
                        'byte_rule': rule, 'period_ms': spec.get('period_ms', v2.T_BEAT_MS), 'splits': len(rows), 'total_macs': rows[-1]['head_macs'],
                        'input_frame_B': rows[0]['i1_frame_bytes'], 'device_only_fits_ram_fp32': rows[-1]['fits_ram_fp32'], 'device_only_fits_ram_int8': rows[-1]['fits_ram_int8'],
                        'device_only_fits_flash_fp32': rows[-1]['fits_flash_fp32'], 'device_only_fits_flash_int8': rows[-1]['fits_flash_int8'],
                        'headline_baseline': hl, 'combinations_per_baseline': (len(rows) - 2)*len(HEADS)*len(t_edges(name, cal))*len(cal['states']),
                        'wins_headline': tally([x for x in co if x['label'] == WIN and x['baseline'] == hl], 'state', 'head', 'split'),
                        'labels_headline': tally([x for x in co if x['baseline'] == hl], 'label')}
        splits += sp
        bases_all += ba
        combos += co
        axis += ax
        places += pl
    c5_check, loo = checks(cal, [r for r in layers if r['model'] == 'C5'])
    _, old_regions, _, _ = v2.outputs()
    hl_of = {n: m['headline_baseline'] for n, m in models.items()}
    head_co = [x for x in combos if x['baseline'] == hl_of[x['model']]]
    disagree = [p for p in places if p['axis'] != p['projection']]
    summary = {
        'type': 'LAYER_COST_TABLE_V3', 'prepared_by': 'SV3', 'date': '2026-12-25', 'status': 'PROJECTION_WITH_BANDS_NOT_MEASUREMENT',
        'criteria': {'path': CRITERIA[0], 'sha256': CRITERIA[1], 'id': cal['criteria_id']},
        'models_and_byte_rules_from': {'path': V2_SCRIPT[0], 'sha256': V2_SCRIPT[1]}, 'inputs': cal['pins'],
        'win_rule': 'E(split) < E(input baseline at encoding cost 0 for JPEG) and E(split) < E(device-only, radio off)',
        'labels': {WIN: 'both conditions hold', CONN: 'beats the baseline and only the device-only form that keeps the connection; not a win',
                   JPEG: 'beats device-only with the radio off, and JPEG only when encoding costs 200 cycles per pixel; not a win', BOTH: 'needs both; not a win'},
        'constants': {'E_MAC_nJ_fp32': E_MAC, 'kappa_fp32': cal['kappa_fp32'], 'kappa_int8_rows': KAPPAS, 'r_off': cal['r_off'], 'P_off_mW': P_OFF, 'delta_w_mW': DELTA_W,
                      'P_conn_week10_mW': cal['P_conn_w10'], 'beta_ref_uJ_per_B': cal['beta_ref'], 'e_quant_uJ_per_element': cal['e_quant'], 't_quant_ms_per_element': cal['t_quant'],
                      'E_enc_s0c_uJ': cal['E_s0c'], 't_enc_s0c_ms': cal['t_s0c'], 't_edge_band_ms': v2.T_EDGE_BAND_MS, 'clock_MHz': CLOCK, 'image_pixels': PIXELS},
        'states': {n: {**{k: s[k] for k in ('phy', 'interval_ms', 'latency', 'P_conn', 'rho', 'beta_prime', 't_op_slope_above')},
                       'mac_per_B_fp32': 1000*s['beta_prime']/E_MAC, 'mac_per_B_int8': [1000*s['beta_prime']/e_mac(cal, k) for k in KAPPAS]} for n, s in cal['states'].items()},
        'eps_uJ': {f's{s}': e for s, e in cal['eps'].items()},
        'models': models, 'not_included': {k: v for k, v in v2.NOT_INCLUDED.items()},
        'not_included_status': 'No PDF of Kiranyaz 2016, Acharya 2017 or Yildirim 2018 received by 2026-12-25: full text not accessible.',
        'labels_all_baselines': tally(combos, 'model', 'baseline', 'label'),
        'headline_wins_by_state': {c: {'wins': sum(x['label'] == WIN and x['state'] == c for x in head_co),
                                       'wins_extrapolated': sum(x['label'] == WIN and x['extrapolated'] and x['state'] == c for x in head_co),
                                       **{l: sum(x['label'] == l and x['state'] == c for x in head_co) for l in (CONN, JPEG, BOTH)}} for c in cal['states']},
        'all_wins_by_state': {c: {'wins': sum(x['label'] == WIN and x['state'] == c for x in combos),
                                  'wins_extrapolated': sum(x['label'] == WIN and x['extrapolated'] and x['state'] == c for x in combos)} for c in cal['states']},
        'headline_wins': {'main': sum(x['label'] == WIN for x in head_co),
                          **{v: sum((x['changed_to'] == WIN) - (x['main'] == WIN) for x in sens if x['headline'] and x['sensitivity'] == v) + sum(x['label'] == WIN for x in head_co)
                             for v in (*VARIANTS, 'byte_rule_per_channel', 'byte_rule_per_tensor')}},
        'jpeg_threshold_range_cycles_per_pixel': threshold_range(jpeg),
        'sensitivity_changes': tally(sens, 'sensitivity', 'model', 'baseline', 'main', 'changed_to'),
        'version2_at_c_ref': tally([x for x in old_regions if x['wins']], 'model', 'baseline', 'head'),
        'axis_against_projection': {'compared': len(places), 'different_split_sets': len(disagree), 'rows': disagree},
        'c5_check': c5_check, 'c5_check_max_abs_error_pct': max(abs(x['error_pct']) for x in c5_check),
        'interpolation_check': loo,
        'notes': ['Every value is a projection; only C5 with the FP32 head at the measured t_edge in state base uses measured link energy (week 10)',
                  '1.21 nJ per MAC is measured on the FP32 1-D convolutions of C5; depthwise convolutions may cost a different amount per MAC',
                  'INT8 heads at 2 and 3 cycles per MAC are a band, not measured; the measured s10 INT8 value of SV1 is added next to it when it exists',
                  'Accuracy on decoded JPEG images is not measured; camera, PNG encoding and edge decoding outside the t_edge band are not included',
                  'E_ctrl of the C5 cycle (4 to 6 uJ) is not modelled']}
    tables = {'layers.csv': layers, 'splits.csv': splits, 'baselines.csv': bases_all, 'labelled.csv': combos, 'beta_axis.csv': axis, 'jpeg_threshold.csv': jpeg,
              'kappa_star.csv': kstar, 'sensitivity.csv': sens}
    return summary, tables


def markdown(summary, tables):
    s, L = summary, []
    states = list(s['states'])

    def table(head_row, body):
        L.append('| ' + ' | '.join(head_row) + ' |')
        L.append('|' + '---|'*len(head_row))
        L.extend('| ' + ' | '.join(map(str, r)) + ' |' for r in body)
        L.append('')
    L += ['Projection with bands, not a measurement. Win: cheaper than the input baseline and than device-only with the radio off.', '', '## Headline baseline, all states, heads and t_edge values', '']
    lab = lambda m, l: sum(x['combinations'] for x in s['models'][m]['labels_headline'] if x['label'] == l)  # noqa: E731
    table(['Model', 'Splits', 'Total MACs', 'Input frame (B)', 'Headline baseline', 'Combinations', 'Wins', 'Only with the connection kept', 'Only if JPEG costs 200 cycles per pixel', 'Needs both'],
          [[n, m['splits'], f"{m['total_macs']:,}", f"{m['input_frame_B']:,}", m['headline_baseline'], m['combinations_per_baseline'], lab(n, WIN), lab(n, CONN), lab(n, JPEG), lab(n, BOTH)]
           for n, m in s['models'].items()])
    L += ['## Radio states', '']
    table(['State', 'PHY', 'Interval (ms)', 'Latency', 'P_conn (mW)', 'beta (uJ/B)', 'MAC per byte, FP32', 'MAC per byte, INT8 k=2 / k=3', 'Headline wins (extrapolated)', 'All wins (extrapolated)'],
          [[c, v['phy'], v['interval_ms'], v['latency'], f"{v['P_conn']:.3f}", f"{v['beta_prime']:.3f}", f"{v['mac_per_B_fp32']:.0f}", ' / '.join(f'{x:.0f}' for x in v['mac_per_B_int8']),
            f"{s['headline_wins_by_state'][c]['wins']} ({s['headline_wins_by_state'][c]['wins_extrapolated']})", f"{s['all_wins_by_state'][c]['wins']} ({s['all_wins_by_state'][c]['wins_extrapolated']})"]
           for c, v in s['states'].items()])
    L += ['## Break-even JPEG encoding cost, JPEG 75 at the mean payload (cycles per pixel; smallest over the t_edge band, all splits)', '']
    names = list(dict.fromkeys(x['model'] for x in tables['jpeg_threshold.csv']))
    pick = {}
    for x in tables['jpeg_threshold.csv']:
        if x['baseline'] == 'jpeg75_mean' and not x['head_must_fit_ram'] and x['X_cycles_per_pixel'] != 'none':
            k = (x['model'], x['head'], x['state'])
            if k not in pick or x['X_cycles_per_pixel'] < pick[k]['X_cycles_per_pixel']:
                pick[k] = x
    table(['State'] + [f'{n.replace("MLPerfTiny-", "")}, {h}' for n in names for h in HEADS],
          [[c] + [(f"{pick[n, h, c]['X_cycles_per_pixel']:.0f} (s{pick[n, h, c]['split']})" if (n, h, c) in pick else 'none') for n in names for h in HEADS] for c in states])
    L += ['## Break-even JPEG encoding cost over the 14 states and the t_edge band (cycles per pixel)', '']
    num = lambda x: x if x == 'none' else f'{x:.0f}'  # noqa: E731
    table(['Model', 'Head', 'Baseline', 'Head must fit 256 KB RAM', 'Smallest', 'Largest', 'States where no split beats device-only'],
          [[x['model'].replace('MLPerfTiny-', ''), x['head'], x['baseline'], 'yes' if x['head_must_fit_ram'] else 'no', num(x['smallest']), num(x['largest']),
            ', '.join(x['states_without_a_split_below_device_only']) or '-'] for x in s['jpeg_threshold_range_cycles_per_pixel']])
    L += ['## Wins against the headline baseline by sensitivity row', '']
    table(['Row', 'Wins'], [[k, v] for k, v in s['headline_wins'].items()])
    L += ['## Break-even cycles per MAC of device-only with the radio off (t_edge 7.4 ms; C5 at the measured t_edge)', '']
    ks = {(x['model'], x['state'], x['t_edge_ms'], x['baseline']): x for x in tables['kappa_star.csv']}
    cols = [(n, b) for n, m in s['models'].items() for b in dict.fromkeys(('raw', m['headline_baseline']))]
    val = lambda x: f"{x['kappa_star_radio_off']:.2f}" + ('*' if x['exceeds_period_radio_off'] else '')  # noqa: E731
    table(['State'] + [f'{n.replace("MLPerfTiny-", "")}, {b}' for n, b in cols], [[c] + [val(ks[n, c, 'measured' if n == 'C5' else '7.4', b]) for n, b in cols] for c in states])
    L += ['\\* the head time exceeds the period at that value.', '', '## Check on the C5 cycle at c_ref (eps = 0)', '']
    table(['Split', 'Frame (B)', 'Measured (uJ)', 'Model (uJ)', 'Error (%)', 'Version 2 error (%)', 'E_ctrl, not modelled (uJ)'],
          [[x['split'], x['frame_B'], f"{x['measured_E_cycle_uJ']:.1f}", f"{x['model_E_cycle_uJ']:.1f}", f"{x['error_pct']:+.1f}", f"{x['version2_error_pct']:+.1f}", f"{x['E_ctrl_not_modelled_uJ']:.1f}"] for x in s['c5_check']])
    L += ['## Leave-one-out check of the ECHO interpolation', '']
    table(['State', 'Largest error (%)', 'At frame (B)', 'Error there (uJ)', 'Largest error (uJ)'],
          [[c, f"{v['max_abs_error_pct']:.1f}", v['at_frame_B'], f"{v['error_uJ_there']:+.1f}", f"{v['max_abs_error_uJ']:.1f}"] for c, v in s['interpolation_check'].items()])
    return '\n'.join(L).rstrip('\n') + '\n'


def to_csv(rows):
    out = io.StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    for r in rows:
        w.writerow({k: (f'{v:.6g}' if isinstance(v, float) else v) for k, v in r.items()})
    return out.getvalue()


def outputs():
    summary, tables = build()
    files = {k: to_csv(v) for k, v in tables.items()} | {'summary.json': json.dumps(summary, indent=1) + '\n', 'table.md': markdown(summary, tables)}
    blobs = {k: v.encode('utf-8') for k, v in files.items()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{hashlib.sha256(b).hexdigest()} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    return summary, tables, blobs


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    summary, tables, blobs = outputs()
    out = a.output if a.output.is_absolute() else ROOT/a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print(f'layer cost table v3 check OK (Python {sys.version.split()[0]})')
        return
    need(not out.exists(), 'the output folder exists')
    out.mkdir(parents=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    print(f"written {len(tables['splits.csv'])} split rows, {len(tables['labelled.csv'])} labelled combinations, C5 check max |error| {summary['c5_check_max_abs_error_pct']:.1f} %")


if __name__ == '__main__':
    sys.exit(main())
