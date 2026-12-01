"""Pydantic contract for inbound telemetry samples.

Units (SI, fixed by contract, not converted anywhere downstream):
- accel x/y/z: meters per second squared (m/s^2)
- gyro x/y/z: radians per second (rad/s)
- ts_utc: timezone-aware instant, normalized to UTC
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt

from fall_detection.schemas._common import DeviceId, SchemaVersion, UtcDatetime


class Acceleration(BaseModel):
    """Three-axis acceleration in m/s^2. Non-finite readings are rejected."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: StrictFloat = Field(description="Acceleration along the x axis, m/s^2.")
    y: StrictFloat = Field(description="Acceleration along the y axis, m/s^2.")
    z: StrictFloat = Field(description="Acceleration along the z axis, m/s^2.")


class AngularVelocity(BaseModel):
    """Three-axis angular velocity in rad/s. Non-finite readings are rejected."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: StrictFloat = Field(description="Angular velocity about the x axis, rad/s.")
    y: StrictFloat = Field(description="Angular velocity about the y axis, rad/s.")
    z: StrictFloat = Field(description="Angular velocity about the z axis, rad/s.")


class TelemetrySample(BaseModel):
    """One six-axis motion observation.

    Idempotency key: (device_id, session_id, boot_id, seq).
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: SchemaVersion
    device_id: DeviceId
    session_id: UUID = Field(description="Session this sample belongs to.")
    boot_id: UUID = Field(description="Device boot that produced this sample.")
    seq: Annotated[StrictInt, Field(ge=0, description="Non-negative sequence within a boot.")]
    ts_utc: UtcDatetime
    accel: Acceleration
    gyro: AngularVelocity
