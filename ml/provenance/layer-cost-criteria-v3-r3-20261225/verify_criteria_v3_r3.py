"""Check the layer-cost criteria v3 r3 against r2 and the pinned inputs.

Run from the repository root:
    python -I -B ml/provenance/layer-cost-criteria-v3-r3-20261225/verify_criteria_v3_r3.py

Reads committed files only (no MITDB, no DS2) and computes no entry of the version 3 cost table. The input constants of r2
(frame lengths, cycles per MAC, eps_s, rho, slopes) are checked by the r2 script, which is run here unchanged. Exit code 0 when
every check passes.
"""
import csv
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
R3 = 'ml/configs/layer_cost_model_criteria_v3_r3.json'
R2_CHECK = 'ml/provenance/layer-cost-criteria-v3-r2-20261224/verify_criteria_v3_r2.py'
P_CONN = 'results/week12/device/summary/summary-h5-20261203/p_conn.csv'
W10 = 'results/week10/device/analysis/table_iii_week10.csv'
P_OFF = 25.4*5/1000
CHANGED = {  # every leaf of "changes" that differs from r2
    'D2_radio_states/projection', 'D2_radio_states/head/device_only_off', 'D2_radio_states/sensitivity/byte_rule',
    'D3_break_even_beta/definition', 'D3_break_even_beta/reported', 'D4_jpeg_bound_X/main_number', 'D4_jpeg_bound_X/X',
    'D4_jpeg_bound_X/reading', 'D7_reporting/rule', 'D8_break_even_cycles_per_MAC/definition'}
FAILS = []


def check(ok, msg):
    print(('PASS ' if ok else 'FAIL ') + msg)
    if not ok:
        FAILS.append(msg)


def content(path):
    return (ROOT/path).read_bytes().replace(b'\r\n', b'\n')


def leaves(x, path=''):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from leaves(v, f'{path}/{k}' if path else k)
    else:
        yield path, x


def main():
    raw = (ROOT/R3).read_bytes()
    check(b'\r' not in raw and raw.endswith(b'\n') and raw.isascii(), 'r3 file is LF, ASCII, no BOM')
    r3 = json.loads(raw.decode('ascii'))
    check(hashlib.sha256(content(r3['revision_of']['path'])).hexdigest() == r3['revision_of']['sha256'], 'revision_of: r2 unchanged')
    r2 = json.loads(content(r3['revision_of']['path']).decode('ascii'))
    a, b = dict(leaves(r2['changes'])), dict(leaves(r3['changes']))
    diff = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    check(diff == CHANGED, f'rules that differ from r2: {len(diff)}, exactly the declared ones')
    check(r3['history'][:len(r2['history'])] == r2['history'], 'history of r2 kept word for word')
    check(r3['seen_before_writing'][:-1] == r2['seen_before_writing'] and r3['why_r2'] == r2['why_r2'], 'numbers seen and reasons of r2 kept')
    for k in ('purpose', 'unchanged_from_v2', 'unchanged_from_r1', 'changed_in_r2'):
        check(r3[k] == r2[k], f'{k} is the text of r2')

    c = r3['changes']
    rule = 'E(device-only, radio off)'
    check(all(rule in t for t in (c['D2_radio_states']['projection'], c['D3_break_even_beta']['definition'], c['D4_jpeg_bound_X']['X'])),
          'the projection, the beta axis and X use the same device-only baseline (radio off)')
    check('E(s) < E(device-only, connected) of' not in json.dumps(c) and 'both ends of the band' not in json.dumps(c), 'no rule of r2 left on the connected form or on the JPEG band ends')

    p = {r['state']: float(r['P_conn_gross_mW']) for r in csv.DictReader(io.StringIO(content(P_CONN).decode('utf-8')))}
    check(len(p) == 14 and min(p.values()) > P_OFF, f'P_conn(c) above P_off = {P_OFF:.3f} mW in all 14 states (smallest {min(p.values()):.3f} mW)')
    w = {int(r['split']): r for r in csv.DictReader(io.StringIO(content(W10).decode('utf-8')))}
    r_off = float(w[10]['E_dev_off_week9_uJ'])/float(w[10]['E_dev_uJ_mean'])
    rho = {s: 1 + (1 - r_off)*(v - p['base'])/(p['base'] - P_OFF) for s, v in p.items()}
    check(r_off < min(rho.values()), f'r_off = {r_off:.4f} below rho(c) in all 14 states (smallest {min(rho.values()):.4f}): the radio-off form is the cheaper device-only')

    run = subprocess.run([sys.executable, *(['-O'] if sys.flags.optimize else []), '-I', '-B', str(ROOT/R2_CHECK)], capture_output=True, text=True)
    lines = run.stdout.splitlines()
    check(run.returncode == 0 and lines[-1:] == ['RESULT PASS'], f"r2 script unchanged and passing ({sum(x.startswith('PASS') for x in lines)} PASS, {sum(x.startswith('FAIL') for x in lines)} FAIL)")
    print('RESULT ' + ('PASS' if not FAILS else f'FAIL ({len(FAILS)})'))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
