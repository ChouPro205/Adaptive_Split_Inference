"""Lập bộ trace thật cho G5 (protocol v2 §9, v2.1 §3.5, v2.3 §3.5): ghi SHA-256 của mọi file nguồn và phép chia dev/eval, không chép dữ liệu.

    python -B experiments/g5_sim/make_trace_set.py --out experiments/g5_sim/traces/early-r0.json
    ... --load-root experiments/g5_sim/data/load-40000s                 # trace tải của SV2 (thư mục first/ của generate.py)
    ... --still-dev <csv> --away-dev <csv> --still-eval <csv> --away-eval <csv>      # trace kênh K2; bỏ hai file eval thì dùng chung với dev

Mỗi lần có thêm trace thì ghi một file mới (r1, r2…), không sửa file cũ. Đường dẫn ghi tương đối từ gốc repo; `data/` không lên Git.
Chỉ lập G5-early. G5-final (dev 22 bản ghi DS1, eval = các dòng `test_main` của predictions.csv) thêm sau khi lượt DS2 riêng tư xong (§9).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from g5sim import tracefiles as tf  # noqa: E402
from g5sim.traces import lburst_load  # noqa: E402

BEATS = "ml/data/processed/mitdb-ds1ds2-m1-v3-r2"
MANIFEST = "ml/manifests/mitdb-ds1ds2-m1-v3-r2/processed-manifest.json"      # nguồn SHA đã commit của danh sách nhịp
DS1 = (101, 106, 108, 109, 112, 114, 115, 116, 118, 119, 122, 124, 201, 203, 205, 207, 208, 209, 215, 220, 223, 230)
SEEDS = (*range(1, 11), *range(101, 131))


def rel(path: Path) -> str:
    return Path(path).resolve().relative_to(tf.REPO).as_posix()


def ref(path: Path) -> dict:
    return {"path": rel(path), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def beats_part() -> dict:
    files = [ref(tf.REPO / BEATS / f"{s}_metadata.csv") for s in ("train", "val")]
    pinned = (tf.REPO / MANIFEST).read_text(encoding="utf-8")
    for f in files:
        tf.need(f["sha256"] in pinned, f"{f['path']}: SHA-256 không có trong {MANIFEST}")
    data = tf.read_beats([(tf.REPO / f["path"], f["sha256"]) for f in files])
    tf.need(tuple(sorted(data)) == DS1, f"danh sách nhịp không đúng 22 bản ghi DS1: {sorted(data)}")
    dev, ev = tf.split_records(list(DS1))
    return {"fs_hz": tf.FS_HZ, "record_samples": tf.RECORD_SAMPLES, "split_seed": tf.SPLIT_SEED, "split_stream": tf.SPLIT_STREAM,
            **{g: {"records": rs, "n_beats": sum(len(data[r]) for r in rs), "files": files} for g, rs in (("dev", dev), ("eval", ev))}}


def check_load(job: tuple) -> tuple[str, str, dict]:
    """Đọc trọn một trace tải và đối chiếu thời điểm đến với bộ sinh đã khóa của §9."""
    root, phi, seed, horizon = job
    scenario = tf.LOAD_OF_PHI[phi]
    folder = Path(root) / scenario / str(seed)
    sha = hashlib.sha256((folder / "trace.csv").read_bytes()).hexdigest()
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    tf.need(m["duration_ms"] >= horizon, f"{folder}: trace dài {m['duration_ms']} ms, cần {horizon:.0f} ms (v2.1 §3.5)")
    t = tf.read_load(folder, sha, scenario, seed, None).arrival_ms
    want = lburst_load(seed, m["duration_ms"], 1, phi=phi).arrival_ms
    # file ghi tới 10⁻⁶ ms; hàm log của máy khác có thể lệch bit cuối nên không so trùng tuyệt đối
    tf.need(len(t) == len(want) and all(abs(a - b) < 1e-5 for a, b in zip(t, want)), f"{folder}: thời điểm đến khác bộ sinh của §9")
    return f"{scenario}/{seed}", sha, {k: m[k] for k in ("duration_ms", "generator_sha256", "source_sha256", "service_samples")}


def load_part(root: Path, horizon: float, workers: int) -> dict:
    phis = [phi for phi, name in tf.LOAD_OF_PHI.items() if phi not in tf.LOAD_OPTIONAL or (Path(root) / name).is_dir()]
    jobs = [(str(root), phi, s, horizon) for phi in phis for s in SEEDS]
    if workers:
        with ProcessPoolExecutor(workers) as ex:
            rows = list(ex.map(check_load, jobs))
    else:
        rows = [check_load(j) for j in jobs]
    tf.need(all(m == rows[0][2] for _, _, m in rows), f"{root}: các trace không cùng độ dài, cùng bộ sinh, cùng mẫu t_svc")
    return {"root": rel(root), **rows[0][2], "trace_sha256": {k: sha for k, sha, _ in rows}}


def channel_part(a) -> dict:
    dev = {"still": ref(a.still_dev), "away": ref(a.away_dev)}
    shared = a.away_eval is None
    return {"shared": shared, "dev": dev, "eval": dev if shared else {"still": ref(a.still_eval), "away": ref(a.away_eval)}}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--load-root", type=Path)
    for name in ("still-dev", "away-dev", "still-eval", "away-eval"):
        ap.add_argument(f"--{name}", type=Path)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv)
    try:
        tf.need(not a.out.exists(), f"đã có {a.out}: ghi file mới, không sửa bộ trace cũ")
        tf.need((a.still_dev is None) == (a.away_dev is None) and (a.still_eval is None) == (a.away_eval is None)
                and (a.away_eval is None or a.away_dev is not None), "trace kênh phải đi theo cặp (đứng yên 1 m, xa dần) của cùng phiên")
        beats = beats_part()
        horizon = max(len(beats[g]["records"]) for g in ("dev", "eval")) * tf.RECORD_SAMPLES * 1000.0 / tf.FS_HZ + tf.TAIL_MS
        doc = {"schema": tf.SCHEMA, "name": "early", "beats": beats,
               "load": load_part(a.load_root, horizon, a.workers) if a.load_root else None,
               "channel": channel_part(a) if a.away_dev else None}
        text = json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8", newline="\n")
        ts = tf.TraceSet.load(a.out)
        if doc["channel"]:
            for seed in (1, 101):
                ts.channel(seed, horizon)
    except tf.TraceError as e:
        print(f"TỪ CHỐI: {e}")
        return 2
    for g, seed in (("dev", 1), ("eval", 101)):
        print(f"{g}: {beats[g]['records']}, {beats[g]['n_beats']} nhịp, H = {ts.length_ms(seed) / 1000.0:.1f} s")
    print(f"tải: {'chưa có' if doc['load'] is None else len(doc['load']['trace_sha256'])}; kênh: {'chưa có' if doc['channel'] is None else 'dùng chung dev/eval' if doc['channel']['shared'] else 'dev và eval riêng'}")
    have = {k.split("/")[0] for k in doc["load"]["trace_sha256"]} if doc["load"] else set()
    if doc["load"] and set(tf.LOAD_OF_PHI.values()) - have:
        print(f"THIẾU tải {sorted(set(tf.LOAD_OF_PHI.values()) - have)}: dòng độ nhạy φ tương ứng ở §11 chưa chạy được")
    print(f"ghi {a.out} (sha256 {ts.sha256})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
