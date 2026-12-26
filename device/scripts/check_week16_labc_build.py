#!/usr/bin/env python3
"""Offline checks of a lab C image (called by build_week16_labc.ps1): Flash end before the nonce store, the plan and
beats of experiments/labc, package A's FP32 weights and SV3's INT8 parameters (the only copies the compiler read), the
radio, encryption and console settings of the session, the numerics flags of weeks 4 to 16.

Reads only build outputs, no device access. Exit 0 = PASS; writes <report-dir>/week16_build_check.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from check_week6_build import (APP_START, BIN_LIMIT, NVS_SIZE, NVS_START, elf_load_end, ram_static_bytes,
                               read_config, sha256, storage_partition)
from check_week13_build import R3_DIR_MARK, ninja_deps, norm
from check_week16_int8_build import CMSIS_FILES, DSP_FUNCTIONS, PARAMS_RAM_BYTES, symbol_sizes, tool
from week16_int8 import MANIFEST_SHA256

CONTRACT_FILES = ("rice_v1.c", "i1v2_r1.c", "i1v2_codec.c")
NUMERICS = ("head_int8.c", "head_fast.c", "quantization.c", "labc_ops.c")
RAM_BYTES = 256 * 1024
USB = ("CONFIG_USB_DEVICE_STACK", "CONFIG_USB_DEVICE_STACK_NEXT", "CONFIG_SERIAL", "CONFIG_CONSOLE", "CONFIG_PRINTK")
# The radio of the H5 image (weeks 7 and 11), so that E_sw, P_conn and C stay comparable.
RADIO = {"CONFIG_BT_MAX_CONN": "1", "CONFIG_BT_L2CAP_TX_MTU": "247", "CONFIG_BT_BUF_ACL_TX_SIZE": "251",
         "CONFIG_BT_BUF_ACL_TX_COUNT": "4", "CONFIG_BT_USER_PHY_UPDATE": "y", "CONFIG_BT_USER_DATA_LEN_UPDATE": "y",
         "CONFIG_BT_CTLR_PHY_CODED": "y", "CONFIG_BT_CTLR_TX_PWR_DYNAMIC_CONTROL": "y"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", required=True, type=Path)
    args = parser.parse_args()
    output = args.report_dir / "week16_build_check.json"
    if output.exists():
        sys.exit(f"refusing to overwrite {output}")
    build = args.report_dir / "build"
    source = json.loads((args.report_dir / "source.json").read_text(encoding="utf-8-sig"))
    session, mode = source["session"], source["mode"]
    elf, binf = build / "zephyr/zephyr.elf", build / "zephyr/zephyr.bin"
    config = read_config(build / "zephyr/.config")
    load_end, load_start, segments = elf_load_end(elf)
    size, image, ram = binf.stat().st_size, binf.read_bytes(), ram_static_bytes(elf)
    commands = {norm(e["file"]): norm(e.get("command") or " ".join(e["arguments"]))
                for e in json.loads((build / "compile_commands.json").read_text(encoding="utf-8"))}

    def flags(name: str) -> str:
        return next((c for f, c in commands.items() if f.endswith("/" + name)), "")

    read = {d for deps in ninja_deps(build).values() for d in deps}
    headers = {n: sorted(d for d in read if d.lower().endswith("/" + n)) for n in ("head_parameters.h", "head_int8_parameters.h")}
    symbols = symbol_sizes(elf)
    smlad = {n: len(re.findall(r"\bsmlad", tool("arm-zephyr-eabi-objdump", "-d", f"--disassemble={n}", str(elf))))
             for n in DSP_FUNCTIONS}

    def on(key: str) -> bool:
        return config.get(key) == "y"

    def only(name: str, expected: str) -> bool:
        return len(headers[name]) == 1 and sha256(Path(headers[name][0])) == expected

    radio = session != "bench"
    ble_files = [f for f in commands if f.endswith("/ble_link.c")]
    checks = {
        "flash_load_offset_and_size": (int(config.get("CONFIG_FLASH_LOAD_OFFSET", "-1"), 0),
                                       int(config.get("CONFIG_FLASH_LOAD_SIZE", "0"), 0)) == (APP_START, BIN_LIMIT),
        "image_starts_at_app_start": load_start == APP_START,
        "image_ends_before_nonce_store": load_end <= NVS_START and size == load_end - load_start,
        "storage_partition_0xdc000_16k": storage_partition(
            (build / "zephyr/zephyr.dts").read_text(encoding="utf-8")) == (NVS_START, NVS_SIZE),
        "ram_fits": ram <= RAM_BYTES,
        "build_id_plan_beats_in_image": all(source[k].encode() in image for k in ("build_id", "plan_sha256", "beats_sha256")),
        "console_only_in_usb_mode": (on("CONFIG_LABC_USB") and all(map(on, USB[1:]))) if mode == "usb"
        else on("CONFIG_LABC_AUTO") and not any(map(on, USB)),
        "radio_as_in_h5": (all(config.get(k) == v for k, v in RADIO.items()) and not on("CONFIG_BT_GAP_AUTO_UPDATE_CONN_PARAMS")
                           and len(ble_files) == 1 and "/week11/" in ble_files[0]) if radio else not on("CONFIG_BT") and not ble_files,
        "encryption_only_in_c3": (on("CONFIG_BT_SMP") and on("CONFIG_BT_SMP_SC_PAIR_ONLY") and not on("CONFIG_BT_BONDABLE"))
        if session == "c3" else not on("CONFIG_BT_SMP"),
        "answer_carries_edge_state": on("CONFIG_LABC_WANT_STATE"),
        "int8_params_as_chosen": on("CONFIG_LABC_INT8_PARAMS_RAM") == (source["int8_params"] == "RAM") ==
        (symbols.get("params_ram", (0, False)) == (PARAMS_RAM_BYTES, True)),
        "fp32_weights_of_package_a": only("head_parameters.h", source["head_parameters_sha256"]) and
        not any(R3_DIR_MARK in d for d in read) and R3_DIR_MARK not in flags("head_fast.c"),
        "int8_parameters_of_sv3": only("head_int8_parameters.h", source["params_header_sha256"]) and
        source["package_manifest_sha256"] == MANIFEST_SHA256,
        "cmsis_nn_dsp_double_rounding": all("-mcpu=cortex-m4" in flags(n) and "SINGLE_ROUNDING" not in flags(n) for n in CMSIS_FILES)
        and not on("CONFIG_CMSIS_NN_USE_SINGLE_ROUNDING") and all(n > 0 for n in smlad.values()),
        "numerics_flags": all("-ffp-contract=off" in flags(n) and "-fno-fast-math" in flags(n) for n in NUMERICS),
        "codec_of_the_contract": all("contracts/" in flags(n) for n in CONTRACT_FILES) and " -O2" in flags("rice_v1.c"),
    }
    report = {
        "schema": "week16-labc-build-check/1", "status": "PASS" if all(checks.values()) else "FAIL",
        "scope": "STATIC_BUILD_ONLY", "variant": source["variant"], "build_id": source["build_id"], "session": session, "mode": mode,
        "int8_params": source["int8_params"], "plan_sha256": source["plan_sha256"], "checks": checks,
        "elf_sha256": sha256(elf), "bin_sha256": sha256(binf), "bin_bytes": size, "bin_limit_bytes": BIN_LIMIT,
        "headroom_bytes": BIN_LIMIT - size, "image_end_hex": hex(load_end), "load_segments": segments,
        "ram_static_bytes": ram, "smlad_instructions": smlad,
        "optimization": {n: re.findall(r"(?<=\s)-O\w+", flags(n)) for n in (*NUMERICS, *CONTRACT_FILES, *CMSIS_FILES)},
    }
    output.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"image {size} B, headroom {BIN_LIMIT - size} B; RAM static {ram} B")
    print(f"RESULT: {report['status']} ({source['variant']})")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
