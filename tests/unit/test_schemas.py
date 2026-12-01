"""Contract tests for the versioned fall_detection schemas (plan Milestone 1).

Units: acceleration is m/s^2, angular velocity is rad/s, all timestamps are UTC.
"""

import json
from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from fall_detection.schemas import (
    ActivityState,
    ActivityTransition,
    Session,
    SessionSource,
    SessionStatus,
    SuspectedFallEvent,
    TelemetrySample,
)

SESSION_ID = "3f1c9a2e-8d4b-4e6a-9c1f-2b7d5e8a0c11"
BOOT_ID = "b5ea3cb9-739a-4f02-81cf-92f87a754c1f"


def without(data: dict, key: str) -> dict:
    return {k: v for k, v in data.items() if k != key}


VALID_TELEMETRY = {
    "schema_version": 1,
    "device_id": "demo-esp32-01",
    "session_id": SESSION_ID,
    "boot_id": BOOT_ID,
    "seq": 42,
    "ts_utc": "2026-01-15T12:34:56.789Z",
    "accel": {"x": 0.12, "y": -0.08, "z": 9.79},
    "gyro": {"x": 0.01, "y": 0.02, "z": -0.01},
}

VALID_SESSION = {
    "schema_version": 1,
    "session_id": SESSION_ID,
    "device_id": "demo-esp32-01",
    "source": "simulated",
    "status": "running",
    "started_at": "2026-01-15T12:00:00Z",
    "ended_at": None,
    "scenario_id": "walk-then-fall-01",
}

VALID_ACTIVITY = {
    "schema_version": 1,
    "session_id": SESSION_ID,
    "ts_utc": "2026-01-15T12:01:00Z",
    "state": "walking",
    "window_start_seq": 0,
    "window_end_seq": 49,
}

VALID_SUSPECTED_FALL = {
    "schema_version": 1,
    "session_id": SESSION_ID,
    "ts_utc": "2026-01-15T12:02:00Z",
    "event_type": "suspected_fall",
    "window_start_seq": 1000,
    "window_end_seq": 1100,
}


# --- TelemetrySample -------------------------------------------------------


def test_telemetry_valid_json_round_trip():
    sample = TelemetrySample.model_validate_json(json.dumps(VALID_TELEMETRY))

    assert sample.schema_version == 1
    assert sample.device_id == "demo-esp32-01"
    assert sample.session_id == UUID(SESSION_ID)
    assert sample.boot_id == UUID(BOOT_ID)
    assert sample.seq == 42
    assert sample.ts_utc == datetime(2026, 1, 15, 12, 34, 56, 789000, tzinfo=UTC)
    assert sample.accel.z == 9.79
    assert sample.gyro.z == -0.01

    restored = TelemetrySample.model_validate_json(sample.model_dump_json())
    assert restored == sample


def test_telemetry_non_utc_offset_is_normalized_to_utc():
    sample = TelemetrySample.model_validate(
        {**VALID_TELEMETRY, "ts_utc": "2026-01-15T14:34:56.789+02:00"}
    )

    assert sample.ts_utc == datetime(2026, 1, 15, 12, 34, 56, 789000, tzinfo=UTC)
    assert sample.ts_utc.utcoffset().total_seconds() == 0


def test_telemetry_numeric_timestamp_is_rejected():
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, "ts_utc": 1736944496})


def test_telemetry_extreme_timestamp_offset_is_validation_error():
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate(
            {**VALID_TELEMETRY, "ts_utc": "9999-12-31T23:59:59-14:00"}
        )


@pytest.mark.parametrize("reading", [True, "0.1"])
def test_telemetry_axis_requires_numeric_reading(reading):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate(
            {**VALID_TELEMETRY, "accel": {"x": reading, "y": 0.0, "z": 9.8}}
        )


@pytest.mark.parametrize("missing", ["device_id", "session_id", "boot_id"])
def test_telemetry_missing_identifier_rejected(missing):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate(without(VALID_TELEMETRY, missing))


@pytest.mark.parametrize("bad_id", ["jane@example.com", "Jane Doe", "demo/esp32", "demo+1", ""])
def test_telemetry_device_id_must_be_pseudonymous_topic_safe(bad_id):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, "device_id": bad_id})


@pytest.mark.parametrize("field", ["session_id", "boot_id"])
def test_telemetry_identifiers_must_be_uuids(field):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, field: "not-a-uuid"})


@pytest.mark.parametrize(
    "patch",
    [
        {"accel": {"x": float("inf"), "y": -0.08, "z": 9.79}},
        {"accel": {"x": 0.12, "y": float("nan"), "z": 9.79}},
        {"gyro": {"x": 0.01, "y": 0.02, "z": float("-inf")}},
        {"gyro": {"x": float("nan"), "y": 0.02, "z": -0.01}},
    ],
)
def test_telemetry_non_finite_readings_rejected(patch):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, **patch})


def test_telemetry_json_nan_literal_rejected():
    payload = json.dumps(VALID_TELEMETRY).replace('"z": 9.79', '"z": NaN')
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate_json(payload)


@pytest.mark.parametrize(
    "patch",
    [
        {"accel": {"x": 0.12, "y": -0.08}},  # missing axis
        {"gyro": {"x": 0.01, "y": 0.02, "z": -0.01, "w": 0.0}},  # extra axis
        {"ts_utc": "2026-01-15T12:34:56.789"},  # naive timestamp
        {"ts_utc": "not-a-time"},
        {"seq": -1},
        {"seq": "forty-two"},
        {"extra": "unexpected"},
    ],
)
def test_telemetry_invalid_values_rejected(patch):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, **patch})


