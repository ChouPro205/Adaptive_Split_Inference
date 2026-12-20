"""Prepare the locked Package A heads and I1 inputs on the PC."""
import argparse
import csv
from pathlib import Path
import shutil
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from edge.quantize_tail import CUTS, SHAPES, PACKAGE_A, load_full_model, split_modules
from ml.src.quantization import quantize_per_channel, to_ncl
from package_a_board import read, save, seal, sha

MANIFEST = ROOT / "ml/manifests/mitdb-ds1ds2-m1-v3-r2/processed-manifest.json"
DATASETS = {"val": ("val", 9523), "ds2": ("test_aux22", 49687)}


def prepare(args):
    prefix, count = DATASETS[args.mode]
    x_path = args.inputs / f"{prefix}_X.npy"
    meta_path = args.inputs / f"{prefix}_metadata.csv"
    input_hashes = {}
    for path in (x_path, meta_path):
        entry = read(MANIFEST)["artifacts"][path.name]
        input_hashes[path.name] = sha(path)
        if input_hashes[path.name] != entry["sha256"] or path.stat().st_size != entry["bytes"]:
            raise ValueError(f"Input differs from the locked manifest: {path}")
    x = np.load(x_path, mmap_mode="r", allow_pickle=False)
    if x.shape != (count, 360) or x.dtype != np.dtype("<f4"):
        raise ValueError(f"Unexpected input shape or dtype: {x.shape}, {x.dtype}")
    with meta_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    keys = {(r["record_id"], r["r_peak_sample"]) for r in rows}
    if len(rows) != count or len(keys) != count or any(not 0 <= int(r["class_index"]) < 5 for r in rows):
        raise ValueError("Invalid sample identifiers or labels")
    torch.set_num_threads(1)
    model = load_full_model(args.checkpoint, profile=PACKAGE_A)
    head, _ = split_modules(model, 9)

    args.output.mkdir()
    shutil.copyfile(meta_path, args.output / meta_path.name)
    arrays = {}
    for split, shape in SHAPES.items():
        channels = shape[1]
        length = shape[2] if len(shape) == 3 else 1
        arrays[split] = (
            np.lib.format.open_memmap(args.output / f"q_s{split}.npy", "w+", "i1", (count, channels, length)),
            np.lib.format.open_memmap(args.output / f"scale_s{split}.npy", "w+", "<f2", (count, channels)),
        )
    with torch.inference_mode():
        for start in range(0, count, 128):
            stop = min(start + 128, count)
            values = torch.from_numpy(x[start:stop, None, :].copy())
            for split, (q, scale) in arrays.items():
                if split:
                    for layer in head[CUTS[split - 1]:CUTS[split]]:
                        values = layer(values)
                q[start:stop], scale[start:stop] = quantize_per_channel(to_ncl(values.numpy(), split))
    for q, scale in arrays.values():
        q.flush()
        scale.flush()
    save(args.output / "prepared.json", {
        "mode": args.mode, "rows": count, "metadata": meta_path.name,
        "inputs": input_hashes, "manifest_sha256": sha(MANIFEST),
        "checkpoint_sha256": sha(args.checkpoint), "source_sha256": sha(__file__),
        "torch_version": str(torch.__version__), "numpy_version": np.__version__,
    })
    seal(args.output, "SHA256SUMS.txt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=DATASETS)
    for name in ("inputs", "checkpoint", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    prepare(parser.parse_args())
