"""Compressed-input baselines for the 96 x 96 image models of the per-layer cost table, version 2.

Criteria ml/configs/layer_cost_model_criteria_v2.json, changes.C2_compressed_input_baselines. The 100 COCO val2017 images
are the first 50 person and first 50 non-person rows of the MLPerf Tiny VWW performance index (mlcommons/tiny
benchmark/evaluation/datasets/vww01/y_labels.csv). They are downloaded once to a local folder outside Git; this script
checks the index SHA-256, selects the rows, resizes every image to 96 x 96 RGB as convert_vww.py does, encodes it as
PNG and as JPEG at quality 75 and 90, and writes the per-image sizes and SHA-256 of every source file to the repository.

    python -I -B ml/scripts/layer_cost_image_codecs_v2.py --images <folder with <id>.jpg> --index <y_labels.csv> \
        --output ml/results/layer-cost-v2/image-codecs [--check]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import PIL
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CRITERIA = ('ml/configs/layer_cost_model_criteria_v2.json', 'b55c07f110f782c511a6c891d2de12931e361de20487a0dff4b451f13c72c0e5')
INDEX_SHA = '3697ca57c48b23b21602ae9bdb32b1925407a1d41d79167cdfb365054cb9c33d'
PILLOW_VERSION = '12.3.0'
PER_LABEL = 50
SIZE = (96, 96)
ENCODERS = {'png': {'format': 'PNG', 'optimize': True},
            'jpeg75': {'format': 'JPEG', 'quality': 75, 'optimize': True},
            'jpeg90': {'format': 'JPEG', 'quality': 90, 'optimize': True}}


def need(ok, msg):
    if not ok:
        raise SystemExit(f'image codecs: {msg}')


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def select(index: Path, images: Path):
    """First PER_LABEL rows of each label in file order; a row whose image is missing is replaced by the next row of the
    same label (criteria C2.image_set.selection)."""
    data = index.read_bytes()
    need(sha(data) == INDEX_SHA, 'index file differs from the pinned SHA-256')
    rows = [line.split(',') for line in data.decode('utf-8').replace('\r', '').split('\n') if line]
    need(len(rows) == 1000 and all(len(r) == 3 and r[0].endswith('.bin') for r in rows), 'index layout differs')
    chosen, replaced = [], []
    for label in ('1', '0'):
        n = 0
        for name, _, lab in rows:
            if lab != label or n == PER_LABEL:
                continue
            cid = name[:-4]
            if (images/f'{cid}.jpg').is_file():
                chosen.append((int(label), cid))
                n += 1
            else:
                replaced.append(cid)
        need(n == PER_LABEL, f'fewer than {PER_LABEL} images with label {label}')
    return chosen, replaced


def encode(arr_img: Image.Image, spec) -> bytes:
    out = io.BytesIO()
    kw = {k: v for k, v in spec.items() if k != 'format'}
    arr_img.save(out, format=spec['format'], **kw)
    return out.getvalue()


def build(images: Path, index: Path):
    need(PIL.__version__ == PILLOW_VERSION, f'Pillow {PIL.__version__} differs from the declared {PILLOW_VERSION}')
    crit = ROOT/CRITERIA[0]
    need(sha(crit.read_bytes()) == CRITERIA[1], 'criteria file differs from the pinned SHA-256')
    chosen, replaced = select(index, images)
    table = []
    for label, cid in chosen:
        src = (images/f'{cid}.jpg').read_bytes()
        with Image.open(io.BytesIO(src)) as im:
            need(im.format == 'JPEG', f'{cid} is not a JPEG file')
            small = im.convert('RGB').resize(SIZE)
        raw = np.asarray(small, dtype=np.uint8)
        need(raw.shape == (96, 96, 3), f'{cid} resized shape differs')
        row = {'label': label, 'coco_id': cid, 'source_sha256': sha(src), 'source_B': len(src), 'raw_sha256': sha(raw.tobytes())}
        for name, spec in ENCODERS.items():
            row[f'{name}_B'] = len(encode(small, spec))
        table.append(row)
    stats = {}
    for name in ENCODERS:
        b = np.array([r[f'{name}_B'] for r in table], dtype=np.float64)
        stats[name] = {'mean_B': float(b.mean()), 'p95_B': float(np.percentile(b, 95, method='linear')),
                       'min_B': int(b.min()), 'max_B': int(b.max())}
    headline = min(stats, key=lambda k: stats[k]['mean_B'])
    summary = {'type': 'LAYER_COST_V2_IMAGE_CODECS', 'prepared_by': 'SV3', 'date': '2026-12-01',
               'criteria': {'path': CRITERIA[0], 'sha256': CRITERIA[1]},
               'index': {'repository': 'mlcommons/tiny', 'path': 'benchmark/evaluation/datasets/vww01/y_labels.csv',
                         'commit': '6dff252349fcdcca762fd1aa0d1c47319d37d6f3', 'sha256': INDEX_SHA},
               'source_url': 'http://images.cocodataset.org/val2017/<coco_id>.jpg', 'images': len(table),
               'per_label': PER_LABEL, 'replaced_rows': replaced, 'pillow': PIL.__version__,
               'preprocessing': "Image.open, convert('RGB'), resize((96, 96)) with the default filter",
               'encoders': ENCODERS, 'raw_input_B': 96*96*3, 'stats': stats,
               'headline_encoder': headline,
               'notes': ['Payload = encoded file length, no FP16 scale', 'Encoding energy and time on the device are set to 0 in the table',
                         'Model accuracy on decoded images is not measured; assumed unchanged']}
    return table, summary


def to_csv(rows):
    out = io.StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--images', type=Path, required=True)
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--check', action='store_true')
    a = p.parse_args()
    table, summary = build(a.images, a.index)
    files = {'image_codecs.csv': to_csv(table), 'image_codecs.json': json.dumps(summary, indent=1) + '\n'}
    blobs = {k: v.encode('utf-8') for k, v in files.items()}
    blobs['SHA256SUMS.txt'] = ''.join(f'{sha(b)} *{k}\n' for k, b in blobs.items()).encode('utf-8')
    out = a.output if a.output.is_absolute() else ROOT/a.output
    if a.check:
        bad = [k for k, b in blobs.items() if not (out/k).is_file() or (out/k).read_bytes() != b]
        need(not bad, f'differs from regenerated content: {", ".join(bad)}')
        print('image codecs check OK')
        return
    out.mkdir(parents=True, exist_ok=True)
    for k, b in blobs.items():
        (out/k).write_bytes(b)
    s = summary['stats']
    print('written', len(table), 'images;', ', '.join(f"{k} mean {v['mean_B']:.0f} B p95 {v['p95_B']:.0f} B" for k, v in s.items()))


if __name__ == '__main__':
    sys.exit(main())
