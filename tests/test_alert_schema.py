from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from digitaltwin.ingest import validate_alert_message, validate_inference_message
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

T0 = datetime(2026, 12, 5, 17, 44, 49, tzinfo=UTC)


def event(**overrides) -> dict:
    data = {
        "schema_version": 1,
        "alert_id": str(uuid4()),
        "device_id": "phyphox-iphone-01",
        "status": "open",
        "opened_at": T0.isoformat(),
        "acknowledged_at": None,
        "prediction_count": 2,
        "peak_score": 0.93,
        "mode": "real",
        "changed_at": (T0 + timedelta(seconds=4)).isoformat(),
    }
    data.update(overrides)
    return data


def test_open_alert_is_valid() -> None:
    parsed = FallAlertEvent.model_validate(event())
    assert parsed.status == "open"
    assert parsed.acknowledged_at is None


def test_acknowledged_alert_needs_acknowledged_at() -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(status="acknowledged"))
    parsed = FallAlertEvent.model_validate(
        event(status="acknowledged", acknowledged_at=(T0 + timedelta(minutes=1)).isoformat())
    )
    assert parsed.acknowledged_at is not None


def test_open_alert_must_not_carry_acknowledged_at() -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(acknowledged_at=T0.isoformat()))


@pytest.mark.parametrize(
    "overrides",
    [
        {"schema_version": 2},
        {"device_id": "bad/id"},
        {"status": "closed"},
        {"prediction_count": 0},
        {"mode": "other"},
        {
            "opened_at": datetime(
                2026, 12, 5, 17, 0, tzinfo=timezone(timedelta(hours=1))
            ).isoformat()
        },
        {"extra": 1},
    ],
)
def test_invalid_events_are_rejected(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(**overrides))


def test_validate_alert_message_checks_topic_and_device() -> None:
    payload = FallAlertEvent.model_validate(event()).model_dump_json()
    parsed = validate_alert_message("fall/v1/devices/phyphox-iphone-01/alert", payload)
    assert parsed.device_id == "phyphox-iphone-01"
    with pytest.raises(ValueError):
        validate_alert_message("fall/v1/devices/other/alert", payload)
    with pytest.raises(ValueError):
        validate_alert_message("fall/v1/devices/phyphox-iphone-01/inference", payload)


def test_validate_inference_message_checks_device() -> None:
    payload = InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=uuid4(),
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=True,
        score=0.8,
        model_version="lstm-base-w600-e19",
        mode="real",
    ).model_dump_json()
    assert validate_inference_message("fall/v1/devices/dev-1/inference", payload).label is True
    with pytest.raises(ValueError):
        validate_inference_message("fall/v1/devices/dev-2/inference", payload)
