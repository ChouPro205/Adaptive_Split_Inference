"""Sinh LUT GIẢ dạng I3 v1 cho phát triển bộ mô phỏng G5 (CH6). KHÔNG đọc số đo nào; xem README.md cùng thư mục.

    python -B experiments/g5_sim/fake/make_fake_lut.py
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUT = HERE / "lut_fake_r0.json"
FAKE_NOTE = "FAKE: số tổng hợp để phát triển mô phỏng, không phải số đo"

# Cỡ tensor (C kênh × L) của 10 điểm cắt gửi: kiến trúc checkpoint A, không phải số đo.
SHAPES = {0: (1, 360), 1: (16, 360), 2: (16, 180), 3: (32, 180), 4: (32, 90), 5: (48, 90), 6: (48, 45),
          7: (64, 45), 8: (64, 22), 9: (32, 1)}
RADIOS = [  # (id, phy, k ms, L, P_conn mW giả, a M µJ giả, b M µJ/B giả, tốc độ B/ms giả, t_air ms giả)
    ("base", "2M", 15.0, 0, 1.60, 60.0, 0.21, 60.0, 22.0),
    ("k30", "2M", 30.0, 0, 0.90, 75.0, 0.21, 35.0, 45.0),
    ("k100", "2M", 100.0, 0, 0.40, 120.0, 0.21, 12.0, 150.0),
    ("m1", "1M", 15.0, 0, 1.85, 65.0, 0.35, 35.0, 24.0),
]
P_OFF = 0.13
FRAMES_ECHO = [64, 112, 233, 436, 1024, 2048, 4096]


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def main() -> None:
    proto_sha = sha_file(REPO / "experiments" / "g5_sim" / "protocol_v2.md")
    src_sha = sha_file(HERE / "README.md")
    rows: list[dict] = []

    def row(metric, unit, value, action=None, radio="base", dataset="bench", path="bench", stat="mean",
            frame_B=None, ckpt=None, n=1, n_unit="cycle"):
        r = {"row_id": f"fake-{len(rows):04d}", "action_id": action, "radio_id": radio, "dataset": dataset,
             "path": path, "metric": metric, "unit": unit, "stat": stat, "value": round(float(value), 6),
             "ci95_low": None, "ci95_high": None, "ci_method": "none", "n": n, "n_unit": n_unit, "attack": None,
             "checkpoint_sha256": ckpt, "protocol_sha256": proto_sha, "source_id": "fake", "note": FAKE_NOTE}
        if dataset == "bench":
            r["firmware_build"] = "FAKE"
        if frame_B is not None:
            r["frame_B"] = frame_B
        rows.append(r)

    actions = []
    for s, (c, l) in SHAPES.items():
        payload_B = c * l + 2 * c
        aid = "s0-raw" if s == 0 else f"s{s}-int8"
        actions.append({"action_id": aid, "s": s, "payload": "raw" if s == 0 else "tensor_int8", "head": "fp32",
                        "rho": "rho0", "sends_data": True, "payload_B": payload_B,
                        "frame_B": payload_B + 68 + 6 * c})
    for aid, pl in (("s0-rice", "rice"), ("s0-s0c", "s0c")):
        actions.append({"action_id": aid, "s": 0, "payload": pl, "head": "fp32", "rho": "rho0", "sends_data": True,
                        "payload_B": None, "frame_B": None})
    actions.append({"action_id": "s10-fp32", "s": 10, "payload": "none", "head": "fp32", "rho": "rho0",
                    "sends_data": False, "payload_B": 0, "frame_B": 0})
    frame = {a["action_id"]: a["frame_B"] for a in actions}
    frame["s0-rice"], frame["s0-s0c"] = 160 + 2 + 74, 40 + 2 + 74
    ckpt = "0" * 64

    def M(B, a0, b):
        return a0 + b * B

    def t_echo(B, rate):
        return 2.0 + B / rate

    radio_states = [{"radio_id": rid, "connected": True, "phy": phy, "conn_interval_ms": k, "periph_latency": lat,
                     "data_len_B": 251, "tx_power_dBm": 0.0} for rid, phy, k, lat, *_ in RADIOS]
    radio_states.append({"radio_id": "off", "connected": False})

    row("P_off_mW", "mW", P_OFF, radio="off")
    row("E_link_uJ", "uJ", 6000.0, radio="off")
    row("t_link_ms", "ms", 6000.0, radio="off")
    row("E_sw_uJ", "uJ", 50.0, radio="off")
    row("t_sw_ms", "ms", 10.0, radio="off")
    for rid, phy, k, lat, pconn, a0, b, rate, tair in RADIOS:
        row("P_conn_mW", "mW", pconn, radio=rid)
        row("E_sw_uJ", "uJ", 150.0, radio=rid)
        row("t_sw_ms", "ms", 120.0, radio=rid)
        row("t_air_rt_ms", "ms", tair, radio=rid, stat="estimate")
        for B in FRAMES_ECHO:
            row("E_echo_uJ", "uJ", M(B, a0, b), radio=rid, frame_B=B)
            row("t_tx_echo_ms", "ms", t_echo(B, rate), radio=rid, frame_B=B)
    base = RADIOS[0]
    row("dP_wait_mW", "mW", 0.12)
    row("t_switch_ms", "ms", 6.0)
    row("t_svc_ms", "ms", 40.0)
    for a in actions:
        aid, s = a["action_id"], a["s"]
        t_dev = 0.6 + 38.0 * s if s <= 9 else 380.0
        if a["payload"] in ("rice", "s0c"):
            t_dev = 0.6
        e_off = (10.0 + 530.0 * s if s <= 9 else 4800.0) if a["payload"] not in ("rice", "s0c") else 10.0
        row("t_dev_ms", "ms", t_dev, action=aid)
        row("E_dev_uJ", "uJ", e_off, action=aid, radio="off")
        row("E_dev_uJ", "uJ", e_off + (base[4] - P_OFF) * t_dev, action=aid)
        if a["sends_data"]:
            fb = frame[aid]
            row("t_edge_ms", "ms", 5.0 + 0.008 * fb + 4.0 * (10 - s), action=aid)
            if a["payload"] in ("raw", "tensor_int8"):
                eps = 30.0 * ((s * 7) % 5 - 2) / 2.0                          # −30 … +30 µJ, giả
                row("E_comm_uJ", "uJ", M(fb, base[5], base[6]) + eps, action=aid)
                row("t_tx_D2_ms", "ms", t_echo(fb, base[7]) + 1.0, action=aid)
                row("t_air_rt_ms", "ms", 20.0 + 0.001 * fb, action=aid)
        ml_val = {"s0-s0c": 0.55, "s10-fp32": 0.57, "s0-raw": 0.57}.get(aid, 0.56)
        if a["payload"] != "rice":
            row("macro_F1", "1", ml_val, action=aid, radio=None, dataset="DS1_val",
                path="FP32" if s in (0, 10) else "INT8_ref", stat="point", ckpt=ckpt, n=9523, n_unit="beat")
    for aid, pay, e_enc, t_enc in (("s0-rice", 160.0, 15.0, 0.9), ("s0-s0c", 40.0, 6.0, 0.4)):
        row("E_enc_uJ", "uJ", e_enc, action=aid)
        row("t_enc_ms", "ms", t_enc, action=aid)
        row("payload_B", "B", pay, action=aid, radio=None, dataset="DS1_val", path="codec_ref", n=9523,
            n_unit="beat")

    doc = {"schema": "asi-i3-lut/1", "lut_id": "fake-dev-r0", "status": "DRAFT", "created_utc": "2026-12-18T00:00:00Z",
           "energy_reference": "gross_5V_VBUS", "protocol": {"id": "g5-v2-draft5", "sha256": proto_sha},
           "confirmations": [], "actions": actions, "radio_states": radio_states,
           "sources": [{"source_id": "fake", "owner": "SV1", "kind": "summary",
                        "path": "experiments/g5_sim/fake/README.md", "sha256": src_sha, "commit": "0000000",
                        "description": FAKE_NOTE}],
           "rows": rows}
    spec = importlib.util.spec_from_file_location("i3", REPO / "contracts" / "i3_ref" / "i3_lut_v1.py")
    i3 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(i3)
    errors = i3.check(doc)
    if errors:
        raise SystemExit("\n".join(errors))
    OUT.write_bytes(i3.canonical_bytes(doc))
    print(f"{OUT.name}: {len(rows)} dòng, sha256 {hashlib.sha256(i3.canonical_bytes(doc)).hexdigest()}")


if __name__ == "__main__":
    main()
