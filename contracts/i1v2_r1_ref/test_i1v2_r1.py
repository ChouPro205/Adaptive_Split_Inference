"""Host tests of I1 v2 addendum r1. Run: python -B contracts/i1v2_r1_ref/test_i1v2_r1.py (gcc on PATH or CC).

Not evidence of radio, MCU timing or KV260 behaviour.
"""
from __future__ import annotations

import ctypes
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import i1v2_r1 as r1
from i1v2_r1 import v2

HERE = Path(__file__).resolve().parent
PROFILE = v2.load_profile(HERE.parent / "sv3_week5_approved_registry_v2.json")
OLD = json.loads((HERE.parent / "i1v2_ref/vectors.json").read_text(encoding="utf-8"))
NEW = json.loads((HERE / "vectors_r1.json").read_text(encoding="utf-8"))
MODEL = PROFILE.model_profile_id
STATE = r1.EdgeState(**NEW["state"])
BEATS = [bytes.fromhex(b["q_hex"]) for b in NEW["beats"]]
SCALES = [b["scale"] for b in NEW["beats"]]
FRAMES = {k: bytes.fromhex(v["hex"]) for k, v in NEW["frames"].items()}
SNAPSHOT = lambda: STATE  # noqa: E731


class CState(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint8), ("queue_jobs", ctypes.c_uint16), ("t_svc_us", ctypes.c_uint32),
                ("state_seq", ctypes.c_uint32), ("edge_time_ms", ctypes.c_uint32)]


class CRx(ctypes.Structure):
    _fields_ = [("status", ctypes.c_uint16), ("beats", ctypes.c_uint16), ("logits", ctypes.c_void_p),
                ("has_state", ctypes.c_bool), ("state", CState)]


def build() -> ctypes.CDLL:
    folder = Path(tempfile.mkdtemp())
    library = folder / ("r1.dll" if os.name == "nt" else "libr1.so")
    subprocess.run([os.environ.get("CC", "gcc"), "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    *([] if os.name == "nt" else ["-fPIC"]), "-shared", "-I", str(HERE.parent / "i1v2_ref"),
                    "-o", str(library), str(HERE / "rice_v1.c"), str(HERE / "i1v2_r1.c"),
                    str(HERE.parent / "i1v2_ref/i1v2_codec.c")], check=True, stdin=subprocess.DEVNULL)
    c = ctypes.CDLL(str(library))
    size, u8, u16, u32 = ctypes.c_size_t, ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32
    c.rice1_encode.argtypes = [ctypes.c_char_p, size, ctypes.c_char_p, size, ctypes.POINTER(u8)]
    c.rice1_decode.argtypes = [ctypes.c_char_p, size, ctypes.c_char_p, size]
    c.i1r1_encode_request.argtypes = [ctypes.c_char_p, size, u32, u32, u16, u8, u16, u16, u32, ctypes.c_char_p,
                                      ctypes.c_char_p, size, ctypes.c_bool]
    c.i1r1_encode_request.restype = size
    c.i1r1_parse.argtypes = [ctypes.c_char_p, size, u32, u16, ctypes.POINTER(CRx)]
    c.i1r1_state_newer.argtypes = [u32, u32]
    c.i1r1_state_newer.restype = ctypes.c_bool
    return c


C = build()


def c_encode(q: bytes, capacity: int = 1024):
    out, k = ctypes.create_string_buffer(b"\xa5" * (capacity + 8), capacity + 8), ctypes.c_uint8()
    n = C.rice1_encode(q, len(q), out, capacity, ctypes.byref(k))
    assert out.raw[max(n, 0):] == b"\xa5" * (capacity + 8 - max(n, 0)), "wrote past the body"
    return out.raw[:n] if n > 0 else n


def c_decode(body: bytes, count: int):
    out = ctypes.create_string_buffer(count + 8)
    n = C.rice1_decode(body, len(body), out, count)
    return (out.raw[:count], n) if n > 0 else n


def verdict(packet: bytes) -> str:
    try:
        r1.recover_beats(r1.parse_request(packet, PROFILE))
    except r1.Drop:
        return "DROP"
    except r1.Reject as error:
        return error.name
    return "OK"


