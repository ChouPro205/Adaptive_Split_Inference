"""Observation made AFTER the version 3 table was seen; not a rule of the criteria (r3) and not used by the table.

The win rule compares every split with device-only, whether or not the whole network fits the dongle (256 KB RAM, 1 MB flash).
For the models and heads whose whole network does not fit, this prints the splits that cost less than the headline input
baseline (JPEG at encoding cost 0) and whose own head fits. Reads ml/results/layer-cost-v3 only.

    python -I -B ml/provenance/layer-cost-v3-20261225/observe_device_only_not_feasible.py
"""
import csv
from pathlib import Path

D = Path(__file__).resolve().parents[3]/'ml/results/layer-cost-v3'
HEADLINE = {'C5': 's0c_mean', 'MLPerfTiny-VWW-MobileNetV1-0.25': 'jpeg75_mean', 'MobileNetV2-0.35-96': 'jpeg75_mean'}


def read(name):
    with open(D/name, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def main():
    layers = {(r['model'], r['split']): r for r in read('layers.csv')}
    last = {}
    for (m, _), r in layers.items():
        last[m] = r
    fits = lambda r, h: all(r[f'fits_{k}_{"fp32" if h == "FP32" else "int8"}'] == 'True' for k in ('ram', 'flash'))  # noqa: E731
    base = {(b['model'], b['state'], b['head'], b['t_edge_ms']): float(b['E_uJ']) for b in read('baselines.csv') if b['baseline'] == HEADLINE.get(b['model'], 'raw')}
    groups = {}
    for x in read('splits.csv'):
        if not fits(last[x['model']], x['head']):
            g = groups.setdefault((x['model'], x['head']), {}).setdefault(x['state'], [])
            e, e0 = float(x['E_split_uJ']), base[x['model'], x['state'], x['head'], x['t_edge_ms']]
            if e < e0 and fits(layers[x['model'], x['split']], x['head']):
                g.append((1 - e/e0, x['split'], x['boundary'], e, e0))
    for (m, h), states in groups.items():
        print(f'{m}, {h}: whole network does not fit; splits below the headline input baseline with a head that fits:')
        for s, g in states.items():
            if g:
                b = max(g)
                print(f'  {s}: {len({x[1] for x in g})} splits; best s{b[1]} ({b[2]}) {b[3]:.0f} uJ against {b[4]:.0f} uJ, {100*b[0]:.1f} % less')
        if not any(states.values()):
            print('  none in any state')


if __name__ == '__main__':
    main()
