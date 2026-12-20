#!/usr/bin/env python3
"""Week 13 G2 driver and checker (W13-D3, r3): the week 10 ble-usb tools on the 100-beat image.

week10_lab.py, check_week10.py and week10_ble.py are written for the W8-D3 set, the 50-round plan and the
R3 head. This wrapper runs them unchanged, in this process, with the constants and loaders replaced by the G2
ones (generate_week13_g2_inputs.py: 100 DS2 beats, 1100 cycles, package A's head). Inputs, image and edge
reference are authenticated first.

  verify          dongle on laptop USB, no link needed: VERIFY ALL = 1100 q/scale, 1000 plain requests and 100
                  s10 logits/labels against the host C path, the plan digest of the device, and the banner
                  build = the --image build. Then the s10 labels against fp32_A (PyTorch) of the DS2 round.
  edge-reference  no dongle: the offline DPU labels of the 100 beats (dpu_s0..s9.csv of 19/12/2026, SHA-256
                  anchored) as the JSON lines file import-kv260 reads.
  session         G2 itself, against the KV260: SESSION of the plan (default 1100 cycles, 1000 ms gap)
  import-kv260    KV260 request log -> edge/, then the session check with the W13-D3 criterion:
                  label computed from the DPU logits the dongle received = offline DPU label in >= 99.9 % of
                  the s0..s9 cycles pooled (counts per s reported). The week 10 rule (every label and every
                  logit bit equal) does not apply: the offline tensors came from the PyTorch head, the dongle's
                  from the C head, and a few q values differ by 1. A run of part of the plan is a dry run, never G2.
  recheck         check_week10.py again on a session directory (--kind verify|session)
Every directory holds DS2 beats or labels: keep --out outside the repository. Laptop power: correctness
evidence, never energy numbers. Run with device/host/.venv, gcc on PATH. Exit 0 = PASS.
"""
from __future__ import annotations

import argparse
import csv
import ctypes as ct
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_week10 as chk  # noqa: E402
import generate_week13_g2_inputs as g2  # noqa: E402
import week10_ble as wb  # noqa: E402
import week10_common as w10  # noqa: E402
import week10_lab as lab  # noqa: E402
import week13_common as w13  # noqa: E402
import week6_common as wc  # noqa: E402

w8, w9, ROOT = wb.w8, wb.w9, w13.ROOT
SET_SHA256 = "cfd0730291f74207818d4adaa4b0d9e54056a04b140fe5b2bed88de9b88a843f"      # build_week13_g2.ps1
PLAN_SHA256 = "56d7e78ad5cac42819e49420d708c29cd94be7711678776a655db9f11cc9dd5e"
INPUT_ANCHORS = {
    "week8_inputs.h": "1110241763c8e4f48e939053e5774b0bc1781d4fd24b99842f9dda3f5b401f6b",
    "week10_ble_plan.h": "69c7ae52d0e879cb91dd7ae50652a68920c079432124b680929121e2de70dcaa",
    "ble_plan.csv": "cf9f7e786f58d16f214810882252eb0978ab82b29170ac9975d7f9eb0f00d242",
    "set.csv": "30129186830fc890a6d17dea8f51e07b35dc81523e0391bbdd38afc2e5ffb13e",
    "refs.csv": "16674ba84fa9c1cc82eb7fe2292c07a204bbfba71a1072051966a85a14367eec",
    "s10.csv": "eb7cf35235f53471fbf925c8d7e3433cb3e98ff4ed9fc9e23b61d442eae4be17",
}
DPU_CSV_SHA256 = {       # the SHA-256 SV2 sent on 19/12/2026, before any comparison with the CPU path
    0: "71b2001ea55dbef4314349ff970c8ba23f06f054a8b44e4d171e46de3e032354",
    1: "9c08a626eb20a5357cd32de53ead13d48c7629d0ac16ab3c26a7bd5ab7790330",
    2: "42677e9af79230d51bc2f9e3131df5760788c2b32090731c1fcce69a594f1962",
    3: "b4f3d038b54c1fc6accdc2907cd29dc7dadcd2984d4b065567b7969d43469d62",
    4: "fae1b22ec034dcbeb1d8bd5d3c5f9e6ed3712e2ef57fd981666b5e41697cfec4",
    5: "df632b3d34ae08f83b042168655405c099b48cff5a9e2c39f662f6c3dfb2d9c1",
    6: "9372cdbc0c193c7ef69073abcefd63967741b292e7dd3f37bda2b08b4f452335",
    7: "69d751511a5606c0db03e7c0126f08f068a62a64ee0de15f7be786e2e2ed5678",
    8: "b9abcab377f479879eed5af749ed38eb89feceb34d88db2e95c72cc2f8f4be96",
    9: "80d2cdd3dd8d8e2b4c060971ddd73be63c8483ccab1f5f059e1f3794e5e68eb1",
}
EDGE_REFERENCE_SHA256 = "0f093d3926613cf389832abe702ef1c337c8964b05ae4ae18bd4f29559fed826"   # edge-reference output of 20/12/2026
CYCLES = g2.ROUNDS * g2.SPLITS
LABELS_PER_MILLE = 999           # W13-D3: >= 99.9 % over s0..s9 pooled
CRITERION = "g2_labels_equal_dpu_offline_ge_99_9_pct_s0_s9"
TOOLS = ("week13_g2_lab.py", "generate_week13_g2_inputs.py", "week13_common.py", *lab.TOOLS)