def parse_verdict(packet: bytes) -> str:
    try:
        r1.parse_request(packet, PROFILE)
    except r1.Drop:
        return "DROP"
    except r1.Reject as error:
        return error.name
    return "OK"


def patch(packet: bytes, offset: int, data: bytes) -> bytes:
    return v2.recrc(packet[:offset] + data + packet[offset + len(data):])


def with_payload(packet: bytes, payload: bytes) -> bytes:
    h = v2.parse_envelope(packet, 6380)
    return v2.frame(h.message_type, h.flags, h.request_id, packet[32:h.header_length], b"", payload)


def random_beat(rng: random.Random, n: int) -> bytes:
    spread, value, out = rng.choice([0, 1, 2, 5, 20, 80, 254]), rng.randint(-127, 127), []
    for _ in range(n):
        out.append(value & 0xFF)
        value = max(-127, min(127, value + rng.randint(-spread, spread)))
    return bytes(out)


class Rice(unittest.TestCase):
    def test_vectors_and_c(self):
        for beat, q in zip(NEW["beats"], BEATS):
            body = r1.rice_encode(q)
            self.assertEqual(body.hex(), beat["body_hex"], beat["id"])
            self.assertEqual(c_encode(q), body)
            self.assertEqual(r1.rice_decode(body, 360), (q, len(body)))
            self.assertEqual(c_decode(body, 360), (q, len(body)))
        self.assertEqual(NEW["beats"][-3]["sent_as"], "raw")

    def test_same_words_as_s0c(self):
        for b in json.loads((HERE.parent / "s0c_v1_ref/s0c_v1_golden20.json").read_text(encoding="utf-8"))["beats"]:
            q = bytes(v & 0xFF for v in b["q"])
            self.assertEqual(r1.rice_encode(q).hex(), b["body_hex"])
            self.assertEqual(c_encode(q).hex(), b["body_hex"])

    def test_random_c_equals_python(self):
        rng = random.Random(20261217)
        for _ in range(3000):
            n = rng.choice([1, 2, 46, 360])
            q = random_beat(rng, n)
            body = r1.rice_encode(q)
            self.assertEqual(c_encode(q), body)
            tail = bytes(rng.randrange(256) for _ in range(rng.randrange(4)))
            self.assertEqual(c_decode(body + tail, n), (q, len(body)))      # bodies are self-delimiting
            self.assertEqual(r1.rice_decode(body + tail, n), (q, len(body)))
            if n == 360:
                self.assertTrue(47 <= len(body) <= 496)
            self.assertEqual(c_encode(q, len(body) - 1), -3)
            self.assertEqual(c_encode(q, len(body)), body)

    def test_damaged_bodies_same_verdict(self):
        rng, rejected = random.Random(7), 0
        for _ in range(6000):
            body = bytearray(r1.rice_encode(random_beat(rng, 360)))
            for _ in range(rng.randrange(1, 4)):
                body[rng.randrange(len(body))] = rng.randrange(256)
            body = bytes(body[:rng.randrange(1, len(body) + 1)] if rng.random() < 0.3 else body)
            try:
                expected = r1.rice_decode(body, 360)
            except r1.RiceError:
                expected, rejected = None, rejected + 1
            got = c_decode(body, 360)
            self.assertEqual(got if isinstance(got, tuple) else None, expected)
        self.assertGreater(rejected, 1000)

    def test_minus_128(self):
        self.assertEqual(c_encode(b"\x00\x80"), -2)
        with self.assertRaises(ValueError):
            r1.rice_encode(b"\x00\x80")


