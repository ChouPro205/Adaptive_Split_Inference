#!/usr/bin/env python3
"""Kiểm mô hình năng lượng mục 5.2 của protocol G5 v2 (draft5) bằng số đo đã commit.

Không đo gì, không dựng LUT, không mô phỏng. Đọc ba bảng:
  tuần 10  chu kỳ suy luận thật s0-s9, 2M / 15 ms / L 0, q = 0 (B1, B2);
  tuần 11  E_burst theo chu kỳ (TC5);
  tuần 12  ECHO-ACK của H5 theo trạng thái radio và cỡ khung.
In ra: (1) công thức draft4 cộng hai lần event dữ liệu cuối; (2) C(s) đo ở chu kỳ suy luận so với M(B) của H5;
(3) t_wait đo so với t_edge + t_air,rt của ECHO ở base; (4) E_wait của s2 khi có hàng đợi (A1, A2) so với
E_wait của s2 ở B1, B2 + P_conn.(thời gian chờ thêm) + delta_w.t_q; delta_w fit từ chính A1, A2 nên đây là phép kiểm
nhất quán, không phải kiểm độc lập; (5) chênh lệch M giữa các cỡ khung s0 ở từng trạng thái.

Chạy từ gốc repo: python -B experiments/g5_sim/draft5_energy_check.py [--out <file.json>]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TABLE_W10 = "results/week10/device/analysis/table_iii_week10.csv"
W10_JSON = "results/week10/device/analysis/week10_analysis.json"
TC5 = "results/week11/device/tc5_etx-20261127/cycles_etx.csv"
ECHO = "results/week12/device/summary/summary-h5-20261203/echo_cells.csv"
PCONN = "results/week12/device/summary/summary-h5-20261203/p_conn.csv"
AIR = "results/week12/device/summary/summary-h5-20261203/air_rt.csv"
ACK = "1"                       # ECHO-ACK, peripheral latency giữ nguyên trong WAIT
TC5_LINE = (113.2, 0.236)       # draft4: E_tx,full = a + b * payload (µJ, µJ/B), báo cáo tuần 11 mục 3.2
FRAME = {"raw": 436, "rice": 233, "s0c": 112}


def rows(path: str) -> list[dict]:
    with open(REPO / path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def frame_bytes(channels: int, length: int) -> int:
    """I1 v2: header + CRC 68 B, 8 B mỗi kênh, thân INT8."""
    return 68 + 8 * channels + channels * length


def marginal_tables() -> dict[str, dict[int, float]]:
    """M(B, c): năng lượng ECHO-ACK trên mức giữ kết nối, ô dùng được."""
    out: dict[str, dict[int, float]] = defaultdict(dict)
    for r in rows(ECHO):
        if r["flags"] == ACK and r["usable"] == "True" and r["E_op_marg_uJ_mean"]:
            out[r["state"]][int(r["B"])] = float(r["E_op_marg_uJ_mean"])
    return out


def interp(table: dict[int, float], b: float) -> tuple[float, bool]:
    """Nội suy tuyến tính giữa hai cỡ đo kề nhau; ngoài dải thì kéo dài đoạn cuối (trả cờ ngoại suy)."""
    xs = sorted(table)
    if b <= xs[0]:
        lo, hi = xs[0], xs[1]
    elif b >= xs[-1]:
        lo, hi = xs[-2], xs[-1]
    else:
        hi = next(x for x in xs if x >= b)
        lo = xs[xs.index(hi) - 1]
    y = table[lo] + (table[hi] - table[lo]) * (b - lo) / (hi - lo)
    return y, not xs[0] <= b <= xs[-1]


def compute() -> dict:
    w10 = json.loads((REPO / W10_JSON).read_text(encoding="utf-8"))
    line = w10["w10_d3_ewait"]["E_wait_line"]
    sessions = w10["w10_d4_alls"]["P_conn_gross_mW_sessions"]
    p_conn = sum(sessions.values()) / len(sessions)
    burst = defaultdict(list)
    for r in rows(TC5):
        if r["E_burst_uJ"]:
            burst[int(r["split"])].append(float(r["E_burst_uJ"]))
    marg = marginal_tables()
    air = {(r["state"], r["latency_flag"]): float(r["t_air_rt_mean_ms"]) for r in rows(AIR)}
    per_s = []
    for r in rows(TABLE_W10):
        s = int(r["split"])
        if s > 9:
            continue
        g = lambda k: float(r[k])  # noqa: E731
        e_cycle, e_dev, e_tx, e_wait = (g(f"E_{k}_uJ_mean") for k in ("cycle", "dev", "tx", "wait"))
        t_tx, t_wait = g("t_tx_ms_mean"), g("t_wait_ms_mean")
        e_ctrl = e_cycle - e_dev - e_tx - e_wait
        wait_line = line["intercept"] + line["slope"] * t_wait
        b = frame_bytes(int(r["channels"]), int(r["length"]))
        c = e_tx + e_wait - p_conn * (t_tx + t_wait)
        m, extra = interp(marg["base"], b)
        d4_line = e_ctrl + e_dev + TC5_LINE[0] + TC5_LINE[1] * int(r["bytes_payload"]) + wait_line
        d4_point = e_ctrl + e_dev + sum(burst[s]) / len(burst[s]) + wait_line
        d5_echo = e_ctrl + e_dev + m + p_conn * (t_tx + t_wait)
        per_s.append({
            "s": s, "frame_B": b, "payload_B": int(r["bytes_payload"]), "E_cycle_measured_uJ": e_cycle,
            "draft4_line_err_pct": 100 * (d4_line / e_cycle - 1), "draft4_point_err_pct": 100 * (d4_point / e_cycle - 1),
            "C_measured_uJ": c, "M_H5_base_uJ": m, "M_extrapolated": extra, "M_minus_C_uJ": m - c,
            "cycle_err_if_M_used_pct": 100 * (d5_echo / e_cycle - 1),
            "t_wait_measured_ms": t_wait, "t_wait_minus_t_edge_ms": t_wait - g("t_edge_ms_mean"),
            "t_wait_additive_err_pct": 100 * ((g("t_edge_ms_mean") + air[("base", "on")]) / t_wait - 1),
        })
    p_load = w10["w10_d3_ewait"]["P_conn_gross_mW_sessions"]
    delta_w = line["slope"] - p_load
    s2 = next(r for r in rows(TABLE_W10) if int(r["split"]) == 2)      # A1, A2 chạy image energy, split s2
    e_wait2, t_wait2 = float(s2["E_wait_uJ_mean"]), float(s2["t_wait_ms_mean"])
    load = []
    for level, v in sorted(w10["w10_d3_ewait"]["levels"].items(), key=lambda kv: int(kv[0])):
        t_w, t_q = v["t_wait_ms"]["mean"], v["edge_queue_wait_ms"]["mean"]
        meas, pred = v["E_wait_uJ"]["mean"], e_wait2 + p_load * (t_w - t_wait2) + delta_w * t_q
        load.append({"lambda_jobs_per_s": int(level), "q_mean": v["q"]["mean"], "t_wait_ms": t_w, "t_q_ms": t_q,
                     "measured_uJ": meas, "draft5_uJ": pred, "err_pct": 100 * (pred / meas - 1)})
    pconn_h5 = {r["state"]: float(r["P_conn_gross_mW"]) for r in rows(PCONN)}
    states = {}
    for st, tab in sorted(marg.items()):
        states[st] = {"P_conn_mW": pconn_h5[st], "B_max_usable": max(tab),
                      **{f"dM_{k}_vs_raw_uJ": interp(tab, FRAME[k])[0] - interp(tab, FRAME["raw"])[0]
                         for k in ("rice", "s0c")}}
    return {"schema": "g5-draft5-energy-check/1", "P_conn_week10_mW": p_conn,
            "delta_w_mW": delta_w, "s2_E_wait_under_load": load,
            "inputs_sha256": {p: hashlib.sha256((REPO / p).read_bytes()).hexdigest()
                              for p in (TABLE_W10, W10_JSON, TC5, ECHO, PCONN, AIR)},
            "t_air_rt_base_mean_ms": air[("base", "on")], "per_s": per_s, "states": states}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    res = compute()
    print(f"P_conn tuần 10 {res['P_conn_week10_mW']:.4f} mW; delta_w {res['delta_w_mW']:.3f} mW")
    print(" s khung  đo µJ | draft4: đường, điểm | C đo   M(H5)  M-C   chu kỳ nếu dùng M | t_wait đo, trừ t_edge, lệch nếu cộng t_air,rt")
    for r in res["per_s"]:
        print(f"{r['s']:2} {r['frame_B']:5} {r['E_cycle_measured_uJ']:7.1f} | {r['draft4_line_err_pct']:+5.1f}% "
              f"{r['draft4_point_err_pct']:+5.1f}% | {r['C_measured_uJ']:6.1f} {r['M_H5_base_uJ']:6.1f}"
              f"{'*' if r['M_extrapolated'] else ' '}{r['M_minus_C_uJ']:+6.1f} {r['cycle_err_if_M_used_pct']:+5.1f}% | {r['t_wait_measured_ms']:5.1f} "
              f"{r['t_wait_minus_t_edge_ms']:5.1f} {r['t_wait_additive_err_pct']:+5.1f}%")
    print("* ngoại suy ngoài 64-4096 B")
    for v in res["s2_E_wait_under_load"]:
        print(f"s2, tải {v['lambda_jobs_per_s']:2} job/s, q {v['q_mean']:.1f}: E_wait đo {v['measured_uJ']:.1f} µJ, "
              f"draft5 {v['draft5_uJ']:.1f} µJ ({v['err_pct']:+.1f}%)")
    for st, v in res["states"].items():
        print(f"{st:16} P_conn {v['P_conn_mW']:.3f} mW  Rice-thô {v['dM_rice_vs_raw_uJ']:+7.1f} µJ  "
              f"S0c-thô {v['dM_s0c_vs_raw_uJ']:+7.1f} µJ  B tối đa {v['B_max_usable']}")
    if args.out:
        args.out.write_bytes((json.dumps(res, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
