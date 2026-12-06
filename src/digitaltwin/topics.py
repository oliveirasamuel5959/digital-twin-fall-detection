"""MQTT topic templates and parsing for telemetry and inference paths (spec/01)."""

from __future__ import annotations

import re

_TELEMETRY_RE = re.compile(r"^fall/v1/devices/(?P<device_id>[^/]+)/telemetry$")
_INFERENCE_RE = re.compile(r"^fall/v1/devices/(?P<device_id>[^/]+)/inference$")
_ALERT_RE = re.compile(r"^fall/v1/devices/(?P<device_id>[^/]+)/alert$")

TELEMETRY_TOPIC = "fall/v1/devices/{device_id}/telemetry"
INFERENCE_TOPIC = "fall/v1/devices/{device_id}/inference"


def telemetry_topic(device_id: str) -> str:
    return TELEMETRY_TOPIC.format(device_id=device_id)


def inference_topic(device_id: str) -> str:
    return INFERENCE_TOPIC.format(device_id=device_id)


def parse_telemetry_topic(topic: str) -> str:
    match = _TELEMETRY_RE.fullmatch(topic)
    if match is None:
        raise ValueError(f"not a telemetry topic: {topic!r}")
    return match.group("device_id")


def parse_inference_topic(topic: str) -> str:
    match = _INFERENCE_RE.fullmatch(topic)
    if match is None:
        raise ValueError(f"not an inference topic: {topic!r}")
    return match.group("device_id")


ALERT_TOPIC = "fall/v1/devices/{device_id}/alert"


def alert_topic(device_id: str) -> str:
    return ALERT_TOPIC.format(device_id=device_id)


def parse_alert_topic(topic: str) -> str:
    match = _ALERT_RE.fullmatch(topic)
    if match is None:
        raise ValueError(f"not an alert topic: {topic!r}")
    return match.group("device_id")