class Requests(unittest.TestCase):
    def test_every_v2_frame_unchanged(self):
        """Frames I1 v2 accepts are accepted with the same tensor; those it refuses keep their code, except the
        three fields r1 gives a meaning to."""
        changed = set()
        for row in OLD["request_negative"]:
            got = parse_verdict(bytes.fromhex(row["packet_hex"]))
            if got != row["expected"]:
                changed.add((row["id"], row["expected"], got))
        self.assertLessEqual({c[1] for c in changed},
                             {"UNSUPPORTED_FLAGS", "INVALID_TENSOR_METADATA", "UNSUPPORTED_QUANTIZATION"}, changed)
        for case in OLD["golden"].values():
            packet = bytes.fromhex(case["packet_hex"])
            if packet[5] != 1:
                continue
            old, new = v2.parse_request(packet, PROFILE), r1.parse_request(packet, PROFILE)
            self.assertEqual((old.payload, old.scales, old.split), (new.payload, new.scales, new.split))
        q = BEATS[0]
        self.assertEqual(r1.encode_request(9, MODEL, 256, 1, 360, SCALES[:1], [q]),
                         v2.encode_request(9, MODEL, 256, 1, 360, SCALES[:1], q))

    def test_rice_is_lossless_and_lengths(self):
        seen = []

        def tail(split_id, values):
            seen.append((split_id, tuple(values)))
            return NEW["logits"]

        for q, s in zip(BEATS, SCALES):
            raw = r1.encode_s0(5, MODEL, [s], [q], rice=False, want_state=True)
            rice = r1.encode_s0(5, MODEL, [s], [q], rice=True, want_state=True)
            self.assertEqual(len(raw), 436)
            self.assertEqual(len(rice), 76 + min(360, len(r1.rice_encode(q))))
            answers = {r1.receive_request(f, PROFILE, tail, SNAPSHOT) for f in (raw, rice)}
            self.assertEqual(len(answers), 1)
            self.assertEqual(seen[-1], seen[-2])     # the tail sees the same float32 input

    def test_batch(self):
        for n in (2, 3, 12, 16):
            for rice in (False, True):
                frame = r1.encode_s0(7, MODEL, SCALES[:n], BEATS[:n], rice=rice, want_state=True)
                r = r1.parse_request(frame, PROFILE)
                self.assertEqual(r1.recover_beats(r), BEATS[:n])
                size = sum(len(r1.rice_encode(q)) for q in BEATS[:n]) if rice else 360 * n
                self.assertEqual(len(frame), 68 + 8 * n + size)
                answer = r1.receive_request(frame, PROFILE, lambda s, v: NEW["logits"], SNAPSHOT)
                self.assertEqual(len(answer), 60 + 20 * n)
                self.assertEqual(r1.parse_from_edge(answer, 7, n), ("OK", NEW["logits"] * n, STATE))
                with self.assertRaises(r1.Drop):
                    r1.parse_from_edge(answer, 7, n - 1)

    def test_negative(self):
        raw, rice, batch, s0c = (FRAMES[k] for k in ("s0_raw_state", "s0_rice_state", "s0_rice_batch3_state",
                                                     "s0c_state"))
        body = rice[72:-4]
        u32 = lambda v: struct.pack("<I", v)  # noqa: E731
        s2 = r1.encode_request(1, MODEL, 258, 16, 180, [0.5] * 16, [bytes(2880)])
        cases = {
            "unknown flag": (patch(raw, 6, b"\x0c\x00"), "UNSUPPORTED_FLAGS"),
            "encoding 2": (patch(raw, 43, b"\x02"), "INVALID_TENSOR_METADATA"),
            "rice on s2": (patch(s2, 43, b"\x01"), "INVALID_TENSOR_METADATA"),
            "s0c without rice": (patch(s0c, 43, b"\x00"), "INVALID_TENSOR_METADATA"),
            "raw length marked rice": (patch(raw, 43, b"\x01"), "INVALID_LENGTH"),
            "rice marked raw": (patch(rice, 43, b"\x00"), "INVALID_LENGTH"),
            "n = 0": (patch(raw, 48, u32(0)), "INVALID_TENSOR_METADATA"),
            "n = 2, count of 1": (patch(raw, 48, u32(2)), "INVALID_TENSOR_METADATA"),
            "batch of s2": (patch(patch(s2, 48, u32(2)), 44, u32(5760)), "INVALID_TENSOR_METADATA"),
            "batch with axis 1": (patch(batch, 42, b"\x01"), "UNSUPPORTED_QUANTIZATION"),
            "one beat with axis 0": (patch(raw, 42, b"\x00"), "UNSUPPORTED_QUANTIZATION"),
            "batch, one scale missing": (patch(batch, 60, u32(2)), "UNSUPPORTED_QUANTIZATION"),
            "batch, scale 0": (patch(batch, 68, u32(0)), "UNSUPPORTED_QUANTIZATION"),
            "k = 8": (patch(rice, 73, b"\x08"), "INVALID_PAYLOAD_ENCODING"),
            "truncated body": (with_payload(rice, body[:-2]), "INVALID_PAYLOAD_ENCODING"),
            "spare byte": (with_payload(rice, body + b"\x00"), "INVALID_PAYLOAD_ENCODING"),
            "spare one": (with_payload(rice, body + b"\x80"), "INVALID_PAYLOAD_ENCODING"),
            "first value -128": (patch(rice, 72, b"\x80"), "INVALID_PAYLOAD_ENCODING"),
            "raw q = -128": (patch(raw, 72, b"\x80"), "UNSUPPORTED_QUANTIZATION"),
            "crc": (raw[:-1] + bytes([raw[-1] ^ 1]), "DROP"),
        }
        for name, (packet, expected) in cases.items():
            self.assertEqual(verdict(packet), expected, name)
            answer = r1.receive_request(packet, PROFILE, lambda s, v: NEW["logits"], SNAPSHOT)
            if expected == "DROP":
                self.assertIsNone(answer)
                continue
            kind, status, state = r1.parse_from_edge(answer, struct.unpack_from("<I", packet, 16)[0])
            self.assertEqual((kind, r1.STATUS_NAME[status]), ("ERROR", expected), name)
            wants = struct.unpack_from("<H", packet, 6)[0] & 4 and expected != "UNSUPPORTED_FLAGS"
            self.assertEqual(state, STATE if wants else None, name)

    def test_i2_with_state_flag(self):
        packet = bytes.fromhex(OLD["golden"]["i2_s10"]["packet_hex"])
        key = {PROFILE.key_id: bytes.fromhex(OLD["public_test_key_hex"])}
        flagged = patch(packet, 6, b"\x06\x00")
        plain = v2.recover_q(v2.parse_request(packet, PROFILE), key)
        self.assertEqual(r1.recover_beats(r1.parse_request(flagged, PROFILE), key), [plain])
        self.assertEqual(verdict(flagged), "KEY_UNAVAILABLE")


