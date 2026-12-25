"""Check the layer-cost criteria v3 r2 against its pinned inputs and recompute the constants derived for it.

Run from the repository root:
    python -I -B ml/provenance/layer-cost-criteria-v3-r2-20261224/verify_criteria_v3_r2.py

Reads committed measurement summaries only (no MITDB, no DS2). Computes input constants of the version 3 cost table (frame
lengths, cycles per MAC, eps_s, rho, slopes) and no entry of the table itself. Exit code 0 when every check passes.
"""
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
R2 = 'ml/configs/layer_cost_model_criteria_v3_r2.json'
H5 = 'results/week12/device/summary/summary-h5-20261203/'
W10, W10J = 'results/week10/device/analysis/table_iii_week10.csv', 'results/week10/device/analysis/week10_analysis.json'
CODECS = 'results/week11/device/analysis/compression-20261120/codec_results.json'
LENGTHS = [64, 104, 112, 128, 130, 233, 256, 436, 512, 1024, 2048, 4096]
TEACHER7 = [64, 128, 256, 512, 1024, 2048, 4096]
FAILS = []


def check(ok, msg):
    print(('PASS ' if ok else 'FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def content(path):
    return (ROOT/path).read_bytes().replace(b'\r\n', b'\n')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rows(path):
    return list(csv.DictReader(io.StringIO(content(path).decode('utf-8'))))


def ols(xy):
    mx, my = math.fsum(x for x, _ in xy)/len(xy), math.fsum(y for _, y in xy)/len(xy)
    return math.fsum((x - mx)*(y - my) for x, y in xy)/math.fsum((x - mx)**2 for x, _ in xy)


def near(a, b, digits):
    return f'{a:.{digits}f}' == f'{b:.{digits}f}'


def main():
    raw = (ROOT/R2).read_bytes()
    check(b'\r' not in raw and raw.endswith(b'\n') and not raw.startswith(b'\xef\xbb\xbf') and raw.isascii(), 'r2 file is LF, ASCII, no BOM')
    r2 = json.loads(raw.decode('ascii'))
    text = json.dumps(r2)
    c = r2['changes']
    check(sha(content(r2['revision_of']['path'])) == r2['revision_of']['sha256'], 'revision_of: r1 unchanged')
    r1 = json.loads(content(r2['revision_of']['path']).decode('utf-8'))
    check(r2['history'][:len(r1['history'])] == r1['history'], 'history of r1 kept word for word')
    check(c['D1_arithmetic']['rule'] == r1['changes']['D1_arithmetic']['rule']
          and c['D2_radio_states']['states'] == r1['changes']['D2_radio_states']['states']
          and c['D6_ecg_cnns']['rule'] == r1['changes']['D6_ecg_cnns']['rule'], 'D1, D2.states and D6.rule are the text of r1')
    for path, want in c['D2_radio_states']['pinned_inputs'].items():
        check(sha(content(path)) == want, f'pinned {path}')
    for item in ('protocol', 'contract'):
        b = r2['basis'][item]
        got = subprocess.run(['git', '-C', str(ROOT), 'show', f"{b['commit']}:{b['path']}"], capture_output=True)
        check(got.returncode == 0 and sha(got.stdout) == b['sha256'], f"basis {b['id']} at {b['commit'][:7]}")

    w10 = {int(r['split']): r for r in rows(W10)}
    f = lambda s, k: float(w10[s][k])  # noqa: E731
    frame, short = {}, {}
    for s in range(10):
        n, length, b = int(w10[s]['channels']), int(w10[s]['length']), int(w10[s]['bytes_payload'])
        frame[s], short[s] = b + 68 + 6*n, 6*n - 6
        if b != n*length + 2*n:
            check(False, f's{s} payload')
    check(list(frame.values()) == [436, 5956, 3076, 6084, 3204, 4772, 2612, 3460, 1988, 356], f'C5 frames s0-s9: {list(frame.values())}')
    check([short[s] for s in range(10)] == [0, 90, 90, 186, 186, 282, 282, 378, 378, 186], f'bytes missing with the fixed 74 B header: {list(short.values())}')

    t_mac = 1e6*(f(10, 't_dev_ms_mean') - f(0, 't_dev_ms_mean'))/5258016
    kappa = t_mac*0.064
    check(near(kappa, 4.66, 2), f'kappa_FP32 = {kappa:.4f} cycles per MAC ({t_mac:.2f} ns at 64 MHz)')
    check(near(kappa/2, 2.33, 2) and near(kappa/3, 1.55, 2), f'kappa 2 and 3 are {kappa/2:.3f} and {kappa/3:.3f} times cheaper')

    cells = {}
    for r in rows(H5 + 'echo_cells.csv'):
        if r['flags'] == '1':
            if r['usable'] != 'True':
                check(False, f"cell {r['state']} {r['B']} usable")
            cells.setdefault(r['state'], {})[int(r['B'])] = (float(r['E_op_marg_uJ_mean']), float(r['t_op_ms_mean']))
    fits = {r['state']: r for r in rows(H5 + 'etx_fits.csv')}
    pconn = {r['state']: float(r['P_conn_gross_mW']) for r in rows(H5 + 'p_conn.csv')}
    check(len(cells) == 14 and set(cells) == set(fits) == set(pconn) and all(sorted(v) == LENGTHS for v in cells.values()),
          '14 states, 12 usable frame lengths (64 to 4,096 B) in each')
    check(repr(float(fits['base']['beta_prime_uJ_per_B'])) in c['D3_break_even_beta']['definition'], 'beta_ref is beta_prime of state base')
    worst = max(abs(ols([(b, cells[s][b][0]) for b in TEACHER7]) - float(fits[s]['beta_prime_uJ_per_B'])) for s in cells)
    check(worst < 0.02, f'beta_prime recomputed from the cell means differs by at most {worst:.4f} uJ/B (SV1 fits single operations)')

    def m_base(x):
        t = cells['base']
        i = max(1, min(len(LENGTHS) - 1, next((j for j, b in enumerate(LENGTHS) if b >= x), len(LENGTHS) - 1)))
        lo, hi = LENGTHS[i - 1], LENGTHS[i]
        return t[lo][0] + (t[hi][0] - t[lo][0])*(x - lo)/(hi - lo)
    w10j = json.loads(content(W10J).decode('utf-8'))
    sessions = w10j['w10_d4_alls']['P_conn_gross_mW_sessions']
    p10 = math.fsum(sessions.values())/len(sessions)
    eps = [f(s, 'E_tx_uJ_mean') + f(s, 'E_wait_uJ_mean') - p10*(f(s, 't_tx_ms_mean') + f(s, 't_wait_ms_mean')) - m_base(frame[s]) for s in range(10)]
    print('      eps_s (uJ): ' + ', '.join(f's{s} {e:+.1f}' for s, e in enumerate(eps)))
    check(near(min(eps), -51, 0) and near(max(eps), 31, 0), 'eps between -51 and +31 uJ, as protocol section 5.2')
    d3 = w10j['w10_d3_ewait']
    check(near(d3['E_wait_line']['slope'] - d3['P_conn_gross_mW_sessions'], 0.125, 3), 'delta_w = 0.125 mW')

    r_off = f(10, 'E_dev_off_week9_uJ')/f(10, 'E_dev_uJ_mean')
    rho = {s: 1 + (1 - r_off)*(p - pconn['base'])/(pconn['base'] - 0.127) for s, p in pconn.items()}
    print(f'      r_off {r_off:.4f}; rho(c): ' + ', '.join(f'{s} {v:.3f}' for s, v in rho.items()))
    check(abs(rho['base'] - 1) < 1e-15 and abs(1 + (1 - r_off)*(0.127 - pconn['base'])/(pconn['base'] - 0.127) - r_off) < 1e-12,
          'rho is 1 at base and r_off at P_off')

    neg = [s for s, t in cells.items() if t[4096][1] < t[2048][1]]
    slope = {s: 1000*ols([(b, t[b][1]) for b in TEACHER7]) for s, t in cells.items()}
    print('      t_op OLS slope (us/B): ' + ', '.join(f'{s} {v:.1f}' for s, v in slope.items()))
    check(sorted(neg) == ['k100', 'k50'], f'last t_op segment falls at {", ".join(neg)}')
    check(all(max(v, slope['base']) > 0 for v in slope.values()), 'the t_op extrapolation slope is positive in every state')

    s0c = json.loads(content(H5 + 'summary.json').decode('utf-8'))['s0c']
    check(near(s0c['E_encode_uJ']['mean'], 5.525, 3) and near(s0c['t_encode_ms']['mean'], 0.403, 3), 'S0c encoding 5.525 uJ, 0.403 ms')
    ctrl = [f(s, 'E_cycle_uJ_mean') - f(s, 'E_dev_uJ_mean') - (f(s, 'E_tx_uJ_mean') + f(s, 'E_wait_uJ_mean') if s < 10 else 0) for s in range(11)]
    check(near(min(ctrl), 4.1, 1) and near(max(ctrl), 6.4, 1) and max(ctrl) - min(ctrl) < 2.4, f'E_ctrl {min(ctrl):.2f} to {max(ctrl):.2f} uJ')
    rice = json.loads(content(CODECS).decode('utf-8'))['methods']['s0_rice']['body_B_mean'] + 2 + 74
    check(near(rice, 233.41, 2), f'Rice mean frame {rice:.2f} B')
    cpp = 250e6*0.2/(640*400)
    check(near(cpp, 195, 0) and near(0.47*cpp, 92, 0), f'JPEG article: {cpp:.1f} cycles per pixel, JPEG part {0.47*cpp:.1f}')
    check(pconn['base']/64 < 1.21/kappa, 'X_cpp denominator is positive')
    check('C:\\\\' not in text and 'Users' not in text, 'no local path in r2')

    print('RESULT ' + ('PASS' if not FAILS else f'FAIL ({len(FAILS)})'))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
