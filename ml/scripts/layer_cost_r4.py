"""Post hoc rule r4 of the per-layer cost table: device-only is a comparator only when a form of the whole network fits.

Criteria ml/configs/layer_cost_model_criteria_v3_r4.json, written after the version 3 table was seen; r3 stays the main rule.
Energies, models, frames and radio states are those of version 3, whose script is loaded unchanged (pinned by SHA-256). A
projection with bands, not a measurement. Reads only tracked repository files; no MITDB, no DS2.

    python -I -B ml/scripts/layer_cost_r4.py --output ml/results/layer-cost-v3-r4-posthoc
    python -I -B ml/scripts/layer_cost_r4.py --output ml/results/layer-cost-v3-r4-posthoc --check
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRITERIA = ('ml/configs/layer_cost_model_criteria_v3_r4.json', 'd36839e779e4e45ef71664cf9a58a706fc5fe75c48da49e618b89f68a8014b75')
TABLE_SCRIPT = ('ml/scripts/layer_cost_table_v3.py', 'c7b7a000413604dbf98252a0bf05bbe9892bedfdfcc3ea9c7012d2bab4769448')
WIN, NEAR = 'win', 'within_interpolation_error'
FP32 = {'name': 'FP32', 'kappa': None, 'copy': False}


def need(ok, msg):
    if not ok:
        raise SystemExit(f'layer cost r4: {msg}')


def pinned(path, digest):
    b = (ROOT/path).read_bytes().replace(b'\r\n', b'\n')
    need(hashlib.sha256(b).hexdigest() == digest, f'{path} differs from the pinned SHA-256')
    return b


def load_table():
    pinned(*TABLE_SCRIPT)
    spec = importlib.util.spec_from_file_location('layer_cost_table_v3', ROOT/TABLE_SCRIPT[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v3 = load_table()
v2 = v3.v2


# ---------- memory ----------

def convolutions(unit, shape):
    """(INT8 weight bytes, output channels) of every convolution inside a unit; bias, multiplier and shift are not in the bytes."""
    _, kind, p, _ = unit
    c = shape[-1] if len(shape) == 3 else shape[0]
    f = p.get('out')
    if kind == 'conv1d':
        return [(f*c*p['k'], f)]
    if kind == 'preres1d':
        return [(f*c*p['k'], f), (f*f*p['k'], f)]
    if kind == 'conv2d':
        return [(f*c*p['kh']*p['kw'], f)]
    if kind == 'dw2d':
        return [(c*p['k']**2, c)]
    if kind == 'res2d':
        return [(f*c*9, f), (f*f*9, f)] + ([(f*c, f)] if p['stride'] != 1 or c != f else [])
    if kind == 'ir2d':
        e = c*p['t']
        return ([(c*e, e)] if p['t'] != 1 else []) + [(e*9, e), (e*f, f)]
    need(kind in ('pool1d', 'avgpool2d', 'flatten', 'fc', 'tdfc', 'bn1d'), f'unknown unit kind {kind}')
    return []


def copy_buffers(spec):
    """Per boundary, the RAM buffer for the parameters of the largest convolution of the head: weights + 12 B per output channel."""
    shape, largest, out = spec['input'], 0, [0]
    for unit in spec['units']:
        largest = max([largest] + [w + 12*n for w, n in convolutions(unit, shape)])
        shape = v2.apply(unit, shape)[0]
        if unit[3]:
            out.append(largest)
    return out


def fits(row, form, limits):
    """Whether the head up to this boundary (the whole network at the last one) fits flash and RAM in this form."""
    number = 'fp32' if form['kappa'] is None else 'int8'
    flash = row['head_weight_bytes_int8']*(4 if number == 'fp32' else 1)
    ram = row[f'head_peak_ram_{number}_bytes'] + (row['copy_buffer_bytes'] if form['copy'] else 0)
    return flash <= limits['flash_bytes'] and ram <= limits['ram_bytes']


# ---------- the rule ----------

def int8_forms(setting):
    return [{'name': f"INT8 {f['kappa']} cycles per MAC, {f['parameters']}", 'kappa': f['kappa'], 'copy': f['parameters'] == 'ram_copy'}
            for f in setting['forms']]


def margin(e, other):
    return 100*(1 - e/other)


def verdict(e, e_base, e_dev, error_pct):
    """win, within_interpolation_error or ''. e_dev is None without a device-only comparator."""
    if not (e < e_base and (e_dev is None or e < e_dev)):
        return ''
    smallest = min(margin(e, x) for x in (e_base, e_dev) if x is not None)
    return WIN if smallest > error_pct else NEAR


def split_energy(cal, st, r, kappa, te, eps, period):
    s = r['split']
    x, t_link = v3.link(cal, st, r['bytes_sent'], r['i1_frame_bytes'], te[s] if eps else te, eps[s] if eps else None)
    e_h, t_h = v3.head(cal, st, r['head_macs'], r['elements'], kappa)
    return v3.cycle(st, e_h, t_h, 0.0, 0.0, x, t_link, period)


def evaluate(cal, name, spec, rows, setting, limits, errors):
    """Rows of one model at one INT8 setting: comparators, cheaper splits with their label, r3 wins, JPEG thresholds."""
    period, last = spec.get('period_ms', v2.T_BEAT_MS), rows[-1]
    int8 = int8_forms(setting)
    whole = [f for f in [FP32] + int8 if fits(last, f, limits)]
    bases, found, r3_wins, comparators, thresholds = v3.baselines(name, spec, rows, cal), [], [], [], []
    for state, st in cal['states'].items():
        cost = [(v3.device_only(cal, st, last['head_macs'], f['kappa'], period), f) for f in whole]
        (e_dev, _, t_dev), best = min(cost, key=lambda x: x[0][0]) if cost else ((None, None, None), None)
        comparators.append({'model': name, 'int8_setting': setting['id'], 'state': state, 'device_only_form': best['name'] if best else 'none fits',
                            'E_device_only_uJ': e_dev if best else '', 'device_only_exceeds_period': t_dev > period if best else ''})
        for tname, te, eps in v3.t_edges(name, cal):
            te0, eps0 = (te[0], eps[0]) if eps else (te, None)
            e_base = {b['baseline']: (v3.baseline_energy(cal, st, b, te0, eps0, period)[0], b) for b in bases}
            for head, forms in (('FP32', [FP32]), ('INT8', int8)):
                off = v3.device_only(cal, st, last['head_macs'], forms[0]['kappa'], period)[0]
                splits = []
                for r in rows[1:-1]:
                    for b, (e0, _) in e_base.items():           # r3: first form of the head, no condition on memory
                        e = split_energy(cal, st, r, forms[0]['kappa'], te, eps, period)[0]
                        if e < e0 and e < off:
                            r3_wins.append({'model': name, 'int8_setting': setting['id'], 'state': state, 'head': head, 'baseline': b})
                    usable = [f for f in forms if fits(r, f, limits)]
                    if usable:
                        (e, over), f = min(((split_energy(cal, st, r, f['kappa'], te, eps, period), f) for f in usable), key=lambda x: x[0][0])
                        splits.append((e, over, f, r))
                at = {'model': name, 'int8_setting': setting['id'], 'state': state, 'head': head, 't_edge_ms': tname}
                for e, over, f, r in splits:
                    for b, (e0, base) in e_base.items():
                        label = verdict(e, e0, e_dev, errors[state])
                        if label:
                            found.append({**at, 'split': r['split'], 'boundary': r['boundary'], 'baseline': b, 'label': label, 'form': f['name'], 'E_split_uJ': e,
                                          'E_baseline_uJ': e0, 'E_device_only_uJ': '' if e_dev is None else e_dev, 'cheaper_than_baseline_pct': margin(e, e0),
                                          'cheaper_than_device_only_pct': '' if e_dev is None else margin(e, e_dev), 'interpolation_error_pct': errors[state],
                                          'exceeds_period': over, 'extrapolated': r['echo_extrapolated'] or base['F'] > v3.LENGTHS[-1]})
                net = v3.PIXELS*(v3.E_MAC*st['rho']/cal['kappa_fp32'] - st['P_conn']/v3.CLOCK)/1000        # uJ per cycle per pixel (r3, D4)
                for b, (e0, base) in e_base.items():
                    if base['enc'] == 'jpeg':
                        pool = [(e, r) for e, _, _, r in splits if e_dev is None or e < e_dev]
                        e, r = min(pool, key=lambda x: (x[0], x[1]['split'])) if pool else (None, None)
                        thresholds.append({**at, 'baseline': b, 'split': r['split'] if pool else 'none', 'boundary': r['boundary'] if pool else 'none',
                                           'X_cycles_per_pixel': (e - e0)/net if pool else 'none'})
    return comparators, found, r3_wins, thresholds


def kappa_limits(cal, name, spec, rows, limits, errors):
    """For a model without a comparator: cycles per MAC at which its best INT8 split (parameters copied to RAM) stops winning."""
    period, hl = spec.get('period_ms', v2.T_BEAT_MS), v3.headline(name, spec, cal)
    base = next(b for b in v3.baselines(name, spec, rows, cal) if b['baseline'] == hl)
    form, out = {'name': '', 'kappa': 1, 'copy': True}, []
    for state, st in cal['states'].items():
        for tname, te, eps in v3.t_edges(name, cal):
            need(eps is None, 'kappa_limit is defined for the models without measured t_edge')
            e0 = v3.baseline_energy(cal, st, base, te, None, period)[0]
            row = {'model': name, 'state': state, 't_edge_ms': tname, 'baseline': hl}
            for key, target in (('cheaper', e0), ('win', e0*(1 - errors[state]/100))):
                best = None
                for r in rows[1:-1]:
                    if fits(r, form, limits):
                        a, over = split_energy(cal, st, r, 0, te, None, period)
                        slope = r['head_macs']/1000*(st['rho']*v3.e_mac(cal, 1) - st['P_conn']/v3.CLOCK)
                        k = (target - a)/slope
                        if not over and k > 0 and (best is None or k > best[0]):
                            best = (k, r, split_energy(cal, st, r, k, te, None, period)[1])
                row |= {f'kappa_{key}_below': best[0] if best else 'none', f'split_{key}': best[1]['split'] if best else 'none',
                        f'exceeds_period_{key}': best[2] if best else ''}
            out.append(row)
    return out


# ---------- outputs ----------

def tally(rows, *keys):
    c = Counter(tuple(x[k] for k in keys) for x in rows)
    return [{**dict(zip(keys, k)), 'combinations': n} for k, n in sorted(c.items(), key=lambda kv: tuple(map(str, kv[0])))]


def build():
    criteria, cal = json.loads(pinned(*CRITERIA)), v3.calibrate()
    limits, settings = criteria['rule']['limits'], criteria['int8_cost']['settings']
    layers, tables, r3_all, models = [], {'comparators.csv': [], 'cheaper_splits.csv': [], 'jpeg_threshold.csv': [], 'kappa_limit.csv': []}, [], {}
    every = []
    errors = None
    for name, make in v2.MODELS.items():
        spec = make()
        rows = [{**r, 'copy_buffer_bytes': b} for r, b in zip(v3.frames(v2.boundaries(spec, spec.get('byte_rule', 'main'))), copy_buffers(spec), strict=True)]
        if errors is None:                                      # the first model is C5, which the check of version 3 needs
            errors = {s: x['max_abs_error_pct'] for s, x in v3.checks(cal, rows)[1].items()}
        whole = [f for s in settings for f in int8_forms(s) if fits(rows[-1], f, limits)]
        models[name] = {'headline_baseline': v3.headline(name, spec, cal), 'weight_bytes_int8': rows[-1]['head_weight_bytes_int8'], 'whole_network_fits_fp32': fits(rows[-1], FP32, limits),
                        'whole_network_fits_int8_ram_copy': any(f['copy'] for f in whole), 'whole_network_fits_int8_flash': any(not f['copy'] for f in whole),
                        'splits': len(rows) - 2, 'heads_that_fit': {f['name']: sum(fits(r, f, limits) for r in rows[1:-1]) for f in [FP32] + int8_forms(settings[0])}}
        for r in rows:
            layers.append({'model': name, **{k: r[k] for k in ('split', 'boundary', 'head_macs', 'head_weight_bytes_int8', 'head_peak_ram_fp32_bytes', 'head_peak_ram_int8_bytes',
                                                               'copy_buffer_bytes')},
                           'fits_fp32': fits(r, FP32, limits), 'fits_int8_ram_copy': fits(r, {'kappa': 1, 'copy': True}, limits),
                           'fits_int8_flash': fits(r, {'kappa': 1, 'copy': False}, limits)})
        for s in settings:
            com, found, r3_wins, thr = evaluate(cal, name, spec, rows, s, limits, errors)
            tables['comparators.csv'] += com
            tables['cheaper_splits.csv'] += [x for x in found if x['baseline'] == models[name]['headline_baseline']]
            every += found
            tables['jpeg_threshold.csv'] += thr if s['role'] == 'main' else []
            r3_all += r3_wins
        if not whole and not models[name]['whole_network_fits_fp32']:
            tables['kappa_limit.csv'] += kappa_limits(cal, name, spec, rows, limits, errors)
    hl = {n: m['headline_baseline'] for n, m in models.items()}
    head_rows = tables['cheaper_splits.csv']
    r3_head = [x for x in r3_all if x['baseline'] == hl[x['model']]]
    place = ('model', 'head', 'state', 't_edge_ms', 'split')
    flash = [{tuple(x[k] for k in place) for x in head_rows if x['int8_setting'] == s['id'] and x['label'] == WIN} for s in settings if s['role'] == 'sensitivity']
    best = {}
    for x in head_rows:
        k = (x['int8_setting'], x['model'], x['head'], x['state'])
        if k not in best or x['cheaper_than_baseline_pct'] > best[k]['cheaper_than_baseline_pct']:
            best[k] = x
    count = lambda rows, **kw: sum(all(x[k] == v for k, v in kw.items()) for x in rows)  # noqa: E731
    summary = {
        'type': 'LAYER_COST_R4', 'prepared_by': 'SV3', 'status': 'POST_HOC_PROJECTION: r3 is the main rule; not a measurement',
        'criteria': {'path': CRITERIA[0], 'sha256': CRITERIA[1], 'id': criteria['id']}, 'energies_from': {'path': TABLE_SCRIPT[0], 'sha256': TABLE_SCRIPT[1]},
        'inputs': cal['pins'], 'limits': limits, 'int8_settings': settings, 'interpolation_error_pct': errors, 'models': models,
        'headline': {s['id']: {n: {'r3_wins': count(r3_head, int8_setting=s['id'], model=n), 'r4_wins': count(head_rows, int8_setting=s['id'], model=n, label=WIN),
                                   'r4_within_interpolation_error': count(head_rows, int8_setting=s['id'], model=n, label=NEAR)} for n in models} for s in settings},
        'headline_wins_at_both_flash_values': len(set.intersection(*flash)),
        'headline_by_state': tally(head_rows, 'int8_setting', 'model', 'head', 'state', 'label'),
        'headline_best': [best[k] for k in sorted(best)],
        'all_baselines': tally(every, 'int8_setting', 'model', 'head', 'baseline', 'label'),
        'not_measured': criteria['not_measured'], 'limitations': criteria['limitations']}
    return summary, {'layers.csv': layers, **tables}


def markdown(summary, tables):
    L = ['POST HOC rule r4, printed next to the main rule r3. Projection with bands, not a measurement.', '',
         'r4: device-only is the cheapest form of the whole network that fits 1 MB flash and 256 KB RAM; without one there is no such comparator. The head must fit too. '
         'A split wins by more than the interpolation error of the state.', '']

    def table(head_row, body):
        L.append('| ' + ' | '.join(head_row) + ' |')
        L.append('|' + '---|'*len(head_row))
        L.extend('| ' + ' | '.join(map(str, r)) + ' |' for r in body)
        L.append('')
    settings, yes = [s['id'] for s in summary['int8_settings']], lambda x: 'yes' if x else 'no'
    L += ['## Which whole networks fit', '']
    table(['Model', 'INT8 weights (B)', 'FP32', 'INT8, parameters copied to RAM', 'INT8, parameters in flash', 'Device-only comparator'],
          [[n, f"{m['weight_bytes_int8']:,}", yes(m['whole_network_fits_fp32']), yes(m['whole_network_fits_int8_ram_copy']), yes(m['whole_network_fits_int8_flash']),
            yes(m['whole_network_fits_fp32'] or m['whole_network_fits_int8_ram_copy'] or m['whole_network_fits_int8_flash'])] for n, m in summary['models'].items()])
    L += ['## Combinations that win against the headline baseline: r3 / r4 (r4 within the interpolation error)', '']
    table(['Model', 'Baseline'] + [f'INT8 {s}' for s in settings],
          [[n, m['headline_baseline']] + [f"{h['r3_wins']} / {h['r4_wins']} ({h['r4_within_interpolation_error']})" for h in (summary['headline'][s][n] for s in settings)]
           for n, m in summary['models'].items()])
    L += ['Combinations are states x heads (FP32 and INT8) x t_edge values x splits. The FP32 rows are repeated in every column, because the comparator can be the INT8 form. '
          f"With the parameters in flash a win counts only at both measured values: {summary['headline_wins_at_both_flash_values']} combinations.", '',
          '## Best split per state where a split is cheaper under r4', '']
    table(['INT8 setting', 'Model', 'Head', 'State', 'Split', 'Split (uJ)', 'Baseline (uJ)', 'Cheaper by (%)', 'Interpolation error (%)', 'Label'],
          [[x['int8_setting'], x['model'], x['head'], x['state'], f"s{x['split']} ({x['boundary']})", f"{x['E_split_uJ']:.0f}", f"{x['E_baseline_uJ']:.0f}",
            f"{x['cheaper_than_baseline_pct']:.1f}", f"{x['interpolation_error_pct']:.1f}", x['label']] for x in summary['headline_best']] or [['none'] + ['-']*9])
    L += ['## Cycles per MAC below which the best INT8 split of a network that does not fit is cheaper, and wins', '']
    val = lambda x: x if x == 'none' else f'{x:.2f}'  # noqa: E731
    table(['Model', 'State', 't_edge (ms)', 'Cheaper below', 'Split', 'Wins below', 'Split'],
          [[x['model'], x['state'], x['t_edge_ms'], val(x['kappa_cheaper_below']), x['split_cheaper'], val(x['kappa_win_below']), x['split_win']]
           for x in tables['kappa_limit.csv'] if x['kappa_cheaper_below'] != 'none' and x['kappa_cheaper_below'] >= 1])
    L += ['Measured on the C5 convolutions: 2.78 with the parameters in RAM, 3.52 and 3.59 in flash. Models and states not listed: cheaper only below 1 cycle per MAC, or never.', '',
          '## Break-even JPEG encoding cost under r4, INT8 setting "measured" (cycles per pixel, smallest over the t_edge band; negative: cheaper at cost 0)', '']
    main = [x for x in tables['jpeg_threshold.csv'] if x['int8_setting'] == settings[0] and x['baseline'] == 'jpeg75_mean']
    cols = list(dict.fromkeys((x['model'], x['head']) for x in main))
    pick = {}
    for x in main:
        k = (x['model'], x['head'], x['state'])
        if x['X_cycles_per_pixel'] != 'none' and (k not in pick or x['X_cycles_per_pixel'] < pick[k]['X_cycles_per_pixel']):
            pick[k] = x
    table(['State'] + [f'{n}, {h}' for n, h in cols],
          [[s] + [f"{pick[n, h, s]['X_cycles_per_pixel']:.0f} (s{pick[n, h, s]['split']})" if (n, h, s) in pick else 'none' for n, h in cols] for s in summary['interpolation_error_pct']])
    L += ['## Not measured, and limits', ''] + [f'- {x}' for x in summary['not_measured'] + summary['limitations']]
    return '\n'.join(L).rstrip('\n') + '\n'


def outputs():
    summary, tables = build()
    files = {k: v3.to_csv(v) for k, v in tables.items()} | {'summary.json': json.dumps(summary, indent=1) + '\n', 'table.md': markdown(summary, tables)}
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
        print(f'layer cost r4 check OK (Python {sys.version.split()[0]})')
        return
    need(not out.exists(), 'the output folder exists')
    out.mkdir(parents=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    wins = {s: {n: h['r4_wins'] for n, h in m.items() if h['r4_wins']} for s, m in summary['headline'].items()}
    print(f"written {len(tables['cheaper_splits.csv'])} cheaper splits; r4 wins against the headline baseline: {wins}")


if __name__ == '__main__':
    sys.exit(main())
