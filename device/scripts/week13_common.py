"""Shared definitions of the week 13 D1/D4 tools (package A head on the week 9 dev path).

Week 13 changes one thing in the week 9 E_dev measurement (W13-D2): head_parameters.h becomes
package A's (checkpoint A, the model of the paper's accuracy numbers). The W8-D3 sample set, the
W9-D4 plan, the sources and the session rules stay the week 9 ones. The week 9 tools are hash-locked
and anchored to the R3 weights (refs.csv of week 9, the s = 2 gate against the W8-D3 set), so the week
13 tools reuse them through this module:
  - package A is authenticated by its manifest (f005b3ea...) and the files the tools read;
  - refs (generate_week13_refs.py): q/scale SHA-256 of the 50 W8-D3 samples at every s through the
    host C path of week 9 (device/week9/host_test/dev_shim.c + week7/head_fast.c + week5 quantizer,
    gcc, the firmware's numerics flags) with package A's header instead of R3's. Gates: shapes and
    payload bytes = tensor_sizes.csv; at s = 0 (no head) every row equals the week 9 refs (same input,
    same quantizer); at s >= 1 rows differ from week 9 (other weights);
  - golden (week13_golden.py): the 20 golden beats of package A (train DS1, z_s0..z_s10 from
    PyTorch) through the same C head on the host, strict tolerance of weeks 4-5 (max |error| < 1e-3)
    and the same argmax at s = 10.
"""
from __future__ import annotations

import csv
import ctypes as ct
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import week9_common as w9

ROOT = w9.ROOT
w8 = w9.w8
# The week 9 loader (R3 refs), kept before week13_lab.py replaces week9_common.load_refs in its process.
load_refs_week9 = w9.load_refs
PACKAGE_A = ROOT / "ml" / "data" / "package-a" / "m1-v4-package-a-20261105-v1"
PACKAGE_MANIFEST_SHA256 = "f005b3ea4e2440186bce4218c537b12f3b54fe734631c56a90c2378748aedf2f"
HEADER_SHA256 = "552bc7eb3960ce84e17d30ce20f9c82f40468130457828892ae5c0fbeb78833e"
R3_HEADER_SHA256 = "3f811758ca6fc6a8fdefa74ff50ccb48031c006e9a12b617604dad033657487b"
GRAPH = ROOT / "device" / "generated" / "week4_graph.h"
GRAPH_SHA256 = "b91b5cd664cae32f03e49b91669bb337fbea950c575d2b0a0da8959818d37b6c"
WEEK7 = ROOT / "device" / "week7"
WEEK9 = ROOT / "device" / "week9"
DEV_SHIM = WEEK9 / "host_test" / "dev_shim.c"
HEAD_SHIM = WEEK7 / "host_test" / "head_shim.c"
CFLAGS = ["-std=c11", "-O2", "-ffp-contract=off", "-fno-fast-math", "-shared", "-fPIC",
          "-Wall", "-Wextra", "-Werror", "-Wno-unknown-pragmas"]
