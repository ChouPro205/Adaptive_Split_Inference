#!/usr/bin/env python3
"""Week 13, D2: choose the 100 DS2 beats for G2 r3 and D3 (VERIFY ALL), by a rule fixed before DS2 is read.

Decision W13-D4 (03/12/2026, confirmed by SV1 04/12) and W13-D11 (04/12): the rule is written as this script, committed
and pushed before the DS2 quality round of SV3 (CPU path, ml/scripts/evaluate_ds2_quality_v2.py), because it uses the
FP32 and INT8 labels of that round. The script is run once, after the round's receipt, and never edited afterwards; a
changed rule is a new script with a new name.

Input: the output directory of one CPU round of evaluate_ds2_quality_v2.py (summary.json + predictions.csv). The
script reads only these two files, never a DS2 input array. It checks that predictions.csv has the SHA-256 that
summary.json records in files_sha256, and records the SHA-256 of both files.

Rule (applied in this order):
1. Rows of path fp32_A (checkpoint A, the deployed model) are the beats. The excluded record of the round is dropped:
   record 202 on DS2 (test_aux22 -> test_main). A dry run on DS1 validation drops record 118 the same way.
2. A beat is not eligible if any INT8 path int8_s0 ... int8_s9 predicts a label different from fp32_A. G2 r3 runs
   s0-s10 on every chosen beat; s10 is FP32 on the device, s0-s9 are INT8 + FP16 scale over I1. These beats are listed
   apart (excluded_disagree.csv) with the labels of every path, and counted per true class. S0c is not in G2 (W13-D3).
3. Quotas by true class: N 40, S 25, V 25, F 8, Q 2 (total 100). A class with fewer eligible beats than its quota
   gives all of them; the shortfall is filled with further N beats.
4. Within a class, beats are taken in increasing order of
       key = SHA-256 of the UTF-8 string "20261213|<record_id>|<r_peak_sample>"
   (seed 20261213, W13-D4). A hash order is used instead of a random generator so that the result does not depend on
   the NumPy or Python version. Shortfall N beats continue the same N order.

Output (the directory must not exist): samples.csv (100 rows in row_index order), excluded_disagree.csv and
summary.json (rule, inputs with SHA-256, counts per class: beats, eligible, excluded, chosen, script SHA-256).

Run (repo root), DS2 after the receipt of SV3:
    device/host/.venv/Scripts/python.exe -B device/scripts/generate_week13_samples.py \
        --round ml/data/ds2-m1-quality --out <dir>
Dry run on DS1 validation (any CPU dry run of version 2): same command with --round <dry-run dir> --allow-val.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "week13-ds2-samples/1"
SEED = 20261213
CLASSES = ("N", "S", "V", "F", "Q")  # true_class 0..4
QUOTA = {"N": 40, "S": 25, "V": 25, "F": 8, "Q": 2}
TOTAL = sum(QUOTA.values())
FILL_CLASS = "N"
REFERENCE_PATH = "fp32_A"
INT8_PATHS = tuple(f"int8_s{s}" for s in range(10))
EXCLUDED_BY_SPLIT = {"test_aux22": "202", "val": "118"}
EXPECTED_ROWS = {"test_aux22": 49687, "val": 9523}
NEEDED_FIELDS = ("path", "row_index", "record_id", "patient_id", "r_peak_sample", "true_class", "predicted_class")


class RuleError(RuntimeError):
    pass


def need(condition, message):
    if not condition:
        raise RuleError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def order_key(record_id: str, r_peak_sample: str) -> str:
    return sha256_bytes(f"{SEED}|{record_id}|{r_peak_sample}".encode("utf-8"))


def load_round(round_dir: Path, allow_val: bool):
    summary_bytes = (round_dir / "summary.json").read_bytes()
    pred_bytes = (round_dir / "predictions.csv").read_bytes()
    summary = json.loads(summary_bytes.decode("utf-8"))
    split = summary.get("split_read")
    need(split in EXCLUDED_BY_SPLIT, f"summary.json split_read {split!r} is neither test_aux22 nor val")
    need(split == "test_aux22" or allow_val, "a DS1 validation round needs --allow-val (dry run only)")
    excluded = str(summary.get("excluded_record_for_first_row"))
    need(excluded == EXCLUDED_BY_SPLIT[split],
         f"summary.json excludes record {excluded}, the rule needs {EXCLUDED_BY_SPLIT[split]} for {split}")
    recorded = (summary.get("files_sha256") or {}).get("predictions.csv")
    pred_sha = sha256_bytes(pred_bytes)
    need(recorded == pred_sha, "predictions.csv does not have the SHA-256 recorded in summary.json files_sha256")
    reader = csv.DictReader(io.StringIO(pred_bytes.decode("utf-8")))
    missing = [f for f in NEEDED_FIELDS if f not in (reader.fieldnames or [])]
    need(not missing, f"predictions.csv lacks columns {missing}")
    by_path = {}
    for row in reader:
        by_path.setdefault(row["path"], []).append(row)
    inputs = {"summary.json": {"path": (round_dir / "summary.json").as_posix(), "sha256": sha256_bytes(summary_bytes)},
              "predictions.csv": {"path": (round_dir / "predictions.csv").as_posix(), "sha256": pred_sha}}
    return split, excluded, by_path, inputs


def choose(split, excluded, by_path):
    for name in (REFERENCE_PATH, *INT8_PATHS):
        need(name in by_path, f"path {name} missing from predictions.csv")
        need(len(by_path[name]) == EXPECTED_ROWS[split],
             f"path {name} has {len(by_path[name])} rows, expected {EXPECTED_ROWS[split]}")
    ref = by_path[REFERENCE_PATH]
    ident = ("row_index", "record_id", "r_peak_sample", "true_class")
    for name in INT8_PATHS:
        for a, b in zip(ref, by_path[name]):
            need(all(a[k] == b[k] for k in ident), f"row order of {name} differs from {REFERENCE_PATH} at row {a['row_index']}")

    beats = Counter()
    eligible = {c: [] for c in CLASSES}
    disagree = []
    for i, row in enumerate(ref):
        if row["record_id"] == excluded:
            continue
        t = int(row["true_class"])
        need(0 <= t < len(CLASSES), f"true_class {t} outside 0-4 at row {row['row_index']}")
        cls = CLASSES[t]
        beats[cls] += 1
        labels = {name: by_path[name][i]["predicted_class"] for name in INT8_PATHS}
        if any(v != row["predicted_class"] for v in labels.values()):
            disagree.append({"row_index": row["row_index"], "record_id": row["record_id"],
                             "patient_id": row["patient_id"], "r_peak_sample": row["r_peak_sample"],
                             "true_class": cls, REFERENCE_PATH: row["predicted_class"], **labels})
            continue
        eligible[cls].append(row)

    for cls in CLASSES:
        eligible[cls].sort(key=lambda r: order_key(r["record_id"], r["r_peak_sample"]))
    take = {c: min(QUOTA[c], len(eligible[c])) for c in CLASSES}
    shortfall = TOTAL - sum(take.values())
    fill = min(shortfall, len(eligible[FILL_CLASS]) - take[FILL_CLASS])
    take[FILL_CLASS] += fill
    need(sum(take.values()) == TOTAL, f"only {sum(take.values())} eligible beats for {TOTAL} samples")

    chosen = []
    for cls in CLASSES:
        for row in eligible[cls][:take[cls]]:
            chosen.append({"row_index": row["row_index"], "record_id": row["record_id"], "patient_id": row["patient_id"],
                           "r_peak_sample": row["r_peak_sample"], "true_class": cls,
                           "label_fp32_A_and_int8": row["predicted_class"],
                           "order_key": order_key(row["record_id"], row["r_peak_sample"])})
    chosen.sort(key=lambda r: int(r["row_index"]))
    for n, row in enumerate(chosen, 1):
        row["sample_no"] = n
    counts = {c: {"beats": beats[c], "excluded_disagree": sum(1 for d in disagree if d["true_class"] == c),
                  "eligible": len(eligible[c]), "quota": QUOTA[c], "chosen": take[c]} for c in CLASSES}
    return chosen, disagree, counts, {"shortfall_filled_with_N": fill}


def write_csv(path: Path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(round_dir: Path, out: Path, allow_val: bool = False):
    need(not out.exists(), f"output {out} exists; results are never overwritten")
    split, excluded, by_path, inputs = load_round(round_dir, allow_val)
    chosen, disagree, counts, extra = choose(split, excluded, by_path)
    out.mkdir(parents=True)
    write_csv(out / "samples.csv", chosen, ["sample_no", "row_index", "record_id", "patient_id", "r_peak_sample",
                                            "true_class", "label_fp32_A_and_int8", "order_key"])
    write_csv(out / "excluded_disagree.csv", disagree, ["row_index", "record_id", "patient_id", "r_peak_sample",
                                                        "true_class", REFERENCE_PATH, *INT8_PATHS])
    summary = {
        "schema": SCHEMA,
        "status": "DS2_SAMPLES_CHOSEN" if split == "test_aux22" else "DRY_RUN_DS1_VALIDATION",
        "rule": {"decision": "W13-D4 (03/12/2026), committed before the DS2 round (W13-D11)", "seed": SEED,
                 "order": 'ascending SHA-256 of "<seed>|<record_id>|<r_peak_sample>"', "quota": QUOTA,
                 "fill_class": FILL_CLASS, "excluded_record": excluded, "reference_path": REFERENCE_PATH,
                 "agreement_paths": list(INT8_PATHS)},
        "split": split,
        "inputs": inputs,
        "script": {"path": "device/scripts/generate_week13_samples.py", "sha256": sha256_bytes(Path(__file__).read_bytes())},
        "counts": counts,
        **extra,
        "excluded_disagree_total": len(disagree),
        "files_sha256": {n: sha256_bytes((out / n).read_bytes()) for n in ("samples.csv", "excluded_disagree.csv")},
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                                      newline="\n")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--round", required=True, type=Path, help="output directory of one CPU round (summary.json + predictions.csv)")
    ap.add_argument("--out", required=True, type=Path, help="new output directory")
    ap.add_argument("--allow-val", action="store_true", help="accept a DS1 validation round (dry run only)")
    args = ap.parse_args(argv)
    try:
        s = run(args.round, args.out, args.allow_val)
    except RuleError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    print(json.dumps({"status": s["status"], "counts": s["counts"], "shortfall_filled_with_N": s["shortfall_filled_with_N"],
                      "excluded_disagree_total": s["excluded_disagree_total"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
