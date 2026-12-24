#!/usr/bin/env python3
"""Host tests of week13_g2_lab.py (no dongle, no KV260). Needs gcc, package A and the G2 inputs directory
(WEEK13_G2_INPUTS, default D:\\HUST\\ASI_week13\\lab-b\\g2-inputs-20261220), which is not in the repository.

1. Host references of the 100 beats and the plan digest with the firmware's serialization.
2. verify: a synthetic VERIFY ALL capture written from the references passes; one changed q digest, request
   digest, s10 label, plan digest or missing line fails.
3. session + import-kv260 through the real commands on synthetic logs of the whole plan: 1000/1000 and 999/1000
   labels pass, 998/1000 fails; a missing answer counts as a mismatch; part of the plan is not a G2 result;
   logits that differ without changing a label do not fail.
   The verify and session commands themselves run against a scripted console (a fake serial port).
4. Gates: dirty image, other variant, other set, changed input file, changed edge reference, output in the repository.
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week13_g2_host.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_week10_ble_host as t10  # noqa: E402  (synthetic capture and dry-run writers)
import week13_g2_lab as g2lab  # noqa: E402

chk, lab, wb = g2lab.chk, g2lab.lab, g2lab.wb
INPUTS = Path(os.environ.get("WEEK13_G2_INPUTS", r"D:\HUST\ASI_week13\lab-b\g2-inputs-20261220"))
TMP = Path(tempfile.mkdtemp(prefix="week13_g2_host_"))


def banner(h) -> str:
    return (f"READY WEEK10 build=x variant=ble-usb kernel=FAST rounds=100 splits=11 cycles=1100 samples=100 "
            f"set_sha256={g2lab.SET_SHA256} plan_sha256={g2lab.PLAN_SHA256} plan_device_sha256={h.plan_digest} plan_ok=1")


def setUpModule():
    if not INPUTS.exists() or not (os.environ.get("CC") or shutil.which("gcc")):
        raise unittest.SkipTest("G2 inputs or gcc missing")
    g2lab.install()
    t10.banner = banner


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def host():
    return g2lab.G2Refs(INPUTS, INPUTS, TMP / "shim")


class Verify(unittest.TestCase):
    def test_references(self):
        h = host()
        self.assertEqual((h.plan_digest, h.plan_header_sha256), (g2lab.PLAN_SHA256, g2lab.PLAN_SHA256))
        self.assertEqual((len(h.tensors), len(h.s10), len(h.plans.ble)), (1100, 100, 1100))
        self.assertIs(h, host())

    def test_pass_and_fail(self):
        lines = t10.verify_lines(host())
        self.assertEqual(sum(t.startswith("VREQ") for t in lines), 1000)
        checks, _ = chk.check_verify(t10.capture(lines), host())
        self.assertTrue(all(checks.values()), {k for k, v in checks.items() if not v})

        def changed(tag, key, value):
            out, i = list(lines), next(k for k, t in enumerate(lines) if t.startswith(tag))
            out[i] = " ".join(f"{key}={value}" if p.startswith(key + "=") else p for p in out[i].split(" "))
            self.assertNotEqual(out[i], lines[i])
            return out
        cases = [changed("VQ n=99 ", "q_sha256", 0), changed("VREQ n=75 ", "sha256", 0), changed("VLAB n=60 ", "label", 9),
                 changed("READY WEEK10 ", "plan_device_sha256", 0), [t for t in lines if not t.startswith("VREQ n=99 ")]]
        for bad in cases:
            checks, _ = chk.check_verify(t10.capture(bad), host())
            self.assertFalse(all(checks.values()))


class Session(unittest.TestCase):
    """The real import-kv260 command on a synthetic session directory."""

    def run_import(self, name, count=1100, flips=0, drop=False, nudge=False):
        h = host()
        lines, log, offline = t10.dry_run(h, 0, count)
        rows = [r for r in offline if r["split"] == 4][:flips]
        for r in rows:
            order = np.argsort(r["logits"])
            r["logits"][int(order[0])] = float(np.float32(max(r["logits"]) + 5.0))
        if nudge:
            r = next(r for r in offline if r["split"] == 3)
            r["logits"][int(np.argmin(r["logits"]))] -= 1.0
        if drop:
            log = log[:-1]
        out = TMP / name
        out.mkdir()
        (out / "session.json").write_text(json.dumps({
            "schema": "week10-lab-session/1", "kind": "session", "samples": str(INPUTS), "plan": str(INPUTS),
            "first": 0, "count": count}), encoding="utf-8")
        (out / "cdc.log").write_text("".join(f"{i}\t{t}\n" for i, t in enumerate(lines)), encoding="utf-8")
        kv, ref = TMP / f"{name}.log", TMP / f"{name}.jsonl"
        kv.write_text("\n".join(log) + "\n", encoding="utf-8")
        ref.write_text("".join(json.dumps(r) + "\n" for r in offline), encoding="utf-8")
        saved, g2lab.EDGE_REFERENCE_SHA256 = g2lab.EDGE_REFERENCE_SHA256, g2lab.w13.sha256_file(ref)
        try:
            args = g2lab.parse(["import-kv260", "--inputs", str(INPUTS), "--out", str(out), "--kv260-log", str(kv),
                                "--edge-reference", str(ref)])
            with contextlib.redirect_stdout(io.StringIO()):
                code = args.func(args)
        finally:
            g2lab.EDGE_REFERENCE_SHA256 = saved
        result = json.loads((out / "week13_g2_session.json").read_text(encoding="utf-8"))
        return code, result, g2lab.latest_check(out, "session")["checks"]

    def test_all_equal(self):
        code, result, checks = self.run_import("equal")
        self.assertEqual(code, 0, {k for k, v in checks.items() if not v})
        self.assertEqual((result["g2"]["labels_equal"], result["g2"]["expected"]), (1000, 1000))
        self.assertTrue(result["is_g2_result"])

    def test_999_passes_998_fails(self):
        code, result, _ = self.run_import("one", flips=1)
        self.assertEqual((code, result["g2"]["labels_equal"], len(result["g2"]["labels_different"])), (0, 999, 1))
        code, result, checks = self.run_import("two", flips=2)
        self.assertEqual((code, result["g2"]["labels_equal"]), (1, 998))
        self.assertEqual([k for k, v in checks.items() if not v], ["kv260_" + g2lab.CRITERION])

    def test_missing_answer(self):
        code, result, checks = self.run_import("missing", drop=True)
        self.assertEqual((code, result["g2"]["labels_equal"], result["g2"]["expected"]), (1, 999, 1000))
        self.assertFalse(checks["kv260_one_request_per_edge_cycle"])

    def test_logit_bits_are_only_reported(self):
        code, result, _ = self.run_import("nudge", nudge=True)
        self.assertEqual((code, result["g2"]["logits_bit_equal"], result["g2"]["labels_equal"]), (0, 999, 1000))

    def test_part_of_the_plan_is_not_g2(self):
        code, result, _ = self.run_import("part", count=55)
        self.assertEqual((code, result["is_g2_result"]), (0, False))


class FakeCdc:
    """week6_lab.Cdc over scripted lines: the banner on open, then the rest of the run on the last command."""
    lines: list = []

    def __init__(self, port, path):
        self.path, self.seen, self.sent = path, [], []

    def open(self):
        self.emit([self.lines[0]])

    def emit(self, lines):
        self.seen += lines
        with self.path.open("a", encoding="utf-8") as handle:
            handle.writelines(f"{i}\t{t}\n" for i, t in enumerate(lines))

    def send(self, command):
        start = len(self.seen)
        if command == "STATUS":
            self.emit([self.lines[0], "LINK connected=1 ready=1"])
        elif command == "STACK":
            self.emit(["STACK main used=1 size=2"])
        elif command.split()[0] in ("VERIFY", "SESSION"):
            self.emit(self.lines[1:])
        return start

    def wait(self, pattern, start, timeout):
        return next((i, t) for i, t in enumerate(self.seen) if i >= start and re.search(pattern, t))

    def close(self):
        pass


class Commands(unittest.TestCase):
    def run_command(self, command, name, lines, image, extra=()):
        saved = lab.w6.Cdc, lab.require_image, lab.time.sleep
        FakeCdc.lines, lab.w6.Cdc, lab.time.sleep = lines, FakeCdc, lambda s: None
        try:
            args = g2lab.parse([command, "--inputs", str(INPUTS), "--out", str(TMP / name), "--image", str(image), *extra])
            with contextlib.redirect_stdout(io.StringIO()):
                return args.func(args)
        finally:
            lab.w6.Cdc, lab.require_image, lab.time.sleep = saved

    def test_verify(self):
        image = Gates.image("cmd")
        lines = [t.replace("build=x", "build=b") for t in t10.verify_lines(host())]
        self.assertEqual(self.run_command("verify", "v_ok", lines, image), 0)
        result = json.loads((TMP / "v_ok" / "week13_g2_verify.json").read_text(encoding="utf-8"))
        self.assertEqual((result["status"], result["s10_label_vs_pytorch_fp32"]), ("PASS", {"equal": 100, "of": 100}))
        bad = [t.replace("q_sha256=", "q_sha256=0", 1) if t.startswith("VQ n=80 ") else t for t in lines]
        self.assertEqual(self.run_command("verify", "v_bad", bad, image), 1)
        with self.assertRaises(SystemExit):          # the dongle runs another build
            self.run_command("verify", "v_other", t10.verify_lines(host()), image)

    def test_session(self):
        image = Gates.image("cmd_session")
        lines = [t.replace("build=x", "build=b") for t in t10.dry_run(host(), 0, 55)[0]]
        self.assertEqual(self.run_command("session", "s_ok", lines, image, ("--count", "55")), 0)
        bad = [t.replace("res=OK", "res=TIMEOUT") if t.startswith("CYCLE i=7 ") else t for t in lines]
        self.assertEqual(self.run_command("session", "s_bad", bad, image, ("--count", "55")), 1)


class Gates(unittest.TestCase):
    @staticmethod
    def image(name, **change):
        out = TMP / name
        out.mkdir()
        base = {"status": "PASS", "variant": "ble-usb", "build_id": "b", "bin_sha256": "0",
                "set_sha256": g2lab.SET_SHA256, "plan_sha256": g2lab.PLAN_SHA256}
        source = {"app": "week13", "build_id": "b", "dirty": False, "head_parameters_sha256": g2lab.w13.HEADER_SHA256}
        source.update({k: v for k, v in change.items() if k in source})
        base.update({k: v for k, v in change.items() if k in base and k not in source})
        for file, data in (("source.json", source), ("week10_build_check.json", base),
                           ("week13_build_check.json", {"status": "PASS", "build_id": "b"})):
            (out / file).write_text(json.dumps(data), encoding="utf-8")
        return out

    def test_image(self):
        self.assertEqual(g2lab.g2_image(self.image("good"))["build_id"], "b")
        for i, change in enumerate(({"dirty": True}, {"variant": "ble"}, {"set_sha256": "0"}, {"status": "FAIL"},
                                    {"build_id": "c"}, {"head_parameters_sha256": "0"})):
            with self.assertRaises(SystemExit, msg=change):
                g2lab.g2_image(self.image(f"bad{i}", **change))

    def test_changed_input(self):
        copy = TMP / "inputs"
        shutil.copytree(INPUTS, copy)
        with (copy / "refs.csv").open("a", encoding="utf-8") as handle:
            handle.write("\n")
        with self.assertRaises(ValueError):
            g2lab.load_inputs(copy)

    def test_edge_reference_and_output_place(self):
        other = TMP / "other.jsonl"
        other.write_text("{}\n", encoding="utf-8")
        args = g2lab.parse(["import-kv260", "--inputs", str(INPUTS), "--out", str(TMP / "x"), "--kv260-log", str(other),
                            "--edge-reference", str(other)])
        with self.assertRaises(SystemExit):
            args.func(args)
        with self.assertRaises(SystemExit):
            g2lab.outside_repo(g2lab.ROOT / "results" / "x")


if __name__ == "__main__":
    unittest.main(verbosity=2)
