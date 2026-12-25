"""Đọc trace thật theo một bộ trace đã khóa (protocol §9, v2.1 §3.5, v2.3 §3.5).

Bộ trace là file JSON `g5-trace-set/1` do `make_trace_set.py` ghi: danh sách file kèm SHA-256, bản ghi nào thuộc dev, bản ghi nào thuộc
eval. Lúc đọc, file nào khác SHA thì dừng. Seed dev 1–10 chỉ thấy phần dev, seed eval 101–130 chỉ thấy phần eval, seed khác bị từ chối.

 - Nhịp: cột `record_id`, `r_peak_sample` của danh sách nhịp sau bộ lọc M1 v4. Chỉ dùng thời điểm; cột nhãn có trong file không được đọc.
   Các bản ghi nối theo hoán vị của seed, bản ghi sau dời đi đúng tổng độ dài các bản ghi đứng trước.
 - Tải: `trace.csv` (`t_arrival_ms`, `job_id`, `service_ms_nominal`) và `manifest.json` của SV2, một thư mục cho mỗi (kịch bản, seed).
 - Kênh (K2): CSV ô 100 ms (`t_ms`, `goodput_B`, `rssi_dbm`), chia cho trung bình của trace đứng yên 1 m cùng phiên, lặp cho đủ H + 60 s.
"""
from __future__ import annotations

import array
import bisect
import csv
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from .rng import Stream
from .traces import BeatTrace, ChannelTrace, LoadTrace

SCHEMA = "g5-trace-set/1"
REPO = Path(__file__).resolve().parents[3]
FS_HZ = 360
RECORD_SAMPLES = 650_000                  # cả 48 bản ghi MITDB (§9, D7-15)
SPLIT_SEED = 20261113                     # chia 11/11 bản ghi DS1 ở G5-early (§9)
SPLIT_STREAM = "ds1-split"
TAIL_MS = 60_000.0                        # tải và kênh phải phủ H + 60 s (v2.1 §3.5)
SLOT_MS = 100.0
LOAD_OF_PHI = {0.2: "K1", 0.1: "K3-phi0.10", 0.35: "K3-phi0.35", 0.0: "light", 0.5: "S11-phi0.50"}      # tên thư mục của SV2 theo φ
LOAD_OPTIONAL = {0.5}                     # chỉ dùng cho dải độ nhạy φ ở §11: thiếu thì vẫn lập được bộ trace, nhưng ô đó bị từ chối
LOAD_FIELDS = ["t_arrival_ms", "job_id", "service_ms_nominal"]
CHANNEL_FIELDS = ["t_ms", "goodput_B", "rssi_dbm"]


class TraceError(ValueError):
    """Trace thiếu, sai SHA hoặc sai định dạng: không được chạy."""


def need(ok: bool, message: str) -> None:
    if not ok:
        raise TraceError(message)


def split_records(records: list[int]) -> tuple[list[int], list[int]]:
    """(dev, eval) của G5-early: sắp tăng theo số bản ghi, trộn bằng luồng SPLIT_STREAM của SPLIT_SEED, nửa đầu là dev."""
    out = Stream(SPLIT_SEED, SPLIT_STREAM).shuffle(sorted(records))
    half = len(out) // 2
    return sorted(out[:half]), sorted(out[half:])


def read_checked(path: Path, sha256: str) -> bytes:
    need(path.is_file(), f"không có file trace {path}")
    data = path.read_bytes()
    need(hashlib.sha256(data).hexdigest() == sha256, f"{path}: SHA-256 khác bộ trace")
    return data


def rows_of(data: bytes, name: str, fields: list[str], only: bool) -> tuple[list[int], list[list[str]]]:
    """(vị trí các cột cần đọc, các dòng). `only`: file phải có đúng các cột đó."""
    lines = csv.reader(data.decode("utf-8").splitlines())
    head = next(lines, [])
    need(head == fields if only else set(fields) <= set(head), f"{name}: cột {head}, cần {fields}")
    return [head.index(f) for f in fields], list(lines)


def read_beats(files: list[tuple[Path, str]]) -> dict[int, list[int]]:
    """Bản ghi → các mẫu đỉnh R, tăng dần."""
    out: dict[int, list[int]] = {}
    for path, sha in files:
        (i, j), rows = rows_of(read_checked(path, sha), str(path), ["record_id", "r_peak_sample"], only=False)
        for r in rows:
            out.setdefault(int(r[i]), []).append(int(r[j]))
    for rec, xs in out.items():
        need(all(a < b for a, b in zip(xs, xs[1:])) and 0 <= xs[0] and xs[-1] < RECORD_SAMPLES, f"bản ghi {rec}: thời điểm nhịp không tăng hoặc ra ngoài bản ghi")
    return out


