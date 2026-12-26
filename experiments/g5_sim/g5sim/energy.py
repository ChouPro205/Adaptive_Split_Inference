"""Năng lượng thật của một seed: lấy mẫu lại từ chu kỳ đo (protocol v2 §5.3, v2.4).

Bộ chu kỳ là file JSON `g5-energy-cycles/1` do `make_energy_cycles.py` ghi từ các file đo đã commit: mỗi cấu hình có nhiều phiên, mỗi phiên
có các chu kỳ. Mỗi seed gán ngẫu nhiên một phiên cho mỗi cấu hình và giữ phiên đó cả lượt; trong phiên, mỗi nhịp rút một chu kỳ.

    năng lượng thật = giá trị LUT + (chu kỳ được rút − giá trị gộp của ô có chu kỳ)

Ô có chu kỳ đo thì vế phải đúng bằng chu kỳ được rút, vì LUT là giá trị gộp (`Cycles.check`). Ô ước lượng thì đó là "giá trị ước lượng cộng phần dư
của chu kỳ `base` cùng hành động" của §5.3. Đại lượng không theo nhịp (P nền, E_sw, E_link) lấy trung bình của phiên được gán, không đổi trong lượt.
Controller, baseline và b̂ dự báo không thấy gì ở đây: chúng chỉ dùng LUT. Chỉ sổ năng lượng của mô phỏng và Oracle đọc file này.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .lut import Model
from .rng import GOLDEN, Stream, stream_seed

SCHEMA = "g5-energy-cycles/1"
TOL = 1e-3                                # LUT và trung bình của các trung bình phiên phải khớp trong 0,1 %
REPO = Path(__file__).resolve().parents[3]


class EnergyError(ValueError):
    """Bộ chu kỳ sai, thiếu ô, hoặc không phải bộ đã dựng LUT: không được chạy."""


def need(ok: bool, message: str) -> None:
    if not ok:
        raise EnergyError(message)


def pooled(sessions: dict[str, list[float] | float]) -> float:
    """Luật gộp phiên (§17.1): trung bình của các trung bình phiên."""
    means = [float(np.mean(v)) for v in sessions.values()]
    return sum(means) / len(means)


def part(cell: dict, what: str) -> dict[str, list[float]]:
    """Các phiên của một ô có đo đại lượng `what`."""
    return {s: v[what] for s, v in cell.items() if what in v}


def draws(seed: int, name: str, n0: int, n1: int, k: int) -> np.ndarray:
    """⌊k·u_n⌋ với u_n = hash_uniform(seed, name, n), n0 ≤ n < n1: chu kỳ của nhịp n không phụ thuộc thứ tự gọi."""
    with np.errstate(over="ignore"):
        z = (np.arange(n0, n1, dtype=np.uint64) * np.uint64(GOLDEN) ^ np.uint64(stream_seed(seed, name))) + np.uint64(GOLDEN)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        z = z ^ (z >> np.uint64(31))
    return ((z >> np.uint64(11)).astype(np.float64) * (1.0 / (1 << 53)) * k).astype(np.int64)


class Cycles:
    """Nội dung file: `cells["a|c"][phiên]` = {"E_dev": [...], "C": [...]} (cùng chỉ số là cùng chu kỳ), `E_enc[a][phiên]`, và
    `P`, `E_sw`, `E_link` theo phiên."""

    def __init__(self, doc: dict, sha256: str = "", path: Path | None = None):
        need(doc.get("schema") == SCHEMA, "sai schema của bộ chu kỳ")
        low = lambda d, key=str.lower: {key(k): v for k, v in d.items()}      # noqa: E731
        doc = {**doc, "P": low(doc["P"]), "E_sw": low(doc["E_sw"]), "cells": low(doc["cells"], lambda k: "|".join((k.split("|")[0], k.split("|")[1].lower())))}
        self.doc, self.sha256, self.path = doc, sha256, path                  # tên trạng thái radio viết thường như `radio_id` của I3 (`L9` của H5 → `l9`)
        self.name, self.cells = doc["name"], doc["cells"]
        for key, cell in self.cells.items():
            need(bool(cell) and all(len(v["E_dev"]) > 0 and len(v.get("C", v["E_dev"])) == len(v["E_dev"]) for v in cell.values()), f"ô {key}: phiên rỗng hoặc lệch số chu kỳ")

    @classmethod
    def load(cls, path: str | Path) -> Cycles:
        data = Path(path).read_bytes().replace(b"\r\n", b"\n")
        return cls(json.loads(data), hashlib.sha256(data).hexdigest(), Path(path))

    # ------------------------------------------------------------------ ô nào cho chu kỳ của (a, c)
    def source(self, model: Model, a: str, c: str, what: str) -> str:
        """Ô có chu kỳ dùng cho đại lượng `what` ("E_dev" hoặc "C") của cấu hình (a, c): chính nó; không có thì `base` cùng hành động; hành động
        chưa đo (rice, s0c) thì của s0 raw. Ở `off` chỉ nhận chu kỳ đo lúc radio tắt."""
        same = [a] if model.actions[a].payload not in ("rice", "s0c") else [a, "s0-raw"]
        for rad in ([c] if c in ("off", "base") else [c, "base"]):
            for x in same:
                if any(what in v for v in self.cells.get(f"{x}|{rad}", {}).values()):
                    return f"{x}|{rad}"
        raise EnergyError(f"không có chu kỳ {what} cho {a} ở {c}")

    def check(self, model: Model, actions=None) -> None:
        """LUT phải là giá trị gộp của chính bộ này, và mọi cấu hình dùng được phải có chu kỳ."""
        def same(what: str, lut: float, sessions: dict) -> None:
            got = pooled(sessions)
            need(abs(got - lut) <= TOL * max(abs(lut), 1e-9), f"{what}: LUT {lut:.6g}, gộp phiên {got:.6g}; LUT không dựng từ bộ chu kỳ này")
        acts = [a for a in model.actions if actions is None or a in actions]
        for key, cell in self.cells.items():
            a, c = key.split("|")
            if a in acts and c in model.radios:
                for metric, what in (("E_dev_uJ", "E_dev"), ("E_comm_uJ", "C")):
                    if model.has(metric, a, c) and part(cell, what):
                        same(f"{what}({key})", model.get(metric, a, c), part(cell, what))
        for metric, name, rows in (("P_conn_mW", "P", self.doc["P"]), ("E_sw_uJ", "E_sw", self.doc["E_sw"])):
            for c, rad in model.radios.items():
                if name == "P" and c == "off":
                    metric_c = "P_off_mW"
                else:
                    metric_c = metric
                need(c in rows, f"thiếu {name} theo phiên ở {c}")
                same(f"{name}({c})", model.get(metric_c, None, c), rows[c])
        same("E_link", model.E_link(), self.doc["E_link"])
        for a in acts:
            if model.E_enc(a):
                need(a in self.doc["E_enc"], f"thiếu E_enc theo phiên của {a}")
                same(f"E_enc({a})", model.E_enc(a), self.doc["E_enc"][a])
            for c in model.radios:
                if model.usable(a, c):
                    self.source(model, a, c, "E_dev")
                    if model.actions[a].sends_data:
                        self.source(model, a, c, "C")


class SeedEnergy:
    """Năng lượng thật của một seed. Các hàm theo nhịp trả PHẦN LỆCH so với LUT, vì `Sim` đã có sẵn giá trị LUT."""

    def __init__(self, cycles: Cycles, model: Model, seed: int, t_ctrl: float = 0.0):
        self.cy, self.m, self.seed, self.t_ctrl = cycles, model, seed, t_ctrl
        self.sessions: dict[str, str] = {}
        self._flat: dict[str, float] = {}
        self._cell: dict[tuple, tuple] = {}
        self._win: dict[tuple, list] = {}
        self._comm: dict[tuple, list] = {}

    def _assign(self, config: str, sessions: dict) -> str:
        """Phiên đo của một cấu hình ở seed này (rút đều, luồng riêng của cấu hình)."""
        if config not in self.sessions:
            ids = sorted(sessions)
            self.sessions[config] = ids[Stream(self.seed, f"session:{config}").below(len(ids))]
        return self.sessions[config]

    # ------------------------------------------------------------------ không theo nhịp
    def _shift(self, config: str, sessions: dict) -> float:
        v = self._flat.get(config)
        if v is None:
            v = self._flat[config] = float(np.mean(sessions[self._assign(config, sessions)])) - pooled(sessions)
        return v

    def P(self, c: str) -> float:
        return self.m.P_base(c) + self._shift(f"P|{c}", self.cy.doc["P"][c])

    def E_sw(self, c: str) -> float:
        return self.m.E_sw(c) + self._shift(f"E_sw|{c}", self.cy.doc["E_sw"][c])

    def E_link(self) -> float:
        return self.m.E_link() + self._shift("E_link", self.cy.doc["E_link"])

    # ------------------------------------------------------------------ theo nhịp
    def _cycle_dev(self, config: str, what: str, xs: dict, n0: int, n1: int) -> np.ndarray:
        """Chu kỳ được rút cho nhịp n0…n1−1 trừ giá trị gộp. E_dev và C của cùng cấu hình dùng cùng một chu kỳ."""
        key = (config, what)
        v = self._cell.get(key)
        if v is None:
            v = self._cell[key] = np.asarray(xs[self._assign(config, xs)], dtype=float) - pooled(xs)
        return v[draws(self.seed, f"cycle:{config}", n0, n1, len(v))]

    def _grow(self, store: dict, key: tuple, n: int, make) -> list:
        old = store.setdefault(key, [])
        if n >= len(old):
            n1 = max(n + 1, 2 * len(old), 4096)
            old.extend(make(len(old), n1).tolist())
        return old

    def _win_part(self, a: str, c: str):
        cells, act = self.cy.cells, self.m.actions[a]
        cell = part(cells[self.cy.source(self.m, a, c, "E_dev")], "E_dev")
        t_win = self.t_ctrl + self.m.t_dev(a) + self.m.t_enc(a)
        flat = (self.P(c) - self.m.P_base(c)) * t_win          # cửa sổ tính trên nền thật
        enc = self.cy.doc["E_enc"].get(a) if act.payload in ("rice", "s0c") and self.m.E_enc(a) else None

        def make(n0, n1):
            out = self._cycle_dev(f"{a}|{c}", "E_dev", cell, n0, n1) - flat
            return out if enc is None else out + self._cycle_dev(f"E_enc|{a}", "E_enc", enc, n0, n1)
        return make

    def win(self, a: str, c: str, n: int) -> float:
        """Phần lệch của cửa sổ thiết bị (E_dev + E_enc trên nền) ở nhịp n; c = "off" khi radio tắt hoặc đang kết nối lại."""
        v = self._win.get((a, c))
        if v is None or n >= len(v):
            v = self._grow(self._win, (a, c), n, self._win_part(a, c))
        return v[n]

    def _comm_part(self, a: str, c: str):
        src, dev = (self.cy.source(self.m, a, c, w) for w in ("C", "E_dev"))
        xs, ys = part(self.cy.cells[src], "C"), part(self.cy.cells[dev], "E_dev")
        config = f"{a}|{c}" if src == dev and xs.keys() == ys.keys() else f"C|{a}|{c}"      # khác phép đo thì rút phiên riêng
        return lambda n0, n1: self._cycle_dev(config, "C", xs, n0, n1)

    def comm(self, a: str, c: str, n: int) -> float:
        """Phần lệch của C(a, c) ở nhịp n (lượt gom: nhịp đầu của lượt)."""
        v = self._comm.get((a, c))
        if v is None or n >= len(v):
            v = self._grow(self._comm, (a, c), n, self._comm_part(a, c))
        return v[n]

    def array(self, kind: str, a: str, c: str, n: int) -> np.ndarray:
        """n phần lệch đầu tiên, cho bảng của Oracle."""
        if n == 0:
            return np.zeros(0)
        (self.win if kind == "win" else self.comm)(a, c, n - 1)
        return np.asarray((self._win if kind == "win" else self._comm)[a, c][:n])
