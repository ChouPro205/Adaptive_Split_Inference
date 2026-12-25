"""Lập bộ chu kỳ đo cho phần lấy mẫu lại năng lượng thật (protocol v2 §5.3, v2.4), từ các file đo đã commit.

    python -B experiments/g5_sim/make_energy_cycles.py --out experiments/g5_sim/cycles/early-r0.json

Theo luật gộp phiên ở §17.1: lấy MỌI phiên hợp lệ, không chọn phiên. LUT của cùng lượt phải lấy giá trị gộp từ chính file này
(`energy.pooled`), nên năng lượng thật và năng lượng controller thấy có cùng trung bình. Có số đo mới (lab C) thì thêm phiên và ghi file mới.

 - `base`: chu kỳ suy luận thật, radio bật (tuần 10 B1, B2; D0(b) ba phiên tháng 12). C = E_tx,D2 + E_wait,D3 − P_conn·(t_tx,D2 + t_wait,D3) của
   từng chu kỳ, với P_conn của chính phiên đó.
 - `off`: chu kỳ head, radio tắt (tuần 9 ba phiên; lab A ba phiên).
 - P_conn của trạng thái khác, E_sw (op STATE), E_link (op RECONNECT), E_enc của S0c: hai phiên H5. E_link tính từ lúc dongle ngắt (W11-D12)
   nên E_sw(`off`) = 0.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

from g5sim import energy  # noqa: E402

ON = {"B1-20261119": "results/week10/device/sessions/alls_B1-20261119-1537", "B2-20261119": "results/week10/device/sessions/alls_B2-20261119-1557",
      "D0b-20261222-1525": "results/week13/device/lab-b/D0b-1525", "D0b-20261224-1449": "results/week13/device/lab-b-20261224/D0b-1449",
      "D0b-20261224-1508": "results/week13/device/lab-b-20261224/D0b-1508"}
W9, LA = "results/week9/device", "results/week13/device/lab-a"
OFF = {**{f"B4-{i}-20261029": (f"{W9}/analysis/cycles_dev_B4-{i}.csv", f"{W9}/b4_s{i}_analysis_summary.json", f"{W9}/b4_s{i}_check_session_recheck.json") for i in (1, 2, 3)},
       **{f"{d.split('-')[0]}-20261211-{d.split('-')[1]}": (f"{LA}/{d}/analysis/cycles.csv", f"{LA}/{d}/analysis/summary.json", f"{LA}/{d}/check_session.json")
          for d in ("D0a-1444", "D4-1500", "D0a2-1522")}}
H5 = "results/week12/device/summary/summary-h5-20261203/summary.json"
H5_OPS = {"s0-s0-1555": "results/week12/device/sessions/s0-1555/ops_valid_w12.csv", "s1-s1-1659": "results/week12/device/sessions/s1-1659/ops_valid_w12.csv"}
REPORT_ONLY = ("tx-8",)                                    # công suất −8 dBm chỉ báo (§3.2)
V_SUPPLY = 5.0


class Sources:
    """Đọc file trong repo và ghi lại SHA-256 của bản LF, đúng bản nằm trong Git."""

    def __init__(self):
        self.sha: dict[str, str] = {}

    def text(self, rel: str) -> str:
        data = (REPO / rel).read_bytes().replace(b"\r\n", b"\n")
        self.sha[rel] = hashlib.sha256(data).hexdigest()
        return data.decode("utf-8")

    def json(self, rel: str) -> dict:
        return json.loads(self.text(rel))

    def rows(self, rel: str) -> list[dict]:
        return list(csv.DictReader(io.StringIO(self.text(rel))))


def action_id(s: int) -> str:
    return "s0-raw" if s == 0 else "s10-fp32" if s == 10 else f"s{s}-int8"


def h5_name(session: str) -> str:
    """Tên phiên trong tóm tắt H5 là `s0-s0-1555`; bỏ phần lặp."""
    return "H5-" + session.split("-", 1)[1]


def build() -> dict:
    src, cells = Sources(), {}
    P: dict[str, dict[str, list[float]]] = {}

    def add(a: str, c: str, session: str, **values: float) -> None:
        cell = cells.setdefault(f"{a}|{c}", {}).setdefault(session, {})
        for k, v in values.items():
            cell.setdefault(k, []).append(round(v, 4))

    for name, folder in ON.items():
        chk = src.json(f"{folder}/check_alls.json")
        energy.need(chk["status"] == "PASS" and src.json(f"{folder}/check_session.json")["status"] == "PASS", f"{folder}: phiên không hợp lệ")
        p = chk["P_conn"]["P_conn_gross_mW"]["mean"]
        P.setdefault("base", {})[name] = [p]
        for r in src.rows(f"{folder}/alls_rows.csv"):
            s, e = int(r["split"]), float(r["E_dev_uJ"])
            if s == 10:
                add(action_id(s), "base", name, E_dev=e)
            else:
                add(action_id(s), "base", name, E_dev=e, C=float(r["E_tx_uJ"]) + float(r["E_wait_uJ"]) - p * (float(r["t_tx_ms"]) + float(r["t_wait_ms"])))
    for name, (rows, summary, check) in OFF.items():
        energy.need(src.json(check)["status"] == "PASS", f"{check}: phiên không hợp lệ")
        P.setdefault("off", {})[name] = [src.json(summary)["I_idle_uA"] * V_SUPPLY / 1000.0]
        for r in src.rows(rows):
            add(action_id(int(r["split"])), "off", name, E_dev=float(r["E_dev_uJ"]))

    h5 = src.json(H5)
    for c, rec in h5["P_conn"].items():
        if c not in REPORT_ONLY:
            for name, v in rec["P_conn_gross_mW"]["session_means"].items():
                P.setdefault(c, {})[h5_name(name)] = [v]
    E_sw: dict = {"off": {h5_name(n): [0.0] for n in H5_OPS}}
    E_link: dict = {}
    for name, rel in H5_OPS.items():
        for r in src.rows(rel):
            if r["op"] == "STATE" and r["state_name"] not in REPORT_ONLY:
                E_sw.setdefault(r["state_name"], {}).setdefault(h5_name(name), []).append(round(float(r["E_op_uJ"]), 4))
            elif r["op"] == "RECONNECT":
                E_link.setdefault(h5_name(name), []).append(round(float(r["E_op_uJ"]), 4))
    E_enc = {"s0-s0c": {h5_name(n): [v] for n, v in h5["s0c"]["E_encode_uJ"]["session_means"].items()}}
    return {"schema": energy.SCHEMA, "name": "early-r0", "note": "Gross 5 V VBUS. E tính µJ, P tính mW. E_dev[i] và C[i] của một phiên là cùng một chu kỳ.",
            "sources": [{"path": p, "sha256": h} for p, h in sorted(src.sha.items())],
            "cells": cells, "P": P, "E_sw": E_sw, "E_link": E_link, "E_enc": E_enc}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        energy.need(not a.out.exists(), f"đã có {a.out}: ghi file mới, không sửa bộ cũ")
        doc = build()
        energy.Cycles(doc)
    except energy.EnergyError as e:
        print(f"TỪ CHỐI: {e}")
        return 2
    a.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace('"},"', '"},\n"').replace("]},", "]},\n") + "\n"
    energy.need(json.loads(text) == doc, "ghi JSON không khớp")
    a.out.write_text(text, encoding="utf-8", newline="\n")
    for key, cell in sorted(doc["cells"].items(), key=lambda x: (x[0].split("|")[1], len(x[0]), x[0])):
        for what in ("E_dev", "C"):
            xs = energy.part(cell, what)
            if xs:
                means = [energy.pooled({s: v}) for s, v in xs.items()]
                m = energy.pooled(xs)
                print(f"{key:16s} {what:5s} {m:9.1f} µJ, {len(xs)} phiên × {len(next(iter(xs.values())))}, phiên lệch {100 * (min(means) / m - 1):+.1f}…{100 * (max(means) / m - 1):+.1f} %")
    print("P (mW):", {c: round(energy.pooled(v), 4) for c, v in doc["P"].items()})
    print("E_sw (µJ):", {c: round(energy.pooled(v)) for c, v in doc["E_sw"].items()}, "E_link", round(energy.pooled(doc["E_link"])))
    print(f"ghi {a.out} (sha256 {energy.Cycles.load(a.out).sha256})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
