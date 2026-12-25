"""Sinh bộ chu kỳ GIẢ đi cùng `lut_fake_r0.json`, để thử phần lấy mẫu lại năng lượng thật (v2.4). KHÔNG đọc số đo nào; xem README.md cùng thư mục.

    python -B experiments/g5_sim/fake/make_fake_cycles.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from g5sim.rng import Stream  # noqa: E402

LUT, OUT = HERE / "lut_fake_r0.json", HERE / "cycles_fake_r0.json"
SESSIONS, N = ("f1", "f2", "f3"), 40


def sessions(name: str, value: float, session_pct: float, cycle_pct: float, n: int = N) -> dict[str, list[float]]:
    """Ba phiên lệch nhau tới ±session_pct, mỗi phiên n chu kỳ rải ±cycle_pct; trung bình của các trung bình phiên đúng bằng `value`."""
    rng = Stream(1, name)
    out = {s: [1.0 + session_pct * off + cycle_pct * (2 * rng.uniform() - 1) for _ in range(n)] for s, off in zip(rng.shuffle(list(SESSIONS)), (-1.0, 0.25, 0.75))}
    mean = sum(sum(v) / n for v in out.values()) / len(out)
    return {s: [round(value * x / mean, 9) for x in out[s]] for s in SESSIONS}


def main() -> None:
    raw = LUT.read_bytes().replace(b"\r\n", b"\n")
    rows = [r for r in json.loads(raw)["rows"] if r["stat"] == "mean"]
    cells: dict = {}
    doc = {"schema": "g5-energy-cycles/1", "name": "fake-r0", "note": "FAKE: số tổng hợp để phát triển mô phỏng, không phải số đo",
           "sources": [{"path": "experiments/g5_sim/fake/lut_fake_r0.json", "sha256": hashlib.sha256(raw).hexdigest()}],
           "cells": cells, "P": {}, "E_sw": {}, "E_link": {}, "E_enc": {}}
    for r in rows:
        a, c, v, m = r["action_id"], r["radio_id"], r["value"], r["metric"]
        if m in ("E_dev_uJ", "E_comm_uJ"):
            what = "E_dev" if m == "E_dev_uJ" else "C"
            for s, xs in sessions(f"{what}|{a}|{c}", v, 0.06, 0.10).items():
                cells.setdefault(f"{a}|{c}", {}).setdefault(s, {})[what] = xs
        elif m in ("P_conn_mW", "P_off_mW"):
            doc["P"][c] = sessions(f"P|{c}", v, 0.01, 0.0, 1)
        elif m == "E_sw_uJ":
            doc["E_sw"][c] = sessions(f"E_sw|{c}", v, 0.3, 0.0, 1)
        elif m == "E_link_uJ":
            doc["E_link"] = sessions("E_link", v, 0.02, 0.05, 8)
        elif m == "E_enc_uJ":
            doc["E_enc"][a] = sessions(f"E_enc|{a}", v, 0.02, 0.05)
    text = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).replace("]},", "]},\n") + "\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"ghi {OUT.name}: {len(cells)} ô, sha256 {hashlib.sha256(OUT.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
