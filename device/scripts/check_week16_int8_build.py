#!/usr/bin/env python3
"""Offline checks of the week 16 INT8 + Rice test image (called by build_week16_int8.ps1): Flash end before the
nonce store, no radio or NVS, SV3's parameter header, the DSP path of CMSIS-NN in the linked code, double rounding,
the contract's Rice codec compiled unmodified.

It also reports the Flash and RAM of the INT8 head and of the Rice codec, i.e. what they will add to the lab C
image; the parameter buffer in RAM is listed apart (head_int8_set_params). Reads only
build outputs, no device access. Exit 0 = PASS; writes <report-dir>/week16_build_check.json.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from check_week6_build import (APP_START, BIN_LIMIT, NVS_SIZE, NVS_START, elf_load_end, ram_static_bytes,
                               read_config, sha256, storage_partition)
from check_week13_build import ninja_deps, norm

CMSIS_FILES = ("arm_convolve_s8.c", "arm_nn_mat_mult_kernel_s8_s16.c", "arm_fully_connected_per_channel_s8.c",
               "arm_nn_vec_mat_mult_t_per_ch_s8.c", "arm_max_pool_s8.c")
# Functions that carry the multiply-accumulates: with the DSP path they hold SMLAD (two 16-bit MACs per cycle).
DSP_FUNCTIONS = ("arm_nn_mat_mult_kernel_s8_s16", "arm_nn_vec_mat_mult_t_per_ch_s8")
RICE_FILES = ("rice_v1.c", "i1v2_r1.c", "i1v2_codec.c")
PARAMS_RAM_BYTES = 64 * 5 * 64 + 3 * 4 * 64      # weights, bias, multiplier and shift of the largest convolution
WEEK13_BLE_BIN = 714324          # package A `ble` image of 22/12 (headroom 182,700 B)
WEEK13_BLE_RAM = 105020


def tool(name: str, *arguments: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise SystemExit(f"{name} not on PATH (run from build_week16_int8.ps1)")
    return subprocess.run([exe, *arguments], capture_output=True, text=True, check=True).stdout


def symbol_sizes(file: Path) -> dict:
    """name -> (size, in RAM) of every sized symbol of an ELF or object file (b, d = RAM)."""
    out = {}
    for text in tool("arm-zephyr-eabi-nm", "-S", str(file)).splitlines():
        match = re.match(r"^[0-9a-f]+ ([0-9a-f]+) (\w) (\S+)$", text)
        if match:
            out[match.group(3)] = (int(match.group(1), 16), match.group(2) in "bBdD")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", required=True, type=Path)
    args = parser.parse_args()
    output = args.report_dir / "week16_build_check.json"
    if output.exists():
        sys.exit(f"refusing to overwrite {output}")
    build = args.report_dir / "build"
    source = json.loads((args.report_dir / "source.json").read_text(encoding="utf-8-sig"))
    elf, binf = build / "zephyr/zephyr.elf", build / "zephyr/zephyr.bin"
    config = read_config(build / "zephyr/.config")
    load_end, load_start, segments = elf_load_end(elf)
    size, image = binf.stat().st_size, binf.read_bytes()
    commands = {norm(e["file"]): norm(e.get("command") or " ".join(e["arguments"]))
                for e in json.loads((build / "compile_commands.json").read_text(encoding="utf-8"))}
    flags = {name: next((c for f, c in commands.items() if f.endswith("/" + name)), "")
             for name in (*CMSIS_FILES, "head_int8.c", *RICE_FILES)}
    headers = sorted({d for deps in ninja_deps(build).values() for d in deps
                      if d.lower().endswith("/head_int8_parameters.h")})
    symbols = symbol_sizes(elf)
    smlad = {name: len(re.findall(r"\bsmlad", tool("arm-zephyr-eabi-objdump", "-d", f"--disassemble={name}",
                                                   str(elf)))) for name in DSP_FUNCTIONS}
    # The head's own symbols come from its object file: a static name such as `buffers` also exists elsewhere.
    objects = list(build.rglob("head_int8.c.obj"))
    if len(objects) != 1:
        sys.exit(f"expected one head_int8.c.obj, found {len(objects)}")
    head = {name: v for name, v in symbols.items()
            if name.startswith(("arm_nn_", "arm_convolve_", "arm_fully_", "arm_max_pool_", "arm_s8_"))}
    head.update(symbol_sizes(objects[0]))
    rice_flash = sum(s for n, (s, ram) in symbols.items() if not ram and n.startswith(("rice1_", "i1r1_")))
    head_flash = sum(s for s, ram in head.values() if not ram)
    head_ram = sum(s for s, ram in head.values() if ram)
    single = "CMSIS_NN_USE_SINGLE_ROUNDING"
    checks = {
        "flash_load_offset_0x1000": int(config.get("CONFIG_FLASH_LOAD_OFFSET", "-1"), 0) == APP_START,
        "flash_load_size_limits_to_nvs": int(config.get("CONFIG_FLASH_LOAD_SIZE", "0"), 0) == BIN_LIMIT,
        "image_starts_at_app_start": load_start == APP_START,
        "image_ends_before_nonce_store": load_end <= NVS_START and size == load_end - load_start,
        "storage_partition_0xdc000_16k": storage_partition(
            (build / "zephyr/zephyr.dts").read_text(encoding="utf-8")) == (NVS_START, NVS_SIZE),
        "no_radio_no_nvs": not any(config.get(k) == "y" for k in ("CONFIG_BT", "CONFIG_NVS")),
        "usb_console": config.get("CONFIG_USB_DEVICE_STACK_NEXT") == "y" and config.get("CONFIG_PRINTK") == "y",
        "build_id_and_package_in_image": all(source[k].encode() in image for k in (
            "build_id", "package_manifest_sha256", "params_header_sha256", "rice_header_sha256")),
        "one_parameter_header_and_it_is_sv3s": len(headers) == 1 and
        sha256(Path(headers[0])) == source["params_header_sha256"],
        "cmsis_nn_compiled_for_cortex_m4": all("-mcpu=cortex-m4" in f for f in flags.values()),
        "double_rounding": not any(single in f for f in flags.values()) and
        config.get("CONFIG_CMSIS_NN_USE_SINGLE_ROUNDING") != "y",
        "dsp_path_linked": all(n > 0 for n in smlad.values()),
        "head_no_fast_math": "-fno-fast-math" in flags["head_int8.c"] and "-ffp-contract=off" in flags["head_int8.c"],
        "head_ram_in_symbols": head_ram == 12800 + PARAMS_RAM_BYTES + 1,      # + 1: the mode flag
        "rice_codec_of_the_contract": all("contracts/" in f.replace("\\", "/") for n, f in flags.items()
                                          if n in RICE_FILES) and " -O2" in flags["rice_v1.c"],
        "head_fits_the_ble_image": WEEK13_BLE_BIN + head_flash <= BIN_LIMIT,
    }
    report = {
        "schema": "week16-int8-build-check/1", "status": "PASS" if all(checks.values()) else "FAIL",
        "scope": "STATIC_BUILD_ONLY; bytes and cycles need the dongle (week16_int8.py lab)",
        "variant": source["variant"], "build_id": source["build_id"], "checks": checks,
        "elf_sha256": sha256(elf), "bin_sha256": sha256(binf), "bin_bytes": size, "bin_limit_bytes": BIN_LIMIT,
        "headroom_bytes": BIN_LIMIT - size, "image_end_hex": hex(load_end), "load_segments": segments,
        "ram_static_bytes": ram_static_bytes(elf),
        "head_flash_bytes": head_flash, "head_ram_bytes": head_ram, "head_params_ram_bytes": PARAMS_RAM_BYTES,
        "rice_flash_bytes": rice_flash,
        "head_flash_parts": {"parameters": sum(s for n, (s, r) in head.items() if n.startswith("sv3_")),
                             "code_and_tables": sum(s for n, (s, r) in head.items()
                                                    if not r and not n.startswith("sv3_"))},
        "ble_image_estimate": {"bin_bytes": WEEK13_BLE_BIN + head_flash,
                               "headroom_bytes": BIN_LIMIT - WEEK13_BLE_BIN - head_flash,
                               "ram_static_bytes": WEEK13_BLE_RAM + head_ram},
        "smlad_instructions": smlad,
        "optimization": {n: re.findall(r"(?<=\s)-O\w+", f) for n, f in flags.items()},
        "head_symbols": {n: s for n, (s, _) in sorted(head.items()) if not n.startswith("sv3_")},
    }
    output.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"image {size} B, end {hex(load_end)} / limit {hex(NVS_START)}, headroom {BIN_LIMIT - size} B; RAM static "
          f"{report['ram_static_bytes']} B")
    print(f"INT8 head alone: Flash {head_flash} B, RAM {head_ram} B (of which {PARAMS_RAM_BYTES} B parameter buffer); "
          f"Rice and r1 frames: Flash {rice_flash} B; estimate in the ble image: "
          f"{report['ble_image_estimate']}")
    print(f"RESULT: {report['status']} ({source['variant']})")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
