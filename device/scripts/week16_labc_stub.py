#!/usr/bin/env python3
"""Week 16, CH8: the laptop as the edge of lab C, to try the radio sessions without the KV260 (correctness only).

BLE central = week6_lab.Peer (unchanged). Every request is parsed by the reference of I1 v2 r1 and matched with one of the
50 beats. The answer is not a classification: five numbers taken from the SHA-256 of the recovered tensor (fake_logits), so
s0 raw and s0 Rice of a beat must give the same answer. EDGE_STATUS every 500 ms while no request runs, on and off every
30 s. Windows decides PHY and connection parameters, so a state may be refused here.
--pair (session c3): on the connections that the plan encrypts, Windows starts the Just Works pairing itself (a security
request of the peripheral alone would wait for a click on a notification), and removes the pairing before the next one.

  device/host/.venv python -B device/scripts/week16_labc_stub.py --out <new dir> [--max-s 1100] [--idle-s 60] [--pair]
Start it before the plan. It ends idle-s after the last request, or after max-s; writes peer.jsonl and summary.json.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import struct
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import week6_lab  # noqa: E402
import week16_labc as labc  # noqa: E402
import i1_ble_binding as ble  # noqa: E402

sys.path.insert(0, str(labc.CONTRACTS / "i1v2_r1_ref"))
import i1v2_r1 as r1  # noqa: E402

PROFILE = r1.v2.load_profile(labc.CONTRACTS / "sv3_week5_approved_registry_v2.json")
STATUS_PERIOD_S, TOGGLE_S = 0.5, labc.plan.STATUS_TOGGLE_S


def fake_logits(split_id: int, q: bytes, scales) -> list:
    digest = hashlib.sha256(struct.pack("<H", split_id) + q + struct.pack(f"<{len(scales)}f", *scales)).digest()
    return [v / 1024 for v in struct.unpack_from("<5h", digest)]


def fake_sha32(split_id: int, q: bytes, scales) -> str:
    """What the firmware prints as logits= for the answer to this tensor."""
    return hashlib.sha256(struct.pack("<5f", *fake_logits(split_id, q, scales))).hexdigest()[:8]


class PlanPosition:
    """Where plan c3 is, told by the requests: a refused or dropped connection adds one, so connections cannot be counted."""

    def __init__(self):
        self.visits, self.visit, self.done = [], 0, 0           # visits: [encrypted by the plan, its beats that send a request]
        for row in labc.plan.session("c3"):
            if row.op == labc.plan.RADIO and row.arg:
                self.visits.append([False, []])
            elif row.op == labc.plan.SECURE:
                self.visits[-1][0] = True
            elif row.op == labc.plan.BEAT and row.arg <= labc.plan.S2:
                self.visits[-1][1].append((labc.plan.ACTIONS[row.arg], row.sample))

    def request(self, kind: str, beat) -> None:
        for v in range(self.visit, len(self.visits)):
            beats = self.visits[v][1]
            for i in range(self.done if v == self.visit else 0, len(beats)):
                if beats[i] == (kind, beat):
                    self.visit, self.done = v, i + 1
                    return

    def encrypts_new_connection(self) -> bool:
        """After the last beat of a visit the next one begins; a connection within a visit came after its SECURE."""
        if self.done == len(self.visits[self.visit][1]):
            self.visit, self.done = min(self.visit + 1, len(self.visits) - 1), 0
        return self.done == 0 and self.visits[self.visit][0]


class LabEdge(week6_lab.Peer):
    def __init__(self, log_path: Path, want: list, pair: bool = False):
        super().__init__("normal", log_path, expect_mtu=247)
        self.beats = {(256 if r["action"] != "s2-int8" else 258, r["q"]): r["beat"] for r in want if r["len"]}
        self.requests, self.bad, self.status_sent = Counter(), Counter(), 0
        self.last, self.busy, self.seq, self.t0 = time.monotonic(), False, 0, time.monotonic()
        self.position, self.paired, self.pairings = PlanPosition() if pair else None, None, Counter()
        self.pair_task = None

    async def unpair(self) -> None:
        """Windows ends a pairing call 60 s after its start and refuses to unpair until then, encrypted link or not (seen on
        26/12; cancelling the call changes nothing). Keep asking: the dongle waits 30 s for its new connection."""
        if self.paired is None:
            return
        from bleak import BleakClient
        t = time.monotonic()
        while True:
            try:
                await BleakClient(self.paired).unpair()
                self.event("unpaired", seconds=round(time.monotonic() - t, 3))
                break
            except Exception as error:  # noqa: BLE001
                if time.monotonic() - t > 25:
                    self.pairings["unpair_failed"] += 1
                    self.event("unpair_error", error=repr(error))
                    break
                await asyncio.sleep(0.25)
        self.paired = None

    async def find(self, timeout: float = 15.0):
        await self.unpair()
        return await super().find(timeout)

    async def pairing(self) -> None:
        done = 0
        while self.position and not self.stop.is_set():
            await asyncio.sleep(0.1)
            count = self.counts["connections"]
            if not self.ready.is_set() or count == done:
                continue
            done = count
            if not self.position.encrypts_new_connection():
                continue
            self.paired = self.client.address
            self.pair_task = asyncio.ensure_future(self.pair_once(self.client, count))

    async def pair_once(self, client, count: int) -> None:
        await asyncio.sleep(2)                                # the dongle asks for PHY and interval first; two procedures at once end the link
        t = time.monotonic()
        result, detail = "done", {}
        try:
            await client.pair(protection_level=2)             # encryption without authentication: all that Just Works can give
        except Exception as error:  # noqa: BLE001
            result, detail = "failed", {"error": repr(error)}
        self.pairings[result] += 1
        self.event("pairing", connection=count, result=result, seconds=round(time.monotonic() - t, 3), **detail)

    def state(self) -> r1.EdgeState:
        self.seq += 1
        return r1.EdgeState(0, False, 50000, self.seq, int(1000 * (time.monotonic() - self.t0)))

    async def handle(self, stream: int, frame: bytes) -> None:
        self.counts["rx_frames"] += 1
        self.last, self.busy = time.monotonic(), True
        try:
            if stream != ble.STREAM_I1:
                self.bad["stream"] += 1
                return
            try:
                request = r1.parse_request(frame, PROFILE)
                q, = r1.recover_beats(request)
            except (r1.Drop, r1.Reject) as error:
                self.bad[type(error).__name__ + ":" + str(error)] += 1
                self.event("bad_request", error=repr(error), length=len(frame))
                return
            split = request.split.split_id
            kind = {(256, 0): "s0-raw", (256, 1): "s0-rice", (258, 0): "s2-int8"}.get((split, request.encoding), "other")
            beat = self.beats.get((split, q))
            self.requests[kind] += 1
            self.bad["unknown_beat"] += beat is None
            if self.position:
                self.position.request(kind, beat)
            answer = r1.encode_response(request.request_id, fake_logits(split, q, request.scales), self.state() if request.want_state else None)
            await self.send_frame(answer, ble.STREAM_I1)
            self.event("request", kind=kind, beat=beat, request_id=request.request_id, length=len(frame), want_state=request.want_state)
        finally:
            self.busy = False

    async def statuses(self) -> None:
        while not self.stop.is_set():
            await asyncio.sleep(STATUS_PERIOD_S)
            on = int((time.monotonic() - self.t0) / TOGGLE_S) % 2 == 0
            # Not between a request and its answer, and not in a dense run of requests: the plan is idle by then.
            if on and self.ready.is_set() and not self.busy and time.monotonic() - self.last > 2:
                try:
                    await self.send_frame(r1.encode_edge_status(self.state()), ble.STREAM_I1)
                    self.status_sent += 1
                except Exception as error:  # noqa: BLE001  (the link may drop at any time)
                    self.event("status_error", error=repr(error))


async def serve(args, out: Path) -> int:
    peer = LabEdge(out / "peer.jsonl", labc.expected_here(), args.pair)
    started = datetime.now(timezone.utc).isoformat()
    tasks = [asyncio.ensure_future(peer.run()), asyncio.ensure_future(peer.statuses()), asyncio.ensure_future(peer.pairing())]
    print("lab C stub edge: scanning", flush=True)
    try:
        while time.monotonic() - peer.t0 < args.max_s:
            await asyncio.sleep(0.5)
            if tasks[0].done():                              # e.g. Bluetooth is switched off
                tasks[0].result()
            if peer.requests and time.monotonic() - peer.last > args.idle_s:
                break
    finally:
        peer.stop.set()
        await asyncio.sleep(0.5)
        for task in tasks:
            task.cancel()
        await peer.unpair()
        peer.close()
    bad = {k: v for k, v in peer.bad.items() if v}
    ok = sum(peer.requests.values()) > 0 and not bad
    (out / "summary.json").write_bytes((json.dumps({
        "schema": "week16-labc-stub/1", "status": "PASS" if ok else "FAIL", "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(), "command": sys.argv, "scope": "laptop as BLE central; answers are not classifications",
        "requests": dict(peer.requests), "bad": bad, "edge_status_sent": peer.status_sent, "pairings": dict(peer.pairings), "peer_counts": peer.counts,
        "reassembler": peer.reasm.counters}, indent=2) + "\n").encode("utf-8"))
    print(f"requests {dict(peer.requests)}, bad {bad}, EDGE_STATUS sent {peer.status_sent}, connections {peer.counts['connections']}, "
          f"pairings {dict(peer.pairings)}")
    print(f"RESULT: {'PASS' if ok else 'FAIL'} -> {out}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-s", type=float, default=1100)
    parser.add_argument("--idle-s", type=float, default=60)
    parser.add_argument("--pair", action="store_true")
    args = parser.parse_args()
    return asyncio.run(serve(args, week6_lab.new_out(args.out)))


if __name__ == "__main__":
    sys.exit(main())
