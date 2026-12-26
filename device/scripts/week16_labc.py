#!/usr/bin/env python3
"""Week 16, CH8: lab C firmware (device/week16/labc) on the laptop: what every beat must give, the dry run over USB, and
the check of its log. No energy numbers here (USB power); the PPK2 captures are analysed elsewhere.

  expected --output <dir>                     expected.csv: every beat through every action, by the firmware's own C files
                                              compiled with gcc (test_week16_labc_host.py checks them against the references)
  lab   --port COM7 --report-dir <build> --out <new dir> [--entries N] [--stub]    VERIFY, SESSION, STACK, then check
  check --session <dir> --report-dir <build> [--stub]     the same check again on a saved log

--stub: the edge is week16_labc_stub.py on this laptop. Its answers are known, so they are compared too; a radio state that
Windows refuses, or a connection that ends while the state changes, is counted and its beats must be skipped, instead of
failing the check. Reasons accepted: 0x16 (RADIO off of the plan) and 0x2a (the central started a link procedure of its own
while the dongle asked for one); any other one fails the check.

Run with device/host/.venv; gcc on PATH or CC.
"""
from __future__ import annotations

import argparse
import csv
import ctypes as ct
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week13_common as w13  # noqa: E402
import week16_int8 as w16  # noqa: E402
import week16_labc_plan as plan  # noqa: E402

ROOT, DEVICE = plan.ROOT, plan.ROOT / "device"
CONTRACTS = ROOT / "contracts"
PLANS = ROOT / "experiments/labc"
CMSIS = Path("D:/ncs/v3.4.0/modules/lib/cmsis-nn")
REQUEST_ID = 0x01020304                       # main.c VERIFY_REQUEST_ID
FRAME_MAX, NO_LABEL = 6380, 0xFF
SENT = (plan.S0_RAW, plan.S0_RICE, plan.S2)
FIELDS = ("action", "beat", "label", "body", "len", "sha256")


class Out(ct.Structure):
    _fields_ = [("action", ct.c_uint8), ("label", ct.c_uint8), ("channels", ct.c_uint16), ("length", ct.c_uint32),
                ("q", ct.POINTER(ct.c_int8)), ("scale_bits", ct.POINTER(ct.c_uint32)), ("logit_bits", ct.c_uint32 * 5)]


def build(work: Path, cmsis: Path = CMSIS) -> ct.CDLL:
    """labc_ops.c and everything it calls, as in the image (CMSIS-NN on its plain C path)."""
    w13.load_package()
    source = cmsis / "Source"
    nn = [*source.glob("ConvolutionFunctions/*_s8*.c"), *source.glob("FullyConnectedFunctions/*_s8.c"),
          *source.glob("PoolingFunctions/*_s8.c"),
          *(p for p in source.glob("NNSupportFunctions/*.c") if "lstm" not in p.name and "svdf" not in p.name)]
    own = [DEVICE / "week16/labc/labc_ops.c", DEVICE / "week16/head_int8.c", DEVICE / "week7/head_fast.c", DEVICE / "week5/quantization.c",
           CONTRACTS / "i1v2_r1_ref/rice_v1.c", CONTRACTS / "i1v2_r1_ref/i1v2_r1.c", CONTRACTS / "i1v2_ref/i1v2_codec.c"]
    include = [w13.PACKAGE_A / "firmware", w16.PACKAGE, DEVICE / "week16/labc", DEVICE / "week16", DEVICE / "week7", DEVICE / "src",
               DEVICE / "generated", DEVICE / "week6", DEVICE / "week5", CONTRACTS / "i1v2_r1_ref", CONTRACTS / "i1v2_ref",
               CONTRACTS / "i2_ref", cmsis / "Include"]
    include = [f"-I{p}" for p in include]
    compiler, library = w13.cc(), work / ("labc.dll" if os.name == "nt" else "liblabc.so")
    fpic = [] if os.name == "nt" else ["-fPIC"]
    objects = []
    for path in own:
        objects.append(work / (path.stem + ".o"))
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unknown-pragmas", "-ffp-contract=off",
                        "-fno-fast-math", *fpic, "-c", "-o", str(objects[-1]), str(path), *include], check=True, stdin=subprocess.DEVNULL)
    subprocess.run([compiler, "-O2", "-w", *fpic, "-static-libgcc", "-shared", "-o", str(library), *map(str, objects), *include,
                    *map(str, sorted(nn)), "-lm"], check=True, stdin=subprocess.DEVNULL)
    if os.name == "nt" and shutil.which(compiler):
        os.add_dll_directory(str(Path(shutil.which(compiler)).parent))
    lib = ct.CDLL(str(library))
    lib.labc_head.argtypes = [ct.c_uint, ct.c_void_p, ct.POINTER(Out)]
    lib.labc_encode.argtypes = [ct.POINTER(Out), ct.c_void_p, ct.c_size_t]
    lib.labc_frame.argtypes = [ct.POINTER(Out), ct.c_int, ct.c_uint32, ct.c_bool, ct.c_void_p, ct.c_size_t]
    lib.labc_frame.restype = ct.c_size_t
    return lib


