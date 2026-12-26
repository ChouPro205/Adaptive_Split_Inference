#!/usr/bin/env python3
"""Week 16, CH7: s10 INT8 head and RICE-V1 codec on the dongle: inputs, lab session and checker.

  generate  authenticate SV3's package ml/results/s10-int8-v1 and write week16_int8_golden.h (20 golden
            beats + 5 edge beats, SHA-256 of the 15 layers of each) and week16_rice_golden.h for the firmware
  lab       DEVICE STEP: the INT8 commands with the parameters in Flash, then in RAM, then the Rice
            commands (week16_rice.py), over USB CDC, then the checker
  check     the checker alone, on the cdc.log of a session (also a session of the first image, 25/12: INT8
            from Flash only)

The standard is s10_int8_ref.py of the package: the checker recomputes every digest from it and does not
rely on the comparison printed by the dongle. DS1 train beats only; no DS2 file is read.
Run with device/host/.venv. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKAGE = ROOT / "ml/results/s10-int8-v1"
MANIFEST_SHA256 = "85320b92d09ff6511b7ee4649a036e0c3813a69bd1306e0bc85db968ae52913c"
FILES = ("head_int8_parameters.h", "s10_int8_golden20.json", "s10_int8_golden20.npz", "s10_int8_params.npz",
         "s10_int8_ref.py")
GOLDEN = 20
EDGE_SEED = 20261225
RANDOM_SEED, RANDOM_COUNT = 20261225, 200
MACS = 5258016
BENCH_RUNS = 100
MODES = ("FLASH", "RAM")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


class Package:
    """The authenticated package, its reference module and the 25 beats of the firmware."""

    def __init__(self, directory: Path = PACKAGE):
        self.directory = Path(directory)
        if sha256_file(self.directory / "manifest.json") != MANIFEST_SHA256:
            raise SystemExit(f"{self.directory}/manifest.json is not the approved package {MANIFEST_SHA256}")
        self.files = json.loads((self.directory / "manifest.json").read_text(encoding="utf-8"))["files"]
        for name in FILES:
            if sha256_file(self.directory / name) != self.files[name]:
                raise SystemExit(f"{name} differs from the package manifest")
        spec = importlib.util.spec_from_file_location("s10_int8_ref", self.directory / "s10_int8_ref.py")
        self.ref = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ref)
        self.layers = self.ref.LAYERS
        self.params = self.ref.load_params(self.directory / "s10_int8_params.npz")
        with np.load(self.directory / "s10_int8_golden20.npz", allow_pickle=False) as golden:
            stored = {name: golden[name] for name in golden.files}
        self.beats = np.concatenate([stored["x"], self.edge_beats()]).astype(np.float32)
        self.outputs, self.labels = self.ref.run(self.params, self.beats)
        meta = json.loads((self.directory / "s10_int8_golden20.json").read_text(encoding="utf-8"))["beats"]
        if len(meta) != GOLDEN or len(stored["x"]) != GOLDEN:
            raise SystemExit("the package does not hold 20 golden beats")
        for i, beat in enumerate(meta):
            same = stored["label"][i] == self.labels[i] and \
                beat["logits_int8"] == self.outputs["fc2"][i].tolist() and \
                sha256_bytes(self.beats[i].astype("<f4").tobytes()) == beat["x_float32_le_sha256"] and \
                all(self.digest(i, n) == beat["layer_sha256"][n] for n in self.layers) and \
                all(np.array_equal(stored[n][i], self.outputs[n][i]) for n in self.layers)
            if not same:
                raise SystemExit(f"golden beat {i} does not reproduce with the reference")

    def edge_beats(self) -> np.ndarray:
        """Zeros, both saturations of the input, and two beats of exact .5 ties of the input rounding."""
        inv = np.float32(self.ref.scalar(self.params, "input_inv_scale"))
        ties = []
        for k in range(-141, 141):
            x = np.float32((k + 0.5) / float(inv))
            for cand in (x, np.nextafter(x, np.float32(np.inf)), np.nextafter(x, np.float32(-np.inf))):
                if float(np.float32(cand * inv)) == k + 0.5:
                    ties.append(cand)
                    break
        if len(ties) < 100:
            raise SystemExit("too few exact rounding ties for the edge beats")
        rng = np.random.default_rng(EDGE_SEED)
        big = np.float32(1e4)
        return np.stack([np.zeros(360, np.float32), np.full(360, big), np.full(360, -big),
                         *(rng.choice(np.array(ties, np.float32), 360) for _ in range(2))]).astype(np.float32)

    def digest(self, beat: int, layer: str) -> str:
        return self.ref.layer_sha256(self.outputs[layer][beat])

    def beat_digests(self, x: np.ndarray) -> tuple[list, list]:
        """For each beat: SHA-256 of its 15 layers one after another, and the label."""
        outputs, labels = self.ref.run(self.params, x)
        digests = [sha256_bytes(b"".join(np.ascontiguousarray(outputs[n][i]).tobytes() for n in self.layers))
                   for i in range(len(x))]
        return digests, [int(v) for v in labels]


def random_beats(seed: int, count: int) -> np.ndarray:
    """The xorshift32 stream of the RANDOM command: x = (top 16 bits - 32768) / 2048."""
    state, values = seed, np.empty(count * 360, np.float32)
    for i in range(values.size):
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        values[i] = ((state >> 16) - 32768) / 2048
    return values.reshape(count, 360)


# ---------------------------------------------------------------------------------- generate

def golden_header(package: Package) -> str:
    beats = len(package.beats)
    out = ["/* GENERATED by device/scripts/week16_int8.py from the package ml/results/s10-int8-v1 (manifest",
           f" * {MANIFEST_SHA256}) - do not edit.",
           " * Beats 0..19: golden beats (MITDB DS1 train); 20..24: zeros, both input saturations, two beats of",
           " * exact rounding ties. Inputs as float32 bit patterns; SHA-256 of the INT8 bytes of each layer. */",
           "#ifndef WEEK16_INT8_GOLDEN_H", "#define WEEK16_INT8_GOLDEN_H", "#include <stdint.h>",
           f"#define WEEK16_INT8_GOLDEN {GOLDEN}u", f"#define WEEK16_INT8_BEATS {beats}u",
           f"#define WEEK16_INT8_LAYERS {len(package.layers)}u",
           f"static const uint32_t week16_int8_input_bits[{beats}][360] = {{"]
    for x in package.beats.astype("<f4").view("<u4"):
        out.append("\t{")
        out += ["\t\t" + ", ".join(f"0x{v:08x}u" for v in x[i:i + 8]) + "," for i in range(0, 360, 8)]
        out.append("\t},")
    out += ["};", f"static const uint8_t week16_int8_layer_sha256[{beats}][{len(package.layers)}][32] = {{"]
    for i in range(beats):
        out.append("\t{")
        for name in package.layers:
            digest = bytes.fromhex(package.digest(i, name))
            out.append(f"\t\t{{ /* {name} */")
            out += ["\t\t\t" + ", ".join(f"0x{b:02x}" for b in digest[j:j + 16]) + "," for j in (0, 16)]
            out.append("\t\t},")
        out.append("\t},")
    out += ["};", f"static const uint8_t week16_int8_labels[{beats}] = {{",
            "\t" + ", ".join(str(int(v)) for v in package.labels) + ",", "};", "#endif", ""]
    return "\n".join(out)


def cmd_generate(args) -> int:
    package = Package(args.package)
    args.out.mkdir(parents=True, exist_ok=True)
    header = args.out / "week16_int8_golden.h"
    if header.exists():
        raise SystemExit(f"refusing to overwrite {header}")
    header.write_bytes(golden_header(package).encode("ascii"))
    print(f"PASS golden header: {GOLDEN} golden + {len(package.beats) - GOLDEN} edge beats, {sha256_file(header)}")
    import week16_rice
    header = args.out / "week16_rice_golden.h"
    if header.exists():
        raise SystemExit(f"refusing to overwrite {header}")
    header.write_bytes(week16_rice.golden_header().encode("ascii"))
    print(f"PASS Rice header: {sha256_file(header)}")
    return 0


# ---------------------------------------------------------------------------------- check

def check_mode(lines: list, package: Package) -> tuple[dict, dict]:
    """INT8 lines of one parameter mode -> checks, results."""
    from week6_common import kv
    rows = {tag: [kv(t) for t in lines if t.startswith(tag + " ")] for tag in ("VL", "VB", "RB", "BR", "LC")}
    end, rnd, bench = (next((kv(t) for t in reversed(lines) if t.startswith(tag)), {})
                       for tag in ("VERIFY END", "RANDOM END", "BENCH END"))
    beats = len(package.beats)
    want = {(str(i), n): package.digest(i, n) for i in range(beats) for n in package.layers}
    got = {(r.get("beat"), r.get("layer")): r.get("sha256") for r in rows["VL"]}
    equal = [k for k in want if got.get(k) == want[k]]
    logits = {r.get("beat"): (r.get("logits"), r.get("label")) for r in rows["VB"]}
    want_logits = {str(i): (",".join(str(v) for v in package.outputs["fc2"][i]), str(int(package.labels[i])))
                   for i in range(beats)}
    count = int(rnd.get("count", 0))
    digests, labels = package.beat_digests(random_beats(int(rnd["seed"]), count)) if count else ([], [])
    random_equal = sum(r.get("sha256") == digests[i] and r.get("label") == str(labels[i]) and r.get("beat") == str(i)
                       for i, r in enumerate(rows["RB"][:count]))
    cycles = np.array([int(r["cyc"]) for r in rows["BR"]], np.int64)
    checks = {
        "verify_all_layers_equal": len(rows["VL"]) == len(want) and len(equal) == len(want),
        "verify_logits_and_labels_equal": len(rows["VB"]) == beats and logits == want_logits,
        "device_comparison_agrees": end.get("beats_equal") == str(beats) and end.get("layers_equal") == str(len(want)),
        "random_beats_equal": count >= 100 and len(rows["RB"]) == count and random_equal == count,
        "bench_complete": len(cycles) == BENCH_RUNS and bench.get("runs") == str(BENCH_RUNS) and
        bench.get("cpu_hz") == "64000000",
    }
    out = {"layers_equal": f"{len(equal)}/{len(want)}", "random": {"seed": rnd.get("seed"), "equal": f"{random_equal}/{count}"}}
    if len(cycles):
        out["bench"] = {"runs": len(cycles), "cycles_mean": float(cycles.mean()), "cycles_min": int(cycles.min()),
                        "cycles_max": int(cycles.max()), "ms_mean": float(cycles.mean() / 64000),
                        "cycles_per_mac": float(cycles.mean() / MACS), "macs": MACS}
        out["layer_cycles"] = {r["layer"]: int(r["cyc_mean"]) for r in rows["LC"]}
    return checks, out


def check_log(lines: list, package: Package, build: dict | None) -> dict:
    """lines = device lines of one session (text only); build = the image's build check, if known."""
    from week6_common import kv
    ready, stack = (next((kv(t) for t in reversed(lines) if t.startswith(tag)), {})
                    for tag in ("READY WEEK16", "STACK main "))
    first_image = "rice_header_sha256" not in ready            # 2efaf7b, 25/12: no PARAMS command, no Rice
    parts, mode = {"FLASH": []}, "FLASH"
    for text in lines:
        if text.startswith("PARAMS mode="):
            mode = kv(text)["mode"]
            parts.setdefault(mode, [])
        parts[mode].append(text)
    checks = {
        "image_uses_the_approved_package": ready.get("package_manifest_sha256") == MANIFEST_SHA256 and
        ready.get("params_header_sha256") == package.files["head_int8_parameters.h"],
        "image_is_the_checked_build": build is None or (build["status"] == "PASS" and
                                                        ready.get("build") == build["build_id"]),
        "no_error_line": not any(t.startswith(("ERROR", "BENCH ERROR", "RICEBENCH ERROR")) for t in lines),
        "main_stack_margin_1k": bool(stack) and int(stack["size"]) - int(stack["used"]) >= 1024,
    }
    modes = {}
    for name in MODES[:1] if first_image else MODES:
        mode_checks, modes[name.lower()] = check_mode(parts.get(name, []), package)
        checks |= {f"{name.lower()}_{k}": ok for k, ok in mode_checks.items()}
    report = {
        "schema": "week16-int8-check/2", "status": "",
        "scope": "dongle on laptop USB power: correctness and CPU time, never energy numbers",
        "checks": checks, "build_id": ready.get("build"), "package_manifest_sha256": MANIFEST_SHA256,
        "golden_beats": GOLDEN, "edge_beats": len(package.beats) - GOLDEN, "main_stack": stack,
        "head_ram_bytes": ready.get("head_ram"), "int8_params_in": modes,
    }
    if not first_image:
        import week16_rice
        report["rice"] = week16_rice.check(lines, package.beats, kv)
        checks |= report["rice"].pop("checks")
        checks["rice_header_is_the_generated_one"] = ready.get("rice_header_sha256") == \
            sha256_bytes(week16_rice.golden_header().encode("ascii"))
    report["status"] = "PASS" if all(checks.values()) else "FAIL"
    return report


