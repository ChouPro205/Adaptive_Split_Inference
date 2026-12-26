#!/usr/bin/env python3
"""Week 16, CH8: plans of lab C (protocol G5 v2 §17.2), committed before the first session of 04/01/2027.

  write  --output <dir>   beats.csv (the 50 DS1 beats), plan_<session>.csv, manifest.json; deterministic
  check  --plans <dir>    the files equal what this script writes now, and every rule below holds
  header --plans <dir> --session <name> --output <file.h>   plan of one session for the firmware
  inputs --plans <dir> --output <file.h>                    the 50 beats as hexadecimal floats for the firmware

Sessions (one firmware image and one PPK2 capture each, at most 16 minutes):
  bench  radio never on: heads s0, s2, s10-fp32, s10-int8 and the Rice encoder, two passes. Needs no edge.
  c1     C1 + C2b: heads with the radio off, on, on, off; between the two "on" blocks connected idle at base
         and at k100 while the edge switches EDGE_STATUS (500 ms) on and off every 30 s
  c2     C2: 10 rounds over base, k100, l9, coded-k30, each visit 5 beats of s0-raw, s0-rice, s10-fp32 and
         s10-int8: 50 cycles per cell, each of the 50 beats once, and 10 entries into every radio state
  c3     C3: s0-raw and s2 at base and k100, link encryption off and on in alternating connections
C4 (3.7 V) runs the bench and c2 images again with another supply.

Every beat owns a slot of 800 ms. The cycle starts `delay` after the start of its slot: 800 ms is close to a
multiple of every connection interval used, so without it all cycles of a cell would start at the same few
phases of the connection event (seen in H5, week 12). In c2 the delays of a cell are stratified over one
effective interval k*(1+L); in c3 they are uniform.
Only metadata and beats of DS1 are read. Run with device/host/.venv.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import struct
import sys
from collections import Counter
from dataclasses import astuple, dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import week11_common as w11  # noqa: E402

ROOT = w11.ROOT
DATA = ROOT / "ml/data/processed/mitdb-ds1ds2-m1-v3-r2"
REF = ROOT / "contracts/i1v2_r1_ref"
SLOT_MS = 800
SEED = 20270104
BEATS = 50
STATES = tuple(next(s for s in w11.STATES if s.name == n) for n in ("base", "k100", "L9", "coded-k30"))
STATE_IDS = ("base", "k100", "l9", "coded-k30")
BASE, K100, L9, CODED = range(4)
ACTIONS = ("s0-raw", "s0-rice", "s2-int8", "s10-fp32", "s10-int8")
S0_RAW, S0_RICE, S2, S10_FP32, S10_INT8 = range(5)
OPS = ("STATE", "IDLE", "BEAT", "HEAD", "ENC", "RADIO", "SECURE")
STATE, IDLE, BEAT, HEAD, ENC, RADIO, SECURE = range(7)
SESSIONS = ("bench", "c1", "c2", "c3")
ENC_REPEATS = (1, 100)
STATUS_TOGGLE_S = 30           # the edge switches EDGE_STATUS every 30 s during the c1 idle blocks
LIMIT_S = 16 * 60


@dataclass(frozen=True)
class Entry:
    index: int
    block: int
    op: int
    state: int                 # radio state in force (STATE: the target)
    arg: int                   # BEAT, HEAD: action; RADIO: 0 off, 1 on; else 0
    sample: int                # BEAT, HEAD, ENC: position in beats.csv; else 0
    value: int                 # BEAT: delay in 0.1 ms; IDLE: ms; ENC: encodes per pulse; else 0


class Stream:
    """One splitmix64 stream: Fisher-Yates and uniform integers by rejection (week9_common)."""

    def __init__(self, seed: int):
        self.state = seed & w11.w9._MASK64

    def below(self, m: int) -> int:
        limit = (1 << 64) - ((1 << 64) % m)
        while True:
            self.state, x = w11.w9._splitmix64(self.state)
            if x < limit:
                return x % m

    def shuffle(self, items) -> list:
        out, self.state = w11._shuffle(list(items), self.state)
        return out


def k_eff(state: int) -> int:
    """Effective connection interval k*(1+L) in 0.1 ms."""
    return round(STATES[state].interval_ms * (1 + STATES[state].latency) * 10)


# ---------------------------------------------------------------------------------- beats

def read_beats_ids() -> list:
    """(split, row, sample_id) of every DS1 beat, train then val, in file order."""
    out = []
    for split in ("train", "val"):
        with (DATA / f"{split}_metadata.csv").open(encoding="utf-8", newline="") as handle:
            out += [(split, i, r["sample_id"] if "sample_id" in r else f"{r['record_id']}:{r['r_peak_sample']}")
                    for i, r in enumerate(csv.DictReader(handle))]
    return out


def draw_beats() -> list:
    """50 beats without replacement from all of DS1, in draw order, with their Rice body length."""
    import numpy as np
    sys.path.insert(0, str(REF))
    import i1v2_r1 as r1
    from make_vectors_r1 import quantize
    ids, rng, seen, rows = read_beats_ids(), Stream(SEED), set(), []
    x = {s: np.load(DATA / f"{s}_X.npy", mmap_mode="r") for s in ("train", "val")}
    if [len(x["train"]), len(x["val"])] != [sum(i[0] == s for i in ids) for s in ("train", "val")]:
        raise SystemExit("DS1 arrays and metadata differ in length")
    while len(rows) < BEATS:
        n = rng.below(len(ids))
        if n in seen:
            continue
        seen.add(n)
        split, row, sid = ids[n]
        beat = np.asarray(x[split][row], dtype="<f4").reshape(360)
        q = quantize(beat[None])[0][0].tobytes()
        rows.append({"beat": len(rows), "split": split, "row": row, "sample_id": sid,
                     "rice_body_B": len(r1.rice_encode(q)), "x_float32_le_sha256": hashlib.sha256(beat.tobytes()).hexdigest()})
    return rows


# ---------------------------------------------------------------------------------- sessions

def session(name: str) -> list:
    rng, rows = Stream(SEED + 1 + SESSIONS.index(name)), []

    def add(block, op, state=BASE, arg=0, sample=0, value=0):
        rows.append(Entry(len(rows), block, op, state, arg, sample, value))

    def heads(block, state, samples):
        for a, n in rng.shuffle([(a, n) for a in (S0_RAW, S2, S10_FP32, S10_INT8) for n in samples]):
            add(block, HEAD, state, a, n)

    if name == "bench":
        for block, half in enumerate((range(0, 25), range(25, 50))):
            add(block, IDLE, value=20000)
            ops = [(HEAD, a, n, 0) for a in (S0_RAW, S2, S10_FP32, S10_INT8) for n in half]
            ops += [(ENC, S0_RICE, n, r) for n in half for r in ENC_REPEATS]
            for op, a, n, r in rng.shuffle(ops):
                add(block, op, BASE, a, n, r)
        add(1, IDLE, value=20000)
    elif name == "c1":
        parts = [range(k * 10, k * 10 + 20) for k in (0, 2, 1, 3)]
        add(0, IDLE, value=10000)
        heads(0, BASE, parts[0])                        # radio off, never on since power-up
        add(1, RADIO, BASE, 1)
        add(1, IDLE, value=10000)
        heads(1, BASE, parts[1])
        for block, st in ((2, BASE), (3, K100)):        # C2b
            add(block, STATE, st)
            add(block, IDLE, st, value=60000)
            for _ in range(3):
                add(block, IDLE, st, value=60000)
        add(4, STATE, BASE)
        add(4, IDLE, value=10000)
        heads(4, BASE, parts[2])
        add(5, RADIO, BASE, 0)
        add(5, IDLE, value=10000)
        heads(5, BASE, parts[3])                        # radio off after a connection
    elif name == "c2":
        actions = (S0_RAW, S0_RICE, S10_FP32, S10_INT8)
        order = {(s, a): rng.shuffle(range(BEATS)) for s in range(4) for a in actions}
        delay = {}
        for s in range(4):
            width = k_eff(s) // BEATS
            for a in actions:
                delay[s, a] = [j * width + rng.below(width) for j in rng.shuffle(range(BEATS))]
        add(0, RADIO, BASE, 1)
        last, block = None, 0
        for r in range(10):
            perm = rng.shuffle(range(4))
            while perm[0] == last or (r == 0 and perm[0] != BASE):
                perm = rng.shuffle(range(4))
            last = perm[-1]
            for s in perm:
                add(block, STATE, s)
                add(block, IDLE, s, value=1000)
                for a, j in rng.shuffle([(a, j) for a in actions for j in range(5 * r, 5 * r + 5)]):
                    add(block, BEAT, s, a, order[s, a][j], delay[s, a][j])
                block += 1
    elif name == "c3":
        order = {(e, s, a): rng.shuffle(range(BEATS)) for e in range(2) for s in (BASE, K100) for a in (S0_RAW, S2)}
        for r in range(12):
            secure = (r + r // 2) % 2                   # off on on off off on on off ...
            if r > 0:
                add(r, RADIO, BASE, 0)
            add(r, RADIO, BASE, 1)
            if secure:
                add(r, SECURE, BASE, 1)
            for s in ((BASE, K100) if r % 4 < 2 else (K100, BASE)):
                add(r, STATE, s)
                add(r, IDLE, s, value=4000)
                first = 8 * (sum((q + q // 2) % 2 == secure for q in range(r)))
                for a, j in rng.shuffle([(a, j) for a in (S0_RAW, S2) for j in range(first, first + 8)]):
                    add(r, BEAT, s, a, order[secure, s, a][j], rng.below(k_eff(s)))
    else:
        raise ValueError(name)
    return rows


def duration_s(rows) -> float:
    """Expected length without the start-up; link procedures as upper bounds seen in H5."""
    ms = {STATE: 4000, IDLE: 0, BEAT: SLOT_MS, HEAD: SLOT_MS, ENC: SLOT_MS, RADIO: 10000, SECURE: 3000}
    return sum(ms[r.op] + (r.value if r.op == IDLE else 0) for r in rows) / 1000


# ---------------------------------------------------------------------------------- files

STATE_FMT, ENTRY_FMT = "<BBHHHBb", "<BBBBH"


def digest(rows) -> str:
    """SHA-256 of the state table (10 B per state, index = position) and (op, state, arg, sample, value LE) per entry."""
    table = b"".join(struct.pack(STATE_FMT, i, s.phy, s.interval_1250us, s.latency, s.timeout_10ms, s.tx_octets, s.tx_power_dbm)
                     for i, s in enumerate(STATES))
    return hashlib.sha256(table + b"".join(struct.pack(ENTRY_FMT, *astuple(r)[2:]) for r in rows)).hexdigest()


def text_of(header, rows) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def plan_csv(rows) -> bytes:
    def names(r):
        arg = ACTIONS[r.arg] if r.op in (BEAT, HEAD, ENC) else (("off", "on")[r.arg] if r.op == RADIO else "")
        return [r.index, r.block, OPS[r.op], STATE_IDS[r.state], arg, r.sample if r.op in (BEAT, HEAD, ENC) else "", r.value]
    return text_of(["index", "block", "op", "radio_id", "arg", "beat", "value"], [names(r) for r in rows])


def outputs() -> tuple[dict, dict]:
    beats, files = draw_beats(), {}
    files["beats.csv"] = text_of(list(beats[0]), [list(b.values()) for b in beats])
    info = {}
    for name in SESSIONS:
        rows = session(name)
        files[f"plan_{name}.csv"] = plan_csv(rows)
        info[name] = {"seed": SEED + 1 + SESSIONS.index(name), "entries": len(rows), "plan_sha256": digest(rows),
                      "expected_s": duration_s(rows), "ops": {OPS[k]: v for k, v in sorted(Counter(r.op for r in rows).items())}}
    manifest = {"schema": "week16-labc-plan/1", "protocol": "ASI-G5-SIM-PROTOCOL v2, §17.2", "generator": "device/scripts/week16_labc_plan.py",
                "beats_seed": SEED, "slot_ms": SLOT_MS, "states": {i: {"phy": w11.PHY_NAMES[s.phy], "interval_ms": s.interval_ms, "latency": s.latency,
                                                                       "tx_octets": s.tx_octets} for i, s in zip(STATE_IDS, STATES)},
                "status_toggle_s": STATUS_TOGGLE_S, "sessions": info, "checks": checks(beats),
                "files_sha256": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
    files["manifest.json"] = (json.dumps(manifest, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    return files, manifest


def checks(beats) -> dict:
    c2, c3, c1, bench = (session(n) for n in ("c2", "c3", "c1", "bench"))
    cells = {}
    for r in c2:
        if r.op == BEAT:
            cells.setdefault((r.state, r.arg), []).append(r)
    states = [r.state for r in c2 if r.op == STATE]
    strata = all(sorted(e.value * BEATS // k_eff(s) for e in v) == list(range(BEATS)) for (s, _), v in cells.items())
    secure, seen = 0, Counter()
    for r in c3:
        secure = 1 if r.op == SECURE else (0 if r.op == RADIO else secure)
        if r.op == BEAT:
            seen[secure, r.state, r.arg] += 1
    return {
        "beats_distinct_ds1": len({b["sample_id"] for b in beats}) == BEATS and {b["split"] for b in beats} <= {"train", "val"},
        "c2_every_beat_once_per_cell": len(cells) == 16 and all(sorted(e.sample for e in v) == list(range(BEATS)) for v in cells.values()),
        "c2_delays_stratified": strata,
        "c2_ten_entries_per_state": Counter(states) == Counter({s: 10 for s in range(4)}) and all(a != b for a, b in zip(states, states[1:])),
        "c3_equal_cells": len(seen) == 8 and set(seen.values()) == {48},
        "c1_equal_cells": set(Counter((r.block, r.arg) for r in c1 if r.op == HEAD).values()) == {20},
        "bench_equal_cells": set(Counter(r.arg for r in bench if r.op == HEAD).values()) == {50}
        and Counter(r.value for r in bench if r.op == ENC) == Counter({k: 50 for k in ENC_REPEATS}),
        "sessions_fit_capture": all(duration_s(session(n)) + 75 <= LIMIT_S for n in SESSIONS),
        "values_fit": all(0 <= r.value <= 65535 and 0 <= r.sample < BEATS for n in SESSIONS for r in session(n)),
        "cycles_fit_slot": all(k_eff(s) / 10 <= 150 for s in range(4)),
    }


def verify(directory: Path) -> dict:
    files, manifest = outputs()
    for name, data in files.items():
        got = (directory / name).read_bytes().replace(b"\r\n", b"\n")
        if got != data:
            raise SystemExit(f"{directory / name} differs from what the generator writes")
    if not all(manifest["checks"].values()):
        raise SystemExit(f"rule broken: {[k for k, v in manifest['checks'].items() if not v]}")
    return manifest


def plan_header(name: str) -> str:
    rows = session(name)
    out = ["/* GENERATED by device/scripts/week16_labc_plan.py - do not edit. */", "#ifndef WEEK16_LABC_PLAN_H", "#define WEEK16_LABC_PLAN_H",
           "#include <stdint.h>", f'#define LABC_SESSION "{name}"', f"#define LABC_PLAN_ENTRIES {len(rows)}u", f"#define LABC_STATES {len(STATES)}u",
           f"#define LABC_SLOT_MS {SLOT_MS}u", f"#define LABC_PLAN_RADIO {int(any(r.op == RADIO and r.arg for r in rows))}",
           f'#define LABC_PLAN_SHA256 "{digest(rows)}"',
           "struct labc_state { uint8_t index; uint8_t phy; uint16_t interval_1250us; uint16_t latency; uint16_t timeout_10ms; uint8_t tx_octets; int8_t tx_power_dbm; };",
           "struct labc_entry { uint8_t op; uint8_t state; uint8_t arg; uint8_t sample; uint16_t value; };",
           "static const struct labc_state labc_states[LABC_STATES] = {"]
    out += [f"\t{{{i}, {s.phy}, {s.interval_1250us}, {s.latency}, {s.timeout_10ms}, {s.tx_octets}, {s.tx_power_dbm}}},   /* {STATE_IDS[i]} */"
            for i, s in enumerate(STATES)]
    out += ["};", "static const struct labc_entry labc_plan[LABC_PLAN_ENTRIES] = {"]
    for k in range(0, len(rows), 8):
        out.append("\t" + ", ".join("{" + ", ".join(map(str, astuple(r)[2:])) + "}" for r in rows[k:k + 8]) + ",")
    return "\n".join(out + ["};", "#endif", ""])


def inputs_header(directory: Path) -> str:
    import numpy as np
    with (directory / "beats.csv").open(encoding="utf-8", newline="") as handle:
        beats = list(csv.DictReader(handle))
    x = {s: np.load(DATA / f"{s}_X.npy", mmap_mode="r") for s in ("train", "val")}
    out = ["/* GENERATED by device/scripts/week16_labc_plan.py - do not edit. 50 beats of MITDB DS1, exact float32 values. */", "#ifndef WEEK16_LABC_INPUTS_H",
           "#define WEEK16_LABC_INPUTS_H", "#include <stdint.h>", f"#define LABC_BEATS {BEATS}u",
           f'#define LABC_BEATS_SHA256 "{hashlib.sha256((directory / "beats.csv").read_bytes().replace(bytes([13, 10]), bytes([10]))).hexdigest()}"',
           "static const uint16_t labc_rice_body[LABC_BEATS] = {" + ", ".join(b["rice_body_B"] for b in beats) + "};",
           "static const float labc_beat_values[LABC_BEATS][360] = {"]
    for b in beats:
        beat = np.asarray(x[b["split"]][int(b["row"])], dtype="<f4").reshape(360)
        if hashlib.sha256(beat.tobytes()).hexdigest() != b["x_float32_le_sha256"]:
            raise SystemExit(f"beat {b['beat']} differs from beats.csv")
        out.append("\t{" + ", ".join(float(v).hex() + "f" for v in beat) + "},")
    return "\n".join(out + ["};", "#endif", ""])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("write", "check", "header", "inputs"):
        p = sub.add_parser(name)
        if name != "write":
            p.add_argument("--plans", type=Path, required=True)
        if name != "check":
            p.add_argument("--output", type=Path, required=True)
        if name == "header":
            p.add_argument("--session", choices=SESSIONS, required=True)
    args = parser.parse_args()
    if args.command == "write":
        files, manifest = outputs()
        if not all(manifest["checks"].values()):
            raise SystemExit(f"rule broken: {[k for k, v in manifest['checks'].items() if not v]}")
        args.output.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (args.output / name).write_bytes(data)
    else:
        manifest = verify(args.plans)
        if args.command == "header":
            args.output.write_bytes(plan_header(args.session).encode())
        elif args.command == "inputs":
            args.output.write_bytes(inputs_header(args.plans).encode())
    for k, v in manifest["sessions"].items():
        print(f"{k}: {v['entries']} entries, {v['expected_s']:.0f} s, plan_sha256={v['plan_sha256']}")
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