class CEncoder(unittest.TestCase):
    def encode(self, split, channels, length, scales, beats, encoding, capacity=6380, state=True):
        payload = b"".join(map(r1.rice_encode, beats)) if encoding else b"".join(beats)
        out = ctypes.create_string_buffer(6380)
        n = C.i1r1_encode_request(out, capacity, 77, MODEL, split, encoding, len(beats), channels, length,
                                  struct.pack(f"<{len(scales)}f", *scales), payload, len(payload), state)
        return out.raw[:n]

    def test_same_bytes_as_python(self):
        for n in (1, 3, 16):
            for encoding in (0, 1):
                self.assertEqual(self.encode(256, 1, 360, SCALES[:n], BEATS[:n], encoding),
                                 r1.encode_request(77, MODEL, 256, 1, 360, SCALES[:n], BEATS[:n],
                                                   encoding=encoding, want_state=True))
        q = [bytes(i % 100 for i in range(2880))]
        frame = self.encode(258, 16, 180, [0.5] * 16, q, 0, state=False)
        self.assertEqual(frame, v2.encode_request(77, MODEL, 258, 16, 180, [0.5] * 16, q[0]))
        self.assertEqual(self.encode(258, 16, 180, [0.5] * 16, q, 0, capacity=3075), b"")
        self.assertEqual(self.encode(258, 16, 180, [0.5] * 16, q, 1), b"")
        self.assertEqual(self.encode(272, 1, 46, [0.5], [bytes(46)], 0), b"")
        self.assertEqual(len(self.encode(272, 1, 46, [0.5], [bytes(46)], 1)), 76 + 8)