def write_check(out: Path, report: dict) -> int:
    path = out / "check_int8.json"
    if path.exists():
        raise SystemExit(f"refusing to overwrite {path}")
    path.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in report["checks"].items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    for name, mode in report["int8_params_in"].items():
        if "bench" in mode:
            b = mode["bench"]
            print(f"s10 INT8, parameters in {name}: {b['ms_mean']:.2f} ms, {b['cycles_per_mac']:.3f} cycles/MAC "
                  f"(min {b['cycles_min']}, max {b['cycles_max']} cycles)")
    if "bench" in report.get("rice", {}):
        b = report["rice"]["bench"]
        print(f"RICE-V1 encoder: {b['us_mean']:.1f} us (min {b['cycles_min']}, max {b['cycles_max']} cycles), body "
              f"{b['body_length_mean']:.1f} B on average over the 20 golden beats")
    print(f"RESULT: {report['status']} -> {path}")
    return 0 if report["status"] == "PASS" else 1


def load_build(report_dir: Path | None) -> dict | None:
    return json.loads((report_dir / "week16_build_check.json").read_text(encoding="utf-8")) if report_dir else None


def cmd_check(args) -> int:
    import week6_common as wc
    lines = [t for _, t in wc.read_capture(args.session / "cdc.log") if not t.startswith("#HOST")]
    return write_check(args.session, check_log(lines, Package(args.package), load_build(args.report_dir)))


