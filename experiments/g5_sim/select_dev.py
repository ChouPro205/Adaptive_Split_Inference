"""Chọn tham số trên 10 seed dev (protocol G5 v2 §13): static-best, edge-only, heuristic, radio của Neurosurgeon,
V của DPP (K5: độ dài khối tại chỗ), (c, V) của biến thể "không hành động radio". Ghi manifest JSON để commit TRƯỚC lượt eval (§13, §18).

    python -B experiments/g5_sim/select_dev.py --lut experiments/g5_sim/fake/lut_fake_r0.json --out <file.json>

Với LUT giả, chỉ dùng để thử code; không ghi kết quả vào results/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from g5sim import lut, runner  # noqa: E402


def git_head() -> str:
    try:
        rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", str(HERE)], cwd=HERE, capture_output=True,
                               text=True).stdout.strip()
        return rev + ("+dirty" if dirty else "")
    except OSError:
        return "unknown"


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")                # console Windows mặc định cp1252
    ap = argparse.ArgumentParser()
    ap.add_argument("--lut", required=True)
    ap.add_argument("--dataset", default="DS1_val")
    ap.add_argument("--scenario", default="K1", choices=("K1", "K2", "K5"))
    ap.add_argument("--trace-set", type=Path, help="bộ trace thật (make_trace_set.py); không có thì dùng bộ sinh tổng hợp")
    ap.add_argument("--energy-cycles", type=Path, help="bộ chu kỳ đo (make_energy_cycles.py); không có thì năng lượng thật bằng LUT, chỉ để thử mã")
    ap.add_argument("--n-beats", type=int, help="mặc định: cả trace thật, hoặc 4500 nhịp tổng hợp")
    ap.add_argument("--phi", type=float, default=0.2)
    ap.add_argument("--p", default="1/4")
    ap.add_argument("--s10", default="s10-fp32")
    ap.add_argument("--k2-channel", default="away", choices=("away", "ge"), help="kênh của K2: trace xa dần, hoặc Gilbert–Elliott khi chưa có trace đo (v2.3 §3.5)")
    ap.add_argument("--dr-s", type=float, default=10.0, help="hạn D_r (giây), chỉ dùng khi --scenario K5")
    ap.add_argument("--no-rice", action="store_true", help="bỏ payload rice (cấu hình `…-norice`, chỉ báo)")
    ap.add_argument("--workers", type=int, default=15)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    model = lut.load(a.lut, a.dataset)
    pool = runner.Pool(a.lut, a.dataset, a.workers, a.trace_set, a.energy_cycles)
    real = pool.trace_set is not None
    scn = runner.Scenario(name=a.scenario, traces=pool.trace_set.name if real else "synthetic", energy=pool.cycles.name if pool.cycles else "lut",
                          n_beats=a.n_beats if a.n_beats is not None else 0 if real else 4500, phi=a.phi, p=Fraction(a.p), s10=a.s10, rice=not a.no_rice,
                          channel=a.k2_channel if a.scenario == "K2" else "static", holter=a.scenario == "K5", D=1000.0 * a.dr_s if a.scenario == "K5" else 500.0)
    t0 = time.time()
    try:
        out = runner.select_dev(pool, model, scn, log=lambda s: print(f"[{time.time() - t0:7.1f} s] {s}", flush=True))
    finally:
        pool.close()
    out["code_commit"] = git_head()
    out["elapsed_s"] = round(time.time() - t0, 1)
    text = json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True, default=str) + "\n"
    Path(a.out).write_text(text, encoding="utf-8", newline="\n")
    print(f"ghi {a.out} (sha256 {hashlib.sha256(text.encode()).hexdigest()}) sau {out['elapsed_s']} s")
    sb, d, nr = out["static_best"], out["dpp"], out["no_radio_action"]
    print(f"static-best {sb['spec']} N_ok {sb['n_ok_mean']:.1f} Ē {sb['e_mean']:.1f}")
    print(f"edge-only {out['edge_only']['spec']}; heuristic {out['heuristic']['spec']}")
    if "k1_property" in out:
        print(f"tính chất K1 (q ≥ {out['k1_property']['q_burst']}, có nhịp s0 trễ hạn) trên seed dev: {'đạt' if out['k1_property']['ok'] else 'KHÔNG ĐẠT'}")
    print(f"DPP V = {d['V']} ({d['reason']}); không hành động radio: {nr['radio']} V = {nr['V']}")
    old = out["law_v2"]
    print(f"luật v2: DPP V = {old['dpp']['V']}; không hành động radio: {old['no_radio_action']['radio']} V = {old['no_radio_action']['V']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
