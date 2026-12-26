"""Lượt eval 30 seed của G5 v2: khóa kế hoạch rồi mới chạy (protocol §13, §14, §15, §18).

Bước 1, `make_plan`: từ các manifest của `select_dev.py` (tham số chọn trên seed dev) dựng kế hoạch gồm SHA-256 của LUT, protocol, manifest,
mã mô phỏng, trace của từng seed eval, tham số của từng phương pháp và thư mục kết quả. Commit kế hoạch trước khi chạy.
Bước 2, `run_plan`: tính lại mọi SHA, từ chối nếu lệch, chạy mọi phương pháp trên cùng trace và cùng pin, trả các dòng CSV.

Module này không tính thống kê và không kết luận N1, R1: việc đó của `ml/scripts/g5_stats.py` (SV3). Oracle (§10.2) chỉ là mốc tham khảo: cột pct_oracle và danh sách S7.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from dataclasses import asdict, replace
from fractions import Fraction
from pathlib import Path

from . import lut as lut_mod
from . import runner

PLAN_SCHEMA = "g5-eval-plan/1"
G5_DIR = Path(__file__).resolve().parents[1]
PROTOCOL = G5_DIR / "protocol_v2.md"                             # bản LUT phải ghi SHA (v2.1 không đổi nội dung LUT)
PROTOCOLS = (PROTOCOL, G5_DIR / "protocol_v2_1.md", G5_DIR / "protocol_v2_2.md", G5_DIR / "protocol_v2_3.md",
             G5_DIR / "protocol_v2_4.md", G5_DIR / "protocol_v2_5.md", G5_DIR / "protocol_v2_6.md")      # các văn bản đang có hiệu lực, ghi vào kế hoạch
# Nhãn vai trò ghi trong CSV (§15, v2.1 §3.8), theo thứ tự chạy.
ROLES = ("DPP", "static-best", "no-radio", "edge-only", "device-only", "neurosurgeon", "neurosurgeon-e", "heuristic",
         "greedy-count", "fixed-budget", "two-cuts", "no-Z", "no-q", "no-channel", "oracle")
LAW_V2_ROLES = ("DPP", "no-radio")                              # chạy thêm bằng luật v2, ghi ra runs_law_v2.csv (v2.1 §18)
LAW_FREE = ("static-best", "edge-only", "device-only", "neurosurgeon", "neurosurgeon-e", "heuristic", "greedy-count",
            "oracle")
K3_PHI = (("K3-phi0.10", 0.10), ("K3-phi0.35", 0.35))          # §12
S9 = {"name": "S9-phi0.00", "phi": 0.0, "rr_ms": 800.0}         # §12, §16: không tắc nghẽn, kênh đứng yên, nhịp cách đều 0,8 s
KEY = ("scenario", "s10_config", "p", "method", "seed")
COUNTS = ("n_arr", "n_srv", "n_ok", "n_late", "n_local")        # cột bắt buộc của g5_stats.py
METRICS = ("n_timeout", "n_f_empty", "n_y_guard", "died", "t_life_ms", "T_mean_ms", "T_p95_ms", "T_p99_ms", "e_per_beat_uJ", "energy_uJ",
           "energy_hat_uJ", "energy_hat_bias", "b0_uJ", "q_y_end", "n_radio_changes", "n_phy_requests", "n_phy_fail",
           "n_frames_extrapolated", "n_send_fail", "n_link_loss", "pct_oracle", "macro_F1_expected", "y_ok", "late_ok")


class PlanError(ValueError):
    """Kế hoạch hoặc đầu vào không khớp: không được chạy."""


def need(ok: bool, message: str) -> None:
    if not ok:
        raise PlanError(message)


def sha_text(path: Path) -> str:
    """SHA-256 của file chữ tính trên bản LF, như bytes trong Git."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def code_sha() -> dict[str, str]:
    """Mọi file quyết định kết quả: package g5sim, hai script và bộ đọc I3."""
    files = [*sorted((G5_DIR / "g5sim").glob("*.py")), G5_DIR / "run_eval.py", G5_DIR / "select_dev.py", lut_mod._CHECKER]
    return {f.relative_to(lut_mod.REPO).as_posix(): sha_text(f) for f in files}


def protocol_shas() -> dict[str, str]:
    return {p.name: sha_text(p) for p in PROTOCOLS}


def is_fake(lut_id: str) -> bool:
    return lut_id.startswith("fake")


def p_text(p: Fraction) -> str:
    """p dạng thập phân như protocol và g5_stats.py viết: 1/4 → 0.25."""
    return f"{float(p):.6f}".rstrip("0").rstrip(".") or "0"