@pytest.mark.parametrize("version", [0, 2, "1", None, True, 1.0])
def test_telemetry_unsupported_schema_version_rejected(version):
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate({**VALID_TELEMETRY, "schema_version": version})


def test_telemetry_schema_version_is_required():
    with pytest.raises(ValidationError):
        TelemetrySample.model_validate(without(VALID_TELEMETRY, "schema_version"))


def test_telemetry_units_are_documented_in_schema():
    schema = json.dumps(TelemetrySample.model_json_schema())

    assert "m/s^2" in schema
    assert "rad/s" in schema


# --- Session ---------------------------------------------------------------


def test_session_simulated_round_trip():
    session = Session.model_validate_json(json.dumps(VALID_SESSION))

    assert session.source is SessionSource.SIMULATED
    assert session.status is SessionStatus.RUNNING
    assert session.session_id == UUID(SESSION_ID)
    assert session.scenario_id == "walk-then-fall-01"
    assert Session.model_validate_json(session.model_dump_json()) == session


def test_session_real_round_trip_without_scenario():
    real = {**without(VALID_SESSION, "scenario_id"), "source": "real", "status": "completed"}
    real["ended_at"] = "2026-01-15T13:00:00Z"

    session = Session.model_validate_json(json.dumps(real))

    assert session.source is SessionSource.REAL
    assert session.status is SessionStatus.COMPLETED
    assert session.scenario_id is None


def test_session_timestamps_are_normalized_to_utc():
    session = Session.model_validate(
        {**VALID_SESSION, "started_at": "2026-01-15T14:00:00+02:00"}
    )

    assert session.started_at == datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    "patch",
    [
        {"source": "sim"},
        {"source": "SIMULATED"},
        {"status": "paused"},
        {"status": "Running"},
        {"started_at": "2026-01-15T12:00:00"},  # naive
        {"ended_at": "2026-01-15T11:00:00Z"},  # ends before it starts
        {"source": "real", "scenario_id": "walk-then-fall-01"},  # scenario only for simulated
        {"scenario_id": None},  # simulated run must name its scenario
        {"scenario_id": "   "},  # scenario name must not be whitespace
        {"schema_version": 2},
        {"extra": "unexpected"},
    ],
)
def test_session_invalid_values_rejected(patch):
    with pytest.raises(ValidationError):
        Session.model_validate({**VALID_SESSION, **patch})


@pytest.mark.parametrize("missing", ["session_id", "device_id", "schema_version"])
def test_session_missing_required_field_rejected(missing):
    with pytest.raises(ValidationError):
        Session.model_validate(without(VALID_SESSION, missing))


# --- ActivityTransition ----------------------------------------------------


@pytest.mark.parametrize("state", ["stationary", "walking", "running", "unknown"])
def test_activity_transition_round_trip_for_each_state(state):
    transition = ActivityTransition.model_validate_json(
        json.dumps({**VALID_ACTIVITY, "state": state})
    )

    assert transition.state is ActivityState(state)
    assert ActivityTransition.model_validate_json(transition.model_dump_json()) == transition


def test_activity_transition_window_bounds_are_required():
    for field in ("window_start_seq", "window_end_seq"):
        with pytest.raises(ValidationError):
            ActivityTransition.model_validate(without(VALID_ACTIVITY, field))


@pytest.mark.parametrize(
    "patch",
    [
        {"state": "falling"},
        {"state": "Walking"},
        {"ts_utc": "2026-01-15T12:01:00"},  # naive
        {"window_start_seq": -1},
        {"window_start_seq": 50, "window_end_seq": 0},  # now precedes the start
        {"schema_version": 3},
        {"extra": "unexpected"},
    ],
)
def test_activity_transition_invalid_values_rejected(patch):
    with pytest.raises(ValidationError):
        ActivityTransition.model_validate({**VALID_ACTIVITY, **patch})


def test_activity_transition_missing_session_rejected():
    with pytest.raises(ValidationError):
        ActivityTransition.model_validate(without(VALID_ACTIVITY, "session_id"))


# --- SuspectedFallEvent ----------------------------------------------------


def test_suspected_fall_round_trip():
    event = SuspectedFallEvent.model_validate_json(json.dumps(VALID_SUSPECTED_FALL))

    assert event.event_type == "suspected_fall"
    assert event.window_start_seq == 1000
    assert event.window_end_seq == 1100
    assert SuspectedFallEvent.model_validate_json(event.model_dump_json()) == event


def test_suspected_fall_window_bounds_are_required():
    for field in ("window_start_seq", "window_end_seq"):
        with pytest.raises(ValidationError):
            SuspectedFallEvent.model_validate(without(VALID_SUSPECTED_FALL, field))


@pytest.mark.parametrize(
    "patch",
    [
        {"event_type": "fall"},
        {"event_type": "confirmed_fall"},
        {"event_type": "SUSPECTED_FALL"},
        {"ts_utc": "2026-01-15T12:02:00"},  # naive
        {"window_start_seq": -1},
        {"window_start_seq": 1200, "window_end_seq": 1100},  # window ends before it starts
        {"confidence": 0.93},  # no confidence score in the contract
        {"schema_version": 2},
    ],
)
def test_suspected_fall_invalid_values_rejected(patch):
    with pytest.raises(ValidationError):
        SuspectedFallEvent.model_validate({**VALID_SUSPECTED_FALL, **patch})


def test_suspected_fall_missing_session_rejected():
    with pytest.raises(ValidationError):
        SuspectedFallEvent.model_validate(without(VALID_SUSPECTED_FALL, "session_id"))
