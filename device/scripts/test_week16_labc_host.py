#!/usr/bin/env python3
"""Host test of the lab C firmware: device/week16/labc/labc_ops.c compiled with gcc, and the plan header.

  device/host/.venv python -B device/scripts/test_week16_labc_host.py [--refs-a <week 13 refs>] [--samples <W8-D3 set>]
1. FP32 path: s0, s2 and s10 of the 50 W8-D3 samples give the q and scale bytes the dongle matched in week 13 (refs A).
2. The 50 lab C beats: every request parses with the Python reference of I1 v2 r1 to the same q and scales; the Rice body
   equals the Python encoder and beats.csv, and both s0 requests carry the same tensor; s10 INT8 equals SV3's reference.
3. The plan compiled from the C header has the digest of the manifest, for the four sessions.
4. The log checker accepts the log of a correct dongle (bench; c2 and c3 with the stub edge, Coded PHY refused) and rejects
   one wrong value in each kind of line.
Step 1 is skipped (and said so) when the local week 8 and week 13 files are missing.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week16_int8 as w16  # noqa: E402
import week16_labc as labc  # noqa: E402
import week16_labc_stub as stub  # noqa: E402

plan, w13 = labc.plan, labc.w13
sys.path.insert(0, str(labc.CONTRACTS / "i1v2_r1_ref"))
import i1v2_r1 as r1  # noqa: E402

DIGEST_MAIN = '#include <stdio.h>\n#include "labc_plan_bytes.h"\nint main(void) { char h[65]; labc_plan_digest_hex(h); puts(h); return 0; }\n'


def week8_inputs(samples: Path) -> np.ndarray:
    """The 100 beats of week8_inputs.h, FP32."""
    text = (samples / "week8_inputs.h").read_text(encoding="utf-8")
    body = text[re.search(r"float\s+week8_inputs\[", text).start():]
    literal = r"-?(?:0x[0-9a-f.]+p[+-]?\d+|\d+\.?\d*(?:e[+-]?\d+)?)(?=f\b)"
    values = [float.fromhex(v) if "0x" in v else float(v) for v in re.findall(literal, body, re.I)]
    return np.array(values, np.float32).reshape(100, 360)


def check_refs_a(lib, samples: Path, refs: Path) -> int:
    want = w13.load_refs_a(refs, w13.w8.load_set(samples))
    count = 0
    for n, beat in enumerate(week8_inputs(samples)[:50]):
        for action, split in ((plan.S0_RAW, 0), (plan.S2, 2), (plan.S10_FP32, 10)):
            got, ref = labc.run_action(lib, action, beat), want[(n, split)]
            half = got["scales"].astype("<u4").view("<f4").astype("<f2").tobytes()
            assert (w13.w9.sha256_hex(got["q"]), w13.w9.sha256_hex(half)) == (ref.q_sha256, ref.scale_sha256), (n, split)
            count += 1
    return count


def check_beats(lib) -> list:
    rows, x = labc.load_beats()
    want = labc.expected(lib, x)
    by = {(r["action"], r["beat"]): r for r in want}
    profile = r1.v2.load_profile(labc.CONTRACTS / "sv3_week5_approved_registry_v2.json")
    package = w16.Package()
    outputs, labels = package.ref.run(package.params, x)
    for i, info in enumerate(rows):
        raw, rice, s2 = (by[a, i] for a in ("s0-raw", "s0-rice", "s2-int8"))
        assert rice["body"] == int(info["rice_body_B"]) and raw["body"] == s2["body"] == 0, i
        tensors = {}
        for name, row in (("raw", raw), ("rice", rice), ("s2", s2)):
            request = r1.parse_request(row["frame"], profile)
            assert request.request_id == labc.REQUEST_ID and request.want_state, (i, name)
            assert request.encoding == (r1.ENC_RICE1 if name == "rice" else r1.ENC_RAW), (i, name)
            q = r1.recover_beats(request)
            assert q == [row["q"]] and np.array(request.scales, "<f4").tobytes() == row["scales"].astype("<u4").tobytes(), (i, name)
            tensors[name] = (q, request.scales)
            again = r1.encode_request(labc.REQUEST_ID, profile.model_profile_id, 258 if name == "s2" else 256, *row["shape"], list(request.scales), q,
                                      encoding=request.encoding, want_state=True)
            assert again == row["frame"], (i, name)
        assert tensors["raw"] == tensors["rice"], i
        s10 = by["s10-int8", i]
        assert s10["label"] == labels[i] and np.array_equal(s10["logits"].astype("<i4"), np.asarray(outputs["fc2"][i]).reshape(5)), i
        assert int(np.argmax(by["s10-fp32", i]["logits"].view("<f4"))) == by["s10-fp32", i]["label"], i
    return want


def check_plans(work: Path) -> int:
    manifest = json.loads((labc.PLANS / "manifest.json").read_text(encoding="utf-8"))
    (work / "digest.c").write_text(DIGEST_MAIN, encoding="utf-8")
    for name in plan.SESSIONS:
        (work / "week16_labc_plan.h").write_text(plan.plan_header(name), encoding="utf-8")
        exe = work / f"digest_{name}.exe"
        subprocess.run([w13.cc(), "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(work / "digest.c"), str(labc.DEVICE / "week6/sha256.c"),
                        f"-I{work}", f"-I{labc.DEVICE / 'week16/labc'}", f"-I{labc.DEVICE / 'week6'}"], check=True, stdin=subprocess.DEVNULL)
        got = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.strip()
        assert got == manifest["sessions"][name]["plan_sha256"], name
    return len(plan.SESSIONS)


def good_log(want: list, session: str, refuse: int | None = None) -> list:
    """The lines of a correct dongle; radio sessions with the stub edge, which refuses state `refuse`."""
    manifest = json.loads((labc.PLANS / "manifest.json").read_text(encoding="utf-8"))
    sha, beats = manifest["sessions"][session]["plan_sha256"], manifest["files_sha256"]["beats.csv"]
    by = {(r["action"], r["beat"]): r for r in want}
    entries = plan.session(session)
    lines = [f"READY LABC build=test variant=labc-{session}-usb session={session} entries={len(entries)} beats=50 radio={int(session != 'bench')} "
             f"int8_params=RAM beats_sha256={beats} plan_sha256={sha} plan_device_sha256={sha} plan_ok=1"]
    lines += [f"VO action={r['action']} beat={r['beat']} status=0 label={r['label']} body={r['body']} len={r['len']} head_us=100 sha256={r['sha256']}"
              for r in want] + ["VERIFY END actions=5 beats=50 failed=0", f"SESSION BEGIN first=0 count={len(entries)} plan_sha256={sha}"]
    state, failed, encrypted = 0, 0, 0
    for r in entries:
        res, label, body, length, logits = "OK", labc.NO_LABEL, 0, 0, "00000000"
        if r.op in (plan.STATE, plan.RADIO):
            state = r.state if r.op == plan.STATE else 0
            res = "REFUSED" if r.op == plan.STATE and state == refuse else "OK"
        encrypted = 1 if r.op == plan.SECURE else (0 if r.op == plan.RADIO else encrypted)
        if r.op == plan.BEAT and state == refuse:
            res = "SKIPPED"
        elif r.op in (plan.BEAT, plan.HEAD, plan.ENC):
            w = by[plan.ACTIONS[r.arg] if r.op != plan.ENC else "s0-rice", r.sample]
            label = w["label"] if r.op != plan.ENC else labc.NO_LABEL
            body = w["body"] if r.op != plan.HEAD else 0
            if r.op == plan.BEAT and w["len"]:
                length = w["len"]
                logits = stub.fake_sha32(258 if w["action"] == "s2-int8" else 256, w["q"], w["scales"].astype("<u4").view("<f4"))
        failed += res != "OK"
        s = plan.STATES[state]
        lines.append(f"OP i={r.index} op={plan.OPS[r.op]} state={r.state} arg={r.arg} beat={r.sample} value={r.value} res={res} label={label} late=0 "
                     f"ctrl_us=200 head_us=300 enc_us=400 len={length} body={body} invalid=0 logits={logits} status=0 "
                     f"interval_1250us={s.interval_1250us} latency={s.latency} tx_len={s.tx_octets} enc={encrypted}")
    return lines + ["STACK main used=1500 size=8192", f"SESSION END first=0 count={len(entries)} ok={len(entries) - failed} failed={failed}", "STACK END"]


def check_checker(want: list) -> int:
    build, rejected = {"status": "PASS", "build_id": "test"}, 0

    def failed(lines, b=build, stub_edge=False) -> list:
        return [k for k, ok in labc.check_log(lines, want, b, stub_edge)["checks"].items() if not ok]

    def edit(lines, prefix, old, new) -> list:
        at = next(i for i, t in enumerate(lines) if t.startswith(prefix))
        assert old in lines[at], prefix
        return lines[:at] + [lines[at].replace(old, new, 1)] + lines[at + 1:]

    good = good_log(want, "bench")
    assert failed(good) == []
    for prefix, old, new, check in (
            ("VO action=s0-rice beat=7 ", " sha256=", " sha256=0", "verify_every_beat_and_action"),
            ("VO action=s10-int8 beat=9 ", " label=", " label=9", "verify_every_beat_and_action"),
            ("OP i=40 ", " beat=", " beat=9", "every_entry_as_planned"), ("OP i=41 ", " late=0", " late=1", "no_late_slot"),
            ("READY ", " plan_ok=1", " plan_ok=0", "plan_and_beats_of_the_repo"), ("STACK main ", " used=1", " used=7", "stack_has_room")):
        assert failed(edit(good, prefix, old, new)) == [check], prefix
        rejected += 1
    for prefix in ("VO action=s2-int8 beat=3 ", "OP i=100 ", "SESSION END"):
        assert failed([t for t in good if not t.startswith(prefix)]) != [], prefix
        rejected += 1
    assert failed(good, {"status": "PASS", "build_id": "other"}) == ["image_is_the_checked_build"]

    for session in ("c2", "c3"):
        assert failed(good_log(want, session), stub_edge=True) == [], session
    c2 = good_log(want, "c2", refuse=plan.CODED)
    assert failed(c2, stub_edge=True) == [] and failed(c2) == ["session_complete", "every_entry_as_planned"]
    # A connection that ends while the state changes: the first beats of the visit find no link, the others no state.
    dropped, count = [t.replace("res=REFUSED", "res=DISCONNECT") for t in c2], 0
    for i, t in enumerate(dropped):
        count = 3 if "res=DISCONNECT" in t else count
        if "res=SKIPPED" in t and count:
            dropped[i], count = t.replace("res=SKIPPED", "res=NOT_READY"), count - 1
    for reason, bad in (("0x2a", []), ("0x08", ["disconnections_explained"])):
        assert failed(dropped + [f"EVT DISCONNECTED reason={reason}"], stub_edge=True) == bad, reason
    assert failed(dropped) == ["session_complete", "every_entry_as_planned"]
    rejected += 2
    sent = next(r for r in plan.session("c2") if r.op == plan.BEAT and r.arg == plan.S0_RAW and r.state != plan.CODED)
    state = next(r for r in plan.session("c2") if r.op == plan.STATE and r.state != plan.CODED)
    for index, old, new in ((sent.index, " logits=", " logits=0"), (sent.index, " len=", " len=1"), (sent.index, " res=OK", " res=TIMEOUT"),
                            (state.index, " latency=", " latency=7")):
        assert "every_entry_as_planned" in failed(edit(c2, f"OP i={index} ", old, new), stub_edge=True), (index, old)
        rejected += 1
    c3, secure, beats = good_log(want, "c3"), False, {}
    for r in plan.session("c3"):
        secure = r.op == plan.SECURE or (secure and r.op != plan.RADIO)
        if r.op == plan.BEAT:
            beats[secure] = r.index
    for secure, index in beats.items():                       # a beat in clear in an encrypted visit, and the opposite
        assert failed(edit(c3, f"OP i={index} ", f" enc={int(secure)}", f" enc={int(not secure)}"), stub_edge=True) == ["every_entry_as_planned"]
        rejected += 1
    return rejected + 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--samples", type=Path, default=Path("D:/HUST/ASI_week8/samples-20261023-c"))
    parser.add_argument("--refs-a", type=Path, default=Path("D:/HUST/ASI_week13/lab-a/refs-a-20261211"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        lib = labc.build(Path(tmp))
        fp32 = check_refs_a(lib, args.samples, args.refs_a) if args.samples.is_dir() and args.refs_a.is_dir() else None
        want = check_beats(lib)
        plans = check_plans(Path(tmp))
    rejected = check_checker(want)
    print(f"PASS test_week16_labc_host: {'refs A: ' + str(fp32) + ' tensors equal' if fp32 else 'refs A SKIPPED (local files missing)'}; "
          f"{len(want)} rows of the 50 lab C beats equal to the references; {plans} plan digests; checker rejects {rejected} bad logs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
