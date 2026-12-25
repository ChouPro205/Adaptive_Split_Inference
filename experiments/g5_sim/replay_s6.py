"""S6 (protocol v2 §16): phát lại chu kỳ đo ở `base` qua đúng mã của bộ mô phỏng và controller, so năng lượng tính ra với năng lượng đo.

    python -B experiments/g5_sim/replay_s6.py [--lut <lut.json>] [--out <s6.json>]

Mỗi chu kỳ đo thành một nhịp của `Sim`: hành động và mọi thời gian lấy từ log của chính chu kỳ đó, năng lượng lấy từ LUT. Không có --lut thì dùng số
gộp phiên của bộ chu kỳ `cycles/early-r0.json`, tức đúng các giá trị mà LUT thật của G5-early phải chứa.

 1. Cả chu kỳ, s0…s10, hàng đợi trống: năm phiên của v2.4 H5, và riêng hai phiên tuần 10.  Đạt khi |Ê/E − 1| ≤ 5 % ở từng s.
 2. Cửa sổ chờ của s2 khi có hàng đợi (A1, A2), ba mức tải.                                 Đạt khi ≤ 5 % ở từng mức.
 Chỉ báo, vì phần 1 và 2 dùng lại số của chính các chu kỳ đó (δ_w fit từ A1, A2):
 3. Bỏ một phiên: LUT gộp từ các phiên còn lại, đoán phiên bị bỏ. δ_w fit ở A1 đoán A2 và ngược lại.
 4. C(a, `base`) lấy từ ECHO của H5 (M(B), đo ngày khác, firmware khác) thay cho C đo; và E_ctrl = 0 như LUT của G5-early.
"""
from __future__ import annotations

import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_energy_cycles as mk  # noqa: E402
from g5sim import energy, lut, policies, sim, traces  # noqa: E402
from g5sim.predict import EdgeView  # noqa: E402

CYCLES = HERE / "cycles" / "early-r0.json"
LOADED = {"A1": "results/week10/device/sessions/ewait_A1-20261119-1500", "A2": "results/week10/device/sessions/ewait_A2-20261119-1518"}
W10 = "results/week10/device/analysis/week10_analysis.json"
TABLE = "results/week10/device/analysis/table_iii_week10.csv"
ECHO = "results/week12/device/summary/summary-h5-20261203/echo_cells.csv"
LIMIT = 5.0                               # %
SPACING_MS = 2000.0                       # hai chu kỳ phát lại cách nhau, đủ để không chồng lấn


def read(src: mk.Sources) -> dict:
    """Chu kỳ của từng phiên: năng lượng µJ, thời gian ms. `rest` là phần chu kỳ ngoài head, gửi, chờ (E_ctrl, t_ctrl)."""
    out = {}
    for name, folder in mk.ON.items():
        out[name] = []
        for r in src.rows(f"{folder}/alls_rows.csv"):
            v = {k: float(r[c]) if r[c] else 0.0 for k, c in (("E", "E_cycle_uJ"), ("dev", "E_dev_uJ"), ("tx", "E_tx_uJ"), ("wait", "E_wait_uJ"),
                                                               ("T", "t_cycle_ms"), ("t_dev", "t_dev_ms"), ("t_tx", "t_tx_ms"), ("t_wait", "t_wait_ms"), ("t_edge", "t_edge_ms"))}
            out[name].append({**v, "a": mk.action_id(int(r["split"])), "t_q": 0.0, "E_ctrl": v["E"] - v["dev"] - v["tx"] - v["wait"],
                              "t_ctrl": v["T"] - v["t_dev"] - v["t_tx"] - v["t_wait"]})
    return out


