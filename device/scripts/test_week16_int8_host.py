#!/usr/bin/env python3
"""Host test of device/week16/head_int8.c: the C file that goes into the firmware, compiled with gcc and the
CMSIS-NN sources (plain C path), against SV3's integer reference, byte for byte on all 15 layers.

  device/host/.venv python -B device/scripts/test_week16_int8_host.py [--random 200] [--cmsis-nn DIR]
20 golden beats (DS1 train), 5 edge beats, random beats of the firmware's RANDOM command; also checks the label
rule on ties and the checker of week16_int8.py on a simulated session (good, and with one wrong byte).
gcc on PATH or CC. The DSP path of the Cortex-M4 is covered by test_week16_int8_emulated.py and by the dongle.
"""
from __future__ import annotations

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import week16_int8 as w16  # noqa: E402

DEVICE = w16.ROOT / "device"
HOOK = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p)


class Result(ctypes.Structure):
    _fields_ = [("logits", ctypes.c_int8 * 5), ("label", ctypes.c_uint8)]


def build(cmsis: Path, package: Path, work: Path):
    source = cmsis / "Source"
    files = [*source.glob("ConvolutionFunctions/*_s8*.c"), *source.glob("FullyConnectedFunctions/*_s8.c"),
             *source.glob("PoolingFunctions/*_s8.c"),
             *(p for p in source.glob("NNSupportFunctions/*.c") if "lstm" not in p.name and "svdf" not in p.name)]
    compiler, library = os.environ.get("CC", "gcc"), work / ("head.dll" if os.name == "nt" else "libhead.so")
    include = [f"-I{cmsis / 'Include'}", f"-I{package}"]
    head = work / "head_int8.o"
    fpic = [] if os.name == "nt" else ["-fPIC"]
    subprocess.run([compiler, "-O2", "-Wall", "-Wextra", "-Werror", "-ffp-contract=off", *fpic, "-c", "-o", str(head),
                    str(DEVICE / "week16/head_int8.c"), *include], check=True, stdin=subprocess.DEVNULL)
    subprocess.run([compiler, "-O2", "-w", *fpic, "-static-libgcc", "-shared", "-o", str(library), str(head), *include,
                    *map(str, sorted(files)), "-lm"], check=True, stdin=subprocess.DEVNULL)
    if os.name == "nt" and shutil.which(compiler):
        os.add_dll_directory(str(Path(shutil.which(compiler)).parent))
    lib = ctypes.CDLL(str(library))
    lib.head_int8_run.argtypes = [ctypes.c_void_p, ctypes.POINTER(Result), HOOK, ctypes.c_void_p]
    lib.head_int8_ram_bytes.restype = ctypes.c_size_t
    return lib


def run(lib, x: np.ndarray, layers) -> tuple[dict, Result]:
    out, result = {}, Result()

    @HOOK
    def hook(layer, data, size, _user):
        out[layers[layer]] = ctypes.string_at(data, size)

    x = np.ascontiguousarray(x, np.float32)
    assert lib.head_int8_run(x.ctypes.data, ctypes.byref(result), hook, None) == 0
    return out, result


def session_lines(package, seed: int, count: int) -> list:
    """The lines a correct dongle prints."""
    lines = [f"READY WEEK16 build=test variant=int8-usb package_manifest_sha256={w16.MANIFEST_SHA256} "
             f"params_header_sha256={package.files['head_int8_parameters.h']}"]
    for i in range(len(package.beats)):
        lines += [f"VL beat={i} layer={n} sha256={package.digest(i, n)} equal=1" for n in package.layers]
        logits = ",".join(str(v) for v in package.outputs["fc2"][i])
        lines.append(f"VB beat={i} status=0 logits={logits} label={package.labels[i]} equal=1")
    lines.append(f"VERIFY END beats_equal={len(package.beats)} layers_equal={len(package.beats) * 15}")
    digests, labels = package.beat_digests(w16.random_beats(seed, count))
    lines += [f"RB beat={i} status=0 label={labels[i]} sha256={digests[i]}" for i in range(count)]
    lines += [f"RANDOM END seed={seed} count={count} failed=0", *(f"BR run={i} beat={i % 20} cyc=13000000"
                                                                  for i in range(100)),
              "BENCH END runs=100 cpu_hz=64000000", "STACK main used=2000 size=8192"]
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cmsis-nn", type=Path, default=Path("D:/ncs/v3.4.0/modules/lib/cmsis-nn"))
    parser.add_argument("--random", type=int, default=200)
    args = parser.parse_args()
    package = w16.Package()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:      # Windows keeps the loaded DLL
        lib = build(args.cmsis_nn, w16.PACKAGE, Path(tmp))
        for i, x in enumerate(package.beats):
            out, result = run(lib, x, package.layers)
            for name in package.layers:
                assert w16.sha256_bytes(out[name]) == package.digest(i, name), (i, name)
            assert result.label == package.labels[i] and bytes(result.logits) == out["fc2"], i
        beats = w16.random_beats(w16.RANDOM_SEED, args.random)
        digests, labels = package.beat_digests(beats)
        for i, x in enumerate(beats):
            out, result = run(lib, x, package.layers)
            assert w16.sha256_bytes(b"".join(out[n] for n in package.layers)) == digests[i], i
            assert result.label == labels[i], i
        ram = lib.head_int8_ram_bytes()
    lines = session_lines(package, 7, 100)
    good = w16.check_log(lines, package, {"status": "PASS", "build_id": "test"})
    assert good["status"] == "PASS", good["checks"]
    victim = next(i for i, t in enumerate(lines) if t.startswith("VL beat=3 layer=conv5 "))
    wrong = lines[:victim] + [lines[victim].replace("sha256=", "sha256=0")] + lines[victim + 1:]
    failed = [k for k, ok in w16.check_log(wrong, package, None)["checks"].items() if not ok]
    assert failed == ["verify_all_layers_equal"], failed
    assert w16.check_log([t for t in lines if t != lines[victim]], package, None)["status"] == "FAIL"
    assert w16.check_log(lines, package, {"status": "PASS", "build_id": "other"})["status"] == "FAIL"
    print(f"PASS test_week16_int8_host: {len(package.beats)} beats + {args.random} random beats equal on 15 layers; "
          f"static RAM {ram} B; checker accepts a good log and rejects 3 bad ones")
    return 0


if __name__ == "__main__":
    sys.exit(main())
