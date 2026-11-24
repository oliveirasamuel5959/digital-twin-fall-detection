"""Inbound MQTT message validation: topic + payload -> validated sample (spec/01, spec/02)."""

from __future__ import annotations

from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.topics import parse_telemetry_topic


def validate_telemetry_message(topic: str, payload: bytes | str) -> TelemetrySample:
    """Validate one inbound telemetry message, raising ``ValueError`` on any rejection.

    Rejections: not a telemetry topic, malformed JSON, an unsupported schema
    version or other contract violation, or a ``device_id`` that does not match
    the device segment of the topic.
    """
    device_id = parse_telemetry_topic(topic)
    sample = TelemetrySample.model_validate_json(payload)
    if sample.device_id != device_id:
        raise ValueError(
            f"topic/payload device_id mismatch: topic={device_id!r} payload={sample.device_id!r}"
        )
    return sample
