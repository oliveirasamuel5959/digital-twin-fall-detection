"""Validators shared across the telemetry and inference contracts."""

from __future__ import annotations

import re
from datetime import UTC, datetime

SUPPORTED_SCHEMA_VERSION = 1

# device_id is embedded in MQTT topics, so it must not contain the topic
# separator "/" or the MQTT wildcard characters "+" and "#".
DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def validate_schema_version(v: int) -> int:
    if v != SUPPORTED_SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version {v!r}; expected {SUPPORTED_SCHEMA_VERSION}")
    return v


def validate_device_id(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("device_id must not be empty")
    if DEVICE_ID_PATTERN.fullmatch(v) is None:
        raise ValueError(
            "device_id may contain only letters, digits, '_' and '-' (no '/' or MQTT wildcards)"
        )
    return v


def ensure_utc(v: datetime) -> datetime:
    if v.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    if v.utcoffset().total_seconds() != 0:
        raise ValueError("timestamp must be expressed in UTC")
    return v.astimezone(UTC)
