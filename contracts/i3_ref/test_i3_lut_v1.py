"""Test host cho contract I3 v1 (NHÁP v1-draft5): python -B contracts/i3_ref/test_i3_lut_v1.py"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_example_week10 as builder  # noqa: E402
import i3_lut_v1 as lut  # noqa: E402

EXAMPLE = HERE / "lut_example_week10.json"


def first(doc: dict, metric: str) -> dict:
    return next(r for r in doc["rows"] if r["metric"] == metric)


SHA_A = "a" * 64


def payload_row(**kw) -> dict:
    r = {"row_id": "ds1val-s0-s0c-payload_b-mean", "action_id": "s0-s0c", "radio_id": None, "dataset": "DS1_val",
         "path": "codec_ref", "metric": "payload_B", "unit": "B", "stat": "mean", "value": 38.4, "ci95_low": None,
         "ci95_high": None, "ci_method": "none", "n": 9523, "n_unit": "beat", "attack": None,
         "checkpoint_sha256": None, "protocol_sha256": SHA_A, "source_id": "sv1-w10-alls",
         "note": "thử nghiệm: số giả cho test"}
    r.update(kw)
    return r


def edge_rows(decode: float, tail: float, total: float) -> list[dict]:
    rows = []
    for metric, v in (("t_decode_ms", decode), ("t_tail_ms", tail), ("t_edge_ms", total)):
        rows.append({"row_id": f"h6-s0-s0c-{metric}".lower(), "action_id": "s0-s0c", "radio_id": "base",
                     "dataset": "bench", "path": "bench", "metric": metric, "unit": "ms", "stat": "mean", "value": v,
                     "ci95_low": None, "ci95_high": None, "ci_method": "none", "n": 200, "n_unit": "cycle",
                     "attack": None, "checkpoint_sha256": None, "protocol_sha256": SHA_A, "source_id": "sv1-w10-alls",
                     "firmware_build": "test", "note": "thử nghiệm: số giả cho test"})
    return rows


def expect_fail(doc: dict, rule: str, label: str) -> None:
    errors = lut.check(doc)
    assert any(e.startswith(rule) for e in errors), f"{label}: cần lỗi {rule}, nhận {errors}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    doc = lut.load(EXAMPLE)
    assert lut.check(doc) == [], "file ví dụ phải hợp lệ"
    assert lut.canonical_bytes(builder.build()) == EXAMPLE.read_bytes(), "file ví dụ phải tái tạo đúng từng byte"

    cases = []

    def case(rule, label, mutate):
        d = copy.deepcopy(doc)
        mutate(d)
        cases.append((rule, label, d))

    case("L1", "sai schema", lambda d: d.update(schema="asi-i3-lut/0"))
    case("L2", "CONFIRMED thiếu xác nhận", lambda d: d.update(status="CONFIRMED"))
    case("L3", "s10 gửi dữ liệu", lambda d: d["actions"][3].update(sends_data=True))
    case("L3", "s0 payload tensor", lambda d: d["actions"][0].update(payload="tensor_int8"))
    case("L3", "có rho2", lambda d: d["actions"][2].update(rho="rho2"))
    case("L4", "interval không bội 1,25", lambda d: d["radio_states"][0].update(conn_interval_ms=16.0))
    case("L5", "đường dẫn tuyệt đối", lambda d: d["sources"][0].update(path="D:/HUST/x.json"))
    case("L6", "trùng row_id", lambda d: d["rows"].append(copy.deepcopy(d["rows"][0])))
    case("L7", "sai đơn vị", lambda d: first(d, "E_dev_uJ").update(unit="mJ"))
    case("L7", "chỉ số lạ", lambda d: first(d, "E_dev_uJ").update(metric="E_head_uJ"))
    case("L8", "action lạ", lambda d: first(d, "E_dev_uJ").update(action_id="s5-int8"))
    case("L9", "số bàn thiếu firmware", lambda d: first(d, "E_cycle_uJ").pop("firmware_build"))
    case("L10", "Π thiếu checkpoint", lambda d: first(d, "Pi").update(checkpoint_sha256=None))
    case("L11", "Π thiếu tấn công", lambda d: first(d, "Pi").update(attack=None))
    case("L12", "giá trị ngoài CI95", lambda d: first(d, "E_cycle_uJ").update(value=1e9))
    case("L12", "không CI và không note", lambda d: first(d, "P_conn_mW").pop("note"))
    case("L13", "Π > 1", lambda d: first(d, "Pi").update(value=1.2, ci95_high=1.3))
    case("L15", "fit thiếu slope", lambda d: d.update(rows=[r for r in d["rows"] if r["metric"] != "t_wait_ms_per_job"]))
    # draft2
    case("L5", "nguồn thiếu kind", lambda d: d["sources"][0].pop("kind"))
    case("L5", "kind lạ", lambda d: d["sources"][0].update(kind="raw"))
    case("L7", "t_rx_ms đã bỏ", lambda d: first(d, "t_edge_ms").update(metric="t_rx_ms"))
    case("L9", "Π trên codec_ref", lambda d: first(d, "Pi").update(path="codec_ref"))
    case("L13", "n_patients = 0", lambda d: first(d, "Pi").update(n_patients=0))
    case("L13", "percentile_draws thiếu n_draws", lambda d: first(d, "Pi").update(ci_method="percentile_draws"))
    case("L13", "n_draws khi không percentile_draws", lambda d: first(d, "Pi").update(n_draws=200))
    case("L9", "payload_B trên bench", lambda d: d["rows"].append(payload_row(dataset="bench", path="bench")))
    case("L9", "payload_B stat median", lambda d: d["rows"].append(payload_row(stat="median")))
    case("L13", "payload_B âm", lambda d: d["rows"].append(payload_row(value=-1.0)))
    case("L17", "decode + tail > tổng", lambda d: d["rows"].extend(edge_rows(decode=60.0, tail=49.85, total=82.74)))
    # draft4
    case("L3", "payload p3 đã bỏ", lambda d: d["actions"][2].update(s=1, payload="p3"))
    case("L3", "s10 tên cũ", lambda d: d["actions"][3].update(action_id="s10"))
    case("L3", "s10-fp32 khai head int8", lambda d: d["actions"][3].update(head="int8"))
    case("L3", "head INT8 ở s2", lambda d: d["actions"][2].update(head="int8"))
    case("L3", "thiếu head", lambda d: d["actions"][0].pop("head"))
    case("L3", "frame_B bằng payload_B", lambda d: d["actions"][0].update(frame_B=d["actions"][0]["payload_B"]))
    case("L3", "S0c có frame_B cố định", lambda d: d["actions"][1].update(frame_B=112))
    case("L7", "E_tx_full_uJ đã bỏ", lambda d: first(d, "E_comm_uJ").update(metric="E_tx_full_uJ"))
    case("L9", "s10-fp32 dùng path INT8_full", lambda d: first(d, "macro_F1").update(path="INT8_full"))
    case("L18", "E_echo_uJ thiếu frame_B", lambda d: first(d, "E_echo_uJ").pop("frame_B"))
    case("L18", "frame_B ở E_dev_uJ", lambda d: first(d, "E_dev_uJ").update(frame_B=436))
    case("L19", "E_comm_uJ ở s10", lambda d: first(d, "E_comm_uJ").update(action_id="s10-fp32"))
    case("L19", "E_comm_uJ ở off", lambda d: first(d, "E_comm_uJ").update(radio_id="off"))
    case("L19", "E_comm_uJ stat median", lambda d: first(d, "E_comm_uJ").update(stat="median"))
    # draft5
    case("L11", "Π ở s10", lambda d: first(d, "Pi").update(action_id="s10-fp32"))
    for rule, label, d in cases:
        expect_fail(d, rule, label)

    good = copy.deepcopy(doc)
    good["rows"].append(payload_row())
    good["rows"].extend(edge_rows(decode=32.75, tail=49.85, total=82.74))
    int8 = copy.deepcopy(first(good, "macro_F1"))
    int8.update(row_id="ds1val-s2-int8ref-macro_f1", action_id="s2-int8", path="INT8_ref")
    good["rows"].append(int8)
    good["actions"].append({"action_id": "s10-int8", "s": 10, "payload": "none", "head": "int8", "rho": "rho0",
                            "sends_data": False, "payload_B": 0, "frame_B": 0})
    full = copy.deepcopy(first(good, "macro_F1"))
    full.update(row_id="ds1val-s10-int8full-macro_f1", action_id="s10-int8", path="INT8_full")
    good["rows"].append(full)
    assert lut.check(good) == [], f"dòng hợp lệ của draft2, draft4 bị từ chối: {lut.check(good)}"
    case_raw = copy.deepcopy(good)
    case_raw["rows"][-1].update(path="FP32", row_id="ds1val-s10-int8-fp32-macro_f1")
    expect_fail(case_raw, "L9", "s10-int8 chấm bằng path FP32")

    with tempfile.TemporaryDirectory() as tmp:
        crlf = Path(tmp) / "crlf.json"
        crlf.write_bytes(EXAMPLE.read_bytes().replace(b"\n", b"\r\n"))
        try:
            lut.load(crlf)
        except lut.LutError as exc:
            assert str(exc).startswith("L16"), exc
        else:
            raise AssertionError("CRLF phải bị từ chối")
        nan = Path(tmp) / "nan.json"
        text = json.dumps(json.loads(EXAMPLE.read_text(encoding="utf-8")))
        nan.write_text(text.replace('"value": ' + json.dumps(doc["rows"][0]["value"]), '"value": NaN', 1),
                       encoding="utf-8")
        try:
            lut.load(nan)
        except lut.LutError as exc:
            assert str(exc).startswith("L12"), exc
        else:
            raise AssertionError("NaN phải bị từ chối")

    print(f"PASS test_i3_lut_v1: file ví dụ {len(doc['rows'])} dòng hợp lệ và tái tạo đúng; "
          f"{len(cases) + 3} trường hợp sai bị từ chối")
    return 0


if __name__ == "__main__":
    sys.exit(main())
