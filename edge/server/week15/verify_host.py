"""Compare two independently generated TR6 HOST directories."""
import argparse
import csv
import json
import math
from pathlib import Path

from generate import DEV_SEEDS, EVAL_SEEDS, SCENARIOS, LIMIT, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    seeds = DEV_SEEDS + EVAL_SEEDS
    expected = {Path(scenario, str(seed), name)
                for scenario in SCENARIOS for seed in seeds
                for name in ("trace.csv", "manifest.json")}
    for root in (args.first, args.second):
        paths = {p.relative_to(root) for p in root.rglob("*") if p.is_file()}
        if paths != expected:
            raise ValueError(f"Unexpected trace inventory: {root}")
    for path in sorted(expected):
        if sha(args.first/path) != sha(args.second/path):
            raise ValueError(f"Regeneration differs: {path}")
    counts = {}
    for scenario, (rate, phi) in SCENARIOS.items():
        counts[scenario] = 0
        for seed in seeds:
            folder = args.first/scenario/str(seed)
            trace = folder/"trace.csv"
            m = json.loads((folder/"manifest.json").read_text())
            if (m["scenario"], m["seed"], m["lambda_off_jobs_s"], m["phi"],
                m["max_pending_background_jobs"], m["trace_sha256"]) != (
                    scenario, seed, rate, phi, LIMIT, sha(trace)) or m["duration_ms"] < 600000:
                raise ValueError(f"Manifest mismatch: {folder}")
            if m["seed_group"] != ("dev" if seed in DEV_SEEDS else "eval"):
                raise ValueError(f"Seed group mismatch: {folder}")
            previous = -1
            with trace.open(newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != ["t_arrival_ms", "job_id", "service_ms_nominal"]:
                    raise ValueError(f"Unexpected CSV schema: {trace}")
                count = 0
                for count, row in enumerate(reader, 1):
                    at, svc = float(row["t_arrival_ms"]), float(row["service_ms_nominal"])
                    if (not (0 <= at < m["duration_ms"] and previous < at)
                            or int(row["job_id"]) != count or not math.isfinite(svc) or svc <= 0):
                        raise ValueError(f"Invalid arrival, job ID or service: {trace}:{count + 1}")
                    previous = at
                if count == 0:
                    raise ValueError(f"Empty trace: {trace}")
                counts[scenario] += count
    print(json.dumps(dict(status="PASS_HOST", matching_files=len(expected),
                          traces=len(expected)//2, dev_per_scenario=len(DEV_SEEDS),
                          eval_per_scenario=len(EVAL_SEEDS), jobs_by_scenario=counts), indent=2))


if __name__ == "__main__":
    main()