def bench_model(src: mk.Sources, cyc: energy.Cycles, logs: dict, drop: str | None = None, delta_w: float | None = None,
                h5_comm: bool = False, ctrl: bool = True) -> lut.Model:
    """Model chỉ gồm `base` và `off`, giá trị gộp phiên như LUT thật. drop: bỏ một phiên; h5_comm: C lấy từ ECHO của H5."""
    keep = [s for s in logs if s != drop]
    pool = lambda xs: energy.pooled({s: v for s, v in xs.items() if s != drop})      # noqa: E731
    flat = lambda k, a=None: energy.pooled({s: [r[k] for r in logs[s] if a in (None, r["a"])] for s in keep})      # noqa: E731
    rows = []

    def put(metric, a, c, value, frame_B=None):
        rows.append({"metric": metric, "action_id": a, "radio_id": c, "stat": "mean", "dataset": "bench", "value": value, "frame_B": frame_B})
    for r in src.rows(ECHO):
        if r["state"] == "base" and r["flags"] == "1" and r["usable"] == "True":
            put("E_echo_uJ", None, "base", float(r["E_op_marg_uJ_mean"]), int(r["B"]))
            put("t_tx_echo_ms", None, "base", float(r["t_tx_ms_mean"]), int(r["B"]))
    actions = {}
    for r in src.rows(TABLE):
        s, ch, n = int(r["split"]), int(r["channels"]), int(r["length"])
        a = mk.action_id(s)
        actions[a] = lut.Action(a, s, "none" if s == 10 else "raw" if s == 0 else "tensor_int8", "fp32", s < 10, 68 + 8 * ch + ch * n if s < 10 else 0)
        for c in ("base", "off"):
            put("E_dev_uJ", a, c, pool(energy.part(cyc.cells[f"{a}|{c}"], "E_dev")))
        put("t_dev_ms", a, "base", flat("t_dev", a))
        if s < 10:
            put("t_tx_D2_ms", a, "base", flat("t_tx", a)); put("t_edge_ms", a, "base", flat("t_edge", a))
            put("t_air_rt_ms", a, "base", flat("t_wait", a) - flat("t_edge", a))
    echo = lut.Model("h5", "", actions, {}, rows)
    for a, act in actions.items():
        if act.sends_data:
            put("E_comm_uJ", a, "base", echo.M(act.frame_B, "base") if h5_comm else pool(energy.part(cyc.cells[f"{a}|base"], "C")))
    w10 = src.json(W10)["w10_d3_ewait"]
    put("P_conn_mW", None, "base", pool(cyc.doc["P"]["base"])); put("P_off_mW", None, "off", pool(cyc.doc["P"]["off"]))
    put("dP_wait_mW", None, "base", w10["E_wait_line"]["slope"] - w10["P_conn_gross_mW_sessions"] if delta_w is None else delta_w)
    put("E_ctrl_uJ", None, "base", flat("E_ctrl") if ctrl else 0.0); put("t_ctrl_ms", None, "base", flat("t_ctrl"))
    put("t_switch_ms", None, "base", 0.0); put("t_svc_ms", None, "base", w10["t_svc_background_ms"])
    return lut.Model("bench-" + cyc.name, "", actions, {"base": lut.Radio("base", True, "2M", 15.0, 0, 251), "off": lut.Radio("off", False)}, rows)


class Logged:
    """Model của LUT, trừ mọi thời gian: lấy từ log của chu kỳ đang phát lại. Thời gian chuyển xmodel đã nằm trong t_wait đo."""

    def __init__(self, model: lut.Model):
        self.m, self.row = model, None

    def __getattr__(self, name):
        return getattr(self.m, name)

    def t_dev(self, a):
        r = self.row
        return r["T"] - r["t_tx"] - r["t_wait"] - self.m.t_ctrl()

    def t_tx(self, a, radio, B=None):
        return self.row["t_tx"]

    def t_edge(self, a):
        return self.row["t_edge"]

    def t_air(self, a, radio):
        r = self.row
        return r["t_wait"] - r["t_q"] - r["t_edge"]

    def t_switch(self):
        return 0.0


class Replay(policies.Policy):
    """Chọn đúng hành động của log; ghi Ê của controller và năng lượng của sổ mô phỏng trong đúng chu kỳ đó."""
    name, start_radio, adaptive_radio = "replay", "base", False

    def __init__(self, rows: list[dict]):
        self.rows, self.E_hat, self.E_sim, self.T_hat, self.T_sim = rows, [], [], [], []

    def total(self) -> float:
        return sum(self.sim.res.ledger.values())

    def choose(self, ctx):
        s, r = self.sim, self.rows[ctx.n]
        s.m.row = r
        s._terms.clear(); s._air.clear(); s.pred._static.cache_clear()
        t_svc = s.m.t_svc_nominal()
        T, E = s.pred.T_E(r["a"], "base", 0.0, EdgeView(r["t_q"] / t_svc, False, t_svc), r["T"])      # Δ̄ = cả chu kỳ
        self.E_hat.append(E); self.T_hat.append(T)
        self.before = self.total()
        return r["a"], E

    def update(self, ctx, a, sent, e_hat):
        self.E_sim.append(self.total() - self.before)
        self.T_sim.append(self.sim.res.T_ms[-1])


