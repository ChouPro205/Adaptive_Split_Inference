"""Figure: privacy-utility curves of route R (S2 + rho2) and the control C0c (S0c + noise), DS1 only.

Reads the H9 decision table (pinned SHA-256), which itself checks every number against the part c receipt.
Panel (a): per-beat Pi with its 95 % within-patient block bootstrap interval; panel (b): Pi_10 (worse of the two ways of
choosing beats, the locked decision value). Both against macro-F1 on DS1 validation, with the noise-free points, the
gate 0.5398 and Pi_min = 0.5. IEEE style (guidance weeks 11-24, 3.1 item 7): 3.5 in wide, Times 8 pt, vector PDF plus
PNG 600 dpi, readable in black and white (marker shape and line style, no colour coding), no title in the figure.

    python -I -B ml/scripts/plot_route_r_pi_f1.py --output ml/results/figures/route-r-pi-f1
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
H9 = ('ml/provenance/m1-attack-v3-h9-decision-20261129/h9_decision_table.json',
      '7bc78e9d089d66535358736cf2ac8604bbdb9f6d49818a73e965b59f8ddc71e5')
F1_A = 0.5682217462784636  # Checkpoint A macro-F1 on DS1 validation (attack protocol r5, utility.F1_A); noise-free x position
STYLE = {'R2': {'marker': 'o', 'linestyle': '-', 'label': 'S2 + noise (route R)', 'ref': 's2'},
         'C0c': {'marker': 's', 'linestyle': '--', 'label': 'S0c + noise (C0c)', 'ref': 's0c'}}


def load():
    path = ROOT/H9[0]
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != H9[1]:
        raise SystemExit('H9 table differs from the pinned SHA-256')
    return json.loads(data.decode('utf-8'))


def draw(t, out):
    plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'STIXGeneral'], 'font.size': 8,
                         'axes.linewidth': 0.6, 'lines.linewidth': 0.9, 'lines.markersize': 3.5, 'xtick.major.width': 0.6,
                         'ytick.major.width': 0.6, 'legend.frameon': False, 'mathtext.fontset': 'stix',
                         'svg.hashsalt': 'route-r', 'pdf.fonttype': 42})
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 1.75), sharex=True)
    gate = t['criterion_declared_before_run']['gate']
    for cfg, st in STYLE.items():
        pts = sorted((p for p in t['points'] if p['config'] == cfg), key=lambda p: -p['macro_f1'])
        ref = t['noise_free_reference'][st['ref']]
        x = [p['macro_f1'] for p in pts]
        y = [p['Pi'] for p in pts]
        lo = [p['Pi_ci95']['low'] for p in pts]
        hi = [p['Pi_ci95']['high'] for p in pts]
        axes[0].errorbar([F1_A], [ref['Pi_v3']], yerr=[[ref['Pi_v3'] - ref['ci95']['low']], [ref['ci95']['high'] - ref['Pi_v3']]],
                         color='black', marker='x' if cfg == 'R2' else '+', linestyle='none', markersize=5, capsize=1.5,
                         elinewidth=0.5, label=('No noise: ' + ('S2' if cfg == 'R2' else 'S0c')))
        axes[0].errorbar(x, y, yerr=[[a - b for a, b in zip(y, lo)], [b - a for a, b in zip(y, hi)]], color='black',
                         marker=st['marker'], linestyle=st['linestyle'], mfc='white' if cfg == 'C0c' else 'black',
                         capsize=1.5, elinewidth=0.5, label=st['label'])
        axes[1].plot([p['macro_f1'] for p in pts], [p['Pi_k10'] for p in pts], color='black', marker=st['marker'],
                     linestyle=st['linestyle'], mfc='white' if cfg == 'C0c' else 'black', label=st['label'])
    for ax, name in zip(axes, ('(a) per-beat $\\Pi$', '(b) $\\Pi_{10}$')):
        ax.axhline(0.5, color='black', linestyle=':', linewidth=0.6)
        ax.axvline(gate, color='0.5', linestyle='-.', linewidth=0.6)
        ax.set_ylim(0, 0.62)
        ax.set_xlim(0.535, 0.572)
        ax.set_xlabel('Macro-F1 (DS1 validation)')
        ax.text(0.03, 0.98, name, transform=ax.transAxes, va='top', ha='left')
        ax.text(0.5705, 0.51, '$\\Pi_{\\min}$', ha='right', va='bottom', fontsize=7)
        ax.tick_params(labelsize=7)
    axes[0].set_ylabel('Privacy level $\\Pi$')
    axes[0].text(gate + 0.0006, 0.16, 'gate', rotation=90, fontsize=7, color='0.35', va='center')
    axes[1].legend(loc='center right', bbox_to_anchor=(1.0, 0.42), fontsize=6, handlelength=2.2)
    fig.tight_layout(pad=0.3, w_pad=0.6)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out/'route_r_pi_f1.pdf', metadata={'CreationDate': None, 'ModDate': None, 'Producer': None, 'Creator': None})
    fig.savefig(out/'route_r_pi_f1.png', dpi=600, metadata={'Software': None})
    plt.close(fig)
    caption = ('Privacy level against macro-F1 for Gaussian noise added to S2 (route R) and to the 46 S0c values (C0c), '
               'at 99, 98, 97 and 95 % of the unprotected macro-F1, DS1 only (22 patients seen in training). '
               '(a) Per-beat Pi with 95 % within-patient block bootstrap intervals; crosses mark the points without noise. '
               '(b) Pi over 10 beats, worse of consecutive and scattered beats. Dotted: Pi_min = 0.5; dash-dot: macro-F1 gate 0.5398. '
               'No configuration reaches Pi_min.')
    (out/'caption.txt').write_text(caption + '\n', encoding='utf-8', newline='\n')  # LF on every OS, as stored by Git
    sums = ''.join(f"{hashlib.sha256((out/n).read_bytes()).hexdigest()} *{n}\n"
                   for n in ('route_r_pi_f1.pdf', 'route_r_pi_f1.png', 'caption.txt'))
    (out/'SHA256SUMS.txt').write_text(sums + f'{H9[1]} *input:{H9[0]}\n', encoding='utf-8',
                                      newline='\n')


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output if a.output.is_absolute() else ROOT/a.output
    draw(load(), out)
    print(f'figure written to {out}')


if __name__ == '__main__':
    main()
