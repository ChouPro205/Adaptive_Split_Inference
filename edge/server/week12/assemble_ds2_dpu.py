"""Collect the 11 completed DPU CSVs from separately sealed run directories."""
import argparse
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "week10"))
from evidence import save, seal, sha, verify

EXPECTED = {f"dpu_s{s}.csv" for s in range(10)} | {"dpu_s0c.csv"}
SAME_RUN = ("preparation", "prepared_inventory_sha256", "models", "xmodel_lock_sha256",
            "runner_sha256", "script_sha256", "backend_config_sha256")


def assemble(runs, output):
    sources = {}
    reference = None
    for run in runs:
        sealed = verify(run)
        receipt_path = run / "receipt.json"
        receipt = json.loads(receipt_path.read_text())
        if (receipt["status"] != "PASS_EXECUTION" or receipt["row_errors"] != 0
                or receipt["worker_exit"] != 0 or "receipt.json" not in sealed):
            raise ValueError(f"Run did not complete successfully: {run}")
        identity = {name: receipt[name] for name in SAME_RUN}
        if reference is None:
            reference = identity
        elif identity != reference:
            raise ValueError(f"Prepared input or runtime differs: {run}")
        for name, entry in receipt["outputs"].items():
            if (name not in EXPECTED or name in sources or name not in sealed
                    or entry["rows"] != receipt["preparation"]["rows"]
                    or entry["sha256"] != sha(run / name)):
                raise ValueError(f"Unexpected, duplicate, or incomplete output: {run / name}")
            sources[name] = (run, entry)
    if sources.keys() != EXPECTED:
        raise ValueError(f"Missing completed outputs: {sorted(EXPECTED - sources.keys())}")

    output.mkdir()
    log_dir = output / "runs"
    log_dir.mkdir()
    run_paths = {}
    for name, (run, _) in sorted(sources.items()):
        shutil.copyfile(run / name, output / name)
        if run not in run_paths:
            saved = log_dir / Path(name).stem
            saved.mkdir()
            for metadata in ("receipt.json", "worker.log"):
                shutil.copyfile(run / metadata, saved / metadata)
            run_paths[run] = saved.relative_to(output).as_posix()

    outputs = {name: dict(entry, run=run_paths[run]) for name, (run, entry) in sorted(sources.items())}
    (output / "SHA256SUMS.txt").write_text(
        "".join(f'{item["sha256"]}  {name}\n' for name, item in outputs.items()), encoding="utf-8")
    verify(output, "SHA256SUMS.txt")
    save(output / "receipt.json", dict(status="PASS_ASSEMBLY", row_errors=0, outputs=outputs, **reference))
    seal(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", nargs="+", type=Path, required=True, help="Completed run output directories")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assemble([p.resolve() for p in args.runs], args.output)
