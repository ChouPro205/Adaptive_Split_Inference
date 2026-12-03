"""Replay verified codec payloads through the persistent Package A worker on KV260."""
import csv
import json
import struct
import sys
from functools import partial
from pathlib import Path
from time import monotonic_ns

import numpy as np

from package_a_board import CacheBackend, read, save, seal, i1, verify_models


def run(refs, runtime, session, output):
    for codec in ('s0c_v1', 's1f_v1'):
        sys.path.insert(0, str(refs / codec))
    # Board NumPy calls the smallest positive normal value tiny.
    if not hasattr(np.finfo(np.float16), "smallest_normal"):
        np.finfo.smallest_normal = property(lambda info: info.tiny)
    import s0c_v1_ref as s0
    import s1f_v1_ref as s1

    basis, center = s1.load_constants(refs / 's1f_v1/s1f_v1_constants.json')
    deploy = runtime / 'deploy'
    config = read(deploy / 'backend.json')
    verify = partial(verify_models, config=config)
    hashes = verify(deploy)
    output.mkdir()
    cpu = Path(read(session / 'd2_environment.json')['cpu_ops'])
    worker = CacheBackend(session / 'build/asi-cache-worker', deploy, cpu,
                          deploy / 'backend.json', output / 'worker.log', verify_models=verify)
    rows = []
    try:
        for split, codec in enumerate(('s0c_v1', 's1f_v1')):
            prefix = refs / codec / (codec + '_golden20')
            beats = read(prefix.with_suffix('.json'))['beats']
            golden = np.load(prefix.with_suffix('.npz'))
            channels, length = ((1, 46), (2, 23))[split]
            profile = read(runtime/'source/contracts/sv3_week5_approved_registry_v2.json')['model_profile_id']

            def metadata(scales):
                result = bytearray(struct.pack('<I', profile) + i1.tensor_metadata(
                    272+split, channels, length, scales))
                result[11] = int(split == 0)
                return bytes(result)

            def frame(beat, rid):
                key = 'scales_float32_le_hex_for_I1' if split else 'scale_fp16_le_hex'
                scales = np.frombuffer(bytes.fromhex(beat[key]), '<f4' if split else '<f2')
                body = bytes.fromhex(beat['payload_hex' if split else 'body_hex'])
                return i1.frame(i1.MSG_REQUEST, 0, rid, metadata(scales), b'', body)

            def decode(packet):
                header = i1.parse_envelope(packet, 6380)
                start = 64+8*channels
                scales = np.frombuffer(packet, '<f4', count=channels, offset=64)
                if (header.flags or header.message_type != i1.MSG_REQUEST or header.nonce_length
                    or header.metadata_length != start-32 or packet[32:start] != metadata(scales)
                    or not np.array_equal(scales.astype('<f2').astype('<f4'), scales)):
                    raise ValueError('Unexpected H2 draft envelope')
                payload = packet[start:-4]
                if split == 0:
                    return s0.decode(payload, np.float16(scales[0]))
                return s1.decode(payload, scales, basis, center)

            for i, beat in enumerate(beats):
                tensors = decode(frame(beat, i+1))
                expected = golden['tail_input_16x360' if split else 'reconstructed_x360'][i]
                np.testing.assert_allclose(tensors[-1], expected, atol=1e-6, rtol=0)
                np.testing.assert_array_equal(tensors[0], golden['dequantized_latent' if split else 'dequantized_v46'][i])
            beat = beats[0]
            save(output / ('warmup_s%d.json' % split), worker.infer(split, decode(frame(beat, 100+split))[-1]))
            packet = frame(beat, split+1)
            rx = monotonic_ns()
            start = monotonic_ns()
            values = decode(packet)[-1]
            decoded = monotonic_ns()
            tail = monotonic_ns()
            result = worker.infer(split, values)
            end = monotonic_ns()
            label = int(np.argmax(result['logits']))
            done = monotonic_ns()
            assert rx <= start <= decoded <= tail <= end <= done
            rows.append(dict(path=('S0c','S1')[split], request_id=split+1, q=0, status='OK',
                             record_id=beat['record_id'], r_peak_sample=beat['r_peak_sample'],
                             model_sha256=hashes[str(split)], response_cache_hit=False,
                             rx_ns=rx, decode_start_ns=start, decode_end_ns=decoded, tail_start_ns=tail,
                             tail_end_ns=end, label_ns=done, decode_ms=(decoded-start)/1e6,
                             tail_ms=(end-tail)/1e6, total_ms=(done-rx)/1e6, label=label, overhead_ms=(done-rx-decoded+start-end+tail)/1e6, error="",
                             logits=json.dumps(result['logits']), scope='board full H2 draft frame replay'))
    finally:
        worker.close()
    with (output/'requests.csv').open('x',newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    save(output/'status.json', dict(worker_exit=worker.transport.process.returncode, paths=len(rows)))
    seal(output)


if __name__ == '__main__':
    run(*(Path(arg).resolve() for arg in sys.argv[1:]))