def replay(model: lut.Model, rows: list[dict]) -> Replay:
    """Phát lại mọi chu kỳ trong một lượt; hàng đợi t_q của log thành một job nền đến đúng lúc khung tới edge."""
    t = [SPACING_MS * (i + 1) for i in range(len(rows))]
    jobs = [(x + r["T"] - r["t_wait"] - 1e-7, r["t_q"]) for x, r in zip(t, rows) if r["t_q"] > 0]      # sớm hơn 1e-7 ms để làm tròn không đổi thứ tự
    pol, m = Replay(rows), Logged(model)
    m.row = rows[0]
    s = sim.Sim(m, traces.BeatTrace(t), traces.LoadTrace([a for a, _ in jobs], [q for _, q in jobs]), traces.static_channel(),
                sim.Config(D=1e9, p=Fraction(0), actions=tuple(mk.action_id(k) for k in range(11))), pol)
    s.run()
    T = np.array([r["T"] for r in rows])
    if not (np.allclose(pol.T_sim, T, atol=1e-6) and np.allclose(pol.T_hat, T, atol=1e-6)):
        raise ValueError("thời gian phát lại khác log")
    if not np.allclose(pol.E_sim, pol.E_hat, rtol=1e-9):
        raise ValueError("Ê của controller khác sổ năng lượng của mô phỏng ở cùng thời gian và cùng hàng đợi")
    return pol


def by_split(model: lut.Model, logs: dict, sessions) -> dict[str, dict]:
    """Từng hành động: trung bình của các trung bình phiên, đo và tính."""
    got: dict[str, dict[str, list]] = {}
    for s in sessions:
        for r, e in zip(logs[s], replay(model, logs[s]).E_hat):
            got.setdefault(r["a"], {}).setdefault(s, []).append((r["E"], e))
    out = {}
    for a, xs in got.items():
        meas, est = (float(np.mean([np.mean([x[i] for x in v]) for v in xs.values()])) for i in (0, 1))
        out[a] = {"n": sum(map(len, xs.values())), "measured_uJ": meas, "estimate_uJ": est, "err_pct": 100 * (est / meas - 1)}
    return dict(sorted(out.items(), key=lambda kv: int(kv[0].split("-")[0][1:])))


def loaded_rows(src: mk.Sources, name: str) -> list[dict]:
    return [{"level": int(float(r["lambda"])), "E_wait": float(r["E_wait_uJ"]), "t_wait": float(r["t_wait_ms"]), "t_q": float(r["edge_queue_wait_ms"]),
             "t_edge": float(r["edge_service_ms"]), "q": float(r["q"]), "a": "s2-int8"}
            for r in src.rows(f"{LOADED[name]}/ewait_rows.csv") if r["level_use"] == "True"]


def under_load(model: lut.Model, logs: dict, data: dict[str, list[dict]]) -> dict[int, dict]:
    """Cửa sổ chờ của s2 ở từng mức tải. Ngoài cửa sổ chờ dùng trung bình của s2 lúc hàng đợi trống, rồi trừ đi."""
    s2 = {k: energy.pooled({s: [r[k] for r in v if r["a"] == "s2-int8"] for s, v in logs.items()}) for k in ("tx", "t_dev", "t_tx")}
    rows = [{**r, "t_tx": s2["t_tx"], "T": model.t_ctrl() + s2["t_dev"] + s2["t_tx"] + r["t_wait"]} for v in data.values() for r in v]
    outside = model.E_ctrl() + model.E_dev("s2-int8", "base") + s2["tx"]
    est = np.array(replay(model, rows).E_hat) - outside
    out = {}
    for lv in sorted({r["level"] for r in rows}):
        i = [k for k, r in enumerate(rows) if r["level"] == lv]
        meas = float(np.mean([rows[k]["E_wait"] for k in i]))
        out[lv] = {"n": len(i), "q": float(np.mean([rows[k]["q"] for k in i])), "t_q_ms": float(np.mean([rows[k]["t_q"] for k in i])),
                   "measured_uJ": meas, "estimate_uJ": float(est[i].mean()), "err_pct": 100 * (float(est[i].mean()) / meas - 1)}
    return out


