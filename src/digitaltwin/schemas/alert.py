"""Pydantic contract for fall-alert announcements (MQTT alert topic, spec/08).

The bridge owns fall alerts (spec/07); this is its announcement of each change. A fall alert is no
more a confirmed fall than the predictions behind it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from digitaltwin.schemas._common import ensure_utc, validate_device_id, validate_schema_version
from digitaltwin.schemas.inference import DetectorMode

AlertStatus = Literal["open", "acknowledged"]


class FallAlertEvent(BaseModel):
    """The latest state of one fall alert, published retained on its device's alert topic."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: int
    alert_id: UUID
    device_id: str
    status: AlertStatus
    opened_at: datetime
    acknowledged_at: datetime | None
    prediction_count: int = Field(ge=1)
    peak_score: float
    mode: DetectorMode
    changed_at: datetime

    @field_validator("schema_version")
    @classmethod
    def _check_version(cls, v: int) -> int:
        return validate_schema_version(v)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, v: str) -> str:
        return validate_device_id(v)

    @field_validator("opened_at", "changed_at")
    @classmethod
    def _check_utc(cls, v: datetime) -> datetime:
        return ensure_utc(v)

    @field_validator("acknowledged_at")
    @classmethod
    def _check_optional_utc(cls, v: datetime | None) -> datetime | None:
        return None if v is None else ensure_utc(v)

    @model_validator(mode="after")
    def _check_acknowledgement(self) -> FallAlertEvent:
        if (self.status == "acknowledged") != (self.acknowledged_at is not None):
            raise ValueError("acknowledged_at is set exactly when status is 'acknowledged'")
        return self
