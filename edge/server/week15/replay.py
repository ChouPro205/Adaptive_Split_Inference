"""Deterministic Edge FIFO workload, pilot and host verification."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

SCENARIOS = {
    "light": (5, 0), "medium": (15, 0), "K1": (5, .2),
    "K3-phi0.10": (5, .1), "K3-phi0.35": (5, .35),
}
LIMIT = 32


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def plan(seed, scenario, duration_ms, vectors, probes):
    from g5sim.traces import lburst_load
    from g5sim.rng import Stream
    rate, phi = SCENARIOS[scenario]
    arrivals = lburst_load(seed, duration_ms, 1, phi=phi, lam_off=rate).arrival_ms
    stream = Stream(seed, "background-vector")
    background = [(round(t, 6), "background", 2, vectors[2][stream.below(len(vectors[2]))])
                  for t in arrivals]
    foreground = [(float(t), "foreground", 0, vectors[0][i % len(vectors[0])])
                  for i, t in enumerate(range(1000, duration_ms, 2000))] if probes else []
    return [dict(job_id=i, t_arrival_ms=t, kind=kind, split_s=split, vector_index=index)
            for i, (t, kind, split, index) in enumerate(sorted(background+foreground), 1)]


def csv_plan(trace, trace_sha, seed, scenario, duration_ms, vectors):
    """Replay checked HOST arrivals with their original IDs and nominal service."""
    from g5sim.rng import Stream
    manifest = json.loads(trace.with_name("manifest.json").read_text())
    if sha(trace) != trace_sha or manifest["trace_sha256"] != trace_sha:
        raise ValueError("Trace SHA mismatch")
    if (manifest["seed"], manifest["seed_group"], manifest["scenario"],
        manifest["max_pending_background_jobs"]) != (seed, "dev", scenario, LIMIT):
        raise ValueError("Trace selection differs from manifest")
    if duration_ms > manifest["duration_ms"]:
        raise ValueError("Replay exceeds trace duration")
    stream = Stream(seed, "background-vector")
    previous = -1
    rows = []
    with trace.open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["t_arrival_ms", "job_id", "service_ms_nominal"]:
            raise ValueError("Trace CSV schema")
        for i, row in enumerate(reader, 1):
            at = float(row["t_arrival_ms"])
            nominal = float(row["service_ms_nominal"])
            if (int(row["job_id"]) != i or not previous < at < manifest["duration_ms"]
                    or at < 0 or not 0 < nominal < float("inf")):
                raise ValueError(f"Invalid trace row {i}")
            previous = at
            if at < duration_ms:
                rows.append(dict(job_id=i, t_arrival_ms=at, service_ms_nominal=nominal,
                                 kind="background", split_s=2,
                                 vector_index=vectors[2][stream.below(len(vectors[2]))]))
    if not rows:
        raise ValueError("Empty replay")
    return rows


def replay(rows, tensors, backend, out, duration_ms):
    from shared_queue import Dispatcher
    dispatcher = Dispatcher(backend, out, limit=LIMIT)
    accepted = []
    rejected = []
    origin = time.monotonic_ns()
    try:
        for row in rows:
            planned = origin + round(row["t_arrival_ms"] * 1e6)
            time.sleep(max(0, (planned-time.monotonic_ns())/1e9))
            context = dict(trace_job_id=row["job_id"], vector_index=row["vector_index"])
            background = row["kind"] == "background"
            try:
                job = dispatcher.submit(row["split_s"], tensors[row["vector_index"]],
                                        background, planned, context)
            except RuntimeError as exc:
                if background or str(exc) != "Foreground FIFO capacity exceeded":
                    raise
                rejected.append(row["job_id"])
                continue
            if job is not None:
                accepted.append(job)
        time.sleep(max(0, (origin+duration_ms*1000000-time.monotonic_ns())/1e9))
    finally:
        dispatcher.close()
    if dispatcher.failure or any(j["error"] or not j["result"] for j in accepted):
        raise RuntimeError(str(dispatcher.failure))
    records = []
    for j in accepted:
        r = j["result"]
        records.append(dict(trace_job_id=j["trace_job_id"], kind=j["kind"],
                            vector_index=j["vector_index"], split_s=j["split_s"],
                            wait_ms=r["queue_wait_ms"], service_ms=r["dispatch_and_tail_ms"],
                            switch_ms=r["switch_ms"], tail_ms=r["tail_ms"],
                            previous_s=r["previous_s"],
                            edge_residence_ms=(r["tail_end_ns"]-j["enqueued_ns"])/1e6,
                            arrival_lateness_ms=(j["enqueued_ns"]-j["planned_ns"])/1e6))
    save(out/"timings.json", records)
    save(out/"replay.json", dict(clock_origin_ns=origin, rejected_foreground=rejected))
    return records


def analyze(out):
    rows = json.loads((out/"plan.json").read_text())
    events = [json.loads(line) for line in (out/"jobs.jsonl").read_text().splitlines()]
    timing = json.loads((out/"timings.json").read_text())
    replay_info = json.loads((out/"replay.json").read_text())
    plan_by_id = {r["job_id"]: r for r in rows}
    submitted = [r for r in events if r["event"] in ("enqueue", "drop_capacity")]
    rejected = replay_info["rejected_foreground"]
    ids = [r["trace_job_id"] for r in submitted]+rejected
    if sorted(ids) != sorted(plan_by_id):
        raise ValueError("Arrival inventory mismatch")
    if [r["trace_job_id"] for r in submitted] != sorted(set(ids)-set(rejected)):
        raise ValueError("Submission order differs from plan")
    lateness = [(r["enqueued_ns"]-r["planned_ns"])/1e6 for r in submitted]
    if min(lateness, default=0) < 0:
        raise ValueError("Arrival submitted before its planned time")
    for event in events:
        row = plan_by_id[event["trace_job_id"]]
        if any(event[k] != row[k] for k in ("kind", "split_s", "vector_index")):
            raise ValueError("Trace job identity mismatch")
        if event["planned_ns"] != replay_info["clock_origin_ns"]+round(row["t_arrival_ms"]*1e6):
            raise ValueError("Planned time mismatch")
    enqueued = [r for r in submitted if r["event"] == "enqueue"]
    finished = [r for r in events if r["event"] == "finished"]
    if [r["trace_job_id"] for r in enqueued] != [r["trace_job_id"] for r in finished] or any(r["error"] or r["cancelled"] for r in finished):
        raise ValueError("FIFO order or completion mismatch")
    if [r["trace_job_id"] for r in timing] != [r["trace_job_id"] for r in finished]:
        raise ValueError("Timing inventory mismatch")
    background = [r["service_ms"] for r in timing if r["kind"] == "background"]
    probes = [r for r in timing if r["kind"] == "foreground"]
    summary = dict(arrived=len(rows), completed=len(finished),
                   dropped=len(rows)-len(finished), q_max=max((r["queue_length_jobs"] for r in enqueued), default=0),
                   background_q_max=max((r["queue_length_jobs"] for r in enqueued if r["kind"]=="background"), default=0),
                   background_completed=len(background), foreground_completed=len(probes),
                   foreground_rejected=len(rejected),
                   foreground_edge_over_500ms=sum(r["edge_residence_ms"]>500 for r in probes),
                   max_foreground_edge_ms=max((r["edge_residence_ms"] for r in probes), default=None),
                   mean_service_ms=statistics.mean(background) if background else None,
                   max_arrival_lateness_ms=max(lateness, default=None),
                   plan_sha256=sha(out/"plan.json"))
    save(out/"summary.json", summary)
    print(json.dumps(summary), flush=True)


class CheckedBackend:
    def __init__(self, worker, tensors, baseline, hex_logits):
        self.worker = worker
        self.identity = {id(values): index for index, values in tensors.items()}
        self.baseline = baseline
        self.hex_logits = hex_logits

    def infer(self, split, values):
        result = self.worker.infer(split, values)
        expected = self.baseline[str(self.identity[id(values)])]
        if split != expected["split_s"] or self.hex_logits(result["logits"]) != expected["logits_hex_le"]:
            raise ValueError("T7 parity mismatch")
        return result


def board(args):
    import platform
    import numpy
    if platform.machine() != "aarch64":
        raise ValueError("Requires KV260")
    session, deploy, reference = args.session, args.deploy, args.reference
    sys.path.insert(0, str(session/"source/edge/server/week10"))
    from evidence import verify, package, seal
    from bench import packet_data
    from service import i1, hex_logits
    from backend_a import CacheBackend
    from g2_config import models_of
    verify(session, "sha256sum_prepare.txt")
    verify(deploy, "sha256sum_bundle.txt")
    verify(reference)
    if sha(reference/"sha256sum_results.txt") != "013ef3e9d803b6ad759a59fb14c6d4ab2c9c4f08e5f896ce414166c5772508c0":
        raise ValueError("T7 inventory differs")
    if json.loads((reference/"status.json").read_text())["status"] != "PASS":
        raise ValueError("T7 status")
    vectors = package(session/"inputs/packets")
    profile = i1.load_profile(session/"source/contracts/sv3_week5_approved_registry_v2.json")
    tensors, by_split = {}, {}
    for v in vectors:
        index, split = v["vector_index"], v["split_point_s"]
        if split < 10:
            tensors[index] = packet_data(session/"inputs/packets", v, profile)[3]
            by_split.setdefault(split, []).append(index)
    baseline = json.loads((reference/"baseline.json").read_text())
    env = json.loads((session/"d2_environment.json").read_text())
    binary = session/"build/asi-cache-worker"
    if sha(binary) != "2ce046aeff04ced12606d6d8edae2e1d1651ff02d3414d9224b53f007be0a545":
        raise ValueError("Worker SHA mismatch")
    args.out.mkdir(parents=True, exist_ok=False)
    out = args.out
    rows = (csv_plan(args.trace, args.trace_sha256, args.seed, args.scenario, args.duration_ms, by_split)
            if args.trace else plan(args.seed, args.scenario, args.duration_ms, by_split, True))
    save(out/"plan.json", rows)
    save(out/"config.json", dict(scope="TR6_KV260_DEV_REPLAY" if args.pushed_commit else "DEV_PILOT_OFFLINE_EDGE_ONLY",
         pushed_commit=args.pushed_commit, seed=args.seed,
         scenario=args.scenario, duration_ms=args.duration_ms, limit=LIMIT,
         trace_sha256=args.trace_sha256, probe_interval_ms=None if args.trace else 2000, source="Week7 verified packets, T7 baseline", python=sys.version,
         numpy=numpy.__version__, kernel=platform.release(), script_sha256=sha(Path(__file__))))
    worker = CacheBackend(binary, deploy, Path(env["cpu_ops"]), deploy/"backend.json",
                          out/"worker.log", verify_models=models_of)
    try:
        save(out/"backend.json", worker.metadata)
        checked = CheckedBackend(worker, tensors, baseline, hex_logits)
        for split, indices in by_split.items():
            for i in range(20):
                checked.infer(split, tensors[indices[i % len(indices)]])
        print("PILOT_WARMUP_OK", flush=True)
        replay(rows, tensors, checked, out, args.duration_ms)
    finally:
        worker.close()
    if worker.transport.process.returncode != 0:
        raise ValueError("Worker exited unsuccessfully")
    analyze(out)
    seal(out)
    print("PILOT_SAVED", out, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, choices=range(1, 11), required=True)
    p.add_argument("--scenario", choices=SCENARIOS, required=True)
    p.add_argument("--duration-ms", type=int, required=True)
    for field in ("session", "deploy", "reference", "out"):
        p.add_argument("--"+field, type=Path, required=True)
    p.add_argument("--trace", type=Path)
    p.add_argument("--trace-sha256")
    p.add_argument("--pushed-commit")
    args = p.parse_args()
    if args.pushed_commit and (not args.trace or args.duration_ms < 600000
                              or len(args.pushed_commit) != 40
                              or any(c not in "0123456789abcdef" for c in args.pushed_commit)):
        p.error("Official replay requires a checked trace, >=600000 ms and a full Git commit")
    if bool(args.trace) != bool(args.trace_sha256):
        p.error("--trace and --trace-sha256 must be supplied together")
    if args.duration_ms <= 0:
        p.error("duration must be positive")
    board(args)


if __name__ == "__main__":
    main()