def load_inputs(directory: Path) -> dict:
    """The G2 input directory, authenticated (manifest PASS, anchors): beats, plan, refs, s10."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("status"), manifest.get("set_sha256"), manifest.get("plan_sha256")) != ("PASS", SET_SHA256, PLAN_SHA256):
        raise ValueError(f"{directory} is not the PASS G2 set {SET_SHA256}")
    for name, digest in INPUT_ANCHORS.items():
        actual = w13.sha256_file(directory / name)
        if actual != digest:
            raise ValueError(f"{name} SHA-256 {actual} differs from the G2 anchor")
    beats = g2.read_csv(directory / "set.csv")
    plan = w10.read_ble_csv(directory / "ble_plan.csv")
    if plan != g2.g2_plan() or w10.sha256_hex(w10.ble_plan_bytes(plan)) != PLAN_SHA256:
        raise ValueError("ble_plan.csv differs from the generator")
    samples = tuple(SimpleNamespace(index=n, sample_id=b["sample_id"], row_index=int(b["row_index"]),
                                    label_ref=int(b["label_ref"]), record=b) for n, b in enumerate(beats))
    return {"directory": directory, "samples": samples, "plan": tuple(plan),
            "refs": w9.read_refs_csv(directory / "refs.csv"), "s10": g2.read_csv(directory / "s10.csv")}


_HOSTS = {}


class G2Refs(wb.HostRefs):
    """week10_ble.HostRefs of the G2 set: the same fields, recomputed by the C path with package A's head and
    required to equal refs.csv / s10.csv. Built once per process and input directory."""

    def __new__(cls, samples, plan=None, workdir=None):
        return _HOSTS.setdefault(Path(samples).resolve(), super().__new__(cls))

    def __init__(self, samples: Path, plan: Path | None, workdir: Path):
        if hasattr(self, "by_hash"):
            return
        if plan is not None and Path(plan).resolve() != Path(samples).resolve():
            raise ValueError("G2 set and plan are one directory")
        data = load_inputs(samples)
        Path(workdir).mkdir(parents=True, exist_ok=True)
        self.sample_set = SimpleNamespace(directory=Path(samples), set_sha256=SET_SHA256, samples=data["samples"])
        self.plans = SimpleNamespace(directory=Path(samples), ble=data["plan"], ble_sha256=PLAN_SHA256)
        self.refs9, self.tensors, self.s10 = data["refs"], {}, {}
        w13.load_package()
        lib = self.lib = g2.build_shim(Path(workdir), Path(samples), w13.PACKAGE_A)
        if lib.shim_set_sha256().decode() != SET_SHA256:
            raise ValueError("the shim holds another set")
        digest = ct.create_string_buffer(65)
        lib.shim_plan_digest(digest)
        self.plan_digest, self.plan_header_sha256 = digest.value.decode(), lib.shim_plan_sha256().decode()
        q, scale = ct.create_string_buffer(8192), ct.create_string_buffer(256)
        c, length = ct.c_uint(), ct.c_uint()
        for n, sample in enumerate(data["samples"]):
            for s in range(g2.SPLITS):
                if lib.shim_head_quant(n, s, q, len(q), scale, len(scale), ct.byref(c), ct.byref(length)) != 0:
                    raise ValueError(f"shim head/quant failed at n={n} s={s}")
                qb, sb, r = q.raw[:c.value * length.value], scale.raw[:2 * c.value], self.refs9[(n, s)]
                if (sample.sample_id, w9.sha256_hex(qb), w9.sha256_hex(sb), c.value, length.value) != \
                        (r.sample_id, r.q_sha256, r.scale_sha256, r.channels, r.length):
                    raise ValueError(f"host q/scale differ from refs.csv at n={n} s={s}")
                self.tensors[(n, s)] = (c.value, length.value, qb, sb)
            logits = self.head_values(n, wb.DEVICE_ONLY)
            row = data["s10"][n]
            self.s10[n] = (wb.bits_hex(logits), w8.label(tuple(float(v) for v in logits)))
            if self.s10[n] != (row["logits_bits"], int(row["label"])):
                raise ValueError(f"host s10 logits/label differ from s10.csv at n={n}")
        by_hash = {(s, r.q_sha256, r.scale_sha256): n for (n, s), r in self.refs9.items()}
        if len(by_hash) != len(self.refs9):
            raise ValueError("two beats give the same tensor: requests could not be matched to beats")
        self.by_hash = by_hash


_evaluate_week10 = wb.evaluate_requests


def evaluate_g2(records, counters, plan_rows, edge_ref, dongle=None) -> dict:
    """week10_ble.evaluate_requests with the W13-D3 label criterion instead of the two week 10 equality rules."""
    result = _evaluate_week10(records, counters, plan_rows, edge_ref, dongle)
    if edge_ref is None:
        return result
    checks = result["checks"]
    every_label = checks.pop("labels_equal_kv260_offline_every_s")
    every_bit = checks.pop("logits_bit_equal_kv260_offline")
    expected = sum(1 for r in plan_rows if r.split != wb.DEVICE_ONLY)      # a missing answer counts as a mismatch
    equal = sum(v["label_equal_offline"] for v in result["per_s"].values())
    checks[CRITERION] = expected > 0 and 1000 * equal >= LABELS_PER_MILLE * expected
    different = [{"sample": r["sample"], "split": r["split"], "label": r["label"],
                  "label_offline": edge_ref["labels"][(r["sample"], r["split"])][1]}
                 for r in records if r.get("result") == "OK" and r.get("sample") is not None
                 and (r["sample"], r["split"]) in edge_ref["labels"]
                 and r["label"] != edge_ref["labels"][(r["sample"], r["split"])][1]]
    result["g2"] = {
        "criterion": "W13-D3: labels from the DPU logits = offline DPU labels in >= 99.9 % of s0..s9 cycles pooled",
        "full_plan": len(plan_rows) == CYCLES, "expected": expected, "labels_equal": equal,
        "labels_equal_pct": 100.0 * equal / expected if expected else None,
        "logits_bit_equal": sum(v["logits_equal_offline"] for v in result["per_s"].values()),
        "labels_different": different, "every_label_equal": every_label, "every_logit_bit_equal": every_bit}
    return result


def checker_in_process(kind: str, out: Path, record: dict) -> int:
    """week10_lab.checker, but check_week10.main runs here so it sees the G2 set, plan and head."""
    argv = ["check_week10.py", kind, "--session", str(out), "--samples", record["samples"], "--plan", record["plan"],
            "--output", str(Path(out) / f"check_{kind}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json")]
    if kind == "session":
        argv += ["--first", str(record["first"]), "--count", str(record["count"])]
    print("+ (in process)", " ".join(argv))
    saved, sys.argv = sys.argv, argv
    try:
        return chk.main()
    finally:
        sys.argv = saved


def install() -> None:
    """Point the week 10 modules at the G2 set (this process only)."""
    w10.ROUNDS, w10.BLE_CYCLES, w10.BLE_PLAN_SHA256, wb.SAMPLES = g2.ROUNDS, CYCLES, PLAN_SHA256, g2.SAMPLES
    wb.HostRefs = G2Refs
    wb.evaluate_requests = evaluate_g2
    w8.load_set = lambda d: SimpleNamespace(set_sha256=SET_SHA256, samples=load_inputs(d)["samples"])
    w10.load_plans = lambda d: SimpleNamespace(ble=load_inputs(d)["plan"])
    lab.checker = checker_in_process


def g2_image(image: Path) -> dict:
    """A clean build_week13_g2.ps1 ble-usb folder whose two static checks PASSED."""
    image = Path(image)
    source, base, check13 = (json.loads((image / n).read_text(encoding="utf-8-sig"))
                             for n in ("source.json", "week10_build_check.json", "week13_build_check.json"))
    problems = [text for bad, text in (
        (source.get("app") != "week13" or source.get("head_parameters_sha256") != w13.HEADER_SHA256, "not package A's head"),
        (source.get("dirty") is not False, "built from a dirty tree"),
        (base.get("status") != "PASS" or check13.get("status") != "PASS", "static checks not both PASS"),
        (base.get("variant") != "ble-usb", f"variant {base.get('variant')} != ble-usb"),
        (base.get("set_sha256") != SET_SHA256 or base.get("plan_sha256") != PLAN_SHA256, "another sample set or plan"),
        (len({source.get("build_id"), base.get("build_id"), check13.get("build_id")}) != 1, "build IDs differ"),
    ) if bad]
    if problems:
        raise SystemExit(f"{image}: " + "; ".join(problems))
    return {"image": str(image), "build_id": base["build_id"], "bin_sha256": base["bin_sha256"],
            "set_sha256": SET_SHA256, "plan_sha256": PLAN_SHA256, "head_parameters_sha256": w13.HEADER_SHA256}


def require_build(image: dict) -> None:
    """Refuse at once when the dongle runs another build than --image."""
    original = lab.require_image

    def check(banner, sample_set, variant="ble-usb"):
        original(banner, sample_set, variant)
        if banner.get("build") != image["build_id"]:
            raise SystemExit(f"dongle runs build {banner.get('build')}, --image is {image['build_id']}")
    lab.require_image = check


def outside_repo(path: Path) -> Path:
    path = Path(path).resolve()
    if path == ROOT or ROOT in path.parents:
        raise SystemExit("the output holds DS2 beats or labels: use a directory outside the repository")
    return path


def latest_check(out: Path, kind: str) -> dict:
    return json.loads(sorted(Path(out).glob(f"check_{kind}-*.json"))[-1].read_text(encoding="utf-8"))


def report(out: Path, name: str, args, code: int, kind: str, image: dict | None, extra: dict) -> int:
    base = latest_check(out, kind)
    data = {"schema": f"week13-g2-{name}/1", "status": "PASS" if code == 0 and base["status"] == "PASS" else "FAIL",
            "created_utc": datetime.now(timezone.utc).isoformat(), "command": sys.argv, "image": image,
            "inputs": str(args.inputs), "set_sha256": SET_SHA256, "plan_sha256": PLAN_SHA256, **extra,
            "tool_sha256": {n: w13.sha256_file(HERE / n) for n in TOOLS}}
    wc.write_new_json(Path(out) / f"week13_g2_{name}.json", data)
    print(f"RESULT: {data['status']} (week 13 G2 {name}) -> {out}")
    return 0 if data["status"] == "PASS" else 1


def s10_vs_pytorch(inputs: Path) -> dict:
    """W13-D3, second part: the s10 label (dongle = host C path, checked bit for bit) against fp32_A."""
    data = load_inputs(inputs)
    equal = sum(int(r["label"]) == s.label_ref for r, s in zip(data["s10"], data["samples"]))
    print(f"[s10] C FP32 label = PyTorch FP32 label: {equal}/{len(data['samples'])}")
    return {"equal": equal, "of": len(data["samples"])}


def cmd_verify(args) -> int:
    image = g2_image(args.image)
    require_build(image)
    args.out = outside_repo(args.out)
    code = lab.cmd_verify(args)
    return report(args.out, "verify", args, code, "verify", image, {"s10_label_vs_pytorch_fp32": s10_vs_pytorch(args.inputs)})


def cmd_session(args) -> int:
    require_build(g2_image(args.image))
    args.out = outside_repo(args.out)
    lab.cmd_session(args)            # its check stays FAIL until the KV260 log is imported
    print("G2: import the KV260 log with week13_g2_lab.py import-kv260 (not week10_lab.py)")
    return 0 if latest_console_ok(args.out) else 1


def latest_console_ok(out: Path) -> bool:
    checks = latest_check(out, "session")["checks"]
    failed = [k for k, ok in checks.items() if not ok and k != "kv260_log_imported"]
    print(f"console part: {'PASS' if not failed else 'FAIL ' + ', '.join(failed)}")
    return not failed


def cmd_import(args) -> int:
    if w13.sha256_file(args.edge_reference[0]) != EDGE_REFERENCE_SHA256:
        raise SystemExit(f"{args.edge_reference[0]} is not the edge-reference output {EDGE_REFERENCE_SHA256}")
    args.out = outside_repo(args.out)
    code = lab.cmd_import_kv260(args)
    result = json.loads((args.out / "edge" / "summary.json").read_text(encoding="utf-8"))["result"]
    g = result["g2"]
    for s, v in result["per_s"].items():
        print(f"  s{s}: labels {v['label_equal_offline']}/{v['n']}, logits bit-equal {v['logits_equal_offline']}/{v['n']}")
    print(f"[G2] labels = offline DPU: {g['labels_equal']}/{g['expected']} ({g['labels_equal_pct']:.2f} %, limit 99.9 %)")
    if not g["full_plan"]:
        print("[G2] part of the plan only: a dry run, not the G2 result")
    return report(args.out, "session", args, code, "session", None,
                  {"g2": g, "is_g2_result": g["full_plan"], "s10_label_vs_pytorch_fp32": s10_vs_pytorch(args.inputs)})


def edge_reference_lines(inputs: Path, csv_dir: Path) -> str:
    data = load_inputs(inputs)
    by_row = {s.row_index: s for s in data["samples"]}
    lines = []
    for split, digest in DPU_CSV_SHA256.items():
        path = Path(csv_dir) / f"dpu_s{split}.csv"
        if w13.sha256_file(path) != digest:
            raise SystemExit(f"{path} is not the file SV2 submitted ({digest})")
        found = {}
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                sample = by_row.get(int(row["row_index"]))
                if sample is None:
                    continue
                logits = [float(row[f"logit_{c}"]) for c in g2.CLASSES]
                same = all(row[k] == sample.record[k] for k in ("record_id", "patient_id", "r_peak_sample"))
                if not same or w8.label(logits) != int(row["predicted_class"]) or \
                        not np.array_equal(np.asarray(logits, "<f4").astype(float), logits):
                    raise SystemExit(f"{path}: row {row['row_index']} has another identity, label or number format")
                found[sample.index] = logits
        if sorted(found) != list(range(g2.SAMPLES)):
            raise SystemExit(f"{path}: {len(found)} of {g2.SAMPLES} beats found")
        lines += [json.dumps({"set_index": n, "sample_id": data["samples"][n].sample_id, "split": split, "logits": found[n]})
                  for n in range(g2.SAMPLES)]
    return "\n".join(lines) + "\n"


def cmd_edge_reference(args) -> int:
    output = outside_repo(args.output)
    text = edge_reference_lines(args.inputs, args.dpu_csv)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    digest = w13.sha256_file(output)
    print(f"{output}: {text.count(chr(10))} rows, sha256={digest}")
    ok = digest == EDGE_REFERENCE_SHA256
    print(f"RESULT: {'PASS' if ok else 'FAIL'} (anchor {EDGE_REFERENCE_SHA256 or 'not set'})")
    return 0 if ok else 1


def cmd_recheck(args) -> int:
    record = json.loads((Path(args.out) / "session.json").read_text(encoding="utf-8"))
    return checker_in_process(args.kind, Path(args.out), {**record, "samples": str(args.inputs), "plan": str(args.inputs)})


def parse(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, out=None):
        p = sub.add_parser(name)
        p.add_argument("--inputs", type=Path, required=True, help="generate_week13_g2_inputs.py directory")
        if out:
            p.add_argument("--out", type=Path, required=True, help=out)
        p.set_defaults(func=func)
        return p

    for name, func in (("verify", cmd_verify), ("session", cmd_session)):
        p = add(name, func, "new directory")
        p.add_argument("--image", type=Path, required=True, help="clean build_week13_g2.ps1 ble-usb folder on the dongle")
        p.add_argument("--port", help="application CDC port (default: VID 2FE3 PID 0004)")
    p.add_argument("--gap-ms", type=int, default=1000)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--count", type=int, default=CYCLES)
    p.add_argument("--conn-interval", type=int, default=12, help="1.25 ms units (12 = 15 ms, W13-D3)")
    p.add_argument("--connect-timeout-s", type=float, default=180.0)
    p.add_argument("--peer-name", default="KV260")
    p = add("import-kv260", cmd_import, "the session directory")
    p.add_argument("--kv260-log", type=Path, required=True)
    p.add_argument("--edge-reference", type=Path, nargs=1, required=True, help="edge-reference output")
    p.add_argument("--queue-dir", type=Path)
    p.add_argument("--require-queue", action="store_true")
    p = add("edge-reference", cmd_edge_reference)
    p.add_argument("--dpu-csv", type=Path, required=True, help="directory of dpu_s0.csv .. dpu_s9.csv")
    p.add_argument("--output", type=Path, required=True, help="new .jsonl file")
    p = add("recheck", cmd_recheck, "a verify or session directory")
    p.add_argument("--kind", choices=["verify", "session"], required=True)
    args = parser.parse_args(argv)
    args.samples = args.plan = args.inputs
    return args


def main(argv=None) -> int:
    args = parse(argv)
    install()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
