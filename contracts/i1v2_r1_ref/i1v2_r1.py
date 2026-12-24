"""I1 v2 addendum r1, host reference (../i1_device_edge_packet_v2_addendum_r1.md).

Adds to I1 v2, without changing a byte of any frame I1 v2 already defines:
  * payload_encoding (packet offset 43, reserved_tensor of I1 v2): RICE-V1 bodies for s0 and S0c v1;
  * batch: n = 1..16 beats of s0 in one request (dimensions[0] = n);
  * flag 0x0004 EDGE_STATE: the answer carries a 16-byte snapshot of the edge queue;
  * message 0x04 EDGE_STATUS: the same snapshot, sent by the edge while no request is running.
Framing, validation order and codecs only; the tail is a callback. Host reference, not firmware or edge code.
"""
from __future__ import annotations

import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "i1v2_ref"))
import i1v2_reference as v2  # noqa: E402

FLAG_I2, FLAG_EDGE_STATE = v2.FLAG_I2_TRANSFORMED, 0x0004
MSG_EDGE_STATUS = 0x04
ENC_RAW, ENC_RICE1 = 0x00, 0x01
SPLIT_S0, SPLIT_S0C = 256, 272
S0C_LENGTH = 46
MAX_BEATS = 16
STATE_BYTES = 16
STATE_VERSION = 1
STATE_ACTIVE_JOB, STATE_SVC_VALID = 0x01, 0x02
INVALID_PAYLOAD_ENCODING = 0x0015
STATUS = dict(v2.STATUS, INVALID_PAYLOAD_ENCODING=INVALID_PAYLOAD_ENCODING)
STATUS_NAME = {value: name for name, value in STATUS.items()}
K_MAX = 7
# One body: 2 bytes + at least 1 bit and at most 11 bits (k = 7, z <= 508) per difference.
BODY_MIN = {SPLIT_S0: 47, SPLIT_S0C: 8}
BODY_MAX = {SPLIT_S0: 496, SPLIT_S0C: 64}

Drop = v2.Drop


class Reject(Exception):
    """state_allowed: the answer may carry the edge state (the frame got past check B6)."""

    def __init__(self, name: str, request_id: int, want_state: bool = False) -> None:
        super().__init__(name)
        self.name, self.status, self.request_id, self.want_state = name, STATUS[name], request_id, want_state


class RiceError(ValueError):
    pass


# --- RICE-V1 ---------------------------------------------------------------------------------------------------

def _signed(q) -> list[int]:
    values = [b - 256 if b > 127 else b for b in bytes(q)]
    if -128 in values:
        raise ValueError("q must not contain -128")
    return values


