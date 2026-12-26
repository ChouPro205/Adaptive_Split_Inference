"""Đọc `lut.json` (contract I3 v1) thành mô hình năng lượng và thời gian của protocol G5 v2 §5.

Mọi số vào mô phỏng đi qua đây (protocol §17: không chép số tay vào code). Thiếu một số đo thì hành động hoặc trạng thái
cần nó bị loại khỏi tập dùng được, trừ các giá trị tạm protocol cho phép (E_ctrl, t_ctrl = 0; ΔP_st, ΔP_sec = 0 ở
G5-early).
"""
from __future__ import annotations

import bisect
import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
_CHECKER = REPO / "contracts" / "i3_ref" / "i3_lut_v1.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("i3_lut_v1", _CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def air_ms_per_B(phy: str, data_len_B: int) -> float:
    """Thời gian phát tối thiểu trên không cho mỗi byte dữ liệu (ms/B, v2.6 U1): gói dữ liệu đầy, IFS, gói rỗng của central, IFS. Gói 251 B chở 244 B ATT."""
    t = {"2M": lambda n: 4 * (11 + n), "1M": lambda n: 8 * (10 + n), "coded_s8": lambda n: 80 + 256 + 16 + 24 + 64 * (5 + n) + 24}[phy]
    return (t(data_len_B) + 150 + t(0) + 150) / 1000 / (data_len_B * 244 / 251)


class LutGap(KeyError):
    """Thiếu số đo bắt buộc."""


@dataclass(frozen=True)
class Action:
    action_id: str
    s: int
    payload: str
    head: str
    sends_data: bool
    frame_B: float          # cả khung I1 v2; với rice/s0c là độ dài trung bình theo tập dữ liệu


@dataclass(frozen=True)
class Radio:
    radio_id: str
    connected: bool
    phy: str | None = None
    k_ms: float | None = None
    latency: int = 0
    data_len_B: int | None = None


