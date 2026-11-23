"""Pydantic contract for published predictions (MQTT inference topic, spec/01, spec/03).

A prediction is a model claim about one input window, not a confirmed real-world fall.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from digitaltwin.schemas._common import ensure_utc, validate_device_id, validate_schema_version

DetectorMode = Literal["demo", "real"]


class InferenceResult(BaseModel):
    """A binary fall/no-fall model output for one inference window."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: int
    prediction_id: UUID
    device_id: str
    boot_id: UUID
    window_start_seq: int
    window_end_seq: int
    window_start_utc: datetime
    window_end_utc: datetime
    label: bool
    score: float
    model_version: str
    mode: DetectorMode

    @field_validator("schema_version")
    @classmethod
    def _check_version(cls, v: int) -> int:
        return validate_schema_version(v)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, v: str) -> str:
        return validate_device_id(v)

    @field_validator("window_start_utc", "window_end_utc")
    @classmethod
    def _check_utc(cls, v: datetime) -> datetime:
        return ensure_utc(v)

    @model_validator(mode="after")
    def _check_window_order(self) -> InferenceResult:
        if self.window_end_seq < self.window_start_seq:
            raise ValueError("window_end_seq must be >= window_start_seq")
        if self.window_end_utc < self.window_start_utc:
            raise ValueError("window_end_utc must be >= window_start_utc")
        return self
