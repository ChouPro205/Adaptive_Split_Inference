"""Compare SV2's DS2 T4 report with SV3's DPU check report, field by field.

SV2 computes T4 with edge/server/week12/calculate_ds2_t4.py (dev/edge-sv2); SV3 checks the same 11 DPU files with
check_dpu_predictions.py check --mode ds2. This script reads the two JSON reports and states, for every path and
every quantity the two reports share, whether they agree. It computes no new statistic and only reads numbers
already in the two files.

Usage:
  python -B compare_ds2_t4.py --sv2 T4.json --sv3 check_dpu_ds2.json --output compare.json
      [--expect-script-sha256 HEX] [--expect-cpu-zip-sha256 HEX] [--expect-dpu-zip-sha256 HEX] [--rerun T4_rerun.json]

--rerun: SV3's own run of SV2's script on SV3's copies of the inputs; it must equal --sv2 byte for byte after CRLF -> LF
(the script writes text mode, so a Windows run ends lines with CRLF). Exit 0: no difference; 1: some difference;
2: unusable input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PATHS = [f'dpu_s{i}' for i in range(10)] + ['dpu_s0c']
RATES = ['Se_S', 'P_S', 'Se_V', 'P_V']
TIER2_DROP = 0.02
DROP_TOLERANCE = 1e-12  # SV3 subtracts floats, SV2 subtracts Fractions then rounds once


class InputError(ValueError):
    pass


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path: Path) -> tuple[dict, bytes]:
    raw = path.read_bytes()
    try:
        return json.loads(raw.decode('utf-8')), raw
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f'{path.name}: not UTF-8 JSON ({exc})') from exc


def comparator(name: str) -> str:
    return 's0c' if name == 'dpu_s0c' else 'int8_s' + name[len('dpu_s'):]


class Ledger:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def same(self, scope: str, field: str, sv2, sv3) -> None:
        self.items.append({'scope': scope, 'field': field, 'sv2': sv2, 'sv3': sv3,
                           'status': 'equal' if sv2 == sv3 else 'DIFFERENT'})

    def close(self, scope: str, field: str, sv2: float, sv3: float, tol: float) -> None:
        ok = abs(sv2 - sv3) <= tol
        self.items.append({'scope': scope, 'field': field, 'sv2': sv2, 'sv3': sv3, 'tolerance': tol,
                           'status': 'equal' if ok else 'DIFFERENT'})

    def only(self, scope: str, field: str, side: str, value) -> None:
        self.items.append({'scope': scope, 'field': field, side: value, 'status': f'only_{side}'})


def compare(sv2: dict, sv3: dict, expect: dict[str, str | None]) -> Ledger:
    led = Ledger()
    try:
        inputs, paths2, paths3 = sv2['inputs'], sv2['paths'], sv3['reported_only']
        files3 = sv3['files']
    except (KeyError, TypeError) as exc:
        raise InputError(f'missing top-level key {exc}') from exc
    for key in ('script_sha256', 'cpu_zip_sha256', 'dpu_zip_sha256'):
        if expect.get(key):
            led.same('inputs', key, inputs.get(key), expect[key])
        else:
            led.only('inputs', key, 'sv2', inputs.get(key))
    led.same('inputs', 'summary_sha256 bound by SV2 script / used by SV3',
             '5b13a5d364134c87163cd0eccde80bf90cc89f1d4b2f0745589104024dc1fc78',
             sv3.get('cpu_round', {}).get('sha256', {}).get('summary.json'))
    if set(paths2) != set(PATHS) or set(paths3) != set(PATHS):
        raise InputError(f'paths differ from the 11 expected: sv2 {sorted(paths2)}, sv3 {sorted(paths3)}')
    for name in PATHS:
        p2, p3 = paths2[name], paths3[name]
        comp = comparator(name)
        led.same(name, 'csv sha256', p2['sha256'], files3[name]['sha256'])
        led.same(name, 'gate threshold_exact', sv2['threshold_exact'], p3['score']['gate']['threshold_exact'])
        for row in ('test_main', 'test_aux22'):
            r2, r3 = p2[row], p3['score']['rows'][row]
            scope = f'{name}/{row}'
            led.same(scope, 'samples', r2['samples'], r3['samples'])
            led.same(scope, 'confusion_matrix', r2['confusion_matrix'], r3['confusion_matrix'])
            led.same(scope, 'correct', r2['correct'], sum(r3['confusion_matrix'][i][i] for i in range(5)))
            led.same(scope, 'accuracy', r2['accuracy'], r3['accuracy'])
            led.same(scope, 'macro_f1_NSVF_fixed4 exact', r2['macro_f1_exact'], r3['macro_f1_NSVF_fixed4_exact'])
            led.same(scope, 'macro_f1_NSVF_fixed4', r2['macro_f1_NSVF_fixed4'], r3['macro_f1_NSVF_fixed4'])
            led.only(scope, 'macro_f1 with xc_match = 0 beats counted wrong', 'sv2', r2['macro_f1_mismatches_wrong'])
            for k in RATES:
                led.same(scope, k, r2['rates'][k], r3[k])
            key_all = 'labels_equal_main' if row == 'test_main' else 'labels_equal_all'
            for method in (comp, 'fp32_A'):
                c2, a3 = r2['comparisons'][method], p3['agreement'][method]
                led.same(scope, f'labels equal to {method}', c2['matched'], a3[key_all])
                if row == 'test_aux22':
                    led.same(scope, f'max |logit error| vs {method}', c2['max_abs_logit_error'],
                             a3['logit_abs_error']['max'])
                else:
                    led.only(scope, f'max |logit error| vs {method}', 'sv2', c2['max_abs_logit_error'])
            if name == 'dpu_s0c':
                led.same(scope, 'xc_match = 0 beats', r2['xc_mismatches'], p3['xc_mismatch']['beats'])
            if row == 'test_main':
                t1, t2 = p3['tier1'], p3['tier2']
                led.same(scope, 'gate 19/20 passes', r2['gate_19_20_pass'], p3['score']['gate']['passes'])
                led.same(scope, 'reference', r2['reference'], t1['reference'])
                led.same(scope, 'tier1 difference', r2['tier1_difference'], t1['difference'])
                led.same(scope, 'tier1 passes', r2['tier1_pass'], t1['passes'])
                for k in RATES:
                    led.close(scope, f'tier2 drop {k}', r2['tier2_drops'][k], t2['drop'][k], DROP_TOLERANCE)
                warn2 = [k for k in RATES if r2['tier2_drops'][k] > TIER2_DROP]
                led.same(scope, 'tier2 warnings (drop > 0.02)', warn2, t2['warnings'])
                led.same(scope, 'SV2 tier2_pass == no SV3 warning', r2['tier2_pass'], not t2['warnings'])
            else:
                for field in ('gate_19_20_pass', 'tier1_difference', 'tier1_pass', 'tier2_pass'):
                    led.only(scope, field + ' (row reported only)', 'sv2', r2[field])
    return led


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--sv2', type=Path, required=True)
    ap.add_argument('--sv3', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--rerun', type=Path)
    ap.add_argument('--expect-script-sha256')
    ap.add_argument('--expect-cpu-zip-sha256')
    ap.add_argument('--expect-dpu-zip-sha256')
    args = ap.parse_args(argv)
    if args.output.exists():
        print(f'refusing to overwrite {args.output}', file=sys.stderr)
        return 2
    try:
        sv2, raw2 = load(args.sv2)
        sv3, raw3 = load(args.sv3)
        led = compare(sv2, sv3, {'script_sha256': args.expect_script_sha256,
                                 'cpu_zip_sha256': args.expect_cpu_zip_sha256,
                                 'dpu_zip_sha256': args.expect_dpu_zip_sha256})
        rerun = None
        if args.rerun:
            raw_r = args.rerun.read_bytes()
            lf2, lfr = raw2.replace(b'\r\n', b'\n'), raw_r.replace(b'\r\n', b'\n')
            rerun = {'sha256': sha256(raw_r), 'sha256_lf': sha256(lfr), 'sv2_sha256_lf': sha256(lf2),
                     'equal_after_crlf_to_lf': lf2 == lfr}
            led.same('rerun', 'SV2 file == SV3 rerun (CRLF -> LF)', sha256(lf2), sha256(lfr))
    except (InputError, KeyError, TypeError, IndexError, OSError) as exc:
        print(f'unusable input: {exc!r}', file=sys.stderr)
        return 2
    counts: dict[str, int] = {}
    for item in led.items:
        counts[item['status']] = counts.get(item['status'], 0) + 1
    report = {'schema': 'asi-ds2-t4-compare/1',
              'script_sha256': sha256(Path(__file__).read_bytes()),
              'sv2_report': {'name': args.sv2.name, 'sha256': sha256(raw2), 'sha256_lf': sha256(raw2.replace(b'\r\n', b'\n'))},
              'sv3_report': {'name': args.sv3.name, 'sha256': sha256(raw3)},
              'rerun': rerun, 'counts': counts,
              'differences': [i for i in led.items if i['status'] == 'DIFFERENT'],
              'items': led.items}
    with args.output.open('x', encoding='utf-8', newline='\n') as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False, allow_nan=False)
        fh.write('\n')
    print(f"{counts.get('equal', 0)} equal, {counts.get('DIFFERENT', 0)} different, "
          f"{sum(v for k, v in counts.items() if k.startswith('only_'))} on one side only")
    return 1 if counts.get('DIFFERENT') else 0


if __name__ == '__main__':
    sys.exit(main())
