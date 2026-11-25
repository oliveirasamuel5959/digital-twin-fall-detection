"""Pydantic contract for a recording session (simulated or real)."""

from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from fall_detection.schemas._common import (
    DeviceId,
    SchemaVersion,
    UtcDatetime,
    validate_scenario_id,
)


class SessionSource(StrEnum):
    SIMULATED = "simulated"
    REAL = "real"


class SessionStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    INTERRUPTED = "interrupted"


class Session(BaseModel):
    """A recording session.

    ``scenario_id`` is required for simulated runs and forbidden for real ones.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion
    session_id: UUID
    device_id: DeviceId
    source: SessionSource
    status: SessionStatus
    started_at: UtcDatetime
    ended_at: UtcDatetime | None = None
    scenario_id: Annotated[
        str, Field(min_length=1), AfterValidator(validate_scenario_id)
    ] | None = None

    @model_validator(mode="after")
    def _check_consistency(self):
        if self.source is SessionSource.SIMULATED and self.scenario_id is None:
            raise ValueError("simulated sessions must name a scenario_id")
        if self.source is SessionSource.REAL and self.scenario_id is not None:
            raise ValueError("scenario_id is only allowed for simulated sessions")
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at must not be earlier than started_at")
        return self
