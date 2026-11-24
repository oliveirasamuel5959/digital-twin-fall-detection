import json

import pytest

from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.schemas.telemetry import TelemetrySample

TOPIC = "fall/v1/devices/demo-esp32-01/telemetry"


def _payload(**overrides) -> str:
    base = {
        "schema_version": 1,
        "device_id": "demo-esp32-01",
        "boot_id": "b5ea3cb9-739a-4f02-81cf-92f87a754c1f",
        "seq": 0,
        "ts_utc": "2026-01-15T12:00:00Z",
        "accel": {"x": 0.1, "y": 0.2, "z": 9.8},
        "gyro": {"x": 0.0, "y": 0.0, "z": 0.0},
    }
    base.update(overrides)
    return json.dumps(base)


def test_valid_message_matches_topic():
    sample = validate_telemetry_message(TOPIC, _payload())
    assert isinstance(sample, TelemetrySample)
    assert sample.device_id == "demo-esp32-01"
    assert sample.seq == 0


def test_bytes_payload_accepted():
    assert validate_telemetry_message(TOPIC, _payload().encode()).device_id == "demo-esp32-01"


def test_malformed_json_rejected():
    with pytest.raises(ValueError):
        validate_telemetry_message(TOPIC, b"{not json")


def test_wrong_schema_version_rejected():
    with pytest.raises(ValueError):
        validate_telemetry_message(TOPIC, _payload(schema_version=2))


def test_topic_payload_device_mismatch_rejected():
    with pytest.raises(ValueError, match="mismatch"):
        validate_telemetry_message("fall/v1/devices/other-esp32/telemetry", _payload())


def test_non_telemetry_topic_rejected():
    with pytest.raises(ValueError):
        validate_telemetry_message("fall/v1/devices/demo-esp32-01/inference", _payload())


def test_non_finite_axis_rejected():
    payload = _payload(accel={"x": float("nan"), "y": 0.2, "z": 9.8})
    with pytest.raises(ValueError):
        validate_telemetry_message(TOPIC, payload)
