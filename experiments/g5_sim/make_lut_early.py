"""Dựng LUT thật của G5-early (I3 v1, `lut_id` g5-early-r0) từ số đo tuần 9–13 đã commit và dòng DS1 của SV3.

    python -B experiments/g5_sim/make_lut_early.py --out experiments/g5_sim/luts/g5-early-r0

Ghi `lut.json` (dạng chuẩn L16) và `gaps.json` (chỗ thiếu số đo). Luật dựng:
 - E_dev, C(a, `base`), P_conn, P_off, E_sw, E_link, E_enc: `energy.pooled` của `cycles/early-r0.json`, tức trung bình của các trung bình phiên, lấy
   MỌI phiên hợp lệ (§17.1). CI95 tính theo phiên (t, từ 3 phiên trở lên); 2 phiên thì chỉ báo khoảng phiên.
 - Thời gian ở `base` (t_dev, t_tx, t_edge, t_wait) gộp cùng cách từ năm phiên radio bật. t_air,rt(a, `base`) = t_wait − t_edge (§5.1, nguồn 1);
   trạng thái khác = ECHO ack của H5 + L·k (nguồn 2, cận trên, stat `estimate`).
 - Trạng thái khác `base` không có dòng E_comm: mô phỏng tự tính theo cách 2 của §5.2 từ đường ECHO.
 - E_ctrl, t_ctrl là phần đóng khung của firmware tuần 10; phần của controller tạm bằng 0 (§5.2).
 - `s0-rice` và `s10-int8` chưa đủ số đo nên không dùng được trong LUT này (xem `gaps.json`).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_energy_cycles as mk  # noqa: E402
import replay_s6  # noqa: E402
from g5sim import energy  # noqa: E402

LUT_ID, CREATED = "g5-early-r0", "2026-12-26T00:00:00Z"
CYCLES = "experiments/g5_sim/cycles/early-r0.json"
PROTOCOL = "experiments/g5_sim/protocol_v2.md"
SV3 = "ml/results/i3-ds1-rows-r1/sv3_ds1_rows_r1.json"
W10_EDGE, W10_EDGE_PROV = "results/week10/edge/summary.json", "results/week10/edge/provenance.json"
H6 = "results/week12/edge/h6_summary.json"
H5_NOTE = "Gộp hai phiên H5 s0-1555, s1-1659 (03/12)."
RADIOS = [("base", "2M", 15.0, 0, 251), ("k7.5", "2M", 7.5, 0, 251), ("k30", "2M", 30.0, 0, 251), ("k50", "2M", 50.0, 0, 251),
          ("k100", "2M", 100.0, 0, 251), ("l2", "2M", 15.0, 2, 251), ("l4", "2M", 15.0, 4, 251), ("l9", "2M", 15.0, 9, 251),
          ("1m", "1M", 15.0, 0, 251), ("1m-k30", "1M", 30.0, 0, 251), ("len27", "2M", 15.0, 0, 27), ("coded-k30", "coded_s8", 30.0, 0, 251),
          ("coded-k30-len27", "coded_s8", 30.0, 0, 27)]
T975 = {2: 4.302653, 3: 3.182446, 4: 2.776445, 5: 2.570582, 6: 2.446912}      # t(0,975; df)


def _checker():
    spec = importlib.util.spec_from_file_location("i3_lut_v1", mk.REPO / "contracts/i3_ref/i3_lut_v1.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


i3 = _checker()


class Builder:
    def __init__(self):
        self.src, self.sources, self.rows = mk.Sources(), {}, []

    def source(self, sid: str, owner: str, rel: str, desc: str) -> str:
        """Khai một nguồn: file phải đã commit và không sửa kể từ commit đó."""
        self.src.text(rel)
        git = lambda *a: subprocess.run(["git", *a], cwd=mk.REPO, capture_output=True, text=True, check=True).stdout.strip()      # noqa: E731
        commit = git("log", "-1", "--format=%h", "--", rel)
        energy.need(bool(commit) and not git("status", "--porcelain", "--", rel), f"{rel}: chưa commit hoặc đang sửa")
        self.sources[sid] = {"source_id": sid, "owner": owner, "kind": "summary", "path": rel, "sha256": self.src.sha[rel], "commit": commit, "description": desc}
        return sid

    def put(self, metric: str, value: float, *, src: str, plan: str, fw: str, a=None, c="base", stat="mean", n: int, n_unit: str, note=None, sessions=None,
            ci=None, method="none", frame_B=None, core=None) -> None:
        r = {"row_id": "-".join(x for x in (a, c, metric.lower().replace("_", "-"), f"{frame_B}b" if frame_B else None) if x).lower(), "action_id": a, "radio_id": c,
             "dataset": "bench", "path": "bench", "metric": metric, "unit": i3.METRICS[metric][0], "stat": stat, "value": value,
             "ci95_low": ci[0] if ci else None, "ci95_high": ci[1] if ci else None, "ci_method": method, "n": n, "n_unit": n_unit, "attack": None,
             "checkpoint_sha256": None, "protocol_sha256": plan, "firmware_build": fw, "source_id": src}
        if frame_B is not None:
            r["frame_B"] = frame_B
        if core is not None:
            r["value_core"] = core
        if sessions:
            r["session_means"] = sessions
            if len(sessions) > 1 and value:
                r["session_range_pct"] = 100.0 * (max(sessions.values()) - min(sessions.values())) / abs(value)
        if note:
            r["note"] = note
        self.rows.append(r)

    def pooled(self, metric: str, xs: dict[str, list[float]], note: str = "", **kw) -> float:
        """Một đại lượng theo phiên: giá trị = trung bình các trung bình phiên; n = số phiên."""
        means = {s: float(np.mean(v)) for s, v in sorted(xs.items())}
        value, k = energy.pooled(xs), len(means)
        ci, method = None, "none"
        if k >= 3:
            half = T975[k - 1] * float(np.std(list(means.values()), ddof=1)) / math.sqrt(k)
            ci, method = (value - half, value + half), "t"
        else:
            note = (note + " " if note else "") + f"n = {k} phiên nên không báo CI95, báo khoảng phiên."
        self.put(metric, value, n=k, n_unit="session", sessions=means, ci=ci, method=method, note=note or None, **kw)
        return value


def core(rows: list[dict]) -> float:
    """Năng lượng lõi của một phiên: chặn của E_dev theo tỉ lệ mẫu mức cao (như `week9_figures.core_fit`)."""
    f, e = (np.array([float(r[k]) for r in rows]) for k in ("dev_high_fraction", "E_dev_uJ"))
    return float(np.polyfit(f, e, 1)[1]) if np.std(f) else float(e.mean())


def session_images(b: Builder, files: list[str]) -> tuple[str, str]:
    """(build_id nối các image khác nhau, SHA plan); mọi phiên phải cùng một plan."""
    docs = [b.src.json(f) for f in files]
    plans = {d.get("plan_sha256") or d["image"]["plan_sha256"] for d in docs}
    energy.need(len(plans) == 1, f"các phiên khác plan: {plans}")
    return " + ".join(sorted({d["image"]["build_id"] for d in docs})), plans.pop()


def device_rows(b: Builder, cyc: energy.Cycles) -> None:
    on_fw, on_plan = session_images(b, [f"{d}/session.json" for d in mk.ON.values()])
    off_fw, off_plan = session_images(b, [summary.replace("_analysis_summary.json", "_session.json").replace("analysis/summary.json", "session.json")
                                          for _, summary, _ in mk.OFF.values()])
    cy = b.source("sv1-cycles-early-r0", "SV1", CYCLES, "Chu kỳ đo của mọi phiên hợp lệ tuần 9–13 (make_energy_cycles.py); giá trị gộp là energy.pooled")
    raw = {"base": {n: b.src.rows(f"{d}/alls_rows.csv") for n, d in mk.ON.items()}, "off": {n: b.src.rows(r[0]) for n, r in mk.OFF.items()}}
    for key, cell in cyc.cells.items():
        a, c = key.split("|")
        fw, plan = (on_fw, on_plan) if c == "base" else (off_fw, off_plan)
        s = int(a.split("-")[0][1:])
        cores = [core([r for r in rs if int(r["split"]) == s]) for rs in raw[c].values()]
        b.pooled("E_dev_uJ", energy.part(cell, "E_dev"), a=a, c=c, src=cy, plan=plan, fw=fw, core=float(np.mean(cores)))
        if energy.part(cell, "C"):
            b.pooled("E_comm_uJ", energy.part(cell, "C"), a=a, c=c, src=cy, plan=plan, fw=fw,
                     note="C = E_tx,D2 + E_wait,D3 − P_conn·(t_tx,D2 + t_wait,D3) từng chu kỳ, hàng đợi trống (§5.2 cách 1).")
    # thời gian và phần đóng khung ở `base`
    logs = replay_s6.read(b.src)
    flat = lambda f, a=None: {s: [f(r) for r in rs if a in (None, r["a"])] for s, rs in logs.items()}      # noqa: E731
    B1 = b.source("sv1-w10-alls-b1-rows", "SV1", f"{mk.ON['B1-20261119']}/alls_rows.csv", "Chu kỳ suy luận từng dòng, phiên B1; bốn phiên radio bật còn lại cùng dạng "
                  "(đường dẫn và SHA trong nguồn của cycles/early-r0.json)")
    for a in sorted({r["a"] for r in logs["B1-20261119"]}, key=lambda x: int(x.split("-")[0][1:])):
        kw = dict(a=a, src=B1, plan=on_plan, fw=on_fw)
        b.pooled("t_dev_ms", flat(lambda r: r["t_dev"], a), **kw)
        if a != "s10-fp32":
            b.pooled("t_tx_D2_ms", flat(lambda r: r["t_tx"], a), **kw)
            b.pooled("t_edge_ms", flat(lambda r: r["t_edge"], a), note="Log KV260 ghép theo request trong chính các phiên này (tail tuần 10).", **kw)
            b.pooled("t_air_rt_ms", flat(lambda r: r["t_wait"] - r["t_edge"], a), note="Chu kỳ suy luận thật, hàng đợi trống: t_wait − t_edge (§5.1 nguồn 1).", **kw)
    note = "Phần đóng khung của firmware tuần 10 (ngoài head, gửi, chờ); phần của controller tạm bằng 0 tới khi đo bản C (§5.2)."
    b.pooled("E_ctrl_uJ", flat(lambda r: r["E_ctrl"]), src=B1, plan=on_plan, fw=on_fw, note=note)
    b.pooled("t_ctrl_ms", flat(lambda r: r["t_ctrl"]), src=B1, plan=on_plan, fw=on_fw, note=note)
    # công suất nền
    h5_fw, h5_plan = " + ".join(b.src.json(f"results/week12/device/sessions/{s}/session.json")["image"]["build_id"] for s in ("s0-1555", "s1-1659")), \
        b.src.json("results/week12/device/sessions/s0-1555/session.json")["plan_sha256"]
    for c, xs in cyc.doc["P"].items():
        if c == "off":
            b.pooled("P_off_mW", xs, c=c, src=cy, plan=off_plan, fw=off_fw, note="Dòng nghỉ radio tắt × 5 V.")
        elif c == "base":
            b.pooled("P_conn_mW", xs, c=c, src=cy, plan=on_plan, fw=f"{on_fw} + {h5_fw}", note="Năm phiên radio bật và hai phiên H5 (plan H5: xem các trạng thái khác).")
        else:
            b.pooled("P_conn_mW", xs, c=c, src=cy, plan=h5_plan, fw=h5_fw)
    h5_rows(b, cyc, cy, h5_fw, h5_plan)
    # δ_w, tuần 10 A1 + A2
    w10 = b.source("sv1-w10-analysis", "SV1", replay_s6.W10, "Hồi quy E_wait theo t_wait khi có hàng đợi, phiên A1 + A2 (W10-D3)")
    d, a1 = b.src.json(replay_s6.W10)["w10_d3_ewait"], b.src.json(f"{replay_s6.LOADED['A1']}/session.json")
    line, p = d["E_wait_line"], d["P_conn_gross_mW_sessions"]
    kw = dict(src=w10, plan=a1["load_csv_sha256"], fw=a1["image"]["build_id"], n=line["n"], n_unit="cycle")
    b.put("dP_wait_mW", line["slope"] - p, stat="estimate", ci=(line["slope_ci95"][0] - p, line["slope_ci95"][1] - p), method="fit_ols",
          note=f"δ_w = độ dốc E_wait theo t_wait (s2, R² {line['r2']:.4f}) trừ P_conn cùng phiên {p:.4f} mW; CI95 chỉ của độ dốc.", **kw)
    b.put("t_svc_ms", d["t_svc_background_ms"], note="Job nền s2, log KV260 của A1 + A2; chỉ là giá trị đầu khi chưa có job nền nào xong, sau đó dùng thời gian của trace.", **kw)


def h5_rows(b: Builder, cyc: energy.Cycles, cy: str, fw: str, plan: str) -> None:
    sid = b.source("sv1-w12-h5", "SV1", mk.H5, "H5: ECHO ack, P_conn, t_air,rt, S0c, kết nối lại; hai phiên 03/12")
    h5 = b.src.json(mk.H5)
    name = {c.lower(): c for c in h5["P_conn"]}                              # tên trong file H5
    index = {rec["state"]: c.lower() for c, rec in h5["P_conn"].items()}
    known = [r[0] for r in RADIOS]                                         # danh sách: thứ tự dòng cố định
    for cell in h5["echo_cells"].values():
        c = index[cell["state"]]
        if c not in known or cell["flags"] != 1 or not cell["usable"]:
            continue
        for key, metric in (("E_op_marg_uJ", "E_echo_uJ"), ("t_tx_ms", "t_tx_echo_ms")):
            st = cell[key]
            b.put(metric, st["mean"], c=c, src=sid, plan=plan, fw=fw, n=st["n"], n_unit="cycle", sessions=st["session_means"], ci=(st["ci95_low"], st["ci95_high"]),
                  method="t", frame_B=cell["B"], note=H5_NOTE)
    for c, phy, k, L, dl in RADIOS:
        rec = h5["P_conn"][name[c]]
        energy.need((rec["phy"].replace("CodedS8", "coded_s8"), rec["interval_ms"], rec["latency"], rec["tx_octets"]) == (phy, k, L, dl), f"{c}: thông số radio khác H5: {rec}")
        if c == "base":
            continue
        st = h5["air_rt"][f"{name[c]}|L_on"]["all"]
        b.put("t_air_rt_ms", st["mean"] + L * k, c=c, stat="estimate", src=sid, plan=plan, fw=fw, n=st["n"], n_unit="cycle",
              note=f"Cận trên (§5.1 nguồn 2): trung bình ECHO ack {st['mean']:.2f} ms" + (f" + L·k = {L * k:g} ms." if L else "."))
    ops = b.source("sv1-w12-h5-ops", "SV1", mk.H5_OPS["s0-s0-1555"], "H5 phiên s0-1555, từng op; phiên s1-1659 cùng dạng")
    t_sw = {}
    for session, rel in mk.H5_OPS.items():
        for r in b.src.rows(rel):
            if r["op"] == "STATE" and r["state_name"].lower() in known:
                t_sw.setdefault(r["state_name"].lower(), {}).setdefault(mk.h5_name(session), []).append(float(r["t_op_ms"]))
    n_sw = "Op STATE vào trạng thái này, mỗi phiên một lần (`base` hai lần); hai phiên có thể lệch nhau nhiều lần, lab C đo lại."
    for c in known:
        b.pooled("E_sw_uJ", cyc.doc["E_sw"][c], c=c, src=cy, plan=plan, fw=fw, note=n_sw)
        b.pooled("t_sw_ms", t_sw[c], c=c, src=ops, plan=plan, fw=fw, note=n_sw)
    off = "Theo định nghĩa: E_link, t_link tính từ lúc dongle ngắt (W11-D12), nên việc ngắt không có giá riêng."
    b.put("E_sw_uJ", 0.0, c="off", stat="mean", src=cy, plan=plan, fw=fw, n=2, n_unit="session", note=off)
    b.put("t_sw_ms", 0.0, c="off", stat="mean", src=cy, plan=plan, fw=fw, n=2, n_unit="session", note=off)
    b.pooled("E_link_uJ", cyc.doc["E_link"], c="off", src=cy, plan=plan, fw=fw, note="Cửa sổ op RECONNECT, 8 lần mỗi phiên, 16/16 thành công.")
    b.pooled("t_link_ms", {mk.h5_name(s): [v] for s, v in h5["reconnect"]["t_link_ms"]["session_means"].items()}, c="off", src=sid, plan=plan, fw=fw,
             note="Cửa sổ op RECONNECT, gồm cả thời gian chờ của firmware.")
    b.pooled("E_enc_uJ", cyc.doc["E_enc"]["s0-s0c"], a="s0-s0c", src=cy, plan=plan, fw=fw, note="Bộ mã S0c, op S0C.")
    b.pooled("t_enc_ms", {mk.h5_name(s): [v] for s, v in h5["s0c"]["t_encode_ms"]["session_means"].items()}, a="s0-s0c", src=sid, plan=plan, fw=fw, note="Bộ mã S0c, op S0C.")


def edge_rows(b: Builder) -> None:
    sid = b.source("sv2-w10-switch", "SV2", W10_EDGE, "Đổi xmodel khi cache đã nóng, 1.801 lượt, KV260 (tuần 10)")
    prov = b.source("sv2-w10-prov", "SV2", W10_EDGE_PROV, "Cấu hình đo của SV2 tuần 10")
    w, p = b.src.json(W10_EDGE), b.src.json(W10_EDGE_PROV)
    b.put("t_switch_ms", w["warm_switch"]["mean_ms"], src=sid, plan=p["capture_receipt_sha256"], fw="kv260-week10-" + w["run_id"], n=w["warm_switch"]["count"], n_unit="cycle",
          note=f"p95 {w['warm_switch']['p95_ms']:.3f} ms; chỉ gồm các cặp split kề nhau (§5.1); protocol_sha256 là receipt trong {prov}.")
    h6 = b.source("sv2-w12-h6", "SV2", H6, "H6: phát lại khung S0c và S1 trên KV260 với gói A, 200 lượt mỗi đường")
    d = b.src.json(H6)
    t = d["timing"]["S0c"]
    for metric, key in (("t_decode_ms", "decode_ms"), ("t_tail_ms", "tail_ms"), ("t_edge_ms", "total_ms")):
        b.put(metric, t[key]["mean"], a="s0-s0c", src=h6, plan=d["raw_manifests"]["timing"], fw="kv260-week12-h6", n=t["n"], n_unit="beat",
              note=f"p95 {t[key]['p95']:.3f} ms; protocol_sha256 là manifest lượt đo thời gian của SV2.")


def build() -> tuple[dict, dict]:
    b = Builder()
    cyc = energy.Cycles.load(mk.REPO / CYCLES)
    device_rows(b, cyc)
    edge_rows(b)
    sv3 = b.src.json(SV3)
    energy.need(sv3["protocol"]["sha256"] == b.src.sha.get(PROTOCOL, "") or bool(b.src.text(PROTOCOL)), "thiếu protocol")
    energy.need(sv3["protocol"]["sha256"] == b.src.sha[PROTOCOL], "dòng SV3 dựng theo bản protocol khác")
    sources = {**b.sources, **{s["source_id"]: s for s in sv3["sources"]}}
    energy.need(len(sources) == len(b.sources) + len(sv3["sources"]), "trùng source_id với SV3")
    for s in sv3["sources"]:                                                  # file SV3 trích phải còn nguyên
        b.src.text(s["path"])
        energy.need(b.src.sha[s["path"]] == s["sha256"], f"{s['path']}: khác SHA trong dòng của SV3")
    radios = [{"radio_id": c, "connected": True, "phy": phy, "conn_interval_ms": k, "periph_latency": L, "data_len_B": dl, "tx_power_dBm": 0.0} for c, phy, k, L, dl in RADIOS]
    doc = {"schema": i3.SCHEMA, "lut_id": LUT_ID, "status": "DRAFT", "created_utc": CREATED, "energy_reference": "gross_5V_VBUS",
           "protocol": {"id": sv3["protocol"]["id"], "sha256": b.src.sha[PROTOCOL]}, "confirmations": [], "actions": sv3["actions"],
           "radio_states": [*radios, {"radio_id": "off", "connected": False}], "sources": list(sources.values()), "rows": [*b.rows, *sv3["rows"]]}
    gaps = {"lut_id": LUT_ID, "missing": {
                "s0-rice": "Không có trong LUT: chưa đo E_enc, t_enc trên dongle và thời gian giải trên KV260. Hạn golden + E_enc: hết 03/01/2027 (§3.1).",
                "s10-int8": "Có dòng macro-F1; chưa đo E_dev (PPK2) nên không dùng được. t_dev trên dongle 294,68 ms, đo 25/12, chưa đưa vào bảng.",
                "E_comm ngoài base": "Không có dòng: mô phỏng tính theo cách 2 của §5.2 với ε_c = 0. Lab C đo k100, L9, coded-k30.",
                "t_air_rt ngoài base": "Cận trên từ ECHO (stat estimate).",
                "dP_status_mW, dP_sec_mW": "Chưa đo, mô phỏng lấy 0 (§5.2).",
                "E_ctrl, t_ctrl của controller": "Tạm 0; dòng trong LUT chỉ là phần đóng khung của firmware tuần 10 (§5.2)."},
            "tx-8": "Trạng thái −8 dBm chỉ báo (§3.2), không đưa vào LUT.", "sv3": b.src.json(SV3.rsplit("/", 1)[0] + "/gaps.json")}
    return doc, gaps


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    out = ap.parse_args(argv).out
    try:
        energy.need(not (out / "lut.json").exists(), f"đã có {out / 'lut.json'}: LUT có số mới thì dùng lut_id mới")
        doc, gaps = build()
    except energy.EnergyError as e:
        print(f"TỪ CHỐI: {e}")
        return 2
    errors = i3.check(doc)
    if errors:
        print("LUT không qua bộ kiểm I3:\n" + "\n".join(errors[:40]))
        return 1
    out.mkdir(parents=True, exist_ok=True)
    (out / "lut.json").write_bytes(i3.canonical_bytes(doc))
    (out / "gaps.json").write_text(json.dumps(gaps, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{out / 'lut.json'}: {len(doc['rows'])} dòng, {len(doc['sources'])} nguồn, sha256 {i3.hashlib.sha256(i3.canonical_bytes(doc)).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