def as_tuple(x):
    return tuple(as_tuple(v) for v in x) if isinstance(x, (list, tuple)) else x


def jsonable(x):
    if isinstance(x, Fraction):
        return str(x)
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    return x.item() if hasattr(x, "item") else x                   # số của NumPy


def dump(doc) -> str:
    return json.dumps(jsonable(doc), ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def scenario_from(doc: dict) -> runner.Scenario:
    kw = dict(doc)
    kw["p"], kw["p_ref"] = Fraction(kw["p"]), Fraction(kw["p_ref"])
    return runner.Scenario(**kw)


def specs_from(sel: dict) -> tuple[dict[str, tuple], dict[str, str]]:
    """(nhãn vai trò → chính sách, nhãn → ghi chú). Biến thể không có tham số nào hợp lệ trên dev thì không có chính sách."""
    abl = sel["ablations"]
    raw = {"DPP": sel["dpp"]["spec"], "static-best": sel["static_best"]["spec"], "no-radio": sel["no_radio_action"]["spec"],
           "edge-only": sel["edge_only"]["spec"], "device-only": ("h-device",) if sel["scenario"].get("holter") else ("device",), "neurosurgeon": sel["neurosurgeon"]["spec"],
           "neurosurgeon-e": sel["neurosurgeon_e"]["spec"], "heuristic": sel["heuristic"]["spec"],
           "greedy-count": sel["greedy_count"]["spec"],
           **{role: abl[role]["spec"] for role, _ in runner.ABLATIONS}, "oracle": ("oracle",)}
    specs, notes = {}, {}
    for role in ROLES:
        if raw[role] is None:
            src = sel["dpp"] if role == "DPP" else sel["no_radio_action"] if role == "no-radio" else abl[role]
            notes[role] = f"không chạy: {src['reason']}"
            continue
        specs[role] = as_tuple(raw[role])
        if role in abl and not abl[role]["meets_constraints_on_dev"]:
            notes[role] = "không đạt ràng buộc trên dev, dùng V của DPP (§10.3)"
    return specs, notes


def law_v2_from(sel: dict) -> dict:
    """Chính sách của luật v2 cho ô này (rỗng nếu DPP luật v2 không có V nào hợp lệ trên dev)."""
    old = sel["law_v2"]
    raw = {"DPP": old["dpp"], "no-radio": old["no_radio_action"]}
    notes = {role: f"không chạy: {raw[role]['reason']}" for role in LAW_V2_ROLES if raw[role]["spec"] is None}
    specs = {} if "DPP" in notes else {role: as_tuple(raw[role]["spec"]) for role in LAW_V2_ROLES if role not in notes}
    return {"specs": specs, "notes": notes}


# ---------------------------------------------------------------------- bước 1: kế hoạch
def make_plan(selections: list[Path], lut_path: Path, out_dir: str, pool: runner.Pool, k3: bool = False,
              seeds=runner.EVAL_SEEDS, s9: bool = False) -> dict:
    model = lut_mod.load(lut_path, pool.dataset)
    doc = json.loads(Path(lut_path).read_text(encoding="utf-8"))
    fake = is_fake(model.lut_id)
    if not fake:
        need(doc["protocol"]["sha256"] == sha_text(PROTOCOL), "LUT ghi SHA-256 protocol khác bản protocol_v2.md đang có")
        ts = pool.trace_set
        need(ts is not None and ts.doc["load"], "LUT thật chỉ chạy trên bộ trace thật có nhịp và tải (§9)")
        need(pool.cycles is not None and not is_fake(pool.cycles.name), "LUT thật cần bộ chu kỳ đo để lấy mẫu lại năng lượng thật (§5.3)")
    need(len(set(seeds)) == len(seeds), "seed eval bị lặp")
    cells, sel_info, seen = [], [], set()
    for path in selections:
        sel = json.loads(Path(path).read_text(encoding="utf-8"))
        need(sel["lut_sha256"] == model.lut_sha256, f"{path}: chọn tham số trên LUT khác")
        need(not set(sel["dev_seeds"]) & set(seeds), f"{path}: seed dev trùng seed eval (§9)")
        need(fake or tuple(sel["dev_seeds"]) == runner.DEV_SEEDS, f"{path}: không dùng đủ 10 seed dev 1–10 (§13)")
        need(fake or "+dirty" not in sel["code_commit"], f"{path}: chọn tham số bằng mã chưa commit")
        need(sel.get("trace_set") == runner.trace_set_ref(pool), f"{path}: chọn tham số trên bộ trace khác")
        need(sel.get("energy_cycles") == runner.cycles_ref(pool), f"{path}: chọn tham số trên bộ chu kỳ đo khác")
        base = scenario_from(sel["scenario"])
        need(fake or (base.traces != "synthetic" and base.n_beats == 0), f"{path}: không chạy trên cả trace nhịp thật")
        need(fake or base.energy != "lut", f"{path}: năng lượng thật chưa lấy mẫu lại từ chu kỳ đo (§5.3)")
        need(fake or base.channel != "away" or pool.trace_set.doc["channel"], f"{path}: K2 chưa có trace kênh đo (v2.3 §3.5)")
        actions, f1 = runner.action_set(model, base)
        need(list(actions) == sel["actions"], f"{path}: tập hành động khác lúc chọn tham số")
        runner.check_cycles(pool, model, base, actions)
        specs, notes = specs_from(sel)
        need("DPP" in specs, f"{path}: DPP không đạt ở kịch bản {base.name} (§13 bước 3): {notes.get('DPP')}")
        need(fake or base.name != "K1" or sel["k1_property"]["ok"], f"{path}: tải K1 không có tính chất của §12 trên mọi seed dev")
        scns = [base]
        if base.name == "K1" and base.p == Fraction(1, 4):                           # giữ tham số chọn ở K1 (§11, §12)
            scns += [replace(base, name=name, phi=phi) for name, phi in K3_PHI if k3]
            scns += [replace(base, **S9)] if s9 else []
        index = len(sel_info)
        sel_info.append({"file": Path(path).name, "sha256": sha_text(path), "code_commit": sel.get("code_commit")})
        for scn in scns:
            key = (scn.name, scn.s10_config, p_text(scn.p))
            need(key not in seen, f"ô {key} có trong hai manifest")
            seen.add(key)
            cells.append({"scenario": asdict(scn), "selection": index, "actions": list(actions), "specs": specs, "notes": notes,
                          "law_v2": law_v2_from(sel),
                          "macro_F1": {r["action"]: r["macro_F1"] for r in f1 if r["kept"]},
                          "traces": pool.map([(scn, s) for s in seeds], runner.trace_digest)})
    need(not (k3 or s9) or len(cells) > len(sel_info), "K3 và S9 cần manifest K1 ở p = 0,25")
    return {"schema": PLAN_SCHEMA, "trial_fake_lut": fake, "out_dir": out_dir, "eval_seeds": list(seeds),
            "trace_set": runner.trace_set_ref(pool), "energy_cycles": runner.cycles_ref(pool), "lut_id": model.lut_id, "lut_sha256": model.lut_sha256, "lut_status": doc["status"], "dataset": pool.dataset,
            "protocol_sha256": protocol_shas(), "code_sha256": code_sha(), "selections": sel_info, "cells": cells}


# ---------------------------------------------------------------------- bước 2: chạy
def verify_plan(plan: dict, selections: list[Path], model: lut_mod.Model, trace_set: dict | None = None,
                cycles: dict | None = None) -> None:
    need(plan["schema"] == PLAN_SCHEMA, "sai schema kế hoạch")
    need(plan["lut_sha256"] == model.lut_sha256, "LUT khác bản trong kế hoạch")
    need(plan["trial_fake_lut"] == is_fake(model.lut_id), "nhãn LUT giả không khớp")
    need(plan["trace_set"] == trace_set, "bộ trace khác bản trong kế hoạch")
    need(plan["energy_cycles"] == cycles, "bộ chu kỳ đo khác bản trong kế hoạch")
    need(plan["protocol_sha256"] == protocol_shas(), "protocol khác bản trong kế hoạch")
    now = code_sha()
    diff = sorted(f for f in set(now) | set(plan["code_sha256"]) if now.get(f) != plan["code_sha256"].get(f))
    need(not diff, f"mã khác bản trong kế hoạch: {diff}")
    need([sha_text(p) for p in selections] == [s["sha256"] for s in plan["selections"]], "manifest chọn tham số khác bản trong kế hoạch")


def _row(cell: dict, scn: runner.Scenario, role: str, r: dict, b0: float) -> dict:
    n = r["n_srv"]
    f1 = cell["macro_F1"]
    out = {"scenario": scn.name, "s10_config": scn.s10_config, "p": p_text(scn.p), "method": role, "seed": r["seed"],
           "n_arr": r["n_arr"], "n_srv": n, "n_ok": r["n_ok"], "n_late": r["n_late"], "n_local": r["n_local"],
           "died": int(r["died_at_ms"] is not None),
           "t_life_ms": r["t_end_ms"] if r["died_at_ms"] is None else r["died_at_ms"],
           "e_per_beat_uJ": r["e_per_beat"], "b0_uJ": b0,
           "energy_hat_bias": (r["energy_hat_uJ"] - r["energy_uJ"]) / r["energy_uJ"] if r["energy_uJ"] else math.nan,
           # kỳ vọng theo tần suất dùng: xấp xỉ, bỏ qua tương quan giữa hành động và lớp (§14.2, G5-early)
           "macro_F1_expected": math.fsum(c * f1[a] for a, c in sorted(r["action_counts"].items())) / n if n else math.nan,
           "y_ok": int(n > 0 and r["local_frac"] >= float(scn.p) - runner.Y_TOL),
           "late_ok": int(n > 0 and r["late_frac"] <= runner.LATE_CAP)}
    for k in METRICS:
        out.setdefault(k, r.get(k))
    out.update({f"act[{a}]": c for a, c in r["action_counts"].items()})
    out.update({f"radio[{c}]": k for c, k in r["radio_beats"].items()})
    out.update({f"batch[{n}]": k for n, k in r["batch_counts"].items()})
    return out


def want_keys(plan: dict, law_v2: bool = False) -> set[tuple]:
    """(kịch bản, cấu hình, p, phương pháp) phải có trong runs.csv, hoặc trong runs_law_v2.csv."""
    out = set()
    for c in plan["cells"]:
        scn = scenario_from(c["scenario"])
        old = c["law_v2"]["specs"]
        roles = (*old, *(m for m in c["specs"] if m in LAW_FREE)) if law_v2 and old else () if law_v2 else c["specs"]
        out |= {(scn.name, scn.s10_config, p_text(scn.p), m) for m in roles}
    return out


def check_rows(rows: list[dict], plan: dict, law_v2: bool = False) -> list[str]:
    """Bất biến phải đúng ở mọi dòng trước khi ghi kết quả. Trả danh sách lỗi."""
    bad, seeds = [], set(plan["eval_seeds"])
    loops = {c["scenario"]["name"] for c in plan["cells"] if c["scenario"].get("holter")}
    groups: dict[tuple, dict] = {}
    for r in rows:
        tag = "|".join(str(r[k]) for k in KEY)
        if r["n_ok"] + r["n_late"] != r["n_srv"] or r["n_srv"] > r["n_arr"]:
            bad.append(f"{tag}: n_ok + n_late khác n_srv hoặc n_srv > n_arr")
        for pre in ("act[", "radio["):
            if sum(v for k, v in r.items() if k.startswith(pre)) != r["n_srv"]:
                bad.append(f"{tag}: tổng cột {pre}…] khác n_srv")
        if not r["died"] and r["n_srv"] != r["n_arr"]:
            bad.append(f"{tag}: chưa hết pin mà không phục vụ đủ nhịp")
        g = groups.setdefault((r["scenario"], r["s10_config"], r["p"], r["method"]), {})
        if r["seed"] in g:
            bad.append(f"{tag}: trùng dòng")
        g[r["seed"]] = r
    for key, g in groups.items():
        if set(g) != seeds:
            bad.append(f"{key}: thiếu hoặc thừa seed")
        ref = groups[(*key[:3], "DPP")]
        cols = ("b0_uJ",) if key[0] in loops else ("n_arr", "b0_uJ")      # H = ∞: N_arr là số nhịp đến trước lúc hết pin (v2.2)
        if any(g[s][k] != ref[s][k] for k in cols for s in g if s in ref):
            bad.append(f"{key}: khác trace hoặc khác pin ban đầu so với DPP")
    want = want_keys(plan, law_v2)
    if set(groups) != want:
        bad.append(f"thiếu hoặc thừa phương pháp: {sorted(set(groups) ^ want)}")
    return bad


def run_plan(plan: dict, pool: runner.Pool, log=lambda s: None) -> list[dict]:
    """Chạy mọi ô của kế hoạch. Trace dựng lại phải trùng SHA trong kế hoạch."""
    rows = []
    seeds = plan["eval_seeds"]
    for cell in plan["cells"]:
        scn, actions = scenario_from(cell["scenario"]), tuple(cell["actions"])
        need(pool.map([(scn, s) for s in seeds], runner.trace_digest) == cell["traces"], f"{scn.name}: trace khác kế hoạch")
        bat = runner.batteries(pool, scn, seeds, actions)
        specs = {role: as_tuple(sp) for role, sp in cell["specs"].items()}
        order = [role for role in ROLES if role in specs]
        log(f"{scn.name}, p = {p_text(scn.p)}, {scn.s10}: {len(order)} phương pháp × {len(seeds)} seed")
        tags = [(role, s) for s in seeds for role in order]
        res = pool.map([(scn, specs[role], s, bat[s], actions) for role, s in tags])
        for (role, s), r in sorted(zip(tags, res), key=lambda x: (order.index(x[0][0]), x[0][1])):
            need(r["seed"] == s, "kết quả lệch seed")
            rows.append(_row(cell, scn, role, r, bat[s]))
    ref = {tuple(r[k] for k in KEY if k != "method"): r["n_ok"] for r in rows if r["method"] == "oracle"}
    for r in rows:
        top = ref[tuple(r[k] for k in KEY if k != "method")]
        r["pct_oracle"] = 100.0 * r["n_ok"] / top if top else math.nan
    return rows


def run_law_v2(plan: dict, pool: runner.Pool, rows: list[dict], log=lambda s: None) -> list[dict]:
    """Kết quả theo luật v2 (§18: sửa sau khi thấy mô phỏng thì báo cả hai): DPP và "không hành động radio" chạy bằng luật v2 trên
    cùng trace, cùng pin; các phương pháp không phụ thuộc luật chép nguyên dòng từ `rows`. File này đứng riêng, đọc được bằng
    g5_stats.py như runs.csv, nên không làm đổi họ Holm nào của kết quả chính."""
    by = {tuple(r[k] for k in KEY): r for r in rows}
    out = []
    for cell in plan["cells"]:
        specs = {role: as_tuple(v) for role, v in cell["law_v2"]["specs"].items()}
        scn, actions = scenario_from(cell["scenario"]), tuple(cell["actions"])
        head = (scn.name, scn.s10_config, p_text(scn.p))
        if not specs:
            log(f"luật v2 {head}: {cell['law_v2']['notes']}")
            continue
        log(f"luật v2 {head}: {len(specs)} phương pháp")
        jobs = [(role, s) for role in specs for s in plan["eval_seeds"]]
        b0 = {s: by[(*head, "DPP", s)]["b0_uJ"] for s in plan["eval_seeds"]}
        res = pool.map([(scn, specs[role], s, b0[s], actions) for role, s in jobs])
        for (role, s), r in zip(jobs, res):
            row = _row(cell, scn, role, r, b0[s])
            top = by[(*head, "oracle", s)]["n_ok"]
            row["pct_oracle"] = 100.0 * row["n_ok"] / top if top else math.nan
            out.append(row)
        out += [by[(*head, m, s)] for m in LAW_FREE if m in cell["specs"] for s in plan["eval_seeds"]]
    return out


def s7_failures(rows: list[dict]) -> list[dict]:
    """S7: mọi dòng có N_ok lớn hơn Oracle cùng seed. Phải báo và tìm nguyên nhân; phương pháp trượt Y thì vượt là có thể."""
    return [{**{k: r[k] for k in KEY}, "n_ok": r["n_ok"], "pct_oracle": r["pct_oracle"], "y_ok": bool(r["y_ok"])}
            for r in rows if r["pct_oracle"] > 100.0]


def to_csv(rows: list[dict]) -> str:
    """CSV cho g5_stats.py: khóa, cột đếm, chỉ số, rồi số nhịp theo hành động và theo trạng thái radio. Số thực ghi repr."""
    names = {k for r in rows for k in r}
    extra = [*sorted(k for k in names if k.startswith("act[")), *sorted(k for k in names if k.startswith("radio[")),
             *sorted((k for k in names if k.startswith("batch[")), key=lambda k: int(k[6:-1]))]
    cols = [*KEY, *COUNTS, *METRICS, *extra]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for r in rows:
        w.writerow([r.get(c, 0) for c in cols])
    return buf.getvalue()


def violations(rows: list[dict]) -> list[dict]:
    """Dòng không thỏa Y hoặc trễ hạn quá 5 %: phải báo; phương pháp trượt Y không làm mốc cho N1, R1 (§4, §14.3)."""
    return [{**{k: r[k] for k in KEY}, "y_ok": bool(r["y_ok"]), "late_ok": bool(r["late_ok"]),
             "local_frac": r["n_local"] / r["n_srv"] if r["n_srv"] else None,
             "late_frac": r["n_late"] / r["n_srv"] if r["n_srv"] else None}
            for r in rows if not (r["y_ok"] and r["late_ok"])]
