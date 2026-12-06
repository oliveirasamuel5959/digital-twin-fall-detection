from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.context.measures import (
    ALERT_ATTRS,
    DEVICE_ATTRS,
    PERSON_ATTRS,
    activity_measures,
    alert_entity_id,
    alert_iot_id,
    alert_measures,
    attrs_topic,
    device_entity_id,
    person_entity_id,
    prediction_measures,
    presence_measures,
    wearer_iot_id,
)
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def prediction() -> InferenceResult:
    return InferenceResult(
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
    )


def alert(status: str = "open") -> FallAlertEvent:
    return FallAlertEvent(
        schema_version=1,
        alert_id=uuid4(),
        device_id="dev-1",
        status=status,
        opened_at=T0,
        acknowledged_at=T0 + timedelta(minutes=1) if status == "acknowledged" else None,
        prediction_count=2,
        peak_score=0.93,
        mode="real",
        changed_at=T0,
    )


def object_ids(table) -> set[str]:
    return {object_id for object_id, _, _ in table}


def test_ids_and_topic() -> None:
    assert device_entity_id("dev-1") == "urn:ngsi-ld:Device:dev-1"
    assert person_entity_id("wearer-1") == "urn:ngsi-ld:Person:wearer-1"
    assert alert_entity_id("dev-1") == "urn:ngsi-ld:FallAlert:dev-1"
    assert wearer_iot_id("dev-1") == "wearer-dev-1"
    assert alert_iot_id("dev-1") == "alert-dev-1"
    assert attrs_topic("falltwin", "dev-1") == "/json/falltwin/dev-1/attrs"


def test_measures_use_only_provisioned_object_ids() -> None:
    assert set(presence_measures(True)) | set(prediction_measures(prediction())) <= object_ids(
        DEVICE_ATTRS
    )
    assert set(activity_measures("walking")) <= object_ids(PERSON_ATTRS)
    assert set(alert_measures(alert())) == object_ids(ALERT_ATTRS)


def test_measure_values_keep_json_types() -> None:
    assert presence_measures(False) == {"s": "offline"}
    assert prediction_measures(prediction()) == {
        "f": True,
        "p": 0.8,
        "m": "lstm-base-w600-e19",
        "d": "real",
    }
    open_alert = alert_measures(alert())
    assert open_alert["st"] == "open" and open_alert["ak"] is None and open_alert["n"] == 2
    acked = alert_measures(alert("acknowledged"))
    assert acked["ak"] == "2026-12-05T12:01:00.000+00:00"


def test_alert_dates_are_cut_to_milliseconds_for_orion() -> None:
    # Orion 4.1 answers 400 "date has invalid format" to microsecond precision (verified live).
    event = alert("acknowledged").model_copy(
        update={
            "opened_at": T0.replace(microsecond=980123),
            "acknowledged_at": T0.replace(second=5, microsecond=7),
        }
    )
    measures = alert_measures(event)
    assert measures["oi"] == "2026-12-05T12:00:00.980+00:00"
    assert measures["ak"] == "2026-12-05T12:00:05.000+00:00"