GOLDEN_TOLERANCE = 1e-3          # weeks 4-5 strict gate (verify_week4_host.py, accept_week5_mcu.py)
GOLDEN_COUNT = 20
# Filled from the first PASS output of generate_week13_refs.py (deterministic: a regenerated
# directory gives the same refs.csv).
REFS_A_ANCHORS = {
    "refs.csv": "54859b4aa5691c326b47398322d95c273c2e730a0530eaeca5763a1178f30134",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_package(directory: Path = PACKAGE_A) -> dict:
    """path -> manifest entry of package A, after checking the manifest and the header."""
    directory = Path(directory)
    if sha256_file(directory / "manifest.json") != PACKAGE_MANIFEST_SHA256:
        raise SystemExit(f"{directory}/manifest.json is not package A ({PACKAGE_MANIFEST_SHA256})")
    entries = {e["path"]: e for e in json.loads((directory / "manifest.json").read_text(encoding="utf-8"))["files"]}
    if entries.get("firmware/head_parameters.h", {}).get("sha256") != HEADER_SHA256:
        raise SystemExit("package A manifest does not list the expected head_parameters.h")
    check_files(directory, entries, ["firmware/head_parameters.h"])
    if sha256_file(GRAPH) != GRAPH_SHA256:
        raise SystemExit(f"{GRAPH} differs from the week 4/5 anchor")
    return entries


def check_files(directory: Path, entries: dict, names) -> None:
    for name in names:
        if sha256_file(Path(directory) / name) != entries[name]["sha256"]:
            raise SystemExit(f"package A file {name} differs from its manifest")


def cc() -> str:
    compiler = os.environ.get("CC") or shutil.which("gcc")
    if not compiler:
        raise SystemExit("gcc not found (set CC, e.g. C:\\msys64\\ucrt64\\bin\\gcc.exe)")
    return compiler


def build_dev_shim(work: Path, samples: Path, package: Path = PACKAGE_A) -> ct.CDLL:
    """dev_shim.c (week 9, unchanged) as a shared library with package A's header. Include order as
    generate_week9_refs.py, with the package A firmware directory in place of R3's."""
    out = Path(work) / ("dev_shim_a.dll" if os.name == "nt" else "dev_shim_a.so")
    cmd = [cc(), *CFLAGS,
           "-I", str(WEEK7), "-I", str(ROOT / "device" / "src"), "-I", str(ROOT / "device" / "generated"),
           "-I", str(ROOT / "device" / "week5"), "-I", str(Path(package) / "firmware"), "-I", str(samples),
           "-o", str(out), str(DEV_SHIM), str(WEEK7 / "head_fast.c"), str(ROOT / "device" / "week5" / "quantization.c")]
    subprocess.run(cmd, check=True)
    lib = ct.CDLL(str(out))
    lib.shim_set_sha256.restype = ct.c_char_p
    lib.shim_sample_id.restype = ct.c_char_p
    lib.shim_sample_id.argtypes = [ct.c_uint]
    lib.shim_head_quant.argtypes = [ct.c_uint, ct.c_uint, ct.c_char_p, ct.c_uint, ct.c_char_p, ct.c_uint,
                                    ct.POINTER(ct.c_uint), ct.POINTER(ct.c_uint)]
    return lib


def build_head_shim(work: Path, inputs_dir: Path, package: Path = PACKAGE_A) -> ct.CDLL:
    """week7/host_test/head_shim.c (unchanged) with package A's header and the golden inputs written as
    week4_inputs.h in inputs_dir (listed before device/generated, which holds the R3 inputs)."""
    out = Path(work) / ("head_shim_a.dll" if os.name == "nt" else "head_shim_a.so")
    cmd = [cc(), *CFLAGS,
           "-I", str(inputs_dir), "-I", str(WEEK7), "-I", str(ROOT / "device" / "src"),
           "-I", str(ROOT / "device" / "generated"), "-I", str(Path(package) / "firmware"),
           "-o", str(out), str(HEAD_SHIM), str(WEEK7 / "head_fast.c")]
    subprocess.run(cmd, check=True)
    lib = ct.CDLL(str(out))
    lib.shim_run.argtypes = [ct.c_int, ct.c_uint, ct.c_uint, ct.POINTER(ct.c_uint32), ct.c_uint]
    return lib


def load_refs_a(directory: Path, sample_set: w8.SampleSet) -> dict:
    """(sample, split) -> Ref of a PASS generate_week13_refs.py directory (stands in for
    week9_common.load_refs in the week 13 lab wrapper)."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("schema") != "week13-refs/1" or manifest.get("status") != "PASS"
            or manifest.get("set_sha256") != sample_set.set_sha256
            or manifest.get("head_parameters_sha256") != HEADER_SHA256):
        raise ValueError(f"{directory} is not a PASS week 13 (package A) reference set of {sample_set.set_sha256}")
    for name, digest in REFS_A_ANCHORS.items():
        actual = sha256_file(directory / name)
        if actual != digest or manifest["outputs_sha256"].get(name) != digest:
            raise ValueError(f"{name} SHA-256 {actual} differs from the week 13 anchor or its manifest")
    refs = w9.read_refs_csv(directory / "refs.csv")
    sizes = w9.tensor_sizes()
    if sorted(refs) != [(n, s) for n in range(w9.ROUNDS) for s in range(w9.SPLITS)]:
        raise ValueError("refs.csv does not hold samples 0..49 x splits 0..10")
    for (n, s), r in refs.items():
        if r.sample_id != sample_set.samples[n].sample_id or (r.channels, r.length, r.bytes_payload) != sizes[s]:
            raise ValueError(f"refs.csv differs from the W8-D3 set or tensor_sizes.csv at n={n} s={s}")
    return refs


def write_refs_csv(path: Path, rows: list) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=w9.REFS_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def golden_inputs_header(sample_ids: list, inputs) -> str:
    """week4_inputs.h in the week 4 layout (WEEK4_SAMPLE_COUNT, week4_sample_ids, week4_inputs) holding
    package A's golden z_s0 (FP32 bits written as C99 hex floats, exact)."""
    lines = ["/* GENERATED by device/scripts/week13_golden.py from package A golden/z_s0.npy - do not edit. */",
             "#ifndef WEEK4_INPUTS_H", "#define WEEK4_INPUTS_H",
             f"#define WEEK4_SAMPLE_COUNT {len(sample_ids)}U",
             f'#define WEEK4_MANIFEST_SHA256 "{PACKAGE_MANIFEST_SHA256}"',
             "static const char *const week4_sample_ids[WEEK4_SAMPLE_COUNT] = {"]
    lines += [f'    "{sid}",' for sid in sample_ids]
    lines += ["};", f"static const float week4_inputs[WEEK4_SAMPLE_COUNT][{len(inputs[0])}] = {{"]
    for row in inputs:
        lines.append("    {")
        values = [float(v).hex() + "f" for v in row]
        for i in range(0, len(values), 6):
            lines.append("        " + ", ".join(values[i:i + 6]) + ",")
        lines.append("    },")
    lines += ["};", "#endif", ""]
    return "\n".join(lines)
