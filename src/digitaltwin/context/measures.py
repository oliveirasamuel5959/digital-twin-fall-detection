"""NGSI names, IoT Agent ids and the compact measures the context service publishes (spec/08)."""

from __future__ import annotations

from datetime import datetime

from digitaltwin.bridge.activity import Activity
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

FIWARE_SERVICE = "falldetection"
FIWARE_SERVICE_PATH = "/"

Measures = dict[str, str | float | bool | None]

# (object_id on the wire, NGSI attribute name, NGSI type) per entity type.
DEVICE_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("s", "deviceState", "Text"),
    ("f", "fallDetected", "Boolean"),
    ("p", "fallScore", "Number"),
    ("m", "modelVersion", "Text"),
    ("d", "detectorMode", "Text"),
)
PERSON_ATTRS: tuple[tuple[str, str, str], ...] = (("a", "activity", "Text"),)
ALERT_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("i", "alertId", "Text"),
    ("st", "status", "Text"),
    ("oi", "dateIssued", "DateTime"),
    ("ak", "dateAcknowledged", "DateTime"),
    ("n", "predictionCount", "Number"),
    ("pk", "peakScore", "Number"),
)


def device_entity_id(device_id: str) -> str:
    return f"urn:ngsi-ld:Device:{device_id}"


def person_entity_id(wearer_id: str) -> str:
    return f"urn:ngsi-ld:Person:{wearer_id}"


def alert_entity_id(device_id: str) -> str:
    return f"urn:ngsi-ld:FallAlert:{device_id}"


def wearer_iot_id(device_id: str) -> str:
    return f"wearer-{device_id}"


def alert_iot_id(device_id: str) -> str:
    return f"alert-{device_id}"


def attrs_topic(apikey: str, iot_id: str) -> str:
    return f"/json/{apikey}/{iot_id}/attrs"


def presence_measures(online: bool) -> Measures:
    return {"s": "online" if online else "offline"}


def prediction_measures(p: InferenceResult) -> Measures:
    return {"f": p.label, "p": p.score, "m": p.model_version, "d": p.mode}


def activity_measures(activity: Activity) -> Measures:
    return {"a": activity}


def _ngsi_datetime(dt: datetime) -> str:
    # Orion rejects microsecond precision ("date has invalid format"): send milliseconds.
    return dt.isoformat(timespec="milliseconds")


def alert_measures(e: FallAlertEvent) -> Measures:
    return {
        "i": str(e.alert_id),
        "st": e.status,
        "oi": _ngsi_datetime(e.opened_at),
        # null clears the previous alert's ack time; it reaches Orion only via ngsi.NEVER_SKIP.
        "ak": None if e.acknowledged_at is None else _ngsi_datetime(e.acknowledged_at),
        "n": e.prediction_count,
        "pk": e.peak_score,
    }