@dataclass
class Model:
    lut_id: str
    lut_sha256: str
    actions: dict[str, Action]
    radios: dict[str, Radio]
    rows: list[dict] = field(repr=False)
    dataset: str = "DS1_val"

    def __post_init__(self):
        self._idx: dict[tuple, dict] = {}
        for r in self.rows:
            key = (r["action_id"], r["radio_id"], r["metric"], r["stat"], r.get("frame_B"))
            # Số ML chỉ lấy đúng tập dữ liệu của lượt; số bàn có dataset bench.
            if r["dataset"] not in ("bench", self.dataset):
                continue
            self._idx.setdefault(key, r)
        self._echo: dict[tuple[str, str], list[tuple[int, float]]] = {}
        for r in self.rows:
            if r["metric"] in ("E_echo_uJ", "t_tx_echo_ms") and r["stat"] == "mean":
                self._echo.setdefault((r["metric"], r["radio_id"]), []).append((r["frame_B"], r["value"]))
        for v in self._echo.values():
            v.sort()

    # ------------------------------------------------------------------ tra cứu thô
    def get(self, metric: str, action: str | None = None, radio: str | None = None,
            stats: tuple[str, ...] = ("mean",), default: float | None = None) -> float:
        for st in stats:
            r = self._idx.get((action, radio, metric, st, None))
            if r is not None:
                return float(r["value"])
        if default is not None:
            return default
        raise LutGap(f"thiếu {metric} action={action} radio={radio} stat∈{stats}")

    def has(self, metric: str, action: str | None = None, radio: str | None = None,
            stats: tuple[str, ...] = ("mean",)) -> bool:
        return any((action, radio, metric, st, None) in self._idx for st in stats)

    def _any_radio(self, metric: str, action: str | None, stats=("mean",)) -> float:
        """Số không phụ thuộc trạng thái radio (đo phía edge): lấy `base` trước, rồi bất kỳ trạng thái nào."""
        if self.has(metric, action, "base", stats):
            return self.get(metric, action, "base", stats)
        for rid in sorted(self.radios):
            if self.has(metric, action, rid, stats):
                return self.get(metric, action, rid, stats)
        raise LutGap(f"thiếu {metric} action={action}")

    # ------------------------------------------------------------------ nội suy theo độ dài khung (§5.2)
    def _frame_curve(self, metric: str, radio: str, B: float) -> float:
        pts = self._echo.get((metric, radio))
        if not pts or len(pts) < 2:
            raise LutGap(f"thiếu đường {metric} theo độ dài khung ở {radio}")
        xs = [p[0] for p in pts]
        i = bisect.bisect_left(xs, B)
        i = min(max(i, 1), len(pts) - 1)            # ngoài dải: kéo dài đoạn cuối (§5.2)
        (x0, y0), (x1, y1) = pts[i - 1], pts[i]
        if B > x1 and metric == "t_tx_echo_ms":     # nhưng không nhanh hơn thời gian phát của PHY (v2.6 U1)
            rad = self.radios[radio]
            return y1 + max((y1 - y0) / (x1 - x0), air_ms_per_B(rad.phy, rad.data_len_B)) * (B - x1)
        return y0 + (y1 - y0) * (B - x0) / (x1 - x0)

    def M(self, B: float, radio: str) -> float:
        """M(B, c): năng lượng ECHO-ACK trên mức giữ kết nối với khung B byte (µJ)."""
        return self._frame_curve("E_echo_uJ", radio, B)

    def frame_out_of_range(self, B: float, radio: str) -> bool:
        pts = self._echo.get(("E_echo_uJ", radio)) or []
        return bool(pts) and not (pts[0][0] <= B <= pts[-1][0])

    # ------------------------------------------------------------------ đại lượng của §5
    def P_base(self, radio: str) -> float:
        """Công suất nền (mW) ở trạng thái radio: P_conn + ΔP_st + ΔP_sec, hoặc P_off."""
        if radio == "off":
            return self.get("P_off_mW", None, "off")
        return (self.get("P_conn_mW", None, radio)
                + self.get("dP_status_mW", None, radio, default=0.0)
                + self.get("dP_sec_mW", None, radio, default=0.0))

    def E_dev(self, a: str, radio: str) -> float:
        """E_dev(s, c) của cả cửa sổ head (đã gồm giữ kết nối). Trạng thái chưa đo: nội suy giữa `off` và `base`
        theo P_conn(c) − P_off (§5.2)."""
        a = self._same_split(a)
        if self.has("E_dev_uJ", a, radio):
            return self.get("E_dev_uJ", a, radio)
        e_off, e_on = self.get("E_dev_uJ", a, "off"), self.get("E_dev_uJ", a, "base")
        p_off, p_on = self.get("P_off_mW", None, "off"), self.get("P_conn_mW", None, "base")
        return e_off + (e_on - e_off) * (self.get("P_conn_mW", None, radio) - p_off) / (p_on - p_off)

    def t_dev(self, a: str) -> float:
        """t_dev coi như không đổi theo c (§5.2): lấy số đo lúc radio bật."""
        return self._any_radio("t_dev_ms", self._same_split(a))

    def _same_split(self, a: str) -> str:
        """E_dev, t_dev chỉ theo điểm cắt s (§5.1, §5.2): `rice`, `s0c` không có dòng riêng thì dùng của s0 raw, như bộ chu kỳ của v2.4."""
        return "s0-raw" if self.actions[a].payload in ("rice", "s0c") and not self.has("t_dev_ms", a, "base") else a

    def E_enc(self, a: str) -> float:
        return self.get("E_enc_uJ", a, "base", default=0.0) if self.actions[a].payload in ("rice", "s0c") else 0.0

    def t_enc(self, a: str) -> float:
        return self.get("t_enc_ms", a, "base", default=0.0) if self.actions[a].payload in ("rice", "s0c") else 0.0

    def E_ctrl(self) -> float:
        return self.get("E_ctrl_uJ", None, "base", default=0.0)       # tạm 0 tới khi đo bản C (§5.2)

    def t_ctrl(self) -> float:
        return self.get("t_ctrl_ms", None, "base", default=0.0)

    def eps_a(self, a: str) -> float:
        """ε_a = C(a, base) − M(B(a), base); rice, s0c (chưa đo trực tiếp) dùng ε của s0 raw (§5.2)."""
        src = a if self.has("E_comm_uJ", a, "base") else "s0-raw"
        return self.get("E_comm_uJ", src, "base") - self.M(self.actions[src].frame_B, "base")

    def C(self, a: str, radio: str, B: float | None = None) -> float:
        """C(a, c) của §5.2 cho khung B byte (mặc định khung danh nghĩa của hành động)."""
        act = self.actions[a]
        B = act.frame_B if B is None else B
        if self.has("E_comm_uJ", a, radio):                       # cách 1: đo trực tiếp
            return self.get("E_comm_uJ", a, radio) + (self.M(B, radio) - self.M(act.frame_B, radio))
        if self.has("E_comm_uJ", a, radio, ("estimate",)):        # ước lượng do SV1 dựng sẵn trong LUT
            return self.get("E_comm_uJ", a, radio, ("estimate",)) + (self.M(B, radio) - self.M(act.frame_B, radio))
        eps_c = 0.0                                               # cách 2: M + ε_a + ε_c
        if self.has("E_comm_uJ", "s0-raw", radio):
            eps_c = self.get("E_comm_uJ", "s0-raw", radio) - self.M(436, radio) - self.eps_a("s0-raw")
        return self.M(B, radio) + self.eps_a(a) + eps_c

    def t_tx(self, a: str, radio: str, B: float | None = None) -> float:
        """t_tx(B, c): số đo `base` theo hành động cộng hiệu ECHO giữa hai trạng thái (§5.1)."""
        act = self.actions[a]
        B = act.frame_B if B is None else B
        src = a if self.has("t_tx_D2_ms", a, "base") else "s0-raw"
        base = self.get("t_tx_D2_ms", src, "base") + (self._frame_curve("t_tx_echo_ms", "base", B)
                                                       - self._frame_curve("t_tx_echo_ms", "base",
                                                                           self.actions[src].frame_B))
        if radio == "base":
            return base
        return base + self._frame_curve("t_tx_echo_ms", radio, B) - self._frame_curve("t_tx_echo_ms", "base", B)

    def t_air(self, a: str, radio: str) -> float:
        """t_air,rt(c): chu kỳ thật theo hành động trước, rồi cận trên ECHO của trạng thái (§5.1)."""
        if self.has("t_air_rt_ms", a, radio):
            return self.get("t_air_rt_ms", a, radio)
        if self.actions[a].payload in ("rice", "s0c") and self.has("t_air_rt_ms", "s0-raw", radio):
            return self.get("t_air_rt_ms", "s0-raw", radio)
        return self.get("t_air_rt_ms", None, radio, ("mean", "estimate"))

    def t_edge(self, a: str) -> float:
        return self._any_radio("t_edge_ms", a)

    def t_switch(self) -> float:
        return self._any_radio("t_switch_ms", None)

    def t_svc_nominal(self) -> float:
        return self._any_radio("t_svc_ms", None)

    def delta_w(self) -> float:
        return self.get("dP_wait_mW", None, "base", ("mean", "estimate"))      # độ dốc fit trừ P_conn: contract ghi `estimate`

    def E_link(self) -> float:
        return self.get("E_link_uJ", None, "off")

    def t_link(self) -> float:
        return self.get("t_link_ms", None, "off")

    def E_sw(self, target: str) -> float:
        return self.get("E_sw_uJ", None, target)

    def t_sw(self, target: str) -> float:
        return self.get("t_sw_ms", None, target)

    def macro_f1(self, a: str, path: str) -> float | None:
        src = "s0-raw" if self.actions[a].payload == "rice" else a
        for stat in ("mean", "point", "estimate"):                 # `estimate`: số điểm có CI95 bootstrap (dòng của SV3)
            for r in self.rows:
                if (r["metric"], r["action_id"], r["dataset"], r["path"], r["stat"]) == ("macro_F1", src, self.dataset, path, stat):
                    return float(r["value"])
        return None

    # ------------------------------------------------------------------ tập dùng được
    def usable(self, a: str, radio: str) -> bool:
        """Hành động a dùng được ở trạng thái radio (đủ số đo; `off` và lúc kết nối lại chỉ có s10)."""
        act = self.actions[a]
        try:
            if radio == "off":
                if act.sends_data:
                    return False
                self.E_dev(a, "off"); self.t_dev(a)
                return True
            self.E_dev(a, radio); self.t_dev(a)
            if act.sends_data:
                self.C(a, radio); self.t_tx(a, radio); self.t_air(a, radio); self.t_edge(a)
            return True
        except LutGap:
            return False


