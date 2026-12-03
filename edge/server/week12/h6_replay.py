"""Run H6 frame replay on KV260 with the authenticated Package A runtime."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from functools import partial
import platform
from pathlib import Path
import struct
import subprocess
import sys
from time import monotonic_ns

import numpy as np

from package_a_board import CacheBackend, i1, read, save, seal, sha, verify_models

CODECS = ('s0c_v1', 's1f_v1')
CODEC_MANIFEST_HASHES = (
    '8b73d1eee6428d2b97bb96995d38c3a8b46c9d7e5db356433970b04a0e1bf317',
    'eb975455df4c0127c0f69fb3ca85ada08f29ab8d3f6f74fce324a8c132ac75fb',
)
PATHS = ('S0c', 'S1')
FIELDS = ('path', 'dataset', 'sample_id', 'record_id', 'r_peak_sample',
          'request_id', 'payload_sha256', 'decoded_sha256', 'model_sha256', 'q', 'status',
          'eligible', 'response_cache_hit', 'rx_ns', 'decode_start_ns',
          'decode_end_ns', 'tail_start_ns', 'tail_end_ns', 'label_ns',
          'decode_ms', 'tail_ms', 'native_tail_ms', 'total_ms',
          'overhead_ms', 'label', 'logits', 'error')


class Codecs:
    def __init__(self, refs, profile):
        for name, expected in zip(CODECS, CODEC_MANIFEST_HASHES):
            folder = refs / name
            if sha(folder/'SHA256SUMS.txt') != expected:
                raise ValueError(f'Unexpected codec manifest: {name}')
            subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS.txt'],cwd=folder,check=True)
            sys.path.insert(0, str(folder))
        # The board NumPy uses the older name for this same FP16 limit.
        if not hasattr(np.finfo(np.float16), 'smallest_normal'):
            np.finfo.smallest_normal = property(lambda info: info.tiny)
        import s0c_v1_ref
        import s1f_v1_ref
        self.s0 = s0c_v1_ref
        self.s1 = s1f_v1_ref
        self.refs = refs
        self.basis, self.center = self.s1.load_constants(refs / 's1f_v1/s1f_v1_constants.json')
        self.profile = profile

    def golden(self, split):
        name = CODECS[split]
        prefix = self.refs/name/(name+'_golden20')
        beats = read(prefix.with_suffix('.json'))['beats']
        with np.load(prefix.with_suffix('.npz'), allow_pickle=False) as arrays:
            for i, beat in enumerate(beats):
                payload = beat['payload_hex' if split else 'body_hex']
                scale = beat['scales_float32_le_hex_for_I1'] if split else np.frombuffer(
                    bytes.fromhex(beat['scale_fp16_le_hex']), '<f2').astype('<f4').tobytes().hex()
                inputs = dict(dataset='golden20', sample_id=f'golden_{i:02}', record_id=beat['record_id'],
                              r_peak_sample=beat['r_peak_sample'], body_hex=payload, scale_hex=scale)
                tensors = self.decode(split, self.frame(split, inputs, i+1))
                np.testing.assert_array_equal(tensors[0], arrays['dequantized_latent' if split else 'dequantized_v46'][i])
                np.testing.assert_allclose(tensors[-1], arrays['tail_input_16x360' if split else 'reconstructed_x360'][i],
                                           atol=1e-6, rtol=0)
                yield inputs

    def metadata(self, split, scales):
        channels, length = ((1, 46), (2, 23))[split]
        data = bytearray(struct.pack('<I', self.profile) +
                         i1.tensor_metadata(272+split, channels, length, scales))
        data[11] = int(split == 0)
        return data

    def frame(self, split, sample, rid):
        scales = np.frombuffer(bytes.fromhex(sample['scale_hex']), '<f4')
        return i1.frame(i1.MSG_REQUEST, 0, rid, self.metadata(split, scales), b'',
                        bytes.fromhex(sample['body_hex']))

    def decode(self, split, packet):
        header = i1.parse_envelope(packet, 6380)
        channels = split+1
        end = 64+8*channels
        scales = np.frombuffer(packet, '<f4', count=channels, offset=64)
        if (header.flags or header.message_type != i1.MSG_REQUEST or header.nonce_length
            or header.metadata_length != end-32 or packet[32:end] != self.metadata(split, scales)
            or not np.array_equal(scales.astype('<f2').astype('<f4'), scales)):
            raise ValueError('Unexpected H2 draft envelope')
        if split == 0:
            return self.s0.decode(packet[end:-4], np.float16(scales[0]))
        return self.s1.decode(packet[end:-4], scales, self.basis, self.center)


def replay(worker, codecs, split, sample, rid, model_hash, eligible):
    packet = codecs.frame(split, sample, rid)
    row = {key: sample[key] for key in ('dataset','sample_id','record_id','r_peak_sample')}
    row.update(path=PATHS[split], request_id=rid, q=0, eligible=0,
               response_cache_hit=False, model_sha256=model_hash,
               payload_sha256=sha256(packet[32:-4]).hexdigest())
    row['rx_ns'] = monotonic_ns()  # Complete offline frame handed to the decoder.
    try:
        row['decode_start_ns'] = monotonic_ns()
        values = codecs.decode(split, packet)[-1]
        row['decode_end_ns'] = monotonic_ns()
        row['tail_start_ns'] = monotonic_ns()
        result = worker.infer(split, values)
        row['tail_end_ns'] = monotonic_ns()
        label = int(np.argmax(result['logits']))
        row['label_ns'] = monotonic_ns()
        decode = (row['decode_end_ns'] - row['decode_start_ns']) / 1e6
        tail = (row['tail_end_ns'] - row['tail_start_ns']) / 1e6
        total = (row['label_ns'] - row['rx_ns']) / 1e6
        row.update(status='OK', eligible=eligible, decode_ms=decode, tail_ms=tail,
                   native_tail_ms=result['tail_ms'], total_ms=total, overhead_ms=total-decode-tail,
                   label=label, logits=result['logits'],
                   decoded_sha256=sha256(np.asarray(values, dtype='<f4').tobytes()).hexdigest())
    except Exception as error:
        row.update(status='ERROR', error=str(error))
    return row


def run(a):
    if platform.machine() != 'aarch64':
        raise RuntimeError('Run H6 DPU replay on KV260')
    deploy = a.runtime / 'deploy'
    config = read(deploy/'backend.json')
    check = partial(verify_models, config=config)
    hashes = check(deploy)
    registry = a.runtime/'source/contracts/sv3_week5_approved_registry_v2.json'
    codecs = Codecs(a.refs, read(registry)['model_profile_id'])
    cpu = Path(read(a.session/'d2_environment.json')['cpu_ops'])
    a.output.mkdir()
    rid = 0
    status = 'FAIL'
    worker = None
    try:
        worker = CacheBackend(a.session/'build/asi-cache-worker', deploy, cpu, deploy/'backend.json',
                              a.output/'worker.log', verify_models=check)
        save(a.output/'run.json', dict(scope='KV260 full H2 draft frame replay, no BLE, no background queue',
            mode=a.mode, repeats_per_path=a.count, warmups_per_path=20, backend=worker.metadata,
            source_sha256=sha(__file__), samples_sha256=sha(a.samples) if a.samples else None,
            tail_boundary='host timestamps around worker.infer, including selection and IPC',
            native_tail_boundary='native inference reported by worker, excluding IPC and selection'))
        with (a.output/'requests.csv').open('x',newline='') as stream, (a.output/'warmup.csv').open('x',newline='') as warm:
            output, warmup = [csv.DictWriter(file, fieldnames=FIELDS) for file in (stream,warm)]
            for writer in (output,warmup):
                writer.writeheader()
            for split in range(2):
                golden = list(codecs.golden(split))
                if len(golden) != 20:
                    raise ValueError('Expected 20 signed reference vectors')
                if a.mode == 'timing':
                    samples = [golden[i % len(golden)] for i in range(a.count)]
                else:
                    samples = read(a.samples)[PATHS[split]]
                for writer, file, cases in ((warmup,warm,golden),(output,stream,samples)):
                    for sample in cases:
                        rid += 1
                        row = replay(worker, codecs, split, sample, rid, hashes[str(split)],
                                     int(a.mode == 'timing' and writer is output))
                        writer.writerow(row)
                        file.flush()
                        if row['status'] != 'OK':
                            raise RuntimeError(row['error'])
                print(f'{PATHS[split]} {len(samples)} measured/compared',flush=True)
        status = 'PASS_EXECUTION'
    finally:
        if worker:
            worker.close()
        rc = worker.transport.process.returncode if worker else None
        save(a.output/'status.json', dict(status=status if rc == 0 else 'FAIL', worker_exit=rc))
        seal(a.output,'SHA256SUMS')
    if rc != 0:
        raise RuntimeError(f'Worker exit {rc}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('timing','labels'))
    for name in ('refs','runtime','session','output'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--count',type=int,default=200)
    parser.add_argument('--samples',type=Path)
    args = parser.parse_args()
    if args.count < 200 or (args.mode == 'labels') != bool(args.samples):
        parser.error('Timing needs at least 200 requests per path; labels needs --samples')
    run(args)
