"""SV3 DS1 rows r2 for I3 v1: SV1's locked validator accepts the file, every row, action and source of r1 is kept as it is, the eight
new rows equal the committed results of the b17 run and are labelled as upper bounds. Uses only tracked files and the r2 files."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_i3_ds1_rows_r2 as m  # noqa: E402
from test_make_i3_ds1_rows_r1 import load_validator  # noqa: E402

NEW = {f's{s}-int8': f's{s}' for s in (1, 3, 6, 7)}


class RowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lut = load_validator()
        cls.doc, cls.blobs = m.outputs()
        cls.r1 = json.loads(m.r1.pinned(*m.R1_ROWS).decode('utf-8'))
        cls.b, cls.k = (json.loads((m.ROOT/m.SOURCES[s][0]).read_text(encoding='utf-8')) for s in (m.B17, m.K17))
        cls.new = cls.doc['rows'][len(cls.r1['rows']):]

    def pick(self, metric, aid):
        out = [r for r in self.new if r['metric'] == metric and r['action_id'] == aid]
        self.assertEqual(len(out), 1, (metric, aid))
        return out[0]

    def test_locked_validator_accepts(self):
        self.assertEqual(self.lut.check(self.doc), [])
        self.assertEqual(self.lut.canonical_bytes(self.doc), self.blobs['sv3_ds1_rows_r2.json'])

    def test_locked_validator_rejects_broken_rows(self):
        pi, k10 = (next(i for i, r in enumerate(self.doc['rows']) if r['row_id'] == f'ds1-s1-int8-int8-ref-{x}') for x in ('pi', 'pi-k10'))
        for rule, change in (('L12', lambda d: d['rows'][pi].update(ci95_high=d['rows'][pi]['value'] - 0.01)),
                             ('L13', lambda d: d['rows'][k10].pop('n_draws')),
                             ('L11', lambda d: d['rows'][pi].update(attack=None)),
                             ('L10', lambda d: d['rows'][k10].update(checkpoint_sha256=None))):
            bad = copy.deepcopy(self.doc)
            change(bad)
            self.assertTrue(any(e.startswith(rule + ':') for e in self.lut.check(bad)), rule)

    def test_r1_is_kept(self):
        self.assertEqual(self.doc['rows'][:31], self.r1['rows'])
        self.assertEqual(self.doc['sources'][:5], self.r1['sources'])
        self.assertEqual({k: v for k, v in self.doc.items() if k not in ('rows', 'sources', 'lut_id', 'created_utc')},
                         {k: v for k, v in self.r1.items() if k not in ('rows', 'sources', 'lut_id', 'created_utc')})
        self.assertEqual((len(self.doc['rows']), len(self.doc['sources']), len(self.doc['actions'])), (39, 7, 13))

    def test_new_rows_equal_the_run(self):
        self.assertEqual({(r['metric'], r['action_id']) for r in self.new}, {(x, a) for x in ('Pi', 'Pi_k10') for a in NEW})
        for aid, s in NEW.items():
            r, src = self.pick('Pi', aid), self.b['Pi_upper'][s]
            self.assertEqual((r['value'], r['ci95_low'], r['ci95_high']), (src['Pi_upper'], src['ci95']['low'], src['ci95']['high']))
            self.assertEqual(r['value'], 1 - max(c['Adv_mean'] for c in self.b['composites'].values() if c['source'] == s))
            self.assertEqual((r['n'], r['n_unit'], r['ci_method'], r['source_id']), (24475, 'beat', 'bootstrap_block', m.B17))
            r, src = self.pick('Pi_k10', aid), self.k['rows'][s]['k']['10']
            self.assertEqual((r['value'], r['ci95_low'], r['ci95_high']), (src['Pi_k'], src['ci95_winner']['low'], src['ci95_winner']['high']))
            self.assertEqual(r['value'], 1 - max(x['Adv_mean'] for x in src['rows']))
            self.assertEqual((r['n'], r['n_unit'], r['n_draws'], r['ci_method'], r['source_id']), (22, 'block', 200, 'percentile_draws', m.K17))

    def test_upper_bound_label(self):
        for r in self.new:
            self.assertTrue(r['note'].startswith('CẬN TRÊN: '), r['row_id'])
            self.assertEqual((r['path'], r['dataset'], r['protocol_sha256']), ('INT8_ref', 'DS1', m.APPENDIX[1]))
            self.assertIn('b17', r['attack'])
        self.assertFalse([r for r in self.doc['rows'][:31] if 'CẬN TRÊN' in r['note']])
        gaps = json.loads(self.blobs['gaps.json'])
        self.assertEqual((gaps['pi_not_measured'], set(gaps['pi_upper_bound_only'])), ([], set(NEW)))

    def test_every_sending_action_has_pi(self):
        sending = {a['action_id'] for a in self.doc['actions'] if a['sends_data']}
        for metric in ('Pi', 'Pi_k10'):
            self.assertEqual({r['action_id'] for r in self.doc['rows'] if r['metric'] == metric}, sending)

    def test_missing_bound_label_or_changed_input_stops(self):
        bad = copy.deepcopy(self.b)
        bad['Pi_upper']['s3']['bound'] = 'Pi'
        with self.assertRaises(SystemExit):
            m.pi_rows(bad, self.k, 24475)
        old = m.SOURCES[m.K17]
        m.SOURCES[m.K17] = (old[0], '0'*64, *old[2:])
        try:
            with self.assertRaises(SystemExit):
                m.build()
        finally:
            m.SOURCES[m.K17] = old

    def test_committed_output(self):
        for name, blob in self.blobs.items():
            self.assertEqual((m.ROOT/'ml/results/i3-ds1-rows-r2'/name).read_bytes(), blob, name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