# ---------------------------------------------------------------------------------- lab

def cmd_lab(args) -> int:
    import week6_lab as w6
    import week16_rice
    package, build = Package(args.package), load_build(args.report_dir)     # before touching the dongle
    out = w6.new_out(args.out)
    (out / "session.json").write_bytes((json.dumps({
        "schema": "week16-int8-session/1", "command": sys.argv, "started_utc": datetime.now(timezone.utc).isoformat(),
        "tool_sha256": {n: sha256_file(HERE / n) for n in ("week16_int8.py", "week16_rice.py", "week6_lab.py", "week6_common.py")},
        "report_dir": str(args.report_dir), "scope": "laptop USB power: no energy numbers"}, indent=2) + "\n")
        .encode("utf-8"))
    cdc = w6.Cdc(args.port, out / "cdc.log")
    try:
        cdc.open()
        cdc.wait(r"^READY WEEK16 ", 0, 20)
        int8 = (("VERIFY", "VERIFY END", 180), ("BENCH", "BENCH (END|ERROR)", 180), ("LAYERS", "LAYERS END", 60),
                (f"RANDOM {args.seed} {args.count}", "RANDOM END|ERROR", 60 + args.count))
        for command, end, timeout in (
                *((c for mode in MODES for c in ((f"PARAMS {mode}", "PARAMS mode=|ERROR", 10), *int8))),
                ("RICE", "RICE END", 60),
                (f"RICERANDOM {week16_rice.RANDOM_SEED} {week16_rice.RANDOM_COUNT}", "RICERANDOM END|ERROR", 60),
                ("RICEBENCH", "RICEBENCH (END|ERROR)", 60), ("STACK", "STACK END", 10)):
            print(cdc.wait(f"^({end})", cdc.send(command), timeout)[1])
    finally:
        cdc.close()
    args.session = out
    return cmd_check(args)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", type=Path, default=PACKAGE)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("generate")
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("lab")
    p.add_argument("--port")
    p.add_argument("--out", required=True)
    p.add_argument("--report-dir", type=Path, required=True, help="output of build_week16_int8.ps1")
    p.add_argument("--seed", type=int, default=RANDOM_SEED)
    p.add_argument("--count", type=int, default=RANDOM_COUNT)
    p = sub.add_parser("check")
    p.add_argument("--session", type=Path, required=True)
    p.add_argument("--report-dir", type=Path)
    args = parser.parse_args()
    return {"generate": cmd_generate, "lab": cmd_lab, "check": cmd_check}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
