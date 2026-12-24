# TR6 development workload

The development pilot uses the existing Week 11 Dispatcher and Week 10 native cache worker, Package A H7 models, authenticated public Week 7 test packets and the sealed T7 baseline. Each accepted inference is checked against T7 logits. It runs offline on KV260, with background split s2 and periodic s0 foreground probes. The probes are generated on the board before queueing, so their queue plus service time is an Edge-only lower bound on the corresponding end-to-end delay.

The development deployment contains replay.py, shared_queue.py from Week 11, backend_a.py (the same code as edge/server/week10/backend.py), the G2 model guard and lock, and the locked SV1 G5 generator (g5sim/rng.py, traces.py and __init__.py at 71346f8). Preserve source hashes with each deployment. The board uses the existing Python 3.9 runtime and no BLE service.

Run with the pinned deployment directory as working directory:

```bash
python -B replay.py --seed 10 --scenario K1 --duration-ms 30000 --session SESSION --deploy H7_DEPLOY --reference T7_REFERENCE --out NEW_OUTPUT
```

The pilot reports plan and actual job ledger, timing, queue counts, parity and worker exit. Queue capacity is 32 pending background jobs plus one pending foreground job, excluding the active job. Compare plan.json hashes across repeated runs. Drops and actual timestamps may differ. The generator uses the locked SplitMix64 arrival implementation, with separate streams for input selection and service resampling.

To test the CSV replay path on KV260, add `--trace TRACE_DIR/trace.csv --trace-sha256 TRACE_SHA256` to the pilot command. Keep the generated `manifest.json` next to the CSV. The pilot replays the prefix before `--duration-ms` and preserves the planned background job IDs and arrival times. The ledger records enqueue and capacity-drop timestamps. Compute submission delay as the difference between the observed enqueue timestamp and planned timestamp for both outcomes. The CSV path uses background jobs only.

Generate and compare the full HOST inventory using the locked G5 code at 71346f8 and the verified pilot service log:

```bash
PYTHONPATH=/path/to/locked/experiments/g5_sim python3 -B edge/server/week15/generate.py --pilot VERIFIED_PILOT --duration-ms 600000 --out NEW_FIRST
PYTHONPATH=/path/to/locked/experiments/g5_sim python3 -B edge/server/week15/generate.py --pilot VERIFIED_PILOT --duration-ms 600000 --out NEW_SECOND
PYTHONPATH=/path/to/locked/experiments/g5_sim python3 -B edge/server/week15/verify_host.py NEW_FIRST NEW_SECOND
```

Each invocation writes 200 CSV/JSON pairs across five scenarios. Seeds 1–10 are dev and 101–130 are eval. Medium load is auxiliary at 15 jobs/s. Nominal service is sampled independently of arrivals from the measured background dispatch durations, including model SELECT and IPC. The verifier compares SHA-256 for both file types and validates strictly increasing arrivals, unique sequential IDs, and positive service values.

The board plan is five scenarios with one dev seed each, two 600 s replays per scenario, after verifying the pushed source and plan hashes. Eval traces are generated on HOST only. The short offline pilot remains development evidence.