def compute(lut_path: Path | None = None, cycles: Path = CYCLES) -> dict:
    """lut_path = None: LUT là chính giá trị gộp của bộ chu kỳ. Có LUT thì nó phải dựng từ bộ `cycles`."""
    src, cyc = mk.Sources(), energy.Cycles.load(cycles)
    logs = read(src)
    model = lut.load(lut_path) if lut_path else bench_model(src, cyc, logs)
    if lut_path:
        cyc.check(model)
    week10 = [s for s in logs if s.startswith("B")]
    data = {k: loaded_rows(src, k) for k in LOADED}
    main = {"cycle_all_sessions": by_split(model, logs, logs), "cycle_week10": by_split(model, logs, week10), "wait_under_load": under_load(model, logs, data)}
    worst = {k: max(abs(x["err_pct"]) for x in v.values()) for k, v in main.items()}
    report = {"by_session": {s: by_split(model, logs, [s]) for s in logs},
              "leave_one_session_out": {s: by_split(bench_model(src, cyc, logs, drop=s), logs, [s]) for s in logs},
              "comm_from_h5_echo": by_split(bench_model(src, cyc, logs, h5_comm=True), logs, logs),
              "no_E_ctrl": by_split(bench_model(src, cyc, logs, ctrl=False), logs, logs)}
    cross = {}
    for fit, test in (("A1", "A2"), ("A2", "A1")):
        t, e = (np.array([r[k] for r in data[fit]]) for k in ("t_wait", "E_wait"))
        p = src.json(f"{LOADED[fit]}/check_ewait.json")["P_conn"]["P_conn_gross_mW"]["mean"]
        dw = float(np.polyfit(t, e, 1)[0]) - p
        cross[f"fit_{fit}_predict_{test}"] = {"delta_w_mW": dw, "levels": under_load(bench_model(src, cyc, logs, delta_w=dw), logs, {test: data[test]})}
    return {"schema": "g5-s6/1", "limit_pct": LIMIT, "pass": all(x <= LIMIT for x in worst.values()), "worst_abs_err_pct": worst,
            "lut_id": model.lut_id, "lut_sha256": model.lut_sha256 or None, "energy_cycles": {"name": cyc.name, "sha256": cyc.sha256},
            "criterion": main, "report_only": {**report, "delta_w_cross_fit": cross},
            "sources": [{"path": p, "sha256": h} for p, h in sorted(src.sha.items())]}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lut", type=Path, help="LUT thật; phải dựng từ bộ chu kỳ của --energy-cycles")
    ap.add_argument("--energy-cycles", type=Path, default=CYCLES)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    r = compute(a.lut, a.energy_cycles)
    c, q = r["criterion"], r["report_only"]
    print(f"S6 với {r['lut_id']}: {'ĐẠT' if r['pass'] else 'KHÔNG ĐẠT'} (ngưỡng {LIMIT:g} %), lệch lớn nhất " + ", ".join(f"{k} {v:.2f} %" for k, v in r["worst_abs_err_pct"].items()))
    print("hành động   đo µJ (5 phiên)  Ê lệch | tuần 10 đo   Ê lệch | bỏ một phiên: lệch từng phiên              | C từ H5  E_ctrl = 0")
    for k, v in c["cycle_all_sessions"].items():
        w, loo = c["cycle_week10"][k], " ".join(f"{x[k]['err_pct']:+6.2f}" for x in q["leave_one_session_out"].values())
        print(f"{k:10s} {v['measured_uJ']:10.1f} {v['err_pct']:+12.2f} % | {w['measured_uJ']:8.1f} {w['err_pct']:+7.2f} % | {loo} % | {q['comm_from_h5_echo'][k]['err_pct']:+6.2f} % {q['no_E_ctrl'][k]['err_pct']:+6.2f} %")
    for lv, v in c["wait_under_load"].items():
        x = " ".join(f"{k}: {y['levels'][lv]['err_pct']:+.2f} %" for k, y in q["delta_w_cross_fit"].items())
        print(f"s2 chờ, tải {lv:2d} job/s (q {v['q']:.1f}, n {v['n']}): đo {v['measured_uJ']:.1f} µJ, Ê {v['estimate_uJ']:.1f} µJ ({v['err_pct']:+.2f} %); {x}")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(r, ensure_ascii=False, sort_keys=True, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"ghi {a.out}")
    return 0 if r["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
