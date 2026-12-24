"""Generate the TR6 HOST trace sets from measured pilot service times."""
import argparse
import csv
import json
import math
from pathlib import Path

from replay import SCENARIOS, LIMIT, sha, save
from g5sim.rng import Stream
from g5sim.traces import lburst_load


DEV_SEEDS = tuple(range(1, 11))
EVAL_SEEDS = tuple(range(101, 131))


def generate(scenario, seed, samples, duration_ms):
    rate, phi = SCENARIOS[scenario]
    schedule = lburst_load(seed, duration_ms, 1, phi=phi, lam_off=rate)
    stream = Stream(seed, "measured-service")
    return [(round(t, 6), i, samples[stream.below(len(samples))])
            for i, t in enumerate(schedule.arrival_ms, 1)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pilot", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--duration-ms", type=int, default=600000)
    args = p.parse_args()
    if args.duration_ms < 600000:
        p.error("duration must be at least 600000 ms")
    times = args.pilot/"timings.json"
    inventory = dict(line.split("  ", 1)[::-1] for line in
                     (args.pilot/"sha256sum_results.txt").read_text().splitlines())
    for source in (times, args.pilot/"config.json"):
        if sha(source) != inventory.get(source.name):
            raise ValueError(f"Pilot checksum mismatch: {source.name}")
    config = json.loads((args.pilot/"config.json").read_text())
    if config["scope"] != "DEV_PILOT_OFFLINE_EDGE_ONLY":
        raise ValueError("Expected DEV pilot source")
    samples = [r["service_ms"] for r in json.loads(times.read_text()) if r["kind"] == "background"]
    if not samples or not all(math.isfinite(v) and v > 0 for v in samples):
        raise ValueError("Invalid service sample inventory")
    args.out.mkdir(parents=True, exist_ok=False)
    for scenario, (rate, phi) in SCENARIOS.items():
        for seed in DEV_SEEDS + EVAL_SEEDS:
            rows = generate(scenario, seed, samples, args.duration_ms)
            folder = args.out/scenario/str(seed)
            folder.mkdir(parents=True)
            with (folder/"trace.csv").open("x", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["t_arrival_ms", "job_id", "service_ms_nominal"])
                writer.writerows(rows)
            save(folder/"manifest.json", dict(scope="HOST_GENERATED", seed=seed, scenario=scenario,
                 seed_group="dev" if seed in DEV_SEEDS else "eval",
                 arrival_model="poisson_constant" if phi == 0 else "poisson_on_off",
                 role="auxiliary" if scenario == "medium" else "protocol",
                 lambda_off_jobs_s=rate, lambda_on_jobs_s=30, phi=phi, on_mean_s=20,
                 duration_ms=args.duration_ms, max_pending_background_jobs=LIMIT,
                 service_samples=len(samples), source_sha256=sha(times),
                 nominal_service_scope="measured dispatcher service including SELECT and IPC",
                 generator_sha256=sha(Path(__file__)), trace_sha256=sha(folder/"trace.csv")))
    print("HOST_GENERATION_OK 200 traces")


if __name__ == "__main__":
    main()
