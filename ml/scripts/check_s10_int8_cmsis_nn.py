"""Check C8 of the s10 INT8 plan: the whole network through CMSIS-NN equals s10_int8_ref.py byte for byte.

  python -B ml/scripts/check_s10_int8_cmsis_nn.py --package <dir with s10_int8_params.npz and the golden files>
         --cmsis-nn <CMSIS-NN source tree of NCS v3.4.0, commit d20117c9e88cf9018d6fa06744dddac700c3e3a1>
         [--random 500] [--seed 20261219] [--out report.json]

What it does (no MITDB data is read; the golden beats are already in the package):
- compiles SV1's host shim (device/week14/host_test/cmsis_nn_shim.c, read from Git object 4b56fad by default) with the
  CMSIS-NN sources, exactly as device/scripts/test_week14_cmsis_nn_host.py does (plain C path, gcc -O2), plus a small C
  function for the input step of the plan: q = clamp(roundf(x * inv_scale) + zp, -128, 127) in float32;
- chains the CMSIS-NN calls layer by layer (8 conv + ReLU, 4 max pool, fc1, fc2, per-channel quantization) for the 20
  golden beats, for --random beats drawn around the calibrated input range, and for edge-case beats (zeros, saturation,
  exact rounding ties of the input step);
- compares every layer of every beat with s10_int8_ref.run (bytes), the label, and for the golden beats the per-layer
  SHA-256 and the q_in bytes stored in s10_int8_golden20.json.
Exit 0 only if every byte matches. The DSP path of the Cortex-M4 is not covered: SV1 checks it on the dongle.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s10_int8_ref as ref  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SHIM_OBJECT = '4b56fad:device/week14/host_test/cmsis_nn_shim.c'
CMSIS_COMMIT = 'd20117c9e88cf9018d6fa06744dddac700c3e3a1'
INPUT_C = r'''
#include <math.h>
#include <stdint.h>
/* Input step of the s10 INT8 plan: one float32 multiply, roundf (half away from zero), then clamp. */
int quantize_input_c(const float *x, int n, float inv_scale, int zero_point, int8_t *q)
{
	for (int i = 0; i < n; ++i) {
		float r = roundf(x[i] * inv_scale);
		if (r > 1000.0f) r = 1000.0f;
		if (r < -1000.0f) r = -1000.0f;
		int32_t v = (int32_t)r + zero_point;
		q[i] = (int8_t)(v < -128 ? -128 : (v > 127 ? 127 : v));
	}
	return 0;
}
'''


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_shim(source):
    if Path(source).is_file():
        return Path(source).read_bytes(), str(source)
    data = subprocess.run(['git', 'show', source], cwd=ROOT, check=True, capture_output=True).stdout
    return data, source


def build(cmsis: Path, shim_bytes: bytes, work: Path):
    source = cmsis / 'Source'
    files = [*source.glob('ConvolutionFunctions/*_s8*.c'), *source.glob('FullyConnectedFunctions/*_s8.c'),
             *source.glob('PoolingFunctions/*_s8.c'),
             *(p for p in source.glob('NNSupportFunctions/*.c') if 'lstm' not in p.name and 'svdf' not in p.name)]
    if not files:
        raise SystemExit(f'No CMSIS-NN sources under {cmsis}')
    shim = work / 'cmsis_nn_shim.c'
    shim.write_bytes(shim_bytes)
    extra = work / 'input_step.c'
    extra.write_text(INPUT_C, encoding='utf-8')
    library = work / ('nn.dll' if os.name == 'nt' else 'libnn.so')
    compiler = os.environ.get('CC', 'gcc')
    flags = ['-O2', '-w', *([] if os.name == 'nt' else ['-fPIC']), '-static-libgcc', '-shared']
    subprocess.run([compiler, *flags, '-o', str(library), str(shim), str(extra), f'-I{cmsis / "Include"}',
                    *map(str, sorted(files))], check=True, stdin=subprocess.DEVNULL)
    if os.name == 'nt' and shutil.which(compiler):
        os.add_dll_directory(str(Path(shutil.which(compiler)).parent))
    version = subprocess.run([compiler, '--version'], capture_output=True, text=True).stdout.splitlines()[0]
    return ctypes.CDLL(str(library)), {'compiler': version, 'flags': flags, 'sources': len(files)}


def ptr(a):
    return a.ctypes.data_as(ctypes.c_void_p)


def i32(a):
    return np.ascontiguousarray(np.asarray(a).reshape(-1), dtype=np.int32)


def cmsis_forward(lib, p, x):
    """One float32 beat [360] -> dict layer -> int8 array (same shapes as s10_int8_ref.SHAPES)."""
    out = {}
    x = np.ascontiguousarray(x, dtype=np.float32)
    q = np.zeros((360, 1), np.int8)
    inv = ctypes.c_float(float(np.float32(ref.scalar(p, 'input_inv_scale'))))
    if lib.quantize_input_c(ptr(x), 360, inv, int(ref.scalar(p, 'input_zero_point')), ptr(q)) != 0:
        raise SystemExit('input step failed')
    out['q_in'] = q
    z = q
    for name in ref.LAYERS[1:13]:
        length, channels = z.shape
        if name.startswith('conv'):
            w = np.ascontiguousarray(p[f'{name}_w'], dtype=np.int8)
            c_out = w.shape[0]
            y = np.zeros((length, c_out), np.int8)
            status = lib.shim_conv(ptr(z), length, channels, ptr(w), c_out, ptr(i32(p[f'{name}_b'])),
                                   ptr(i32(p[f'{name}_mult'])), ptr(i32(p[f'{name}_shift'])),
                                   int(ref.scalar(p, f'{name}_zp_in')), int(ref.scalar(p, f'{name}_zp_out')),
                                   int(ref.scalar(p, f'{name}_act_min')), ptr(y))
        else:
            y = np.zeros((length // 2, channels), np.int8)
            status = lib.shim_pool(ptr(z), length, channels, ptr(y))
        if status != 0:
            raise SystemExit(f'CMSIS-NN returned {status} at {name}')
        out[name] = z = y
    flat = np.ascontiguousarray(z.reshape(-1))
    for name in ('fc1', 'fc2'):
        w = np.ascontiguousarray(p[f'{name}_w'], dtype=np.int8)
        y = np.zeros(w.shape[0], np.int8)
        status = lib.shim_fc(ptr(flat), w.shape[1], ptr(w), w.shape[0], ptr(i32(p[f'{name}_b'])),
                             ptr(i32(p[f'{name}_mult'])), ptr(i32(p[f'{name}_shift'])), 1,
                             int(ref.scalar(p, f'{name}_zp_in')), int(ref.scalar(p, f'{name}_zp_out')),
                             int(ref.scalar(p, f'{name}_act_min')), ptr(y))
        if status != 0:
            raise SystemExit(f'CMSIS-NN returned {status} at {name}')
        out[name] = flat = y
    return out


def edge_beats(p, rng):
    """Zeros, both saturations, and beats whose input products are exact .5 ties for roundf."""
    scale = float(ref.scalar(p, 'input_scale'))
    inv = np.float32(ref.scalar(p, 'input_inv_scale'))
    beats = [np.zeros(360, np.float32), np.full(360, 1e4*scale, np.float32), np.full(360, -1e4*scale, np.float32)]
    ties = []
    for k in range(-140, 140):
        for target in (k + 0.5, k - 0.5):
            x = np.float32(target/float(inv))
            for cand in (x, np.nextafter(x, np.float32(np.inf)), np.nextafter(x, np.float32(-np.inf))):
                if float(np.float32(cand*inv)) == target:
                    ties.append(cand)
                    break
    ties = np.array(ties, np.float32)
    if len(ties):
        for _ in range(2):
            beats.append(rng.choice(ties, 360).astype(np.float32))
    return np.stack(beats), int(len(ties))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--package', type=Path, required=True)
    parser.add_argument('--cmsis-nn', type=Path, required=True)
    parser.add_argument('--shim', default=SHIM_OBJECT, help='file path or Git object of the shim')
    parser.add_argument('--random', type=int, default=500)
    parser.add_argument('--seed', type=int, default=20261219)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()

    params_path = args.package/'s10_int8_params.npz'
    golden_npz, golden_json = args.package/'s10_int8_golden20.npz', args.package/'s10_int8_golden20.json'
    p = ref.load_params(params_path)
    golden = np.load(golden_npz, allow_pickle=False)
    meta = json.loads(golden_json.read_text(encoding='utf-8'))
    shim_bytes, shim_source = read_shim(args.shim)
    rng = np.random.default_rng(args.seed)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:   # Windows keeps the loaded DLL
        lib, toolchain = build(args.cmsis_nn, shim_bytes, Path(tmp))
        lo = (-128 - float(ref.scalar(p, 'input_zero_point')))*float(ref.scalar(p, 'input_scale'))
        hi = (127 - float(ref.scalar(p, 'input_zero_point')))*float(ref.scalar(p, 'input_scale'))
        centre, half = (lo + hi)/2, (hi - lo)/2
        random = (centre + half*rng.standard_normal((args.random, 360))*0.6).astype(np.float32)
        edges, ties = edge_beats(p, rng)
        sets = {'golden': golden['x'].astype(np.float32), 'random': random, 'edge': edges}

        report = {'check': 'C8 of ml/configs/s10_int8_ptq_plan_v1.json: CMSIS-NN host C path vs s10_int8_ref.py',
                  'package': {f.name: sha256_file(f) for f in (params_path, golden_npz, golden_json)},
                  'reference_sha256': sha256_file(Path(ref.__file__)),
                  'cmsis_nn': {'path_name': args.cmsis_nn.name, 'expected_commit': CMSIS_COMMIT},
                  'shim': {'source': shim_source, 'sha256': hashlib.sha256(shim_bytes).hexdigest()},
                  'input_step_c_sha256': hashlib.sha256(INPUT_C.encode('utf-8')).hexdigest(),
                  'toolchain': toolchain, 'seed': args.seed, 'tie_values': ties, 'sets': {}}
        failures = []
        for set_name, xs in sets.items():
            want, label = ref.run(p, xs)
            layers_equal = {name: 0 for name in ref.LAYERS}
            beats_equal = 0
            for i, x in enumerate(xs):
                got = cmsis_forward(lib, p, x)
                same = True
                for name in ref.LAYERS:
                    if np.array_equal(got[name].reshape(want[name][i].shape), want[name][i]):
                        layers_equal[name] += 1
                    else:
                        same = False
                        if len(failures) < 10:
                            diff = got[name].reshape(want[name][i].shape).astype(int) - want[name][i].astype(int)
                            failures.append({'set': set_name, 'beat': i, 'layer': name,
                                             'bytes_differing': int((diff != 0).sum()),
                                             'max_abs_diff': int(np.abs(diff).max())})
                if int(np.argmax(got['fc2'])) != int(label[i]):
                    same = False
                if set_name == 'golden':
                    beat = meta['beats'][i]
                    if bytes(got['q_in'].reshape(-1).view(np.uint8)).hex() != beat['q_in_hex']:
                        same = False
                        failures.append({'set': 'golden', 'beat': i, 'layer': 'q_in', 'json': 'q_in_hex differs'})
                    for name in ref.LAYERS:
                        if ref.layer_sha256(got[name].reshape(ref.SHAPES[name])) != beat['layer_sha256'][name]:
                            same = False
                            failures.append({'set': 'golden', 'beat': i, 'layer': name, 'json': 'sha256 differs'})
                beats_equal += same
            report['sets'][set_name] = {'beats': len(xs), 'beats_byte_equal': beats_equal,
                                        'layers_byte_equal': layers_equal}
            print(f'{set_name}: {beats_equal}/{len(xs)} beats equal on all 15 layers and the label')
        report['failures'] = failures
        report['result'] = 'PASS' if not failures and all(
            s['beats_byte_equal'] == s['beats'] for s in report['sets'].values()) else 'FAIL'
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))  # LF on every OS
    print(report['result'], json.dumps(failures[:3]))
    return 0 if report['result'] == 'PASS' else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
