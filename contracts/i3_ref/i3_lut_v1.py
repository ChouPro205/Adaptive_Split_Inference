"""I3 v1: kiểm tra file lut.json (contract `contracts/i3_lut_v1.md`, bản NHÁP v1-draft5).

Chỉ dùng thư viện chuẩn. Cách dùng:
    python -B contracts/i3_ref/i3_lut_v1.py check <lut.json>
    python -B contracts/i3_ref/i3_lut_v1.py sha <lut.json>   # SHA-256 của bản chuẩn hóa

Mọi luật đánh số L1…L19 khớp mục 6 của contract.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

SCHEMA = "asi-i3-lut/1"
STATUSES = {"DRAFT", "CONFIRMED"}
ROLES = {"SV1", "SV2", "SV3"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")

PAYLOADS = {"raw", "rice", "s0c", "tensor_int8", "none"}
PER_BEAT_PAYLOADS = {"rice", "s0c"}  # độ dài đổi theo nhịp: payload_B, frame_B của hành động là null
HEADS = {"fp32", "int8"}
PHYS = {"1M", "2M", "coded_s8"}
DATASETS = {"bench", "DS1", "DS1_val", "DS2"}
PATHS = {"bench", "FP32", "INT8_ref", "INT8_full", "DPU", "codec_ref"}
ML_PATHS = {"FP32", "INT8_ref", "INT8_full", "DPU"}
ML_DATASETS = {"DS1", "DS1_val", "DS2"}
STATS = {"mean", "median", "p95", "max", "point", "estimate", "fit_intercept", "fit_slope"}
CI_METHODS = {"t", "bootstrap_block", "bootstrap", "percentile_draws", "fit_ols", "wilson", "none"}
N_UNITS = {"cycle", "beat", "patient", "session", "fit_point", "window", "block"}
OWNERS = {"SV1", "SV2", "SV3"}
SOURCE_KINDS = {"summary", "per_beat"}
EDGE_SUM_TOL_MS = 0.005

# Từ vựng chỉ số (contract mục 5): tên -> (đơn vị, nhóm, chủ sở hữu số đo).
METRICS = {
    # Thiết bị (SV1), đo trên bàn
    "E_dev_uJ": ("uJ", "device", "SV1"),
    "t_dev_ms": ("ms", "device", "SV1"),
    "E_enc_uJ": ("uJ", "device", "SV1"),
    "t_enc_ms": ("ms", "device", "SV1"),
    "E_tx_D2_uJ": ("uJ", "device", "SV1"),
    "t_tx_D2_ms": ("ms", "device", "SV1"),
    # Năng lượng gửi + chờ trên mức giữ kết nối, hàng đợi trống: C(a, c) của protocol G5 v2 §5.2
    "E_comm_uJ": ("uJ", "device", "SV1"),
    # M(B, c) và cửa sổ D2 của ECHO-ACK H5: dòng theo độ dài khung, có trường frame_B
    "E_echo_uJ": ("uJ", "device", "SV1"),
    "t_tx_echo_ms": ("ms", "device", "SV1"),
    "E_wait_D3_uJ": ("uJ", "device", "SV1"),
    "t_wait_D3_ms": ("ms", "device", "SV1"),
    "E_cycle_uJ": ("uJ", "device", "SV1"),
    "t_cycle_ms": ("ms", "device", "SV1"),
    "P_conn_mW": ("mW", "device", "SV1"),
    "P_off_mW": ("mW", "device", "SV1"),
    "dP_wait_mW": ("mW", "device", "SV1"),
    "dE_sec_uJ": ("uJ", "device", "SV1"),
    "dP_sec_mW": ("mW", "device", "SV1"),
    "dP_status_mW": ("mW", "device", "SV1"),
    "E_link_uJ": ("uJ", "device", "SV1"),
    "t_link_ms": ("ms", "device", "SV1"),
    "E_sw_uJ": ("uJ", "device", "SV1"),
    "t_sw_ms": ("ms", "device", "SV1"),
    "E_ctrl_uJ": ("uJ", "device", "SV1"),
    "t_ctrl_ms": ("ms", "device", "SV1"),
    # Hệ số mô hình (SV1): đi theo cặp intercept/slope cùng model_id
    "t_wait_ms": ("ms", "edge", "SV1"),
    "t_wait_ms_per_job": ("ms/job", "edge", "SV1"),
    # Edge (SV2), biên đo theo protocol G5 v2 §5.1
    "t_q_ms": ("ms", "edge", "SV2"),
    "t_switch_ms": ("ms", "edge", "SV2"),
    "t_decode_ms": ("ms", "edge", "SV2"),
    "t_tail_ms": ("ms", "edge", "SV2"),
    "t_edge_ms": ("ms", "edge", "SV2"),
    "t_svc_ms": ("ms", "edge", "SV2"),
    # Ghép marker D3 của dongle với log KV260 (SV1), thay t_rx_ms của draft1
    "t_air_rt_ms": ("ms", "edge", "SV1"),
    # Dữ liệu: cỡ payload phụ thuộc từng nhịp (S0c, Rice), theo tập dữ liệu
    "payload_B": ("B", "data", "SV3"),
    # ML và riêng tư (SV3)
    "macro_F1": ("1", "ml", "SV3"),
    "Pi": ("1", "privacy", "SV3"),
    "Pi_k10": ("1", "privacy", "SV3"),
}
FIT_STATS = {"fit_intercept", "fit_slope"}
FRAME_METRICS = {"E_echo_uJ", "t_tx_echo_ms"}
FRAME_FIXED_B, FRAME_PER_CHANNEL_B = 68, 6      # I1 v2: khung = payload_B + 68 + 6·C (payload_B đã có 2 B scale mỗi kênh)
TOP_KEYS = {"schema", "lut_id", "status", "created_utc", "energy_reference", "protocol", "confirmations",
            "actions", "radio_states", "sources", "rows"}
ROW_KEYS = {"row_id", "action_id", "radio_id", "dataset", "path", "metric", "unit", "stat", "value",
            "ci95_low", "ci95_high", "ci_method", "n", "n_unit", "session_means", "session_range_pct",
            "value_core", "model_id", "regressor", "attack", "checkpoint_sha256", "protocol_sha256",
            "firmware_build", "source_id", "note", "n_patients", "n_beats", "n_draws", "frame_B"}
ROW_REQUIRED = {"row_id", "action_id", "radio_id", "dataset", "path", "metric", "unit", "stat", "value",
                "ci95_low", "ci95_high", "ci_method", "n", "n_unit", "attack", "checkpoint_sha256",
                "protocol_sha256", "source_id"}


class LutError(ValueError):
    pass


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _need(cond: bool, rule: str, msg: str, errors: list[str]) -> None:
    if not cond:
        errors.append(f"{rule}: {msg}")


def canonical_bytes(doc: dict) -> bytes:
    """Bản chuẩn hóa: UTF-8, sort_keys, indent 1, LF, kết thúc bằng một LF (L16)."""
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")


def check(doc: dict) -> list[str]:
    e: list[str] = []
    if not isinstance(doc, dict):
        return ["L1: gốc phải là object"]
    _need(doc.get("schema") == SCHEMA, "L1", f"schema phải là {SCHEMA}", e)
    _need(set(doc) == TOP_KEYS, "L1", f"khóa gốc phải đúng {sorted(TOP_KEYS)}, có {sorted(doc)}", e)
    _need(isinstance(doc.get("lut_id"), str) and bool(ID.match(doc.get("lut_id", ""))), "L1", "lut_id sai dạng", e)
    _need(doc.get("energy_reference") == "gross_5V_VBUS", "L1", "energy_reference phải là gross_5V_VBUS", e)
    proto = doc.get("protocol") or {}
    _need(isinstance(proto, dict) and isinstance(proto.get("id"), str)
          and bool(HEX64.match(str(proto.get("sha256", "")))), "L1", "protocol cần id và sha256", e)

    status = doc.get("status")
    _need(status in STATUSES, "L2", f"status phải thuộc {sorted(STATUSES)}", e)
    conf = doc.get("confirmations")
    _need(isinstance(conf, list), "L2", "confirmations phải là list", e)
    if isinstance(conf, list):
        roles = [c.get("role") for c in conf if isinstance(c, dict)]
        for c in conf:
            _need(isinstance(c, dict) and c.get("role") in ROLES and isinstance(c.get("date"), str)
                  and isinstance(c.get("commit"), str), "L2", f"confirmation sai: {c}", e)
        if status == "CONFIRMED":
            _need(set(roles) == ROLES and len(roles) == 3, "L2", "CONFIRMED cần đúng một xác nhận của SV1, SV2, SV3", e)

    actions = {}
    for a in doc.get("actions") or []:
        aid = a.get("action_id")
        _need(isinstance(aid, str) and bool(ID.match(aid)) and aid not in actions, "L3", f"action_id trùng/sai: {aid}", e)
        actions[aid] = a
        s, payload, sends = a.get("s"), a.get("payload"), a.get("sends_data")
        _need(isinstance(s, int) and not isinstance(s, bool) and 0 <= s <= 10, "L3", f"{aid}: s ngoài 0..10", e)
        _need(payload in PAYLOADS, "L3", f"{aid}: payload {payload}", e)
        _need(a.get("rho") == "rho0", "L3", f"{aid}: v1 chỉ có rho0 (nhánh R đóng 28/11)", e)
        _need(isinstance(sends, bool), "L3", f"{aid}: sends_data phải là bool", e)
        head = a.get("head")
        _need(head in HEADS, "L3", f"{aid}: head phải thuộc {sorted(HEADS)}", e)
        if s == 10:
            _need(payload == "none" and sends is False, "L3", f"{aid}: s10 không gửi dữ liệu", e)
            _need(aid == f"s10-{head}", "L3", f"{aid}: s10 phải tên s10-fp32 hoặc s10-int8, khớp head", e)
        elif s == 0:
            _need(payload in {"raw", "rice", "s0c"} and sends is True, "L3", f"{aid}: s0 cần payload raw/rice/s0c", e)
        elif isinstance(s, int):
            _need(payload == "tensor_int8" and sends is True, "L3", f"{aid}: s1..s9 gửi tensor_int8", e)
        if s != 10:
            _need(head == "fp32", "L3", f"{aid}: v1 chỉ có head INT8 ở s10", e)
        pb, fb = a.get("payload_B"), a.get("frame_B")
        _need(all(x is None or (isinstance(x, int) and not isinstance(x, bool) and x >= 0) for x in (pb, fb)), "L3",
              f"{aid}: payload_B, frame_B phải là số nguyên ≥ 0 hoặc null", e)
        if s == 10:
            _need(pb == 0 and fb == 0, "L3", f"{aid}: s10 có payload_B = frame_B = 0", e)
        elif payload in PER_BEAT_PAYLOADS:
            _need(pb is None and fb is None, "L3", f"{aid}: độ dài đổi theo nhịp thì payload_B, frame_B là null", e)
        elif isinstance(pb, int) and isinstance(fb, int):
            extra = fb - pb - FRAME_FIXED_B
            _need(extra >= FRAME_PER_CHANNEL_B and extra % FRAME_PER_CHANNEL_B == 0, "L3",
                  f"{aid}: frame_B phải bằng payload_B + 68 + 6·C", e)
        else:
            _need(False, "L3", f"{aid}: cần payload_B và frame_B", e)

    radios = {}
    for r in doc.get("radio_states") or []:
        rid = r.get("radio_id")
        _need(isinstance(rid, str) and bool(ID.match(rid)) and rid not in radios, "L4", f"radio_id trùng/sai: {rid}", e)
        radios[rid] = r
        if r.get("connected") is False:
            _need(rid == "off", "L4", "trạng thái không kết nối duy nhất tên off", e)
            continue
        _need(r.get("connected") is True, "L4", f"{rid}: connected", e)
        _need(r.get("phy") in PHYS, "L4", f"{rid}: phy", e)
        k = r.get("conn_interval_ms")
        _need(_finite(k) and 7.5 <= k <= 4000 and abs(k / 1.25 - round(k / 1.25)) < 1e-9, "L4",
              f"{rid}: conn_interval_ms phải là bội 1,25 trong [7,5; 4000]", e)
        lat = r.get("periph_latency")
        _need(isinstance(lat, int) and 0 <= lat <= 499, "L4", f"{rid}: periph_latency", e)
        dl = r.get("data_len_B")
        _need(isinstance(dl, int) and 27 <= dl <= 251, "L4", f"{rid}: data_len_B", e)
        _need(_finite(r.get("tx_power_dBm")), "L4", f"{rid}: tx_power_dBm", e)

    sources = {}
    for src in doc.get("sources") or []:
        sid = src.get("source_id")
        _need(isinstance(sid, str) and bool(ID.match(sid)) and sid not in sources, "L5", f"source_id trùng/sai: {sid}", e)
        sources[sid] = src
        _need(src.get("owner") in OWNERS, "L5", f"{sid}: owner", e)
        _need(src.get("kind") in SOURCE_KINDS, "L5", f"{sid}: kind phải thuộc {sorted(SOURCE_KINDS)}", e)
        _need(isinstance(src.get("path"), str) and not re.match(r"^[A-Za-z]:|^/|\\", src.get("path", "")),
              "L5", f"{sid}: path phải là đường dẫn tương đối trong repo, dùng /", e)
        _need(bool(HEX64.match(str(src.get("sha256", "")))), "L5", f"{sid}: sha256", e)
        _need(isinstance(src.get("commit"), str) and bool(re.match(r"^[0-9a-f]{7,40}$", src.get("commit", ""))),
              "L5", f"{sid}: commit", e)

    seen_ids, seen_keys, fits, edge_parts = set(), set(), {}, {}
    for row in doc.get("rows") or []:
        rid = row.get("row_id")
        tag = f"row {rid}"
        _need(isinstance(rid, str) and bool(ID.match(rid)) and rid not in seen_ids, "L6", f"{tag}: row_id trùng/sai", e)
        seen_ids.add(rid)
        _need(ROW_REQUIRED <= set(row) and set(row) <= ROW_KEYS, "L6",
              f"{tag}: thiếu {sorted(ROW_REQUIRED - set(row))} / thừa {sorted(set(row) - ROW_KEYS)}", e)
        metric = row.get("metric")
        _need(metric in METRICS, "L7", f"{tag}: metric {metric} không có trong từ vựng", e)
        if metric in METRICS:
            unit, group, _owner = METRICS[metric]
            _need(row.get("unit") == unit, "L7", f"{tag}: unit phải là {unit}", e)
        else:
            group = None
        _need(row.get("action_id") is None or row.get("action_id") in actions, "L8", f"{tag}: action_id lạ", e)
        _need(row.get("radio_id") is None or row.get("radio_id") in radios, "L8", f"{tag}: radio_id lạ", e)
        _need(row.get("source_id") in sources, "L8", f"{tag}: source_id lạ", e)
        _need(row.get("dataset") in DATASETS, "L9", f"{tag}: dataset", e)
        _need(row.get("path") in PATHS, "L9", f"{tag}: path", e)
        if group in ("device", "edge"):
            _need(row.get("dataset") == "bench" and row.get("path") == "bench", "L9", f"{tag}: số đo bàn dùng bench/bench", e)
            _need(isinstance(row.get("firmware_build"), str) and len(row.get("firmware_build", "")) > 0, "L9",
                  f"{tag}: số đo bàn cần firmware_build", e)
            _need(row.get("radio_id") is not None, "L9", f"{tag}: số đo bàn cần radio_id", e)
        if group in ("ml", "privacy"):
            _need(row.get("dataset") in ML_DATASETS and row.get("path") in ML_PATHS, "L9",
                  f"{tag}: số ML cần dataset DS* và path {sorted(ML_PATHS)}", e)
            _need(bool(HEX64.match(str(row.get("checkpoint_sha256") or ""))), "L10", f"{tag}: cần checkpoint_sha256", e)
            head = (actions.get(row.get("action_id")) or {}).get("head")
            if metric == "macro_F1":
                _need((row.get("path") == "INT8_full") == (head == "int8"), "L9",
                      f"{tag}: path INT8_full khi và chỉ khi hành động là s10-int8", e)
        if group == "data":
            _need(row.get("dataset") in ML_DATASETS and row.get("path") == "codec_ref"
                  and row.get("action_id") is not None and row.get("stat") in {"mean", "p95", "max"}, "L9",
                  f"{tag}: payload_B cần dataset DS*, path codec_ref, action_id và stat mean/p95/max", e)
        if group != "data":
            _need(row.get("path") != "codec_ref", "L9", f"{tag}: path codec_ref chỉ dành cho payload_B", e)
        _need(bool(HEX64.match(str(row.get("protocol_sha256") or ""))), "L10", f"{tag}: cần protocol_sha256", e)
        if row.get("checkpoint_sha256") is not None:
            _need(bool(HEX64.match(str(row.get("checkpoint_sha256")))), "L10", f"{tag}: checkpoint_sha256 sai dạng", e)
        if group == "privacy":
            _need(isinstance(row.get("attack"), str) and len(row.get("attack", "")) > 0, "L11", f"{tag}: Π cần attack", e)
            _need((actions.get(row.get("action_id")) or {}).get("sends_data") is not False, "L11",
                  f"{tag}: s10 không gửi gì nên không có dòng Π (ghi ở gaps.json)", e)
        else:
            _need(row.get("attack") is None, "L11", f"{tag}: attack chỉ dành cho Π", e)

        v, lo, hi, cim = row.get("value"), row.get("ci95_low"), row.get("ci95_high"), row.get("ci_method")
        _need(_finite(v), "L12", f"{tag}: value phải là số hữu hạn", e)
        _need(cim in CI_METHODS, "L12", f"{tag}: ci_method", e)
        if cim == "none":
            _need(lo is None and hi is None, "L12", f"{tag}: ci_method none thì ci95 null", e)
            _need(isinstance(row.get("note"), str) and len(row.get("note", "")) > 0, "L12",
                  f"{tag}: không có CI95 phải ghi lý do ở note", e)
        else:
            _need(_finite(lo) and _finite(hi) and _finite(v) and lo <= v <= hi, "L12",
                  f"{tag}: cần ci95_low ≤ value ≤ ci95_high", e)
        fb = row.get("frame_B")
        if metric in FRAME_METRICS:
            _need(isinstance(fb, int) and not isinstance(fb, bool) and fb >= 1 and row.get("action_id") is None, "L18",
                  f"{tag}: {metric} cần frame_B ≥ 1 và action_id null", e)
        else:
            _need(fb is None, "L18", f"{tag}: frame_B chỉ dành cho {sorted(FRAME_METRICS)}", e)
        stat = row.get("stat")
        if metric == "E_comm_uJ":
            act = actions.get(row.get("action_id")) or {}
            _need(act.get("sends_data") is True and (radios.get(row.get("radio_id")) or {}).get("connected") is True,
                  "L19", f"{tag}: E_comm_uJ cần hành động có gửi và trạng thái có kết nối", e)
            _need(stat in {"mean", "estimate"}, "L19", f"{tag}: E_comm_uJ dùng mean (đo) hoặc estimate (ước lượng)", e)
            if stat == "estimate":
                _need(isinstance(row.get("note"), str) and len(row.get("note", "")) > 0, "L19",
                      f"{tag}: E_comm_uJ ước lượng cần note ghi cách tính", e)
        _need(stat in STATS, "L12", f"{tag}: stat", e)
        if stat == "point":
            _need(cim == "none", "L12", f"{tag}: point không có CI", e)
        n = row.get("n")
        _need(isinstance(n, int) and not isinstance(n, bool) and n >= 1, "L13", f"{tag}: n ≥ 1", e)
        _need(row.get("n_unit") in N_UNITS, "L13", f"{tag}: n_unit", e)
        for key in ("n_patients", "n_beats", "n_draws"):
            x = row.get(key)
            _need(x is None or (isinstance(x, int) and not isinstance(x, bool) and x >= 1), "L13",
                  f"{tag}: {key} phải là số nguyên ≥ 1", e)
        _need((cim == "percentile_draws") == (row.get("n_draws") is not None), "L13",
              f"{tag}: n_draws có khi và chỉ khi ci_method = percentile_draws", e)
        if group in ("ml", "privacy") and _finite(v):
            _need(0.0 <= v <= 1.0, "L13", f"{tag}: {metric} phải trong [0, 1]", e)
        if group == "data" and _finite(v):
            _need(v >= 0.0, "L13", f"{tag}: payload_B phải ≥ 0", e)
        sm = row.get("session_means")
        if sm is not None:
            _need(isinstance(sm, dict) and len(sm) >= 1 and all(_finite(x) for x in sm.values()), "L14",
                  f"{tag}: session_means", e)
        for key in ("session_range_pct", "value_core"):
            _need(row.get(key) is None or _finite(row.get(key)), "L14", f"{tag}: {key}", e)

        mid = row.get("model_id")
        if stat in FIT_STATS:
            _need(isinstance(mid, str) and bool(ID.match(mid)) and isinstance(row.get("regressor"), str), "L15",
                  f"{tag}: hệ số fit cần model_id và regressor", e)
            fits.setdefault(mid, []).append(stat)
        else:
            _need(mid is None and row.get("regressor") is None, "L15", f"{tag}: model_id/regressor chỉ cho fit", e)

        key = (row.get("action_id"), row.get("radio_id"), row.get("dataset"), row.get("path"), metric, stat,
               row.get("attack"), mid, fb)
        _need(key not in seen_keys, "L6", f"{tag}: trùng khóa (action, radio, dataset, path, metric, stat, attack, model, frame_B)", e)
        seen_keys.add(key)
        if metric in ("t_decode_ms", "t_tail_ms", "t_edge_ms") and stat == "mean" and _finite(v):
            edge_parts.setdefault((row.get("action_id"), row.get("radio_id"), row.get("dataset"), row.get("path")),
                                  {})[metric] = v
    for mid, stats in fits.items():
        _need(sorted(stats) == ["fit_intercept", "fit_slope"], "L15", f"model {mid}: cần đúng một intercept + một slope", e)
    for k, parts in edge_parts.items():
        if len(parts) == 3:
            _need(parts["t_decode_ms"] + parts["t_tail_ms"] <= parts["t_edge_ms"] + EDGE_SUM_TOL_MS, "L17",
                  f"{k}: t_decode + t_tail > t_edge", e)
    return e


def _reject_constant(name: str):
    raise LutError(f"L12: không cho phép {name} (thiếu số thì bỏ dòng)")


def load(path: str | Path) -> dict:
    raw = Path(path).read_bytes()
    if b"\r\n" in raw:
        raise LutError("L16: file phải dùng LF")
    doc = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    if canonical_bytes(doc) != raw:
        raise LutError("L16: file chưa ở dạng chuẩn hóa (sort_keys, indent 1, LF cuối)")
    errors = check(doc)
    if errors:
        raise LutError("\n".join(errors))
    return doc


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 3 or argv[1] not in {"check", "sha"}:
        print(__doc__)
        return 2
    try:
        doc = load(argv[2])
    except (LutError, json.JSONDecodeError) as exc:
        print(f"FAIL {argv[2]}\n{exc}")
        return 1
    digest = hashlib.sha256(canonical_bytes(doc)).hexdigest()
    if argv[1] == "check":
        print(f"PASS {argv[2]}: {len(doc['rows'])} dòng, status {doc['status']}, sha256 {digest}")
    else:
        print(digest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
