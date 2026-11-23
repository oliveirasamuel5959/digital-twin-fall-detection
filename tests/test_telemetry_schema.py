from datetime import UTC
from uuid import UUID

import pytest
from pydantic import ValidationError

from digitaltwin.schemas.telemetry import TelemetrySample

VALID = {
    "schema_version": 1,
    "device_id": "demo-esp32-01",
    "boot_id": "b5ea3cb9-739a-4f02-81cf-92f87a754c1f",
    "seq": 42,
    "ts_utc": "2026-01-15T12:34:56.789Z",
    "accel": {"x": 0.12, "y": -0.08, "z": 9.79},
    "gyro": {"x": 0.01, "y": 0.02, "z": -0.01},
}


def test_valid_sample_round_trips():
    sample = TelemetrySample.model_validate(VALID)
    assert sample.device_id == "demo-esp32-01"
    assert sample.boot_id == UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
    assert sample.seq == 42
    assert sample.ts_utc.tzinfo is UTC
    assert sample.accel.x == 0.12
    assert sample.gyro.z == -0.01


def test_feature_vector_order():
    sample = TelemetrySample.model_validate(VALID)
    assert sample.to_feature_vector() == [0.12, -0.08, 9.79, 0.01, 0.02, -0.01]


def test_utc_offset_zero_is_normalized_to_utc():
    sample = TelemetrySample.model_validate({**VALID, "ts_utc": "2026-01-15T12:34:56.789+00:00"})
    assert sample.ts_utc.utcoffset().total_seconds() == 0


@pytest.mark.parametrize(
    "patch",
    [
        {"schema_version": 2},
        {"schema_version": 0},
        {"accel": {"x": 0.12, "y": -0.08}},  # missing z
        {"accel": {"x": float("inf"), "y": -0.08, "z": 9.79}},
        {"gyro": {"x": float("nan"), "y": 0.02, "z": -0.01}},
        {"ts_utc": "2026-01-15T12:34:56.789"},  # naive
        {"ts_utc": "2026-01-15T12:34:56.789+02:00"},  # non-utc
        {"ts_utc": "not-a-time"},
        {"seq": -1},
        {"device_id": "demo/esp32"},
        {"device_id": "demo+wildcard"},
        {"boot_id": "not-a-uuid"},
        {"extra": "unexpected"},
    ],
)
def test_invalid_samples_rejected(patch):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID, **patch})
