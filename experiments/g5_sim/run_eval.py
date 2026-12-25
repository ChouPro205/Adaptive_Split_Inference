"""Lượt eval 30 seed (101–130) của G5 v2: hai bước, khóa trước rồi mới chạy (protocol §13, §18).

    # 1) Kế hoạch: SHA của LUT, mã, trace, tham số đã chọn. Commit file này cùng LUT và manifest TRƯỚC bước 2.
    python -B experiments/g5_sim/run_eval.py plan --lut <lut.json> --select <select_K1.json> [--select ...] [--k3] [--s9] \
        --out-dir results/g5_sim/<lượt> --plan <plan.json>
    # 2) Chạy một lần. Từ chối nếu SHA lệch, file chưa commit hoặc thư mục kết quả đã có.
    python -B experiments/g5_sim/run_eval.py run --lut <lut.json> --select <...> --plan <plan.json>

Kết quả: runs.csv (đầu vào của ml/scripts/g5_stats.py), runs_law_v2.csv (cùng dạng, DPP và no-radio theo luật v2, §18), run.json, SHA256SUMS.txt. LUT giả chỉ để thử code: bỏ qua kiểm commit và không
được ghi vào results/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

from g5sim import evaluate as ev  # noqa: E402
from g5sim import energy, lut, runner, tracefiles  # noqa: E402


def git(*args) -> str:
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8")
    ev.need(r.returncode == 0, f"git {' '.join(args[:2])}: {r.stderr.strip()}")
    return r.stdout.strip()


def require_committed(paths: list[Path]) -> str:
    """Mọi file phải nằm trong HEAD và không sửa gì; trả commit HEAD."""
    names = [str(Path(p).resolve()) for p in paths]
    git("ls-files", "--error-unmatch", "--", *names)
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *names, str(HERE))
    ev.need(not dirty, f"còn thay đổi chưa commit:\n{dirty}")
    return git("rev-parse", "HEAD")


def out_path(text: str, fake: bool) -> Path:
    out = (REPO / text).resolve()
    ev.need(not (fake and (REPO / "results").resolve() in [out, *out.parents]), "LUT giả không được ghi vào results/")
    ev.need(not out.exists(), f"đã có {out}: eval chỉ chạy một lần (§18)")
    return out


def cmd_plan(a) -> None:
    ev.need(not a.plan.exists(), f"đã có {a.plan}")
    fake = ev.is_fake(lut.load(a.lut, a.dataset).lut_id)
    out_path(a.out_dir, fake)
    if not fake:
        ev.need(a.trace_set is not None and a.energy_cycles is not None, "LUT thật cần --trace-set và --energy-cycles")
        require_committed([a.lut, *a.select, a.trace_set, a.energy_cycles])
    pool = runner.Pool(a.lut, a.dataset, a.workers, a.trace_set, a.energy_cycles)
    try:
        plan = ev.make_plan(a.select, a.lut, a.out_dir, pool, a.k3, s9=a.s9)
    finally:
        pool.close()
    text = ev.dump(plan)
    a.plan.write_text(text, encoding="utf-8", newline="\n")
    print(f"ghi {a.plan} (sha256 {hashlib.sha256(text.encode()).hexdigest()})")
    for c in plan["cells"]:
        s = c["scenario"]
        print(f"  {s['name']} p = {s['p']} {ev.scenario_from(s).s10_config}: {len(c['specs'])} phương pháp × {len(plan['eval_seeds'])} seed; ghi chú {c['notes'] or 'không'}")
    print("LUT GIẢ: chỉ để thử code" if fake else "Commit file kế hoạch rồi mới chạy bước run.")


def cmd_run(a) -> None:
    plan_bytes = a.plan.read_bytes().replace(b"\r\n", b"\n")
    plan = json.loads(plan_bytes)
    model = lut.load(a.lut, plan["dataset"])
    ts = tracefiles.TraceSet.load(a.trace_set) if a.trace_set else None
    cy = energy.Cycles.load(a.energy_cycles) if a.energy_cycles else None
    ev.verify_plan(plan, a.select, model, ts and {"name": ts.name, "sha256": ts.sha256}, cy and {"name": cy.name, "sha256": cy.sha256})
    out = out_path(plan["out_dir"], plan["trial_fake_lut"])
    head = None if plan["trial_fake_lut"] else require_committed([a.lut, *a.select, a.plan, a.trace_set, a.energy_cycles])
    t0 = time.time()
    pool = runner.Pool(a.lut, plan["dataset"], a.workers, a.trace_set, a.energy_cycles)
    try:
        def log(s):
            print(f"[{time.time() - t0:7.1f} s] {s}", flush=True)
        rows = ev.run_plan(plan, pool, log)
        rows_v2 = ev.run_law_v2(plan, pool, rows, log)
    finally:
        pool.close()
    bad = ev.check_rows(rows, plan) + ev.check_rows(rows_v2, plan, law_v2=True)
    ev.need(not bad, "kết quả sai bất biến, không ghi:\n" + "\n".join(bad[:20]))
    viol, s7 = ev.violations(rows), ev.s7_failures(rows)
    only_v2 = [r for r in rows_v2 if r["method"] in ev.LAW_V2_ROLES]
    label = {id(c): "|".join((c["scenario"]["name"], ev.scenario_from(c["scenario"]).s10_config, c["scenario"]["p"])) for c in plan["cells"]}
    files = {"runs.csv": ev.to_csv(rows), "runs_law_v2.csv": ev.to_csv(rows_v2),
             "run.json": ev.dump({"schema": "g5-eval-run/1", "trial_fake_lut": plan["trial_fake_lut"], "commit": head,
                                  "plan": a.plan.name, "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(), "rows": len(rows),
                                  "constraint_violations": viol, "s7_failures": s7,
                                  "notes": {label[id(c)]: c["notes"] for c in plan["cells"]},
                                  "law_v2": {"rows": len(rows_v2), "constraint_violations": ev.violations(only_v2),
                                             "s7_failures": ev.s7_failures(only_v2),
                                             "notes": {label[id(c)]: c["law_v2"]["notes"] for c in plan["cells"]}}})}
    files["SHA256SUMS.txt"] = "".join(f"{hashlib.sha256(t.encode()).hexdigest()}  {n}\n" for n, t in sorted(files.items()))
    tmp = out.with_name(out.name + ".partial")
    tmp.mkdir(parents=True)
    for name, text in files.items():
        (tmp / name).write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, out)
    print(f"{len(rows)} dòng, {len(viol)} dòng trượt Y hoặc trễ hạn > 5 %, {len(s7)} dòng vượt Oracle (S7) -> {out} sau {time.time() - t0:.1f} s")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("plan", cmd_plan), ("run", cmd_run)):
        p = sub.add_parser(name)
        p.add_argument("--lut", type=Path, required=True)
        p.add_argument("--select", type=Path, action="append", required=True, help="manifest của select_dev.py, lặp lại được")
        p.add_argument("--plan", type=Path, required=True)
        p.add_argument("--trace-set", type=Path, help="bộ trace thật (make_trace_set.py); bắt buộc với LUT thật")
        p.add_argument("--energy-cycles", type=Path, help="bộ chu kỳ đo (make_energy_cycles.py) để lấy mẫu lại năng lượng thật; bắt buộc với LUT thật")
        p.add_argument("--workers", type=int, default=12)
        p.set_defaults(fn=fn)
        if name == "plan":
            p.add_argument("--dataset", default="DS1_val")
            p.add_argument("--out-dir", required=True, help="thư mục kết quả, tính từ gốc repo")
            p.add_argument("--k3", action="store_true", help="thêm K3-phi0.10 và K3-phi0.35 với tham số chọn ở K1")
            p.add_argument("--s9", action="store_true", help="thêm S9-phi0.00 (không tắc nghẽn) với tham số chọn ở K1")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (ev.PlanError, tracefiles.TraceError, energy.EnergyError) as e:
        print(f"TỪ CHỐI: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
