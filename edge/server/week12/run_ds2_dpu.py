"""Evaluate prepared I1 inputs and the H6 S0c path on KV260."""
import argparse
import csv
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
import platform
import sys

import numpy as np

from package_a_board import CacheBackend, Receiver, ROOT, i1, read, save, seal, sha, verify, verify_models
from profile_tail_models import environment

FIELDS = (
    "row_index", "record_id", "patient_id", "r_peak_sample", "true_class", "predicted_class",
    "logit_N", "logit_S", "logit_V", "logit_F", "logit_Q",
)
IDENTITY = ("record_id", "patient_id", "r_peak_sample")
CODEC = ROOT / "contracts/s0c_v1_ref/s0c_v1_ref.py"
CODEC_SHA = "323ffabaa255f80de9730279e7d0abee7571125bb61d1c36e871dc113bcaf0a0"
VAL_STREAM_SHA = "0b7a30131dd2188c853379edca99e5f30073b299cc64d68d4d80acf8937680fc"


def s0c_inputs(path, expected_hash, rows):
    if sha(path) != expected_hash or sha(CODEC) != CODEC_SHA:
        raise ValueError("S0c stream or reference decoder SHA-256 mismatch")
    sys.path.insert(0, str(CODEC.parent))
    if not hasattr(np.finfo(np.float16), "smallest_normal"):
        np.finfo.smallest_normal = property(lambda info: info.tiny)
    from s0c_v1_ref import decode

    with path.open(newline="", encoding="utf-8") as stream:
        entries = list(csv.DictReader(stream))
    if len(entries) != len(rows):
        raise ValueError("S0c stream row count mismatch")
    for index, (row, entry) in enumerate(zip(rows, entries)):
        if int(entry["row_index"]) != index or any(row[k] != entry[k] for k in IDENTITY):
            raise ValueError(f"S0c identity mismatch at {index}")
        body = bytes.fromhex(entry["body_hex"])
        scale = np.frombuffer(bytes.fromhex(entry["scale_fp16_le_hex"]), dtype="<f2")
        if len(scale) != 1 or len(body) != int(entry["body_B"]):
            raise ValueError(f"S0c body or scale length mismatch at {index}")
        decoded = decode(body, scale[0])[-1]
        match = sha_bytes(np.asarray(decoded, dtype="<f4").tobytes()) == entry["xc_sha256"]
        yield decoded.reshape(-1), int(match)


def sha_bytes(data):
    from hashlib import sha256
    return sha256(data).hexdigest()


def raw_inputs(receiver, prepared, split, count):
    q = np.load(prepared / f"q_s{split}.npy", mmap_mode="r", allow_pickle=False)
    scales = np.load(prepared / f"scale_s{split}.npy", mmap_mode="r", allow_pickle=False)
    if q.ndim != 3 or len(q) != count or q.dtype != np.int8 or scales.shape != q.shape[:2] or scales.dtype != np.dtype("<f2"):
        raise ValueError(f"Bad prepared tensor for s{split}")
    channels, length = q.shape[1:]
    for index, (tensor, scale) in enumerate(zip(q, scales)):
        frame = i1.encode_request(index + 1, receiver.profile.model_profile_id, 256 + split,
                                  channels, length, scale.tolist(), tensor.tobytes())
        _, reply = receiver.handle("DS2_OFFLINE_I1", frame, 0.0)
        if reply["result"] != "OK" or reply["split_s"] != split or reply["response_cache_hit"]:
            raise ValueError(f"s{split}, row {index}: {reply.get('reason', reply['result'])}")
        yield reply["logits"], None


def write_predictions(path, rows, results, s0c=False):
    mismatches = []
    count = 0
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS + (("xc_match",) if s0c else ()))
        for index, (row, (logits, match)) in enumerate(zip(rows, results)):
            if len(logits) != 5 or not np.isfinite(logits).all():
                raise ValueError(f"Invalid logits at {index}")
            line = [index, *(row[k] for k in IDENTITY), int(row["class_index"]), int(np.argmax(logits)),
                    *(float(value) for value in logits)]
            if s0c:
                line.append(match)
                if not match:
                    mismatches.append(index)
            writer.writerow(line)
            count += 1
    if count != len(rows):
        raise ValueError(f"Incomplete output {path}: {count}/{len(rows)}")
    return {"rows": count, "xc_mismatch_rows": mismatches, "sha256": sha(path)}


