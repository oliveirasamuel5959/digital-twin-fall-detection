"""The probe's records are the raw evidence every network metric is computed from (spec/09 I1)."""

import json

from digitaltwin.probe.records import marker_record, mqtt_record, sse_data, sse_record


def test_mqtt_record_keeps_arrival_time_size_and_join_keys():
    payload = json.dumps(
        {"device_id": "d", "seq": 7, "prediction_id": "p", "window_end_utc": "2026-01-01T00:00:00Z"}
    ).encode()

    record = mqtt_record("fall/v1/devices/d/telemetry", payload, 123)

    assert record["kind"] == "mqtt"
    assert record["recv_ns"] == 123
    assert record["bytes"] == len(payload)
    assert (record["device_id"], record["seq"], record["prediction_id"]) == ("d", 7, "p")
    assert record["window_end_utc"] == "2026-01-01T00:00:00Z"


def test_unparseable_payload_is_recorded_not_dropped():
    record = mqtt_record("/json/falltwin/x/attrs", b"\xffnot json", 5)

    assert record["bytes"] == 9
    assert record["seq"] is None
    assert "not json" in record["payload"]


def test_sse_stream_yields_only_twin_data_lines():
    lines = [b": keepalive\n", b"\n", b"event: twin\n", b'data: {"device_id": "d"}\n', b"\n"]

    (data,) = list(sse_data(lines))

    assert sse_record(data, 9)["device_id"] == "d"
    assert sse_record(data, 9)["kind"] == "sse"


def test_marker_records_a_fall_onset():
    assert marker_record(42) == {"kind": "marker", "label": "fall_onset", "recv_ns": 42}
