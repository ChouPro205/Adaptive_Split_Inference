#!/usr/bin/env python3
"""The linked week 16 image, before it touches the dongle: run head_int8_run() out of zephyr.elf on an emulated
Cortex-M4 (Unicorn) and compare all 15 layers with SV3's integer reference, byte for byte.

  <python with unicorn and pyelftools> -B device/scripts/test_week16_int8_emulated.py --report-dir DIR
         [--random 200]
Both parameter modes (Flash, RAM copy) are run. This is the code the dongle will execute, DSP instructions (SMLAD,
SXTB16...) included, which the gcc host test does not cover. The kernel is not booted: Flash and initialized data are loaded, the FPU is switched on and the
function is called; one weight byte is then changed to show that the comparison detects it. Unicorn has no
cycle model. The core issues at most one instruction per cycle (IT may be folded and is not counted), so the
instruction count bounds the time from below; the time itself comes from the dongle. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_M4)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import week16_int8 as w16  # noqa: E402

RAM, RAM_SIZE = 0x20000000, 0x40000
WORK = 0x30000000                 # outside the nRF52840 RAM: input, result, stack, return and hook stubs
STUB_RETURN, STUB_HOOK, INPUT, RESULT = WORK, WORK + 0x10, WORK + 0x1000, WORK + 0x3000
STACK_TOP = WORK + 0x10000


class Emulator:
    def __init__(self, elf_path: Path, layers):
        self.layers, self.outputs, self.instructions = layers, {}, 0
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        uc.mem_map(0, 0x100000)
        uc.mem_map(RAM, RAM_SIZE)
        uc.mem_map(WORK, 0x10000)
        with open(elf_path, "rb") as f:
            elf = ELFFile(f)
            for segment in elf.iter_segments():
                if segment["p_type"] == "PT_LOAD" and segment["p_filesz"]:
                    uc.mem_write(segment["p_vaddr"], segment.data())
            symbols = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
        self.symbols, self.entry = symbols, symbols["head_int8_run"] | 1
        uc.mem_write(STUB_RETURN, b"\x00\xbf\x00\xbf")            # nop
        uc.mem_write(STUB_HOOK, b"\x70\x47")                      # bx lr
        uc.reg_write(UC_ARM_REG_C1_C0_2, 0xF << 20)               # CPACR and FPEXC: FPU on, as Zephyr does at boot
        uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        uc.hook_add(UC_HOOK_CODE, self._layer, begin=STUB_HOOK, end=STUB_HOOK)

    def _layer(self, uc, _address, _size, _user):
        layer, data, size = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        self.outputs[self.layers[layer]] = bytes(uc.mem_read(data, size))

    def set_params(self, mode: int) -> None:
        """head_int8_set_params(): 0 = Flash, 1 = RAM copy."""
        for register, value in ((UC_ARM_REG_R0, mode), (UC_ARM_REG_SP, STACK_TOP), (UC_ARM_REG_LR, STUB_RETURN | 1)):
            self.uc.reg_write(register, value)
        self.uc.emu_start(self.symbols["head_int8_set_params"] | 1, STUB_RETURN)
        if self.uc.reg_read(UC_ARM_REG_R0) != 0:
            raise SystemExit("this image has no RAM parameter buffer")

    def run(self, x: np.ndarray) -> tuple[dict, bytes, int]:
        uc, self.outputs = self.uc, {}
        uc.mem_write(INPUT, np.ascontiguousarray(x).astype("<f4").tobytes())
        uc.mem_write(RESULT, b"\xff" * 8)
        for register, value in ((UC_ARM_REG_R0, INPUT), (UC_ARM_REG_R1, RESULT), (UC_ARM_REG_R2, STUB_HOOK | 1),
                                (UC_ARM_REG_R3, 0), (UC_ARM_REG_SP, STACK_TOP), (UC_ARM_REG_LR, STUB_RETURN | 1)):
            uc.reg_write(register, value)
        uc.emu_start(self.entry, STUB_RETURN)
        status = uc.reg_read(UC_ARM_REG_R0)
        if status != 0 or uc.reg_read(UC_ARM_REG_SP) != STACK_TOP:
            raise SystemExit(f"head_int8_run returned {status:#x}")
        result = bytes(uc.mem_read(RESULT, 6))
        return self.outputs, result[:5], result[5]

    def stack_bytes(self, x: np.ndarray) -> int:
        """Stack used by head_int8_run and everything it calls."""
        size = 0x4000
        self.uc.mem_write(STACK_TOP - size, b"\xaa" * size)
        self.run(x)
        return size - next(i for i, b in enumerate(self.uc.mem_read(STACK_TOP - size, size)) if b != 0xAA)

    def count_instructions(self, x: np.ndarray) -> dict:
        """Instructions per layer, IT excluded (Thumb: from the blocks' code, 2 or 4 bytes each)."""
        counts, mark, cache = {}, [0, 0], {}

        def block(uc, address, size, _user):
            if address not in cache:
                code, n, i = uc.mem_read(address, size), 0, 0
                while i < size:
                    n += not (code[i + 1] == 0xBF and code[i] & 0xF)
                    i += 4 if (code[i + 1] >> 3) in (0x1D, 0x1E, 0x1F) else 2
                cache[address] = n
            if address == STUB_HOOK:
                counts[self.layers[uc.reg_read(UC_ARM_REG_R0)]] = mark[0] - mark[1]
                mark[1] = mark[0]
            mark[0] += cache[address]

        self.uc.ctl_flush_tb()                                    # the hook only enters newly translated blocks
        handle = self.uc.hook_add(UC_HOOK_BLOCK, block)
        self.run(x)
        self.uc.hook_del(handle)
        return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--random", type=int, default=200)
    args = parser.parse_args()
    package = w16.Package()
    beats = np.concatenate([package.beats, w16.random_beats(w16.RANDOM_SEED, args.random)])
    digests, labels = package.beat_digests(beats)
    emulator = Emulator(args.report_dir / "build/zephyr/zephyr.elf", package.layers)
    lines = []
    for mode, where in enumerate(("Flash", "RAM")):
        emulator.set_params(mode)
        for i, x in enumerate(beats):
            outputs, logits, label = emulator.run(x)
            for name in package.layers if i < len(package.beats) else ():
                assert w16.sha256_bytes(outputs[name]) == package.digest(i, name), f"{where} beat {i} layer {name}"
            assert w16.sha256_bytes(b"".join(outputs[n] for n in package.layers)) == digests[i], f"{where} beat {i}"
            assert logits == outputs["fc2"] and label == labels[i], f"{where} beat {i} label"
        counts, stack = emulator.count_instructions(package.beats[0]), emulator.stack_bytes(package.beats[0])
        total = sum(counts.values())
        lines.append(f"parameters in {where}: head stack {stack} B; golden beat 0: {total} instructions = "
                     f"{total / w16.MACS:.3f} per MAC, so at least {total / 64000:.0f} ms at 64 MHz: "
                     + ", ".join(f"{k} {v}" for k, v in counts.items()))
    address = emulator.symbols["sv3_s10i8_conv5_weights"] + 1000
    emulator.uc.mem_write(address, bytes([emulator.uc.mem_read(address, 1)[0] ^ 0x40]))
    emulator.uc.ctl_flush_tb()
    outputs, _, _ = emulator.run(package.beats[0])
    wrong = [n for n in package.layers if w16.sha256_bytes(outputs[n]) != package.digest(0, n)]
    assert wrong and wrong[0] == "conv5", wrong
    print(f"PASS test_week16_int8_emulated: {len(package.beats)} beats + {args.random} random beats equal on 15 "
          f"layers, parameters in Flash and in RAM; a changed conv5 weight is detected at {wrong[0]}")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
