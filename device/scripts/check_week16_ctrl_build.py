#!/usr/bin/env python3
"""Offline checks of the controller replay image (called by build_week16_ctrl.ps1): Flash end before the nonce store, no
radio or NVS, ctrl.c of the repository with the flags of the lab image, the generated table; sizes of controller_spec.md 7.3.
Reads only build outputs. Exit 0 = PASS; writes <report-dir>/week16_build_check.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from check_week6_build import (APP_START, BIN_LIMIT, NVS_SIZE, NVS_START, elf_load_end, ram_static_bytes,
                               read_config, sha256, storage_partition)
from check_week13_build import ninja_deps, norm
from check_week16_int8_build import symbol_sizes

TABLE_LIMIT, STATE_LIMIT = 4096, 512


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
    flags = next((c for f, c in commands.items() if f.endswith("/week16/ctrl/ctrl.c")), "")
    tables = {d for deps in ninja_deps(build).values() for d in deps if d.lower().endswith("/ctrl_table.h")}
    code = sum(s for s, ram in symbol_sizes(next(build.rglob("ctrl.c.obj"))).values() if not ram)
    main_object = symbol_sizes(next(p for p in build.rglob("main.c.obj") if "app.dir" in str(p)))
    # The tables are static in ctrl_table.h: every sized read-only symbol of main.c that the header names.
    names = {n for n in main_object if n in Path(next(iter(tables))).read_text(encoding="utf-8")} if tables else set()
    table = sum(main_object[n][0] for n in names if n.startswith("ctrl_") and not main_object[n][1])
    state = main_object.get("ctrl", (0, False))
    checks = {
        "flash_load_offset_and_size": (int(config.get("CONFIG_FLASH_LOAD_OFFSET", "-1"), 0),
                                       int(config.get("CONFIG_FLASH_LOAD_SIZE", "0"), 0)) == (APP_START, BIN_LIMIT),
        "image_ends_before_nonce_store": load_start == APP_START and load_end <= NVS_START and size == load_end - load_start,
        "storage_partition_0xdc000_16k": storage_partition(
            (build / "zephyr/zephyr.dts").read_text(encoding="utf-8")) == (NVS_START, NVS_SIZE),
        "no_radio_no_nvs": not any(config.get(k) == "y" for k in ("CONFIG_BT", "CONFIG_NVS")),
        "usb_pipe_without_printk": config.get("CONFIG_USB_DEVICE_STACK_NEXT") == "y" and config.get("CONFIG_PRINTK") != "y",
        "build_id_and_table_in_image": all(source[k].encode() in image for k in ("build_id", "table_sha256")),
        "one_table_and_it_is_the_generated_one": len(tables) == 1 and sha256(Path(next(iter(tables)))) == source["table_sha256"],
        "controller_flags": "-ffp-contract=off" in flags and "-fno-fast-math" in flags and " -O2" in flags and "-mfpu" in flags,
        "table_below_4_kB": 0 < table < TABLE_LIMIT,
        "state_below_512_B": 0 < state[0] < STATE_LIMIT and state[1],
    }
    report = {"schema": "week16-ctrl-build-check/1", "status": "PASS" if all(checks.values()) else "FAIL", "scope": "STATIC_BUILD_ONLY",
              "variant": source["variant"], "build_id": source["build_id"], "checks": checks, "elf_sha256": sha256(elf),
              "bin_sha256": sha256(binf), "bin_bytes": size, "image_end_hex": hex(load_end), "load_segments": segments,
              "ram_static_bytes": ram_static_bytes(elf), "controller": {"code_bytes": code, "table_bytes": table, "state_bytes": state[0]}}
    output.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    print(f"image {size} B; controller: code {code} B, table {table} B, state {state[0]} B")
    print(f"RESULT: {report['status']} ({source['variant']})")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
