"""Check the layer-cost criteria v3 r1 against its pinned inputs and recompute the numbers quoted in its history.

Run from the repository root:
    python -I -B ml/provenance/layer-cost-criteria-v3-r1-20261203/verify_criteria_v3_r1.py
    python -I -B ml/provenance/layer-cost-criteria-v3-r1-20261203/verify_criteria_v3_r1.py --git-ref origin/main

Without --git-ref the pinned inputs are read from the working tree; with it they are read with `git show <ref>:<path>`
(the H5 files are on main, not yet on dev/ml-sv3). Reads no MITDB data. Exit code 0 when every check passes.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
from pathlib import Path

R1 = 'ml/configs/layer_cost_model_criteria_v3_r1.json'
V3 = 'ml/configs/layer_cost_model_criteria_v3.json'
SV1_MSG = ('ml/provenance/m1-sv1-evidence-20261203/tra_loi_Ky_Anh_tong_hop_va_so_H5_20261203.txt',
           '75cbb421b2c860cbd216d57fef71ac3bd497b69c349841b76a4bd52437f455b4')
H5 = 'results/week12/device/summary/summary-h5-20261203/'
TC5 = 'results/week11/device/tc5_etx-20261127/summary.json'
HEADER_B = 74
FAILS = []


def check(ok, msg):
    print(('PASS ' if ok else 'FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def read(path, ref):
    if ref is None:
        if not Path(path).is_file():
            raise SystemExit(f'FAIL {path} is not in the working tree; run with --git-ref origin/main (H5 is on main)')
        return Path(path).read_bytes()
    return subprocess.run(['git', 'show', f'{ref}:{path}'], check=True, capture_output=True).stdout


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--git-ref', default=None, help='read the pinned inputs from this Git ref instead of the working tree')
    ref = ap.parse_args().git_ref

    r1_bytes = Path(R1).read_bytes()
    check(b'\r' not in r1_bytes and r1_bytes.endswith(b'\n') and not r1_bytes.startswith(b'\xef\xbb\xbf'), 'r1 file is LF, no BOM')
    r1 = json.loads(r1_bytes.decode('utf-8'))
    check(sha(Path(V3).read_bytes()) == r1['revision_of']['sha256'], 'revision_of: version 3 file unchanged')
    check(sha(Path(SV1_MSG[0]).read_bytes()) == SV1_MSG[1], 'SV1 message of 2026-12-03 evening byte-exact')
    check(SV1_MSG[1] in r1['review_evidence'], 'review_evidence names the SV1 message SHA-256')

    pins = r1['changes']['D2_radio_states']['pinned_inputs']
    data = {}
    for path, want in pins.items():
        b = read(path, ref)
        data[path] = b
        check(sha(b) == want, f'pinned {path}')

    tc5_doc = json.loads(data[TC5])
    tc5, per_split = tc5_doc['fits'], tc5_doc['per_split']
    a_ref, b_ref = tc5['means_Eburst_vs_B']['coef']['const']['value'], tc5['means_Eburst_vs_B']['coef']['B']['value']
    cpu_a, cpu_b = tc5['means_Ecpu_vs_B']['coef']['const']['value'], tc5['means_Ecpu_vs_B']['coef']['B']['value']
    d2_etx = r1['changes']['D2_radio_states']['quantities_per_state']['E_tx_full']
    d3 = r1['changes']['D3_break_even_beta']['definition']
    check(repr(a_ref) in d2_etx and repr(b_ref) in d2_etx and repr(b_ref) in d3,
          f'D2/D3 a_ref = {a_ref!r}, beta_ref = {b_ref!r} as in the TC5 fit')
    pts = sorted((v['bytes'], v['E_burst_uJ_mean']) for v in per_split.values())

    def e_v2(x):  # version 2 rule: TC5 burst means interpolated in payload bytes, extended with 0.026 and 0.236 uJ/B
        if x <= pts[0][0]:
            return pts[0][1] + 0.026*(x - pts[0][0])
        if x >= pts[-1][0]:
            return pts[-1][1] + 0.236*(x - pts[-1][0])
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= x <= x1:
                return y0 + (y1 - y0)*(x - x0)/(x1 - x0)
        raise SystemExit('interpolation range error')

    fits = {r['state']: (float(r['alpha_full_uJ']), float(r['beta_full_uJ_per_B']), float(r['r2_teacher7_full']))
            for r in csv.DictReader(io.StringIO(data[H5 + 'etx_fits.csv'].decode('utf-8')))}
    states = [r['state'] for r in csv.DictReader(io.StringIO(data[H5 + 'p_conn.csv'].decode('utf-8')))]
    check(len(fits) == 14 and sorted(fits) == sorted(states), f'14 H5 states in etx_fits.csv and p_conn.csv: {", ".join(states)}')
    a0, b0, _ = fits['base']

    cells = {(r['state'], int(r['B'])): r for r in csv.DictReader(io.StringIO(data[H5 + 'echo_cells.csv'].decode('utf-8')))
             if r['flags'] == '1' and r['usable'] == 'True'}  # ECHO ack, latency on

    b = 362
    line_gap = a_ref + b_ref*b - (a0 + b0*(b + HEADER_B))
    point_gap = e_v2(b) - float(cells[('base', b + HEADER_B)]['E_burst_uJ_mean'])
    cpu_fit, cpu_run = cpu_a + cpu_b*b, per_split['0']['E_cpu_run_uJ_mean']
    print(f'      s0 payload 362 B: TC5 line {a_ref + b_ref*b:.2f}, TC5 point {e_v2(b):.2f} uJ (+{a_ref + b_ref*b - e_v2(b):.2f}); '
          f'line gap {line_gap:.2f}, point gap {point_gap:.2f}, gap at F = b {a_ref + b_ref*b - (a0 + b0*b):.2f}; '
          f'TC5 CPU fit {cpu_fit:.2f}, CPU run {cpu_run:.2f} uJ')
    check([f'{v:.1f}' for v in (a_ref + b_ref*b - e_v2(b), line_gap, point_gap, cpu_fit, cpu_run, e_v2(b), a_ref + b_ref*b)]
          == ['64.8', '65.6', '8.5', '68.1', '37.9', '133.9', '198.6'], 'history numbers at s0 (64.8, 65.6, 8.5, 68.1, 37.9 uJ)')

    s0c = 38.437152157933426  # mean S0c payload on DS1 validation (body + 2 B scale)
    ac, bc, _ = fits['coded-k30']
    main_c = e_v2(s0c) + (ac - a0) + (bc - b0)*(s0c + HEADER_B)
    sv1_c = e_v2(s0c) + (ac - a0) + (bc - b0)*s0c
    raw_c = float(cells[('coded-k30', 112)]['E_burst_uJ_mean'])
    print(f'      coded-k30, S0c payload {s0c:.2f} B: main (frame) {main_c:.1f}, sv1_payload_form {sv1_c:.1f}, '
          f'raw H5 burst of the 112 B frame {raw_c:.1f} uJ')
    check([f'{v:.1f}' for v in (main_c, sv1_c, raw_c)] == ['605.0', '315.5', '510.8'] and sv1_c < raw_c < main_c,
          'history numbers at coded-k30 (605.0, 315.5, 510.8 uJ)')

    print('      state            alpha_H5  beta_H5   R2     dA_c     dB_c   alpha_c(line)  beta_c  dB_c*74')
    extra = {}
    for s, (a, bb, r2) in fits.items():
        da, db = a - a0, bb - b0
        extra[s] = db*HEADER_B
        print(f'      {s:16s} {a:8.2f} {bb:8.4f} {r2:6.3f} {da:8.2f} {db:+8.4f} {a_ref + da + db*HEADER_B:12.2f} '
              f'{b_ref + db:8.4f} {db*HEADER_B:+8.2f}')
    non_coded = max(abs(v) for s, v in extra.items() if not s.startswith('coded'))
    coded = [extra[s] for s in fits if s.startswith('coded')]
    check(non_coded <= 16.5 and all(285 <= v <= 295 for v in coded),
          f'history: dB_c x 74 B at most {non_coded:.1f} uJ outside Coded, {", ".join(f"{v:.1f}" for v in coded)} uJ in Coded')

    d5 = []
    for (s, f), r in cells.items():
        if s == 'base' and 96 <= f - HEADER_B <= 1536:
            d5.append((f - HEADER_B, float(r['E_burst_uJ_mean']) + (a_ref + b_ref*(f - HEADER_B)) - (a0 + b0*f)))
    print('      D5 corrected H5 points (payload B, uJ): ' + ', '.join(f'({p}, {v:.1f})' for p, v in sorted(d5)))
    check(sorted(p for p, _ in d5) == [159, 182, 362, 438, 950], 'D5: five corrected H5 points in [96, 1536] B')
    check(all(math.isfinite(v) for _, v in d5), 'D5 points finite')

    print('RESULT ' + ('PASS' if not FAILS else f'FAIL ({len(FAILS)})'))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
