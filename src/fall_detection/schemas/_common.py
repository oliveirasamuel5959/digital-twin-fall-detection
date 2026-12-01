"""Shared validators and types for the fall_detection contracts.

Every contract carries ``schema_version``. Version 1 is the only one accepted
today; any other value is rejected so that consumers never guess the shape.
"""

import re
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StrictInt

SCHEMA_VERSION = 1
SchemaVersion = Annotated[StrictInt, Field(ge=SCHEMA_VERSION, le=SCHEMA_VERSION)]

# device_id is pseudonymous and is embedded in MQTT topics, so it must be
# letters, digits, "_" or "-" only: no "/", no MQTT wildcards, no spaces, no "@".
DEVICE_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def validate_device_id(value: str) -> str:
    if DEVICE_ID_PATTERN.fullmatch(value) is None:
        raise ValueError(
            "device_id must be a non-empty pseudonymous token of letters, digits, '_' or '-'"
        )
    return value


def validate_iso_datetime(value: object) -> datetime:
    if not isinstance(value, (str, datetime)):
        raise ValueError("timestamp must be an ISO-8601 string or datetime")
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("timestamp must be a valid ISO-8601 datetime") from exc
    return value


def ensure_utc(value: datetime) -> datetime:
    """Reject naive datetimes and normalize any aware datetime to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError("timestamp is outside the UTC datetime range") from exc


def validate_scenario_id(value: str) -> str:
    if not value.strip():
        raise ValueError("scenario_id must not be empty or whitespace")
    return value


DeviceId = Annotated[
    str,
    Field(description="Pseudonymous device token; letters, digits, '_' and '-' only."),
    AfterValidator(validate_device_id),
]

UtcDatetime = Annotated[
    datetime,
    Field(description="Timezone-aware instant, serialized in UTC (naive input is rejected)."),
    BeforeValidator(validate_iso_datetime),
    AfterValidator(ensure_utc),
]