def run(args):
    if platform.system() != "Linux" or platform.machine() != "aarch64":
        raise RuntimeError("Run this command on the KV260")
    verify(args.prepared, "SHA256SUMS.txt")
    prepared = read(args.prepared / "prepared.json")
    with (args.prepared / prepared["metadata"]).open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != prepared["rows"] or sha(args.prepared / prepared["metadata"]) != prepared["inputs"][prepared["metadata"]]:
        raise ValueError("Unexpected input metadata")
    config_path = args.deploy / "backend.json"
    check = partial(verify_models, config=read(config_path))
    hashes = check(args.deploy)
    lock = read(args.lock)
    expected = {f"s{s}" for s in range(10)}
    if (len(lock["models"]) != 10 or {m["split"] for m in lock["models"]} != expected or
            any(m["file"] != f'tail_{m["split"]}.xmodel' or hashes[m["split"][1:]] != m["sha256"]
                for m in lock["models"]) or
            lock["built_from"]["checkpoint_A_sha256"] != prepared["checkpoint_sha256"]):
        raise ValueError("Prepared checkpoint or board xmodels differ from model lock")
    splits = args.splits or (list(range(10)) if args.part in ("all", "raw") else [])
    stream_hash = None
    if not args.splits and args.part in ("all", "s0c"):
        stream_hash = VAL_STREAM_SHA if prepared["mode"] == "val" else args.s0c_sha256
        if not args.s0c_stream or not stream_hash:
            raise ValueError("S0c needs stream and expected SHA-256")

    args.output.mkdir()
    status = {"status": "FAIL", "started_utc": datetime.now(timezone.utc).isoformat(),
              "command": sys.argv, "preparation": prepared, "part": "splits" if args.splits else args.part,
              "splits": splits, "prepared_inventory_sha256": sha(args.prepared / "SHA256SUMS.txt"),
              "backend_config_sha256": sha(config_path),
              "models": hashes, "xmodel_lock_sha256": sha(args.lock), "decoder_sha256": sha(CODEC) if stream_hash else None,
              "runner_sha256": sha(args.runner), "script_sha256": sha(__file__), "s0c_stream_sha256": stream_hash,
              "environment": environment(), "outputs": {}}
    worker = None
    try:
        worker = CacheBackend(args.runner, args.deploy, args.cpu_op_dir, config_path,
                              args.output / "worker.log", verify_models=check)
        for split in splits:
            print(f"Running s{split}", flush=True)
            name = f"dpu_s{split}.csv"
            results = raw_inputs(Receiver(worker), args.prepared, split, len(rows))
            status["outputs"][name] = write_predictions(args.output / name, rows, results)
        if stream_hash:
            print("Running s0c", flush=True)
            name = "dpu_s0c.csv"
            tensors = s0c_inputs(args.s0c_stream, stream_hash, rows)
            results = ((worker.infer(0, x)["logits"], match) for x, match in tensors)
            status["outputs"][name] = write_predictions(args.output / name, rows, results, s0c=True)
        worker.close()
        status["worker_exit"] = worker.transport.process.returncode
        if status["worker_exit"] != 0:
            raise RuntimeError("KV260 worker exited unsuccessfully")
        status["status"] = "PASS_EXECUTION"
        status["row_errors"] = 0
    except Exception as error:
        status["error"] = str(error)
        raise
    finally:
        if worker is not None and worker.transport.process.returncode is None:
            worker.close()
        status["finished_utc"] = datetime.now(timezone.utc).isoformat()
        names = sorted(status["outputs"])
        (args.output / "SHA256SUMS.txt").write_text(
            "".join(f'{status["outputs"][name]["sha256"]}  {name}\n' for name in names))
        save(args.output / "receipt.json", status)
        seal(args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--part", choices=("all", "raw", "s0c"), default="all")
    selection.add_argument("--splits", nargs="+", type=int, choices=range(10),
                           help="Run only these raw splits in a new output directory")
    for name in ("prepared", "deploy", "runner", "cpu-op-dir", "lock", "output", "s0c-stream"):
        parser.add_argument("--" + name, required=name != "s0c-stream", type=lambda value: Path(value).resolve())
    parser.add_argument("--s0c-sha256")
    args = parser.parse_args()
    if args.splits and len(set(args.splits)) != len(args.splits):
        parser.error("--splits must not contain duplicates")
    run(args)