def read_load(folder: Path, trace_sha: str, scenario: str, seed: int, horizon_ms: float | None) -> LoadTrace:
    """Một trace tải của SV2. horizon_ms = None: lấy cả trace (K5 lặp theo độ dài của nó)."""
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8")) if (folder / "manifest.json").is_file() else {}
    group = "dev" if seed <= 10 else "eval"
    need((m.get("scenario"), m.get("seed"), m.get("seed_group"), m.get("trace_sha256")) == (scenario, seed, group, trace_sha),
         f"{folder}: manifest không khớp ({scenario}, seed {seed}, {group})")
    need(m["duration_ms"] >= (horizon_ms or 0.0), f"{folder}: trace dài {m['duration_ms']} ms, cần {horizon_ms} ms (v2.1 §3.5)")
    _, rows = rows_of(read_checked(folder / "trace.csv", trace_sha), str(folder), LOAD_FIELDS, only=True)
    t, v = array.array("d", (float(r[0]) for r in rows)), array.array("d", (float(r[2]) for r in rows))
    need(len(t) > 0 and all(a < b for a, b in zip(t, t[1:])) and t[0] >= 0 and t[-1] < m["duration_ms"], f"{folder}: thời điểm đến không tăng hoặc ra ngoài trace")
    need(min(v) > 0 and math.isfinite(max(v)), f"{folder}: thời gian phục vụ không hợp lệ")
    if horizon_ms is not None:
        k = bisect.bisect_left(t, horizon_ms)
        t, v = t[:k], v[:k]
    return LoadTrace(t, v, f"sv2-{scenario}", float(m["duration_ms"]))


def goodput(data: bytes, name: str) -> list[float]:
    (i, j, _), rows = rows_of(data, name, CHANNEL_FIELDS, only=True)
    need(rows and all(abs(float(r[i]) - k * SLOT_MS) < 1e-6 for k, r in enumerate(rows)), f"{name}: ô không liền nhau 100 ms từ 0")
    out = [float(r[j]) for r in rows]
    need(min(out) >= 0, f"{name}: goodput âm")
    return out


@dataclass
class TraceSet:
    path: Path
    sha256: str
    doc: dict
    root: Path = REPO
    _beats: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> TraceSet:
        path = Path(path)
        data = path.read_bytes().replace(b"\r\n", b"\n")
        doc = json.loads(data)
        need(doc.get("schema") == SCHEMA, f"{path}: sai schema")
        dev, ev = doc["beats"]["dev"], doc["beats"]["eval"]
        need(not set(dev["records"]) & set(ev["records"]), f"{path}: dev và eval chung bản ghi (§9)")
        if doc["name"] == "early":
            need((dev["records"], ev["records"]) == split_records(dev["records"] + ev["records"]), f"{path}: không đúng phép chia seed {SPLIT_SEED}")
        return cls(path, hashlib.sha256(data).hexdigest(), doc)

    @property
    def name(self) -> str:
        return self.doc["name"]

    @staticmethod
    def group(seed: int) -> str:
        need(1 <= seed <= 10 or 101 <= seed <= 130, f"seed {seed} không phải dev (1–10) hay eval (101–130)")
        return "dev" if seed <= 10 else "eval"

    # ------------------------------------------------------------------ nhịp
    def length_ms(self, seed: int) -> float:
        """H: tổng độ dài các bản ghi của lượt."""
        return len(self.doc["beats"][self.group(seed)]["records"]) * RECORD_SAMPLES * 1000.0 / FS_HZ

    def beats(self, seed: int, n: int = 0) -> BeatTrace:
        """Trace nhịp của seed; n > 0 chỉ lấy n nhịp đầu (thử mã)."""
        g = self.group(seed)
        src = self.doc["beats"][g]
        if g not in self._beats:
            data = read_beats([(self.root / f["path"], f["sha256"]) for f in src["files"]])
            need(set(src["records"]) <= set(data), f"{self.path}: thiếu bản ghi {sorted(set(src['records']) - set(data))}")
            self._beats[g] = {r: data[r] for r in src["records"]}
        order = Stream(seed, "records").shuffle(sorted(src["records"]))
        t = [(j * RECORD_SAMPLES + x) * 1000.0 / FS_HZ for j, r in enumerate(order) for x in self._beats[g][r]]
        return BeatTrace(t[:n] if n else t, None, f"mitdb-{self.name}-{g}", self.length_ms(seed))

    # ------------------------------------------------------------------ tải
    def load_trace(self, seed: int, phi: float, horizon_ms: float | None) -> LoadTrace:
        src, scenario = self.doc["load"], LOAD_OF_PHI.get(phi)
        need(src is not None, f"{self.path}: chưa có trace tải của SV2")
        key = f"{scenario}/{seed}"
        need(key in src["trace_sha256"], f"{self.path}: không có trace tải {key} (φ = {phi})")
        self.group(seed)
        return read_load(self.root / src["root"] / str(scenario) / str(seed), src["trace_sha256"][key], str(scenario), seed, horizon_ms)

    # ------------------------------------------------------------------ kênh K2
    def channel(self, seed: int, horizon_ms: float) -> ChannelTrace:
        """Trace "xa dần" của nhóm seed, bắt đầu ở một ô rút đều theo seed, lặp cho đủ horizon (v2.3 G5)."""
        src = self.doc["channel"]
        need(src is not None, f"{self.path}: chưa có trace kênh của SV2")
        f = src[self.group(seed)]
        read = lambda x: goodput(read_checked(self.root / x["path"], x["sha256"]), x["path"])      # noqa: E731
        still, away = read(f["still"]), read(f["away"])
        ref = math.fsum(still) / len(still)
        need(ref > 0, f"{f['still']['path']}: goodput trung bình bằng 0")
        g = [round(min(x / ref, 1.0), 2) for x in away]
        need(max(g) > 0, f"{f['away']['path']}: cả trace không có goodput")
        k, n = Stream(seed, "channel-start").below(len(g)), int(horizon_ms // SLOT_MS) + 1
        turn = g[k:] + g[:k]
        return ChannelTrace(SLOT_MS, (turn * (n // len(g) + 1))[:n], f"sv2-away x{n / len(g):.1f}")