class FromEdge(unittest.TestCase):
    def c_parse(self, frame: bytes, request_id: int, beats: int):
        rx = CRx()
        buffer = ctypes.create_string_buffer(frame, len(frame))
        kind = C.i1r1_parse(ctypes.cast(buffer, ctypes.c_char_p), len(frame), request_id, beats, ctypes.byref(rx))
        if kind == -1:
            return "DROP"
        s = rx.state
        state = r1.EdgeState(s.queue_jobs, bool(s.flags & 1), s.t_svc_us, s.state_seq,
                             s.edge_time_ms) if rx.has_state else None
        if kind == 2:
            return "STATUS", None, state
        if kind == 1:
            return "ERROR", rx.status, state
        return "OK", list(struct.unpack(f"<{5 * beats}f", ctypes.string_at(rx.logits, 20 * beats))), state

    def py_parse(self, frame: bytes, request_id: int, beats: int):
        try:
            return r1.parse_from_edge(frame, request_id, beats)
        except r1.Drop:
            return "DROP"

    def test_vectors(self):
        logits = NEW["logits"]
        self.assertEqual({k: len(v) for k, v in FRAMES.items() if k in (
            "response_state", "response_batch3_state", "error_state", "edge_status")},
            {"response_state": 80, "response_batch3_state": 120, "error_state": 60, "edge_status": 52})
        for frame, rid, n, expected in [
                (FRAMES["response_state"], 0x202, 1, ("OK", logits, STATE)),
                (FRAMES["response_batch3_state"], 0x203, 3, ("OK", logits * 3, STATE)),
                (FRAMES["error_state"], 0x202, 1, ("ERROR", 0x15, STATE)),
                (FRAMES["edge_status"], 0, 1, ("STATUS", None, STATE)),
                (FRAMES["edge_status"], 0x202, 1, ("STATUS", None, STATE)),   # also while a request waits
                (v2.encode_response(0x202, logits), 0x202, 1, ("OK", logits, None)),
                (v2.encode_error(0x202, 8), 0x202, 1, ("ERROR", 8, None)),
                (FRAMES["response_state"], 0, 1, "DROP"), (FRAMES["response_state"], 0x203, 1, "DROP"),
                (patch(FRAMES["edge_status"], 33, b"\x05"), 0, 1, "DROP"),
                (patch(FRAMES["edge_status"], 36, bytes(4)), 0, 1, "DROP"),
                (patch(FRAMES["edge_status"], 16, b"\x01"), 0, 1, "DROP")]:
            self.assertEqual(self.py_parse(frame, rid, n), expected)
            self.assertEqual(self.c_parse(frame, rid, n), expected)

    def test_fuzz_same_verdict(self):
        rng, accepted = random.Random(11), 0
        pool = [(FRAMES["response_state"], 0x202, 1), (FRAMES["response_batch3_state"], 0x203, 3),
                (FRAMES["error_state"], 0x202, 1), (FRAMES["edge_status"], 0, 1)]
        for _ in range(8000):
            frame, rid, n = rng.choice(pool)
            frame = bytearray(frame)
            for _ in range(rng.randrange(1, 3)):
                frame[rng.randrange(len(frame))] = rng.choice([0, 1, 2, 3, 4, 8, 0x7F, 0x80, 0xFF, rng.randrange(256)])
            frame = v2.recrc(bytes(frame)) if rng.random() < 0.9 else bytes(frame)
            a, b = self.py_parse(frame, rid, n), self.c_parse(frame, rid, n)
            self.assertEqual(repr(a), repr(b), frame.hex())
            accepted += a != "DROP"
        self.assertGreater(accepted, 500)

    def test_state_order(self):
        for now, kept, newer in [(2, 1, True), (1, 1, False), (1, 2, False), (0, 0xFFFFFFFF, True),
                                 (0xFFFFFFFF, 0, False)]:
            self.assertEqual(r1.state_newer(now, kept), newer)
            self.assertEqual(C.i1r1_state_newer(now, kept), newer)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main()
