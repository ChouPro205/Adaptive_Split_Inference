"""Writes vectors_r1.json and rice_sizes_ds1.json (DS1 only; DS2 is never opened).

python -B contracts/i1v2_r1_ref/make_vectors_r1.py --data ml/data/processed/mitdb-ds1ds2-m1-v3-r2
The vectors hold q, so test_i1v2_r1.py does not need the arrays.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

import i1v2_r1 as r1

HERE = Path(__file__).resolve().parent
REGISTRY = HERE.parent / "sv3_week5_approved_registry_v2.json"
S0C = HERE.parent / "s0c_v1_ref"
MODEL = 1296651265


def quantize(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Registry v2 rule, one channel per beat (the q and scale of s0 raw): x float32 [N, 360]."""
    top = np.abs(x).max(axis=1)
    raw = np.maximum(top / np.float32(127), np.float32(np.finfo(np.float16).smallest_normal))
    scale = np.where(top == 0, np.float32(1), raw).astype(np.float16)
    return np.clip(np.rint(x / scale.astype(np.float32)[:, None]), -127, 127).astype(np.int8), scale


def body_lengths(q: np.ndarray) -> np.ndarray:
    d = np.diff(q.astype(np.int32), axis=1)
    z = np.where(d >= 0, 2 * d, -2 * d - 1)
    bits = np.stack([((z >> k) + 1 + k).sum(axis=1) for k in range(8)])
    return 2 + (bits.min(axis=0) + 7) // 8


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def synthetic() -> list[tuple[str, np.ndarray]]:
    up = np.tile(np.array([127, -127], np.int8), 180)
    step = np.zeros(360, np.int8)
    step[180:] = 127
    spike = np.zeros(360, np.int8)
    spike[100] = -127
    return [("zeros", np.zeros(360, np.int8)), ("alternating_full_scale_raw_fallback", up),
            ("step", step), ("single_spike", spike)]


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    data = parser.parse_args().data

    golden = json.loads((S0C / "s0c_v1_golden20.json").read_text(encoding="utf-8"))["beats"]
    beats = [(f"golden20_{b['index']:02d}", b["record_id"], b["aami_class"]) for b in golden]
    q, scale = quantize(np.load(S0C / "s0c_v1_golden20.npz")["x"])
    qs, scales = list(q), list(scale)

    stats = {"unit": "B", "frame_B": "76 + body, or 436 when the body is not shorter than 360 B",
             "sets": {}}
    for name in ("train", "val"):
        x = np.load(data / f"{name}_X.npy").reshape(-1, 360)
        meta = read_csv(data / f"{name}_metadata.csv")
        assert x.dtype == np.float32 and len(x) == len(meta)
        q, scale = quantize(x)
        length = body_lengths(q)
        classes = np.array([m["aami_class"] for m in meta])
        rows = {}
        for c in ["all", "N", "S", "V", "F", "Q"]:
            part = length if c == "all" else length[classes == c]
            if len(part):
                frame = np.where(part >= 360, 436, 76 + part)
                rows[c] = {"n": int(len(part)), "body_mean": round(float(part.mean()), 2),
                           "body_p05_p50_p95": [int(v) for v in np.percentile(part, [5, 50, 95], method="nearest")],
                           "body_min": int(part.min()), "body_max": int(part.max()),
                           "n_raw_fallback": int((part >= 360).sum()), "frame_mean": round(float(frame.mean()), 2)}
        stats["sets"][f"ds1_{name}"] = {"X_sha256": hashlib.sha256((data / f"{name}_X.npy").read_bytes()).hexdigest(),
                                        "classes": rows}
        if name == "train":   # first beat of every class not in golden20, same row order as package A
            order = sorted(range(len(meta)), key=lambda i: (int(meta[i]["record_id"]), int(meta[i]["r_peak_sample"]),
                                                            meta[i]["lead_name"]))
            for c in "SVFQ":
                i = next((i for i in order if classes[i] == c), None)
                if i is not None:
                    beats.append((f"ds1_train_first_{c}", meta[i]["record_id"], c))
                    qs.append(q[i])
                    scales.append(scale[i])
    for name, values in synthetic():
        beats.append((name, None, None))
        qs.append(values)
        scales.append(np.float16(0.0078125))

    out = []
    for (name, record, c), q, s in zip(beats, qs, scales):
        raw = q.tobytes()
        body = r1.rice_encode(raw)
        out.append({"id": name, "record_id": record, "aami_class": c, "q_hex": raw.hex(), "scale": float(s),
                    "k": body[1], "body_hex": body.hex(), "sent_as": "raw" if len(body) >= 360 else "rice"})
    q0, s0 = [bytes.fromhex(b["q_hex"]) for b in out], [b["scale"] for b in out]
    state = r1.EdgeState(3, True, 51700, 0x01020304, 0x0A0B0C0D)
    s0c = json.loads((S0C / "s0c_v1_golden20.json").read_text(encoding="utf-8"))["beats"][0]
    s0c_q = bytes(v & 0xFF for v in s0c["q"])
    s0c_scale = struct.unpack("<e", bytes.fromhex(s0c["scale_fp16_le_hex"]))[0]
    logits = [63.5, -31.75, 0.0, 2.0, -0.125]
    frames = {
        "s0_raw_state": r1.encode_s0(0x201, MODEL, s0[:1], q0[:1], rice=False, want_state=True),
        "s0_rice_state": r1.encode_s0(0x202, MODEL, s0[:1], q0[:1], rice=True, want_state=True),
        "s0_rice_batch3_state": r1.encode_s0(0x203, MODEL, s0[:3], q0[:3], rice=True, want_state=True),
        "s0c_state": r1.encode_request(0x204, MODEL, r1.SPLIT_S0C, 1, 46, [s0c_scale], [s0c_q],
                                       encoding=r1.ENC_RICE1, want_state=True),
        "response_state": r1.encode_response(0x202, logits, state),
        "response_batch3_state": r1.encode_response(0x203, logits * 3, state),
        "error_state": r1.encode_error(0x202, r1.INVALID_PAYLOAD_ENCODING, state),
        "edge_status": r1.encode_edge_status(state),
    }
    dump(HERE / "vectors_r1.json", {
        "contract": "I1 v2 addendum r1", "rice_version": "RICE-V1", "model_profile_id": MODEL,
        "registry_sha256": hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),
        "beats": out, "state": {"queue_jobs": 3, "active_job": True, "t_svc_us": 51700, "state_seq": 0x01020304,
                                "edge_time_ms": 0x0A0B0C0D},
        "logits": logits, "frames": {k: {"length": len(v), "hex": v.hex()} for k, v in frames.items()}})
    dump(HERE / "rice_sizes_ds1.json", stats)
    for name, s in stats["sets"].items():
        for c, row in s["classes"].items():
            print(name, c, row)
    print({k: len(v) for k, v in frames.items()})


if __name__ == "__main__":
    main()