def run_action(lib, action: int, x: np.ndarray, request_id: int = REQUEST_ID) -> dict:
    """main.c cmd_verify() for one beat; adds the frame and the tensor for the tests."""
    out, frame = Out(), ct.create_string_buffer(FRAME_MAX)
    x = np.ascontiguousarray(x, np.float32)
    if lib.labc_head(action, x.ctypes.data, ct.byref(out)) != 0:
        raise SystemExit(f"labc_head({action}) failed")
    logits = np.array(out.logit_bits, "<u4")
    row = {"action": plan.ACTIONS[action], "label": out.label, "body": 0, "len": 0, "logits": logits, "frame": b""}
    if action != plan.S10_INT8:
        row |= {"q": ct.string_at(out.q, out.channels * out.length), "shape": (out.channels, out.length),
                "scales": np.ctypeslib.as_array(out.scale_bits, (out.channels,)).copy()}
    if action in SENT:
        if action == plan.S0_RICE:
            row["body"] = lib.labc_encode(ct.byref(out), frame, FRAME_MAX)
        row["len"] = lib.labc_frame(ct.byref(out), row["body"], request_id, True, frame, FRAME_MAX)
        row["frame"] = frame.raw[:row["len"]]
    row["sha256"] = hashlib.sha256(row["frame"] if action in SENT else logits.tobytes()).hexdigest()
    return row


