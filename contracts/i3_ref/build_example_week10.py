"""Sinh lut_example_week10.json: file ví dụ cho contract I3 v1 (NHÁP), lấy số từ các file đã commit.

Không phải LUT cho G5. Số tuần 10 dùng firmware có head của checkpoint cũ và chưa có H5; LUT thật
được dựng sau D1/D4 tuần 13 và H5. Chạy từ gốc repo:
    python -B contracts/i3_ref/build_example_week10.py
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import i3_lut_v1 as lut  # noqa: E402

OUT = Path(__file__).resolve().parent / "lut_example_week10.json"
T_975_DF8 = 2.306004135204166  # Student t, 0,975, df = 8 (fit 10 điểm, 2 tham số)

SOURCES = {
    "sv1-w10-alls": ("SV1", "results/week10/device/summaries/summary-alls-20261119-1614/alls_summary.json",
                     "Chu kỳ mọi s, radio bật, 2M/15 ms/L 0, hàng đợi trống, phiên B1 + B2 (W10-D4)"),
    "sv1-w10-alls-b1": ("SV1", "results/week10/device/sessions/alls_B1-20261119-1537/session.json",
                        "Phiên B1: build firmware và SHA plan"),
    "sv1-w10-ewait-a1": ("SV1", "results/week10/device/sessions/ewait_A1-20261119-1500/session.json",
                         "Phiên A1: build firmware và SHA CSV tải"),
    "sv1-w10-analysis": ("SV1", "results/week10/device/analysis/week10_analysis.json",
                         "Hồi quy E_wait theo t_wait và t_wait theo q (W10-D3), phiên A1 + A2"),
    "sv1-w10-table": ("SV1", "results/week10/device/analysis/table_iii_week10.csv", "Byte payload danh nghĩa theo s"),
    "sv1-w11-tc5": ("SV1", "results/week11/device/tc5_etx-20261127/summary.json",
                    "E_tx,full theo connection event (TC5 tuần 11), tính lại trên B1 + B2"),
    "sv3-w9-report": ("SV3", "docs/sv3_ml_week9_report.md", "macro-F1 validation của checkpoint A (C5, seed 20261101)"),
    "sv3-ds1-partb": ("SV3", "ml/provenance/m1-attack-v3-abd-run-20261127/results/part-b-result.json",
                      "Π_v3 theo nhịp, DS1, attack v3 r5 phần b"),
    "sv3-ds1-s10": ("SV3", "ml/provenance/m1-attack-v3-abd-run-20261127/results/s10-rho0.json",
                    "Π trên logits s10, DS1, attack v3 r5 phần a"),
}
CHECKPOINT_A = "fcf3f8469f0671871aa1a9bafe0aea5053d10ccd2b7f8b60f015738454171e2c"
M1_V4_PROTOCOL = "7f9eb564176f1a14e521c91e464f4fb79eb77b792e6be69fd884374b8b471e18"
ATTACK_SPLIT_CONFIG = "ml/configs/mitdb_m1_attack_protocol_v2.json"  # số nhịp test DS1 của phép chia tấn công


def lf_sha256(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def last_commit(rel: str) -> str:
    out = subprocess.run(["git", "log", "-1", "--format=%h", "--", rel], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.strip()
    if not out:
        raise SystemExit(f"{rel} chưa được commit")
    return out


def jload(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def row(**kw) -> dict:
    base = {"action_id": None, "radio_id": None, "ci95_low": None, "ci95_high": None, "ci_method": "none",
            "attack": None, "checkpoint_sha256": None, "session_means": None, "session_range_pct": None,
            "value_core": None, "model_id": None, "regressor": None, "firmware_build": None, "note": None}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not None or k in lut.ROW_REQUIRED}


def build() -> dict:
    sources = [{"source_id": sid, "owner": owner, "kind": "summary", "path": rel, "sha256": lf_sha256(rel),
                "commit": last_commit(rel),
                "description": desc} for sid, (owner, rel, desc) in SOURCES.items()]

    b1 = jload(SOURCES["sv1-w10-alls-b1"][1])
    fw_alls, plan_alls = b1["image"]["build_id"], b1["plan_sha256"]
    a1 = jload(SOURCES["sv1-w10-ewait-a1"][1])
    fw_ewait, plan_ewait = a1["image"]["build_id"], a1["load_csv_sha256"]

    payload = {}
    with open(ROOT / SOURCES["sv1-w10-table"][1], encoding="utf-8") as fh:
        head = fh.readline().strip().split(",")
        for line in fh:
            rec = dict(zip(head, line.strip().split(",")))
            payload[int(rec["split"])] = int(rec["bytes_payload"])

    actions = [
        {"action_id": "s0-raw", "s": 0, "payload": "raw", "rho": "rho0", "sends_data": True, "payload_B": payload[0]},
        {"action_id": "s0-s0c", "s": 0, "payload": "s0c", "rho": "rho0", "sends_data": True, "payload_B": None},
        {"action_id": "s2-int8", "s": 2, "payload": "tensor_int8", "rho": "rho0", "sends_data": True,
         "payload_B": payload[2]},
        {"action_id": "s10", "s": 10, "payload": "none", "rho": "rho0", "sends_data": False, "payload_B": 0},
    ]
    radios = [
        {"radio_id": "base", "connected": True, "phy": "2M", "conn_interval_ms": 15.0, "periph_latency": 0,
         "data_len_B": 251, "tx_power_dBm": 0.0},
        {"radio_id": "off", "connected": False},
    ]

    rows = []
    per_s = jload(SOURCES["sv1-w10-alls"][1])["per_s"]
    metric_map = [("E_dev_uJ", "E_dev_uJ"), ("t_dev_ms", "t_dev_ms"), ("E_tx_uJ", "E_tx_D2_uJ"),
                  ("t_tx_ms", "t_tx_D2_ms"), ("E_wait_uJ", "E_wait_D3_uJ"), ("t_wait_ms", "t_wait_D3_ms"),
                  ("E_cycle_uJ", "E_cycle_uJ"), ("t_cycle_ms", "t_cycle_ms"), ("t_edge_ms", "t_edge_ms")]
    for s, aid in ((0, "s0-raw"), (2, "s2-int8"), (10, "s10")):
        rec = per_s[str(s)]
        for key, metric in metric_map:
            st = rec.get(key)
            if not isinstance(st, dict) or "mean" not in st:
                continue
            core = rec["E_dev_core"]["mean"] if metric == "E_dev_uJ" and isinstance(rec.get("E_dev_core"), dict) else None
            note = None
            if metric in ("E_tx_D2_uJ", "E_wait_D3_uJ"):
                note = ("Cửa sổ marker tuần 10. Event cuối (~98 µJ) rơi vào WAIT (TC5 tuần 11); G5 dùng E_tx_full + "
                        "E_wait theo trạng thái, không cộng hai dòng này với E_tx_full.")
            if metric == "t_edge_ms":
                note = "Từ log KV260 của SV2, ghép theo request trong phiên B1/B2; tail tuần 10."
            rows.append(row(
                row_id=f"w10-{aid}-base-{metric}".lower(), action_id=aid, radio_id="base", dataset="bench",
                path="bench", metric=metric, unit=lut.METRICS[metric][0], stat="mean", value=st["mean"],
                ci95_low=st["ci95_low"], ci95_high=st["ci95_high"], ci_method="t", n=st["n"], n_unit="cycle",
                session_means=st.get("session_means"), session_range_pct=st.get("session_range_pct"),
                value_core=core, protocol_sha256=plan_alls, firmware_build=fw_alls, source_id="sv1-w10-alls",
                note=note))

    pconn = jload(SOURCES["sv1-w10-alls"][1])["P_conn_gross_mW_sessions"]
    vals = list(pconn.values())
    rows.append(row(
        row_id="w10-base-p_conn_mw", radio_id="base", dataset="bench", path="bench", metric="P_conn_mW", unit="mW",
        stat="mean", value=sum(vals) / len(vals), n=len(vals), n_unit="session", session_means=pconn,
        session_range_pct=100.0 * (max(vals) - min(vals)) / (sum(vals) / len(vals)), protocol_sha256=plan_alls,
        firmware_build=fw_alls, source_id="sv1-w10-alls",
        note="Hai phiên, mỗi phiên một trung bình cửa sổ IDLE; n = 2 nên không báo CI95, báo khoảng phiên."))

    ana = jload(SOURCES["sv1-w10-analysis"][1])["w10_d3_ewait"]
    line = ana["E_wait_line"]
    for stat, metric, key, ci_key in (("fit_intercept", "E_wait_uJ", "intercept", "intercept_ci95"),
                                      ("fit_slope", "E_wait_uJ_per_ms", "slope", "slope_ci95")):
        rows.append(row(
            row_id=f"w10-base-ewait-line-{stat}".replace("_", "-"), radio_id="base", dataset="bench", path="bench",
            metric=metric, unit=lut.METRICS[metric][0], stat=stat, value=line[key], ci95_low=line[ci_key][0],
            ci95_high=line[ci_key][1], ci_method="fit_ols", n=line["n"], n_unit="cycle", model_id="w10-ewait-line",
            regressor="t_wait_ms", protocol_sha256=plan_ewait, firmware_build=fw_ewait, source_id="sv1-w10-analysis",
            note=f"E_wait = a + b·t_wait, R² {line['r2']:.4f}; chu kỳ s2 P1/P0 có tải nền (A1, A2)."))
    tq = ana["t_wait_vs_q"]
    rows.append(row(
        row_id="w10-base-twait-q-fit-intercept", radio_id="base", dataset="bench", path="bench", metric="t_wait_ms",
        unit="ms", stat="fit_intercept", value=tq["intercept"], n=tq["n"], n_unit="cycle", model_id="w10-twait-q",
        regressor="q_job", protocol_sha256=plan_ewait, firmware_build=fw_ewait, source_id="sv1-w10-analysis",
        note="File nguồn chỉ có CI95 cho hệ số góc; t_wait = a + b·q, request s2."))
    rows.append(row(
        row_id="w10-base-twait-q-fit-slope", radio_id="base", dataset="bench", path="bench", metric="t_wait_ms_per_job",
        unit="ms/job", stat="fit_slope", value=tq["slope"], ci95_low=tq["slope_ci95"][0], ci95_high=tq["slope_ci95"][1],
        ci_method="fit_ols", n=tq["n"], n_unit="cycle", model_id="w10-twait-q", regressor="q_job",
        protocol_sha256=plan_ewait, firmware_build=fw_ewait, source_id="sv1-w10-analysis",
        note=f"R² {tq['r2']:.4f}; số job nền chờ lúc request đến."))

    fit = jload(SOURCES["sv1-w11-tc5"][1])["fits"]["means_Eburst_vs_B"]
    for stat, metric, key in (("fit_intercept", "E_tx_full_uJ", "const"), ("fit_slope", "E_tx_full_uJ_per_B", "B")):
        c = fit["coef"][key]
        half = T_975_DF8 * c["se"]
        rows.append(row(
            row_id=f"w11-base-etx-full-{stat}".replace("_", "-"), radio_id="base", dataset="bench", path="bench",
            metric=metric, unit=lut.METRICS[metric][0], stat=stat, value=c["value"], ci95_low=c["value"] - half,
            ci95_high=c["value"] + half, ci_method="fit_ols", n=fit["n"], n_unit="fit_point", model_id="w11-etx-full",
            regressor="payload_B", protocol_sha256=plan_alls, firmware_build=fw_alls, source_id="sv1-w11-tc5",
            note=f"Fit trên 10 trung bình theo s (s0–s9), R² {fit['r2']:.4f}; CI95 = ±t(0,975; 8)·se. Luật W11-D10."))

    w9 = (ROOT / SOURCES["sv3-w9-report"][1]).read_text(encoding="utf-8")
    m = re.search(r"macro-F1 validation \*\*(0,\d+)\*\*", w9)
    if not m:
        raise SystemExit("không tìm thấy macro-F1 của checkpoint A trong báo cáo SV3 tuần 9")
    rows.append(row(
        row_id="ds1val-s10-fp32-macro_f1", action_id="s10", dataset="DS1_val", path="FP32", metric="macro_F1",
        unit="1", stat="point", value=float(m.group(1).replace(",", ".")), n=9523, n_unit="beat", n_patients=4,
        checkpoint_sha256=CHECKPOINT_A, protocol_sha256=M1_V4_PROTOCOL, source_id="sv3-w9-report",
        note="Toàn mô hình (s10 = mọi s khi không nén); 9.523 nhịp DS1 validation, 4 bệnh nhân; nguồn chỉ có số điểm."))

    n_test = jload(ATTACK_SPLIT_CONFIG)["data"]["trial_week11"]["counts"]["test"]
    partb = jload(SOURCES["sv3-ds1-partb"][1])["Pi_v3"]
    attack_protocol = jload("ml/provenance/m1-attack-v3-abd-run-20261127/receipt.json")["bindings"]["protocol_sha256"]
    # path = tensor the attacker observes (r5): s0 raw is the INT8 payload (360 B + scale), S0c the decoded FP32 x_c
    for s_key, aid, path in (("s0", "s0-raw", "INT8_ref"), ("s0c", "s0-s0c", "FP32")):
        rec = partb[s_key]
        rows.append(row(
            row_id=f"ds1-{aid}-{path.lower()}-pi", action_id=aid, dataset="DS1", path=path, metric="Pi", unit="1",
            stat="estimate", value=rec["Pi_v3"], ci95_low=rec["ci95"]["low"], ci95_high=rec["ci95"]["high"],
            ci_method="bootstrap_block", n=n_test, n_unit="beat", n_patients=22, attack=f"attack-v3-r5 strongest: {rec['winner']}",
            checkpoint_sha256=CHECKPOINT_A, protocol_sha256=attack_protocol, source_id="sv3-ds1-partb",
            note=("Π = 1 − Adv (bacc tái định danh), k = 1; DS1, 22 bệnh nhân đã có trong tập train của A; chỉ cảnh báo sớm. "
                  "n = số nhịp test (đơn vị lấy mẫu lại của CI, bootstrap khối 10 nhịp, 2000 lần).")))
    s10 = jload(SOURCES["sv3-ds1-s10"][1])["B_naive"]
    rows.append(row(
        row_id="ds1-s10-int8_ref-pi_logits", action_id="s10", dataset="DS1", path="INT8_ref", metric="Pi", unit="1",
        stat="estimate", value=s10["Pi"], ci95_low=s10["ci95"]["low"], ci95_high=s10["ci95"]["high"],
        ci_method="bootstrap_block", n=n_test, n_unit="beat", n_patients=22, attack="attack-v3-r5 B_naive on s10 logits",
        checkpoint_sha256=CHECKPOINT_A, protocol_sha256=attack_protocol, source_id="sv3-ds1-s10",
        note="Π nếu logits s10 bị gửi đi. Ở G5, s10 không gửi gì nên protocol dùng Π(s10) = 1 theo cấu tạo."))

    return {
        "schema": lut.SCHEMA, "lut_id": "example-week10-draft", "status": "DRAFT",
        "created_utc": "2026-12-01T00:00:00Z", "energy_reference": "gross_5V_VBUS",
        "protocol": {"id": "ASI-G5-SIM-PROTOCOL v2-draft3",
                     "sha256": lf_sha256("experiments/g5_sim/protocol_v2.md")},
        "confirmations": [], "actions": actions, "radio_states": radios, "sources": sources, "rows": rows,
    }


def main() -> int:
    doc = build()
    errors = lut.check(doc)
    if errors:
        print("\n".join(errors))
        return 1
    OUT.write_bytes(lut.canonical_bytes(doc))
    print(f"{OUT.relative_to(ROOT).as_posix()}: {len(doc['rows'])} dòng, "
          f"sha256 {hashlib.sha256(lut.canonical_bytes(doc)).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
