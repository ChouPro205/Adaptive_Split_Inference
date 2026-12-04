"""Prepare H6 inputs and labels from the codec references and checkpoint A on PC."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
from pathlib import Path
import sys

import numpy as np
import torch

from h6_replay import Codecs, PATHS, read, save, seal, sha

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'edge'))
sys.path.insert(0,str(ROOT/'ml/scripts'))
from model_profiles import CHECKPOINT_SHAS, PACKAGE_A, PACKAGES, PACKAGE_A_MODEL_SOURCE_SHA


def validation(raw, package, n_per_record, seed):
    from mitdb_ds1ds2_m1_v3 import load_record

    data = package/'data'
    manifest = read(data/'processed-manifest.json')
    norm = read(data/'normalization.json')
    with (data/'split.csv').open() as f:
        records = [row['record_id'] for row in csv.DictReader(f) if row['split'] == 'val']
    rng = np.random.default_rng(seed)
    xs, ys, selected = [], [], []
    for record in records:
        for extension in ('hea', 'dat', 'atr'):
            name = f'{record}.{extension}'
            if sha(raw/name) != manifest['raw_sha256'][name]:
                raise ValueError(f'Record file hash mismatch: {name}')
        x, y, meta, _ = load_record(raw,record)
        xs.append(((x-norm['mean'])/norm['std']).astype('<f4'))
        ys.append(y)
        for index in sorted(rng.choice(len(x),size=n_per_record,replace=False).tolist()):
            row = meta[index]
            selected.append(dict(dataset='ds1_val', sample_id=f'{record}:{row["r_peak_sample"]}',
                                 record_id=record, r_peak_sample=row['r_peak_sample'],
                                 validation_index=sum(map(len, xs[:-1]))+index))
    binding = read(ROOT/'ml/manifests/mitdb-baseline-grid-v4/plan-manifest.json')['binding']['data_files']
    x, y = np.concatenate(xs), np.concatenate(ys)
    for name, array in (('val_X.npy',x),('val_y.npy',y)):
        buf = io.BytesIO()
        np.save(buf,array,allow_pickle=False)
        if hashlib.sha256(buf.getvalue()).hexdigest() != binding[name]['sha256']:
            raise ValueError(f'Reconstructed DS1 does not match Package A validation: {name}')
    return selected, x[[row['validation_index'] for row in selected]], records, binding


def prepare(a):
    package = PACKAGES[PACKAGE_A]
    checkpoint = package/'model/checkpoint.pt'
    source = package/'model/mitdb_baseline_model.py'
    if sha(checkpoint) != CHECKPOINT_SHAS[PACKAGE_A] or sha(source) != PACKAGE_A_MODEL_SOURCE_SHA:
        raise ValueError('Checkpoint A or model source hash differs')
    sys.path.insert(0,str(source.parent))
    from mitdb_baseline_model import MitdbBaselineCNN

    a.output.mkdir()
    lock = dict(checkpoint_sha256=sha(checkpoint), torch=torch.__version__, numpy=np.__version__,
                execution='CPU FP32 eval', source_sha256=sha(__file__))
    if a.raw:
        selected, val, records, binding = validation(a.raw,package,a.per_record,a.seed)
        lock.update(seed=a.seed, per_record=a.per_record, records=records,
                    rule='sorted sample indexes after uniform draw without replacement within each record',
                    sample_index=selected, val_X=binding['val_X.npy'], val_y=binding['val_y.npy'])
    else:
        selected = []
    save(a.output/'selection.json',lock)
    registry = ROOT/'contracts/sv3_week5_approved_registry_v2.json'
    codecs = Codecs(a.refs,read(registry)['model_profile_id'])
    model = MitdbBaselineCNN()
    ckpt = torch.load(checkpoint,map_location='cpu',weights_only=True)
    model.load_state_dict(ckpt['state_dict'])
    model.eval()
    torch.set_num_threads(1)
    with torch.inference_mode():
        activation = model.features[:2](torch.from_numpy(val[:,None,:])).numpy() if selected else []
        paths = {}
        for split, name in enumerate(PATHS):
            rows = list(codecs.golden(split))
            for i, sample in enumerate(selected):
                if split == 0:
                    payload, scale, _ = codecs.s0.encode(val[i])
                else:
                    payload, scale, _, _ = codecs.s1.encode(activation[i],codecs.basis,codecs.center)
                rows.append(dict(sample,body_hex=payload.hex(),scale_hex=np.asarray(scale,dtype='<f4').tobytes().hex()))
            for i, row in enumerate(rows):
                packet = codecs.frame(split,row,i+1)
                tensor = np.ascontiguousarray(codecs.decode(split,packet)[-1],dtype='<f4')
                inp = torch.from_numpy(tensor.reshape(1,split*15+1,360))
                features = model.features if split == 0 else model.features[2:]
                logits = model.classifier(features(inp))[0].numpy()
                row.update(label_python=int(logits.argmax()), logits_python=logits.tolist(),
                           decoded_sha256=hashlib.sha256(tensor.tobytes()).hexdigest(),
                           payload_sha256=hashlib.sha256(packet[32:-4]).hexdigest())
            if split == 1:
                ref = codecs.refs/'s1f_v1/s1f_v1_golden20.json'
                if [row['label_python'] for row in rows[:20]] != [
                    beat['label_tail_s1_fp32_cpu'] for beat in read(ref)['beats']]:
                    raise ValueError('FP32 S1 golden labels differ from SV1 reference')
            paths[name] = rows
    save(a.output/'samples.json',paths)
    seal(a.output,'SHA256SUMS')
    print([(path,len(rows)) for path,rows in paths.items()])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('refs',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--raw',type=Path)
    parser.add_argument('--per-record',type=int,default=20)
    parser.add_argument('--seed',type=int,default=20261130)
    prepare(parser.parse_args())