def load_beats() -> tuple[list, np.ndarray]:
    """beats.csv and the 50 float32 beats, each checked against its SHA-256."""
    with (PLANS / "beats.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    data = {s: np.load(plan.DATA / f"{s}_X.npy", mmap_mode="r") for s in ("train", "val")}
    x = np.stack([np.asarray(data[r["split"]][int(r["row"])], "<f4").reshape(360) for r in rows])
    if [hashlib.sha256(b.tobytes()).hexdigest() for b in x] != [r["x_float32_le_sha256"] for r in rows]:
        raise SystemExit("the DS1 arrays differ from beats.csv")
    return rows, x


def expected(lib, x: np.ndarray) -> list:
    return [run_action(lib, a, beat) | {"beat": i} for a in range(len(plan.ACTIONS)) for i, beat in enumerate(x)]


def expected_here() -> list:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:       # Windows keeps the loaded DLL
        return expected(build(Path(tmp)), load_beats()[1])


def expected_csv(rows: list) -> bytes:
    return plan.text_of(FIELDS, [[r[f] for f in FIELDS] for r in rows])


# ---------------------------------------------------------------------------------- check of a console log

def stats(values) -> dict:
    v = np.asarray(values, float)
    return {"n": len(v), "mean": float(v.mean()), "min": float(v.min()), "max": float(v.max())} if len(v) else {"n": 0}


def check_log(lines: list, want: list, build_check: dict | None, stub: bool = False) -> dict:
    """lines = the device lines of one session, in order. Without stub, every entry must be granted and answered."""
    from week6_common import kv
    ready = [kv(t) for t in lines if t.startswith("READY LABC ")]
    vo = [kv(t) for t in lines if t.startswith("VO ")]
    ops = [kv(t) for t in lines if t.startswith("OP ")]
    begin = [kv(t) for t in lines if t.startswith("SESSION BEGIN")]
    ends = [kv(t) for t in lines if t.startswith("SESSION END")]
    stack = {t.split()[1]: kv(t) for t in lines if t.startswith("STACK ") and "used=" in t}
    if not ready or ready[0]["session"] not in plan.SESSIONS:
        raise SystemExit("no READY LABC line")
    session, manifest = ready[0]["session"], json.loads((PLANS / "manifest.json").read_text(encoding="utf-8"))
    rows = plan.session(session)
    by = {(r["action"], r["beat"]): r for r in want}

    def verify_ok(got: dict) -> bool:
        r = by.get((got["action"], int(got["beat"])))
        return r is not None and got["status"] == "0" and all(str(r[f]) == got[f] for f in ("label", "body", "len", "sha256"))

    first = int(begin[0]["first"]) if begin else 0
    planned = rows[first:first + int(begin[0]["count"])] if begin else []

    # With the stub: the entries that Windows refused or dropped, and the beats of those visits.
    refused, visit = set(), False
    for g, r in zip(ops, planned):
        if r.op in (plan.STATE, plan.RADIO):
            visit = stub and r.op == plan.STATE and g["res"] in ("REFUSED", "DISCONNECT")
        if visit and (r.op == plan.STATE or (r.op == plan.BEAT and g["res"] in ("SKIPPED", "NOT_READY"))):
            refused.add(r.index)
    secure, encrypted = False, {}                             # by the plan: from SECURE to the end of the connection
    for r in planned:
        secure = r.op == plan.SECURE or (secure and r.op != plan.RADIO)
        encrypted[r.index] = "1" if secure else "0"
    if stub:
        from week16_labc_stub import fake_sha32
        answers = {k: fake_sha32(258 if k[0] == "s2-int8" else 256, r["q"], r["scales"].astype("<u4").view("<f4"))
                   for k, r in by.items() if r["len"]}

    def op_ok(got: dict, r) -> bool:
        same = (int(got["i"]), got["op"], int(got["state"]), int(got["arg"]), int(got["beat"]), int(got["value"])) == (
            r.index, plan.OPS[r.op], r.state, r.arg, r.sample, r.value)
        if same and r.index in refused:
            return True
        if not same or got["res"] != "OK":
            return False
        if r.op == plan.STATE:
            s = plan.STATES[r.state]
            if (int(got["interval_1250us"]), int(got["latency"]), int(got["tx_len"])) != (s.interval_1250us, s.latency, s.tx_octets):
                return False
        if r.op in (plan.BEAT, plan.HEAD, plan.ENC):
            w = by[plan.ACTIONS[r.arg if r.op != plan.ENC else plan.S0_RICE], r.sample]
            if r.op != plan.ENC and int(got["label"]) != w["label"]:
                return False
            if r.op == plan.BEAT and got["enc"] != encrypted[r.index]:
                return False
            if r.op == plan.BEAT and w["len"] and (int(got["len"]) != w["len"] or got["invalid"] != "0"
                                                   or (stub and got["logits"] != answers[w["action"], r.sample])):
                return False
            if r.op == plan.ENC or (r.op == plan.BEAT and r.arg == plan.S0_RICE):
                return int(got["body"]) == w["body"]
        return True

    slotted = [g for g, r in zip(ops, planned) if r.op in (plan.BEAT, plan.HEAD, plan.ENC)]
    heads = {a: [int(g["head_us"]) for g, r in zip(ops, planned) if r.op in (plan.BEAT, plan.HEAD) and r.arg == i and g["res"] == "OK"]
             for i, a in enumerate(plan.ACTIONS)}
    checks = {
        "one_boot": len(ready) >= 1 and len({r["build"] for r in ready}) == 1,
        "plan_and_beats_of_the_repo": all(r["plan_ok"] == "1" and r["plan_sha256"] == manifest["sessions"][session]["plan_sha256"]
                                          and r["plan_device_sha256"] == r["plan_sha256"]
                                          and r["beats_sha256"] == manifest["files_sha256"]["beats.csv"] for r in ready),
        "verify_every_beat_and_action": len(vo) == len(want) and len({(v["action"], v["beat"]) for v in vo}) == len(want)
        and all(map(verify_ok, vo)),
        "session_complete": len(begin) == len(ends) == 1 and len(ops) == len(planned) > 0 and int(ends[0]["failed"]) == len(refused),
        "every_entry_as_planned": len(ops) == len(planned) > 0 and all(map(op_ok, ops, planned)),
        "no_late_slot": all(g["late"] == "0" for g in slotted),
        "stack_has_room": "main" in stack and all(int(s["used"]) < 0.8 * int(s["size"]) for s in stack.values()),
        "no_error_line": not any(t.startswith("ERROR") for t in lines),
        "disconnections_explained": set(kv(t)["reason"] for t in lines if t.startswith("EVT DISCONNECTED")) <= {"0x16", "0x2a"},
    }
    if build_check is not None:
        checks["image_is_the_checked_build"] = build_check["status"] == "PASS" and ready[0]["build"] == build_check["build_id"]
    enc = {k: [int(g["enc_us"]) / k for g, r in zip(ops, planned) if r.op == plan.ENC and r.value == k] for k in plan.ENC_REPEATS}
    enc["beat"] = [int(g["enc_us"]) for g, r in zip(ops, planned) if r.op == plan.BEAT and r.arg == plan.S0_RICE and g["res"] == "OK"]
    states = [(plan.STATE_IDS[r.state], g) for g, r in zip(ops, planned) if r.op == plan.STATE]
    radio = {"states_granted": dict(Counter(s for s, g in states if g["res"] == "OK")),
             "states_refused": dict(Counter(s for s, g in states if g["res"] == "REFUSED")),
             "states_dropped": dict(Counter(s for s, g in states if g["res"] not in ("OK", "REFUSED"))),
             "disconnect_reasons": dict(Counter(kv(t)["reason"] for t in lines if t.startswith("EVT DISCONNECTED"))),
             "beats_answered": dict(Counter(plan.ACTIONS[r.arg] for g, r in zip(ops, planned) if r.op == plan.BEAT and g["res"] == "OK")),
             "beats_skipped": sum(r.op == plan.BEAT and g["res"] in ("SKIPPED", "NOT_READY") for g, r in zip(ops, planned)),
             "edge_status_received": sum(int(g.get("status", 0)) for g in ops),
             "encrypted_beats": sum(r.op == plan.BEAT and g["enc"] == "1" for g, r in zip(ops, planned))} if ready[0]["radio"] == "1" else None
    return {"schema": "week16-labc-dry-run/1", "status": "PASS" if all(checks.values()) else "FAIL",
            "scope": "laptop USB power: correctness and CPU time, no energy numbers", "session": session, "build_id": ready[0]["build"],
            "int8_params": ready[0]["int8_params"], "stub_edge": stub, "radio": radio, "entries_run": len(ops), "entries_in_plan": len(rows), "checks": checks,
            "verify_mismatch": [f"{v['action']}/{v['beat']}" for v in vo if not verify_ok(v)],
            "entry_mismatch": [g["i"] for g, r in zip(ops, planned) if not op_ok(g, r)],
            "head_us": {a: stats(v) for a, v in heads.items() if v}, "encode_us_per_beat": {str(k): stats(v) for k, v in enc.items() if v},
            "ctrl_us": stats([int(g["ctrl_us"]) for g in slotted]), "stack": stack}


def write_check(out: Path, report: dict) -> int:
    path = out / "check_labc.json"
    if path.exists():
        raise SystemExit(f"refusing to overwrite {path}")
    path.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    for name, ok in report["checks"].items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    for name, s in report["head_us"].items():
        print(f"head {name}: {s['mean'] / 1000:.3f} ms (n={s['n']}, {s['min'] / 1000:.3f} to {s['max'] / 1000:.3f})")
    for k, s in report["encode_us_per_beat"].items():
        print(f"RICE-V1, {k if k != 'beat' else 'in a beat, 1'} encodings per entry: {s['mean']:.1f} us per beat ({s['min']:.1f} to {s['max']:.1f})")
    if report["radio"]:
        print("radio: " + ", ".join(f"{k} {v}" for k, v in report["radio"].items()))
    print(f"RESULT: {report['status']} ({report['entries_run']}/{report['entries_in_plan']} entries) -> {path}")
    return 0 if report["status"] == "PASS" else 1


def cmd_check(args) -> int:
    import week6_common as wc
    lines = [t for _, t in wc.read_capture(args.session / "cdc.log") if not t.startswith("#HOST")]
    return write_check(args.session, check_log(lines, expected_here(), w16.load_build(args.report_dir), args.stub))


def cmd_lab(args) -> int:
    import week6_lab as w6
    build_check = w16.load_build(args.report_dir)
    entries = plan.session(build_check["session"])
    count = min(args.entries or len(entries), len(entries))
    out = w6.new_out(args.out)
    (out / "session.json").write_bytes((json.dumps({
        "schema": "week16-labc-session/1", "command": sys.argv, "started_utc": datetime.now(timezone.utc).isoformat(),
        "tool_sha256": {n: w16.sha256_file(HERE / n) for n in ("week16_labc.py", "week16_labc_plan.py", "week6_lab.py", "week6_common.py")},
        "report_dir": str(args.report_dir), "scope": "laptop USB power: no energy numbers"}, indent=2) + "\n").encode("utf-8"))
    cdc = w6.Cdc(args.port, out / "cdc.log")
    try:
        cdc.open()
        cdc.send("STACK")       # a banner of n x 64 bytes stays in the USB driver until a shorter packet follows (c2: 576 B)
        cdc.wait(r"^READY LABC ", 0, 20)
        for command, end, timeout in (("VERIFY", "VERIFY END", 180), (f"SESSION 0 {count}", "SESSION END|ERROR", 120 + 1.2 * plan.duration_s(entries)),
                                      ("STACK", "STACK END", 10)):
            print(cdc.wait(f"^({end})", cdc.send(command), timeout)[1])
    finally:
        cdc.close()
    args.session = out
    return cmd_check(args)


def cmd_expected(args) -> int:
    args.output.mkdir(parents=True, exist_ok=True)
    data = expected_csv(expected_here())
    (args.output / "expected.csv").write_bytes(data)
    print(f"RESULT: PASS expected.csv sha256={hashlib.sha256(data).hexdigest()}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("expected")
    p.add_argument("--output", type=Path, required=True)
    p = sub.add_parser("lab")
    p.add_argument("--port", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report-dir", type=Path, required=True)
    p.add_argument("--entries", type=int, help="run only the first N entries of the plan")
    p.add_argument("--stub", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("--session", type=Path, required=True)
    p.add_argument("--report-dir", type=Path)
    p.add_argument("--stub", action="store_true")
    args = parser.parse_args()
    return {"expected": cmd_expected, "lab": cmd_lab, "check": cmd_check}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
