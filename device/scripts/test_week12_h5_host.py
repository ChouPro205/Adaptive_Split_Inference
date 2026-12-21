#!/usr/bin/env python3
"""Host tests of the two week 12 acceptance rules of week12_h5.py (no dongle, no PPK2, no KV260).

1. W12-D8 echo match: records in plan order with KV260 times LATER than D2 end by an on-air drain of up to 150 ms
   pass (the week 11 two-sided check fails on the same data); one record 40 ms EARLIER than D2 end fails; a swapped
   length or a request_id gap fails as in week 11.
2. W12-D7 post-session rule: one 0.29 ms burst outside the RTC marks with the post mean 0.19 % from idle passes; a
   0.8 ms burst, two bursts, or a 1.5 % deviation fail; a session whose week 10 radio rule already passes is not
   touched (applied = False).
Run: device\\host\\.venv\\Scripts\\python.exe -B device\\scripts\\test_week12_h5_host.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week11_analysis as an  # noqa: E402
import week11_common as w11  # noqa: E402
import week12_h5 as w12  # noqa: E402


def make(n=40, drain=None, early=None):
    rows, recs = [], []
    t = 1000.0
    for i in range(n):
        size = (64, 512, 2048, 130)[i % 4]
        t_wait = 20.0
        end = t + 5.0 + t_wait
        rows.append({"op": "ECHO", "a": size, "b": w11.ECHO_ACK, "active_end_sample": int(round(end / an.DT_MS)),
                     "t_wait_ms": t_wait})
        tx_end = rows[-1]["active_end_sample"] * an.DT_MS - t_wait
        extra = (drain(i) if drain else 0.0) - (40.0 if early == i else 0.0)
        recs.append({"request_id": 100 + i, "length": size, "mode": 1, "t_rx_ms": 5.0e6 + tx_end + extra,
                     "t_tx_done_ms": 5.0e6 + tx_end + extra + 2.0, "connection": 1})
        t += 300.0
    return rows, recs


class EchoMatch(unittest.TestCase):
    def test_drain_passes_one_sided_fails_two_sided(self):
        rows, recs = make(drain=lambda i: 150.0 if i % 5 == 0 else 0.0)
        r = w12.echo_match_w12d8(recs, rows)
        self.assertTrue(r["pass"])
        self.assertFalse(r["two_sided_week11"]["pass"])
        self.assertGreater(r["max_centred_ms"], 100.0)

    def test_early_record_fails(self):
        rows, recs = make(early=7)
        r = w12.echo_match_w12d8(recs, rows)
        self.assertFalse(r["pass"])
        self.assertFalse(r["time_lower_ok"])

    def test_identity_checks_kept(self):
        rows, recs = make()
        recs[3]["length"], recs[4]["length"] = recs[4]["length"], recs[3]["length"]
        self.assertFalse(w12.echo_match_w12d8(recs, rows)["pass"])
        rows, recs = make()
        recs[10]["request_id"] += 5
        self.assertFalse(w12.echo_match_w12d8(recs, rows)["pass"])
        rows, recs = make()
        self.assertFalse(w12.echo_match_w12d8(recs[:-1], rows)["pass"])


def post(events, outside, deviation=0.19, rule_pass=False, on_s=0.5):
    return {"found": True, "deviation_from_idle_pct": deviation,
            "events_above_3mA": [{"t_s": t + on_s, "duration_ms": d} for t, d in events],
            "radio_rule_w10": {"pass": rule_pass, "events_elsewhere_s_from_on": outside,
                               "events_at_rtc_marks_s_from_on": {"2": [1024.8988]}}}


class PostRule(unittest.TestCase):
    def test_one_short_burst_passes(self):
        r = w12.post_rule_w12d7(post([(1024.8988, 0.24), (1254.2713, 0.29)], [1254.2713]), 0.5)
        self.assertTrue(r["pass"])
        self.assertEqual(r["outside_durations_ms"], [0.29])

    def test_failures(self):
        self.assertFalse(w12.post_rule_w12d7(post([(1254.2713, 0.8)], [1254.2713]), 0.5)["pass"])
        self.assertFalse(w12.post_rule_w12d7(post([(1100.0, 0.2), (1254.2713, 0.29)], [1100.0, 1254.2713]), 0.5)["pass"])
        self.assertFalse(w12.post_rule_w12d7(post([(1254.2713, 0.29)], [1254.2713], deviation=1.5), 0.5)["pass"])

    def test_not_applied_when_week10_rule_passes(self):
        r = w12.post_rule_w12d7(post([], [], rule_pass=True), 0.5)
        self.assertTrue(r["pass"])
        self.assertFalse(r["applied"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