def load(path: str | Path, dataset: str = "DS1_val", check: bool = True) -> Model:
    path = Path(path)
    chk = _load_checker()
    doc = json.loads(path.read_text(encoding="utf-8"))
    if check:
        errors = chk.check(doc)
        if errors:
            raise ValueError("LUT không qua bộ kiểm I3:\n" + "\n".join(errors[:20]))
    sha = __import__("hashlib").sha256(chk.canonical_bytes(doc)).hexdigest()
    mean_frame: dict[str, float] = {}
    for r in doc["rows"]:
        if r["metric"] == "payload_B" and r["dataset"] == dataset and r["stat"] == "mean":
            mean_frame[r["action_id"]] = float(r["value"]) + 68 + 6      # khung = payload + 68 + 6·C, C = 1 ở s0
    actions = {}
    for a in doc["actions"]:
        fb = a["frame_B"] if a["frame_B"] is not None else mean_frame.get(a["action_id"])
        if fb is None:
            continue                                                       # thiếu cỡ khung theo tập: không dùng
        actions[a["action_id"]] = Action(a["action_id"], a["s"], a["payload"], a["head"], a["sends_data"], float(fb))
    radios = {}
    for r in doc["radio_states"]:
        if r["connected"]:
            radios[r["radio_id"]] = Radio(r["radio_id"], True, r["phy"], float(r["conn_interval_ms"]),
                                          int(r["periph_latency"]), int(r["data_len_B"]))
        else:
            radios[r["radio_id"]] = Radio(r["radio_id"], False)
    return Model(doc["lut_id"], sha, actions, radios, doc["rows"], dataset)
