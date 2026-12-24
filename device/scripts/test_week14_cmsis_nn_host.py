"""CMSIS-NN of NCS v3.4.0 against the integer arithmetic of the s10 INT8 plan (TFLite double rounding).

device/host/.venv python -B device/scripts/test_week14_cmsis_nn_host.py [--cmsis-nn D:/ncs/v3.4.0/modules/lib/cmsis-nn]
Random tensors with the shapes of checkpoint A; no MITDB data. gcc on PATH or CC. Host C path only: the Cortex-M4
DSP path is checked on the dongle with the golden beats.
"""
import argparse
import ctypes
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SHIM = Path(__file__).resolve().parents[1] / "week14/host_test/cmsis_nn_shim.c"
CONVS = [(1, 16, 360), (16, 16, 360), (16, 32, 180), (32, 32, 180), (32, 48, 90), (48, 48, 90), (48, 64, 45),
         (64, 64, 45)]


def build(cmsis: Path):
    source = cmsis / "Source"
    files = [*source.glob("ConvolutionFunctions/*_s8*.c"), *source.glob("FullyConnectedFunctions/*_s8.c"),
             *source.glob("PoolingFunctions/*_s8.c"),
             *(p for p in source.glob("NNSupportFunctions/*.c") if "lstm" not in p.name and "svdf" not in p.name)]
    library = Path(tempfile.mkdtemp()) / ("nn.dll" if os.name == "nt" else "libnn.so")
    subprocess.run([os.environ.get("CC", "gcc"), "-O2", "-w", *([] if os.name == "nt" else ["-fPIC"]), "-shared",
                    "-o", str(library), str(SHIM), f"-I{cmsis / 'Include'}", *map(str, files)], check=True,
                   stdin=subprocess.DEVNULL)
    return ctypes.CDLL(str(library))


def quantize_multiplier(m: float) -> tuple[int, int]:
    fraction, exponent = math.frexp(m)
    q = math.floor(fraction * 2 ** 31 + 0.5)
    return (q // 2, exponent + 1) if q == 2 ** 31 else (q, exponent)


def requantize(value: int, multiplier: int, shift: int) -> int:
    """SaturatingRoundingDoublingHighMul, then RoundingDivideByPOT (gemmlowp definitions)."""
    product = value * (1 << max(shift, 0)) * multiplier
    nudged = product + (2 ** 30 if product >= 0 else 1 - 2 ** 30)
    high = abs(nudged) // 2 ** 31 * (1 if nudged >= 0 else -1)      # C division truncates
    right = max(-shift, 0)
    mask = (1 << right) - 1
    return (high >> right) + ((high & mask) > (mask >> 1) + (high < 0))


def reference(acc, scales, zp_out, act_min):
    return np.array([[max(act_min, min(127, requantize(int(a), *scales[c]) + zp_out)) for c, a in enumerate(row)]
                     for row in acc], np.int8)


def pointer(a):
    return a.ctypes.data_as(ctypes.c_void_p)


def arrays(scales):
    return (np.array([m for m, _ in scales], np.int32), np.array([s for _, s in scales], np.int32))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cmsis-nn", type=Path, default=Path("D:/ncs/v3.4.0/modules/lib/cmsis-nn"))
    lib, rng, cases = build(parser.parse_args().cmsis_nn), np.random.default_rng(20261217), 0
    for c_in, c_out, length in CONVS:
        for variant in range(3):
            x = rng.integers(-128, 128, (length, c_in)).astype(np.int8)
            w = rng.integers(-127, 128, (c_out, 5, c_in)).astype(np.int8)
            b = rng.integers(-20000, 20000, c_out).astype(np.int32)
            zp = -128 if c_in > 1 else int(rng.integers(-60, 60))
            real = 2.0 ** (-rng.integers(6, 12, c_out).astype(float) if variant == 2     # exact ties
                           else rng.uniform(-12, -7, c_out))
            scales = [quantize_multiplier(float(v)) for v in real]
            padded = np.pad(x.astype(np.int64) - zp, ((2, 2), (0, 0)))
            acc = np.stack([np.einsum("kc,okc->o", padded[i:i + 5], w.astype(np.int64)) for i in range(length)]) + b
            want, got = reference(acc, scales, -128, -128), np.zeros((length, c_out), np.int8)
            m, s = arrays(scales)
            assert lib.shim_conv(pointer(x), length, c_in, pointer(w), c_out, pointer(b), pointer(m), pointer(s),
                                 zp, -128, -128, pointer(got)) == 0
            assert (want > -128).mean() > 0.05 and np.array_equal(got, want), (c_in, c_out, length, variant)
            cases += 1
    for per_channel in (1, 0):
        for c_in, c_out, zp_out in [(1408, 32, -128), (32, 5, 17)] * 4:
            x = rng.integers(-128, 128, c_in).astype(np.int8)
            w = rng.integers(-127, 128, (c_out, c_in)).astype(np.int8)
            b = rng.integers(-9999, 9999, c_out).astype(np.int32)
            scales = [quantize_multiplier(float(v)) for v in 2.0 ** rng.uniform(-14, -9, c_out)]
            if not per_channel:
                scales = [scales[0]] * c_out
            acc = ((x.astype(np.int64) + 128) @ w.T.astype(np.int64) + b)[None]
            want, got = reference(acc, scales, zp_out, -128)[0], np.zeros(c_out, np.int8)
            m, s = arrays(scales)
            assert lib.shim_fc(pointer(x), c_in, pointer(w), c_out, pointer(b), pointer(m), pointer(s), per_channel,
                               -128, zp_out, -128, pointer(got)) == 0
            assert np.array_equal(got, want), (per_channel, c_in, c_out)
            cases += 1
    for length, channels in [(360, 16), (180, 32), (90, 48), (45, 64)]:
        x = rng.integers(-128, 128, (length, channels)).astype(np.int8)
        got = np.zeros((length // 2, channels), np.int8)
        assert lib.shim_pool(pointer(x), length, channels, pointer(got)) == 0
        assert np.array_equal(got, x[:length // 2 * 2].reshape(-1, 2, channels).max(axis=1)), length
        cases += 1
    print(f"PASS test_week14_cmsis_nn_host: {cases} trường hợp trùng từng byte")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
