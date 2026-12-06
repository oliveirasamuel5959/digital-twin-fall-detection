"""Inbound MQTT message validation: topic + payload -> validated contract (spec/01, spec/08)."""

from __future__ import annotations

from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.topics import parse_alert_topic, parse_inference_topic, parse_telemetry_topic


def _check_device(topic_device: str, payload_device: str) -> None:
    if payload_device != topic_device:
        raise ValueError(
            f"topic/payload device_id mismatch: topic={topic_device!r} payload={payload_device!r}"
        )


def validate_telemetry_message(topic: str, payload: bytes | str) -> TelemetrySample:
    """Validate one inbound telemetry message, raising ``ValueError`` on any rejection.

    Rejections: not a telemetry topic, malformed JSON, an unsupported schema
    version or other contract violation, or a ``device_id`` that does not match
    the device segment of the topic.
    """
    device_id = parse_telemetry_topic(topic)
    sample = TelemetrySample.model_validate_json(payload)
    _check_device(device_id, sample.device_id)
    return sample


def validate_inference_message(topic: str, payload: bytes | str) -> InferenceResult:
    """Validate one inference message; same rejections as telemetry."""
    device_id = parse_inference_topic(topic)
    result = InferenceResult.model_validate_json(payload)
    _check_device(device_id, result.device_id)
    return result


def validate_alert_message(topic: str, payload: bytes | str) -> FallAlertEvent:
    """Validate one fall-alert announcement; same rejections as telemetry."""
    device_id = parse_alert_topic(topic)
    event = FallAlertEvent.model_validate_json(payload)
    _check_device(device_id, event.device_id)
    return event
