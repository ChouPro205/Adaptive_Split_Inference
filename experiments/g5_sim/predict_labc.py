"""S12 (protocol v2 §16): dự đoán năng lượng và thời gian của mọi ô khối C2 trước khi đo ở lab C, rồi so với số đo.

    python -B experiments/g5_sim/predict_labc.py --plans experiments/labc --dongle <dongle.json> --out experiments/labc/s12_predictions.csv

 - C(a, c): cách 2 của §5.2 với ε_c = 0, lấy trung bình trên đúng 50 nhịp của plan (Rice dài ngắn theo nhịp). s0 raw ở `base` đã có số đo nên giống LUT.
 - t_air,rt: `base` là số đo tuần 10; ba trạng thái kia là cận trên §5.1 (ECHO + L·k), nên T của các ô đó là cận trên.
 - E_dev: đo ở `base`, nội suy theo P_conn ở ba trạng thái kia.
 - Ngoài phương pháp của §5.2, ghi `assumed`: E_enc của Rice = t_enc đo trên dongle × công suất bộ mã S0c (H5); E_dev của s10 INT8 = thời gian đo trên dongle × công suất head
   FP32 ở cùng trạng thái; t_edge của Rice = của s0 raw (chưa có số đo phần giải nén).
E_cycle tính từ sườn lên D4 tới sườn xuống D3 (s10: D0). E_beat cộng thêm nền cho đủ 800 ms.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from g5sim import lut  # noqa: E402

RADIOS, ACTIONS = ("base", "k100", "l9", "coded-k30"), ("s0-raw", "s0-rice", "s10-fp32", "s10-int8")
SLOT_MS, HEADER_B = 800.0, 76                     # khung một nhịp s0 = 76 B + thân (I1 v2 r1 §2.2)
RAW, FP32, S0C = "s0-raw", "s10-fp32", "s0-s0c"


def cell(m: lut.Model, a: str, c: str, bodies: list[int], dongle: dict) -> dict:
    p = m.P_base(c)
    r = {"action": a, "radio_id": c, "E_ctrl_uJ": m.E_ctrl(), "t_ctrl_ms": m.t_ctrl(), "E_enc_uJ": 0.0, "t_enc_ms": 0.0, "C_uJ": 0.0, "t_tx_ms": 0.0, "t_edge_ms": 0.0, "t_air_ms": 0.0}
    r["E_dev_source"], r["C_source"] = "measured" if c == "base" else "interpolated", "none"
    if a.startswith("s10"):
        r["E_dev_uJ"], r["t_dev_ms"] = m.E_dev(FP32, c), m.t_dev(FP32)
        if a == "s10-int8":
            r["E_dev_uJ"] *= dongle["s10_int8_ms"] / r["t_dev_ms"]
            r["t_dev_ms"], r["E_dev_source"] = dongle["s10_int8_ms"], "assumed"
    else:
        r["E_dev_uJ"], r["t_dev_ms"] = m.E_dev(RAW, c), m.t_dev(RAW)
        frames = [HEADER_B + b for b in bodies] if a == "s0-rice" else [436]
        mean = lambda f: statistics.fmean(f(B) for B in frames)      # noqa: E731
        r["frame_B"] = mean(float)
        r["C_uJ"], r["C_source"] = mean(lambda B: m.C(RAW, c, B)), "measured" if (a, c) == (RAW, "base") else "method 2"
        r["t_tx_ms"], r["t_edge_ms"], r["t_air_ms"] = mean(lambda B: m.t_tx(RAW, c, B)), m.t_edge(RAW) + m.t_switch(), m.t_air(RAW, c)
        if a == "s0-rice":
            r["t_enc_ms"] = dongle["rice_encode_ms"]
            r["E_enc_uJ"] = r["t_enc_ms"] * m.get("E_enc_uJ", S0C, "base") / m.get("t_enc_ms", S0C, "base")
    wait = r["t_edge_ms"] + r["t_air_ms"]
    r["T_ms"] = r["t_ctrl_ms"] + r["t_dev_ms"] + r["t_enc_ms"] + r["t_tx_ms"] + wait
    r["E_cycle_uJ"] = r["E_ctrl_uJ"] + r["E_dev_uJ"] + r["E_enc_uJ"] + r["C_uJ"] + p * (r["t_tx_ms"] + wait)
    r["E_beat_uJ"] = r["E_cycle_uJ"] + p * (SLOT_MS - r["T_ms"])
    r["P_conn_mW"] = p
    return r


FIELDS = ("action", "radio_id", "frame_B", "E_cycle_uJ", "T_ms", "E_beat_uJ", "E_ctrl_uJ", "E_dev_uJ", "E_enc_uJ", "C_uJ", "P_conn_mW", "t_ctrl_ms", "t_dev_ms", "t_enc_ms", "t_tx_ms", "t_edge_ms",
          "t_air_ms", "E_dev_source", "C_source")


def predict(m: lut.Model, bodies: list[int], dongle: dict) -> list[dict]:
    return [cell(m, a, c, bodies, dongle) for c in RADIOS for a in ACTIONS]


def table(rows: list[dict]) -> bytes:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(FIELDS)
    for r in rows:
        w.writerow([v if isinstance(v := r.get(k, ""), str) else f"{v:.4f}" if abs(v) < 10 else f"{v:.2f}" for k in FIELDS])
    return out.getvalue().encode("utf-8")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lut", type=Path, default=HERE / "luts/g5-early-r0/lut.json")
    ap.add_argument("--plans", type=Path, default=HERE.parent / "labc")
    ap.add_argument("--dongle", type=Path, required=True, help="s10_int8_ms, rice_encode_ms và nguồn của chúng")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    with (a.plans / "beats.csv").open(encoding="utf-8", newline="") as f:
        bodies = [int(r["rice_body_B"]) for r in csv.DictReader(f)]
    m, dongle = lut.load(a.lut), json.loads(a.dongle.read_text(encoding="utf-8"))
    rows = predict(m, bodies, dongle)
    a.out.write_bytes(table(rows))
    sha = lambda p: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()      # noqa: E731
    meta = {"schema": "s12-predictions/1", "protocol": "ASI-G5-SIM-PROTOCOL v2, §16 S12", "lut_id": m.lut_id, "lut_sha256": m.lut_sha256, "beats_sha256": sha(a.plans / "beats.csv"),
            "plan_c2_sha256": sha(a.plans / "plan_c2.csv"), "dongle": dongle, "table_sha256": sha(a.out)}
    a.out.with_suffix(".json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    for r in rows:
        print(f"{r['radio_id']:10s} {r['action']:9s} E_cycle {r['E_cycle_uJ']:8.1f} µJ  T {r['T_ms']:6.1f} ms  E_beat {r['E_beat_uJ'] / 1000:6.3f} mJ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
