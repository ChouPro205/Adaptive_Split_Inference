"""Tests of make_s0c_per_beat.py on a synthetic stream (random beats, no MITDB); plus --check on the real output when the
ignored dry-run stream is present. Run from the repository root, in normal and -O mode:

    python -B ml/scripts/test_make_s0c_per_beat.py
    python -B -O ml/scripts/test_make_s0c_per_beat.py
"""
from __future__ import annotations

import hashlib
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_s0c_per_beat as m  # noqa: E402

REAL_STREAM = m.ROOT/'ml/data/ds2q-v2-dryrun-20261203/s0c_stream.csv'
REAL_OUTPUT = m.ROOT/'ml/results/s0c-per-beat-ds1val'


def synthetic(n=12, seed=7):
    """Stream text built with the bound reference from random beats, in the dry run format."""
    ref = m.load_reference()
    rng = np.random.default_rng(seed)
    lines = [','.join(m.STREAM_FIELDS)]
    for i in range(n):
        x = rng.standard_normal(360).astype(np.float32)
        body, scale, _ = ref['encode'](x)
        _, xc = ref['decode'](body, scale)
        rec = 100 + i % 3
        lines.append(','.join([str(i), str(rec), f'P{rec}', str(50 + 400*i), str(len(body)), body.hex(),
                               np.asarray(scale, dtype='<f2').tobytes().hex(),
                               hashlib.sha256(np.asarray(xc, np.float32).astype('<f4').tobytes()).hexdigest()]))
    return '\n'.join(lines) + '\n'


def edit(text, row, field, value):
    lines = text.split('\n')
    cells = lines[row + 1].split(',')
    cells[m.STREAM_FIELDS.index(field)] = value
    lines[row + 1] = ','.join(cells)
    return '\n'.join(lines)


class SyntheticStream(unittest.TestCase):
    def setUp(self):
        self.text = synthetic()
        self.ref = m.load_reference()

    def rows(self, text):
        return m.parse_stream(text.encode('utf-8'))

    def test_good_stream_gives_three_column_table(self):
        rows = self.rows(self.text)
        self.assertEqual(m.decode_all(rows, self.ref), 12)
        table = m.per_beat_bytes(rows).decode('ascii')
        lines = table.split('\n')
        self.assertEqual(lines[0], 'record_id,r_peak_sample,body_B')
        self.assertEqual(len(lines), 14)          # header, 12 beats, empty after the final LF
        self.assertEqual(lines[-1], '')
        self.assertNotIn('\r', table)
        self.assertEqual(lines[1], f'{rows[0]["record_id"]},{rows[0]["r_peak_sample"]},{rows[0]["body_B"]}')

    def test_body_B_must_match_hex_length(self):
        r0 = self.rows(self.text)[0]
        with self.assertRaisesRegex(ValueError, 'body_B'):
            self.rows(edit(self.text, 0, 'body_B', str(int(r0['body_B']) + 1)))

    def test_wrong_xc_hash_is_caught_by_decoding(self):
        bad = edit(self.text, 3, 'xc_sha256', '0'*64)
        with self.assertRaisesRegex(ValueError, 'row 3: decoded x_c'):
            m.decode_all(self.rows(bad), self.ref)

    def test_wrong_scale_is_caught_by_decoding(self):
        r5 = self.rows(self.text)[5]
        flipped = format(int(r5['scale_fp16_le_hex'], 16) ^ 0x0100, '04x')
        with self.assertRaisesRegex(ValueError, 'row 5: decoded x_c'):
            m.decode_all(self.rows(edit(self.text, 5, 'scale_fp16_le_hex', flipped)), self.ref)

    def test_join_key_must_be_unique(self):
        r0 = self.rows(self.text)[0]
        bad = edit(edit(self.text, 4, 'record_id', r0['record_id']), 4, 'patient_id', f'P{r0["record_id"]}')
        bad = edit(bad, 4, 'r_peak_sample', r0['r_peak_sample'])
        with self.assertRaisesRegex(ValueError, 'join key'):
            self.rows(bad)

    def test_header_row_index_and_line_endings(self):
        with self.assertRaisesRegex(ValueError, 'header'):
            self.rows(self.text.replace('row_index', 'index', 1))
        with self.assertRaisesRegex(ValueError, 'row_index'):
            self.rows(edit(self.text, 2, 'row_index', '7'))
        with self.assertRaisesRegex(ValueError, 'LF'):
            self.rows(self.text.replace('\n', '\r\n'))
        with self.assertRaisesRegex(ValueError, 'patient_id'):
            self.rows(edit(self.text, 1, 'patient_id', 'P999'))

    def test_size_stats_rule(self):
        s = m.size_stats(list(range(1, 21)))
        self.assertEqual(s, {'mean': 10.5, 'p95': float(np.percentile(np.arange(1, 21), 95)), 'max': 20})

    def test_predictions_check(self):
        rows = self.rows(self.text)
        head = 'path,row_index,record_id,r_peak_sample,s0c_body_B\n'
        good = head + ''.join(f'fp32_A,{r["row_index"]},{r["record_id"]},{r["r_peak_sample"]},\n' for r in rows) \
            + ''.join(f's0c,{r["row_index"]},{r["record_id"]},{r["r_peak_sample"]},{r["body_B"]}\n' for r in rows)
        saved = m.PREDICTIONS_SHA
        try:
            m.PREDICTIONS_SHA = hashlib.sha256(good.encode()).hexdigest()
            self.assertEqual(m.predictions_check(good.encode(), rows), 12)
            bad = good.replace(f's0c,0,{rows[0]["record_id"]},{rows[0]["r_peak_sample"]},{rows[0]["body_B"]}',
                               f's0c,0,{rows[0]["record_id"]},{rows[0]["r_peak_sample"]},{int(rows[0]["body_B"]) + 1}')
            m.PREDICTIONS_SHA = hashlib.sha256(bad.encode()).hexdigest()
            with self.assertRaisesRegex(ValueError, 'row_index 0'):
                m.predictions_check(bad.encode(), rows)
        finally:
            m.PREDICTIONS_SHA = saved

    def test_build_refuses_another_stream(self):
        with self.assertRaisesRegex(ValueError, 'differs from the s0c_stream.csv of the dry run'):
            m.build(self.text.encode('utf-8'))


@unittest.skipUnless(REAL_STREAM.exists() and (REAL_OUTPUT/'manifest.json').exists(), 'dry-run stream or output absent')
class RealOutput(unittest.TestCase):
    def test_check_reproduces_the_committed_output(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = m.main(['--stream', str(REAL_STREAM), '--output', str(REAL_OUTPUT), '--check'])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn('PASS 9523 beats', out.getvalue())


if __name__ == '__main__':
    unittest.main(verbosity=2)
