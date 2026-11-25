"""Pydantic contracts for derived state: activity transitions and suspected-fall events.

These are Python-owned outputs. A suspected fall is a hypothesis for review, never a
confirmed fall, so there is deliberately no confidence field.
"""

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from fall_detection.schemas._common import SchemaVersion, UtcDatetime


class ActivityState(StrEnum):
    STATIONARY = "stationary"
    WALKING = "walking"
    RUNNING = "running"
    UNKNOWN = "unknown"


class ActivityTransition(BaseModel):
    """A change of activity state. Transitions are stored, not one row per sample."""

    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion
    session_id: UUID
    ts_utc: UtcDatetime
    state: ActivityState


NonNegativeSeq = Annotated[StrictInt, Field(ge=0)]


class SuspectedFallEvent(BaseModel):
    """A suspected-fall event with optional sequence bounds of the window that produced it."""

    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion
    session_id: UUID
    ts_utc: UtcDatetime
    event_type: Literal["suspected_fall"]
    window_start_seq: NonNegativeSeq | None = None
    window_end_seq: NonNegativeSeq | None = None

    @model_validator(mode="after")
    def _check_window(self):
        if (
            self.window_start_seq is not None
            and self.window_end_seq is not None
            and self.window_end_seq < self.window_start_seq
        ):
            raise ValueError("window_end_seq must not be earlier than window_start_seq")
        return self