def rice_encode(q: bytes) -> bytes:
    """Body of one beat; q = the INT8 values as bytes (two's complement)."""
    v = _signed(q)
    if not v:
        raise ValueError("empty beat")
    zz = [2 * d if d >= 0 else -2 * d - 1 for d in (b - a for a, b in zip(v, v[1:]))]
    k = min(range(K_MAX + 1), key=lambda p: sum((z >> p) + 1 + p for z in zz))   # ties: smallest k
    bits = "".join("0" * (z >> k) + "1" + (format(z & ((1 << k) - 1), f"0{k}b") if k else "") for z in zz)
    bits += "0" * (-len(bits) % 8)
    return bytes([v[0] & 0xFF, k]) + (int(bits, 2).to_bytes(len(bits) // 8, "big") if bits else b"")


def rice_decode(body: bytes, count: int) -> tuple[bytes, int]:
    """One body from the start of `body`: (q bytes, bytes consumed)."""
    if len(body) < 2 or body[1] > K_MAX:
        raise RiceError("header")
    value = body[0] - 256 if body[0] > 127 else body[0]
    if value == -128:
        raise RiceError("value")
    k, out, end = body[1], [value], 8 * (len(body) - 2)
    bits = format(int.from_bytes(body[2:], "big"), f"0{end}b") if end else ""
    at = 0
    for _ in range(count - 1):
        stop = bits.find("1", at)
        if stop < 0 or stop + 1 + k > end:
            raise RiceError("truncated")
        z = ((stop - at) << k) | (int(bits[stop + 1:stop + 1 + k], 2) if k else 0)
        value += -(z >> 1) - 1 if z & 1 else z >> 1
        if z > 508 or not -127 <= value <= 127:
            raise RiceError("value")
        out.append(value)
        at = stop + 1 + k
    used = (at + 7) // 8
    if "1" in bits[at:8 * used]:
        raise RiceError("padding")
    return bytes(x & 0xFF for x in out), 2 + used


# --- edge state ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class EdgeState:
    queue_jobs: int      # jobs waiting, the job in service not counted
    active_job: bool     # a job is in service at the snapshot
    t_svc_us: int        # mean service time, 0 = not known yet
    state_seq: int
    edge_time_ms: int

    def pack(self) -> bytes:
        flags = (STATE_ACTIVE_JOB if self.active_job else 0) | (STATE_SVC_VALID if self.t_svc_us else 0)
        return struct.pack("<BBHIII", STATE_VERSION, flags, min(self.queue_jobs, 0xFFFF), self.t_svc_us,
                           self.state_seq & 0xFFFFFFFF, self.edge_time_ms & 0xFFFFFFFF)


def unpack_state(block: bytes) -> EdgeState:
    version, flags, queue, t_svc, seq, time_ms = struct.unpack("<BBHIII", block)
    if version != STATE_VERSION or flags & ~3 or bool(flags & STATE_SVC_VALID) != (t_svc != 0):
        raise Drop("STATE")
    return EdgeState(queue, bool(flags & STATE_ACTIVE_JOB), t_svc, seq, time_ms)


def state_newer(now: int, kept: int) -> bool:
    return 0 < (now - kept) & 0xFFFFFFFF < 0x80000000


# --- device -> edge --------------------------------------------------------------------------------------------

def encode_request(request_id: int, model_profile_id: int, split_id: int, channels: int, length: int,
                   scales: list, beats: list, *, encoding: int = ENC_RAW, want_state: bool = False) -> bytes:
    """Request without I2. beats: list of n q tensors (bytes, C*L each); scales: n*C values, beat by beat."""
    n = len(beats)
    payload = b"".join(beats) if encoding == ENC_RAW else b"".join(rice_encode(q) for q in beats)
    metadata = (struct.pack("<IHBBBBbBI", model_profile_id, split_id, v2.DTYPE_INT8, v2.LAYOUT_NCL, 3,
                            v2.SCHEME_PER_CHANNEL, 0 if n > 1 else 1, encoding, n * channels * length)
                + struct.pack("<4I", n, channels, length, n * channels)
                + struct.pack(f"<{n * channels}f", *scales) + bytes(4 * n * channels))
    return v2.frame(v2.MSG_REQUEST, FLAG_EDGE_STATE if want_state else 0, request_id, metadata, b"", payload)


def encode_s0(request_id: int, model_profile_id: int, scales: list, beats: list, *, rice: bool,
              want_state: bool = False) -> bytes:
    """s0 as the device sends it: RICE-V1 unless the bodies are not shorter than the raw payload (§3.2)."""
    if rice and sum(len(rice_encode(q)) for q in beats) >= 360 * len(beats):
        rice = False
    return encode_request(request_id, model_profile_id, SPLIT_S0, 1, 360, scales, beats,
                          encoding=ENC_RICE1 if rice else ENC_RAW, want_state=want_state)


@dataclass(frozen=True)
class Request:
    request_id: int
    flags: int
    split: v2.Split
    beats: int
    encoding: int
    scales: tuple        # beats * channels
    payload: bytes
    inner: v2.Request | None   # the I1 v2 request when I2 is used

    @property
    def want_state(self) -> bool:
        return bool(self.flags & FLAG_EDGE_STATE)


def parse_request(packet: bytes, profile: v2.Profile) -> Request:
    """Checks of I1 v2 §7 in the same order, with the changes of addendum §6. Raises Drop or Reject."""
    h = v2.parse_envelope(packet, profile.max_packet)
    rid, want = h.request_id, False

    def need(ok: bool, name: str) -> None:
        if not ok:
            raise Reject(name, rid, want)

    need(h.version == v2.VERSION, "UNSUPPORTED_VERSION")
    need(h.message_type == v2.MSG_REQUEST, "INVALID_MESSAGE_TYPE")
    need(rid != 0, "INVALID_REQUEST_ID")
    need(not (h.reserved_0 or h.reserved_1), "INVALID_LENGTH")
    need(h.flags & ~(FLAG_I2 | FLAG_EDGE_STATE) == 0, "UNSUPPORTED_FLAGS")
    want, i2 = bool(h.flags & FLAG_EDGE_STATE), bool(h.flags & FLAG_I2)
    if i2:   # only the state flag is new: check the frame as I1 v2 does
        try:
            inner = v2.parse_request(v2.recrc(packet[:6] + struct.pack("<H", FLAG_I2) + packet[8:]), profile)
        except v2.Reject as error:
            raise Reject(error.name, rid, want) from None
        return Request(rid, h.flags, inner.split, 1, ENC_RAW, inner.scales, inner.payload, inner)
    need(h.nonce_length == 0, "INVALID_NONCE")
    need(h.payload_length <= profile.max_payload, "PAYLOAD_TOO_LARGE")
    m = packet[v2.FIXED_HEADER:v2.FIXED_HEADER + h.metadata_length]
    need(len(m) >= 16, "INVALID_LENGTH")
    model, split_id, dtype, layout, ndim, scheme, axis, encoding, count = struct.unpack_from("<IHBBBBbBI", m, 0)
    need(model == profile.model_profile_id, "UNKNOWN_MODEL_PROFILE")
    split = (v2.Split(SPLIT_S0C, 0, 1, S0C_LENGTH, True) if split_id == SPLIT_S0C
             else profile.splits.get(split_id))
    need(split is not None, "UNSUPPORTED_SPLIT")
    need(dtype == v2.DTYPE_INT8, "UNSUPPORTED_DTYPE")
    need(layout == v2.LAYOUT_NCL, "UNSUPPORTED_LAYOUT")
    allowed = {SPLIT_S0: (ENC_RAW, ENC_RICE1), SPLIT_S0C: (ENC_RICE1,)}.get(split_id, (ENC_RAW,))
    need(ndim == 3 and encoding in allowed, "INVALID_TENSOR_METADATA")
    need(scheme == v2.SCHEME_PER_CHANNEL and axis in (0, 1), "UNSUPPORTED_QUANTIZATION")
    need(len(m) >= v2.REQUEST_PREFIX_BYTES, "INVALID_LENGTH")
    n, c, l, quant_count = struct.unpack_from("<4I", m, 16)
    need(1 <= n <= (MAX_BEATS if split_id == SPLIT_S0 else 1) and (c, l) == (split.channels, split.length)
         and count == n * c * l, "INVALID_TENSOR_METADATA")
    need(axis == (0 if n > 1 else 1), "UNSUPPORTED_QUANTIZATION")
    if encoding == ENC_RAW:
        need(h.payload_length == count, "INVALID_LENGTH")
    else:
        top = min(n * BODY_MAX[split_id], count - 1 if split_id == SPLIT_S0 else n * BODY_MAX[split_id])
        need(n * BODY_MIN[split_id] <= h.payload_length <= top, "INVALID_LENGTH")
    need(quant_count == n * c, "UNSUPPORTED_QUANTIZATION")
    need(h.metadata_length == v2.REQUEST_PREFIX_BYTES + 8 * quant_count, "INVALID_LENGTH")
    bits = struct.unpack_from(f"<{quant_count}I", m, 32)
    need(all(v2.scale_is_fp16_normal(b) for b in bits) and not any(m[32 + 4 * quant_count:]),
         "UNSUPPORTED_QUANTIZATION")
    scales = struct.unpack_from(f"<{quant_count}f", m, 32)
    return Request(rid, h.flags, split, n, encoding, scales,
                   bytes(packet[h.header_length:h.header_length + h.payload_length]), None)


def recover_beats(r: Request, keys: dict | None = None) -> list[bytes]:
    """The n INT8 tensors. Raises Reject."""
    if r.inner is not None:
        try:
            return [v2.recover_q(r.inner, keys or {})]
        except v2.Reject as error:
            raise Reject(error.name, r.request_id, r.want_state) from None
    size = r.split.channels * r.split.length
    if r.encoding == ENC_RAW:
        if 0x80 in r.payload:
            raise Reject("UNSUPPORTED_QUANTIZATION", r.request_id, r.want_state)
        return [r.payload[i * size:(i + 1) * size] for i in range(r.beats)]
    out, at = [], 0
    try:
        for _ in range(r.beats):
            q, used = rice_decode(r.payload[at:], size)
            out.append(q)
            at += used
        if at != len(r.payload):
            raise RiceError("spare bytes")
    except RiceError:
        raise Reject("INVALID_PAYLOAD_ENCODING", r.request_id, r.want_state) from None
    return out


def dequantize(q: bytes, scales: tuple, length: int) -> list:
    """NCL float32 values of one beat (INT8 x FP16 scale, rounded once to float32)."""
    return [struct.unpack("<f", struct.pack("<f", (b - 256 if b > 127 else b) * scales[i // length]))[0]
            for i, b in enumerate(q)]


# --- edge -> device --------------------------------------------------------------------------------------------

def encode_response(request_id: int, logits: list, state: EdgeState | None = None) -> bytes:
    """logits: 5*n finite values, beat by beat."""
    if not logits or len(logits) % 5 or len(logits) > 5 * MAX_BEATS or not all(map(math.isfinite, logits)):
        raise ValueError("5*n finite logits")
    metadata = struct.pack("<HBBI", 0, v2.RESULT_SCORE_VECTOR, v2.RESULT_DTYPE_FLOAT32, len(logits))
    return v2.frame(v2.MSG_RESPONSE, FLAG_EDGE_STATE if state else 0, request_id,
                    metadata + (state.pack() if state else b""), b"", struct.pack(f"<{len(logits)}f", *logits))


def encode_error(request_id: int, status: int, state: EdgeState | None = None) -> bytes:
    if status == 0 or status not in STATUS_NAME:
        raise ValueError("known non-OK status")
    return v2.frame(v2.MSG_ERROR, FLAG_EDGE_STATE if state else 0, request_id,
                    struct.pack("<HBBI", status, 0, 0, 0) + (state.pack() if state else b""), b"", b"")


def encode_edge_status(state: EdgeState) -> bytes:
    return v2.frame(MSG_EDGE_STATUS, 0, 0, state.pack(), b"", b"")


def receive_request(packet: bytes, profile: v2.Profile, tail, snapshot, keys: dict | None = None) -> bytes | None:
    """Edge pipeline without queue, cache or timing. tail(split_id, values) -> 5 logits of one beat; for
    SPLIT_S0C values are the 46 dequantized samples (S0C-V1 step 7 belongs to the tail callback). snapshot()
    is called after the last tail, just before the answer is built."""
    try:
        r = parse_request(packet, profile)
        logits = []
        for i, q in enumerate(recover_beats(r, keys)):
            c = r.split.channels
            values = dequantize(q, r.scales[i * c:(i + 1) * c], r.split.length)
            logits += tail(r.split.split_id, values) if r.split.edge_tail else values
        if not all(map(math.isfinite, logits)):
            raise Reject("INFERENCE_FAILED", r.request_id, r.want_state)
    except Drop:
        return None
    except Reject as error:
        return encode_error(error.request_id, error.status, snapshot() if error.want_state else None)
    return encode_response(r.request_id, logits, snapshot() if r.want_state else None)


def parse_from_edge(frame: bytes, expected_request_id: int, beats: int = 1) -> tuple:
    """Device side: ('STATUS', None, state) | ('OK', logits, state|None) | ('ERROR', status, state|None).
    expected_request_id = 0: no request is waiting. Raises Drop."""
    h = v2.parse_envelope(frame, 6380)
    if h.version != v2.VERSION or h.reserved_0 or h.reserved_1 or h.nonce_length or h.payload_length > 5760:
        raise Drop("HEADER")
    m = frame[v2.FIXED_HEADER:h.header_length]
    if h.message_type == MSG_EDGE_STATUS:
        if h.flags or h.request_id or h.payload_length or len(m) != STATE_BYTES:
            raise Drop("EDGE_STATUS")
        return "STATUS", None, unpack_state(m)
    if h.message_type not in (v2.MSG_RESPONSE, v2.MSG_ERROR) or not expected_request_id \
            or h.request_id != expected_request_id or h.flags not in (0, FLAG_EDGE_STATE):
        raise Drop("RESPONSE_HEADER")
    if len(m) != 8 + (STATE_BYTES if h.flags else 0):
        raise Drop("RESPONSE_HEADER")
    state = unpack_state(m[8:]) if h.flags else None
    status, result_type, dtype, count = struct.unpack_from("<HBBI", m, 0)
    if h.message_type == v2.MSG_ERROR:
        if status == 0 or status not in STATUS_NAME or (result_type, dtype, count, h.payload_length) != (0,) * 4:
            raise Drop("ERROR_RESULT")
        return "ERROR", status, state
    if (status, result_type, dtype, count, h.payload_length) != (0, 2, 2, 5 * beats, 20 * beats):
        raise Drop("RESULT")
    logits = list(struct.unpack_from(f"<{count}f", frame, h.header_length))
    if not all(map(math.isfinite, logits)):
        raise Drop("NON_FINITE")
    return "OK", logits, state
