"""Pydantic contract for inbound MQTT telemetry (spec/01).

Wire units are SI: acceleration in m/s², angular velocity in rad/s.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from digitaltwin.schemas._common import ensure_utc, validate_device_id, validate_schema_version


class AxisVector(BaseModel):
    """Three-axis reading. SI units are enforced by the parent contract's documentation."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: float
    y: float
    z: float


class TelemetrySample(BaseModel):
    """One timestamped six-axis motion observation for one device boot."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int
    device_id: str
    boot_id: UUID
    seq: int
    ts_utc: datetime
    accel: AxisVector
    gyro: AxisVector

    @field_validator("schema_version")
    @classmethod
    def _check_version(cls, v: int) -> int:
        return validate_schema_version(v)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, v: str) -> str:
        return validate_device_id(v)

    @field_validator("seq")
    @classmethod
    def _check_seq(cls, v: int) -> int:
        if v < 0:
            raise ValueError("seq must be a non-negative integer")
        return v

    @field_validator("ts_utc")
    @classmethod
    def _check_ts_utc(cls, v: datetime) -> datetime:
        return ensure_utc(v)

    def to_feature_vector(self) -> list[float]:
        """Six model features in the declared order: accel x/y/z then gyro x/y/z."""
        return [
            self.accel.x,
            self.accel.y,
            self.accel.z,
            self.gyro.x,
            self.gyro.y,
            self.gyro.z,
        ]
