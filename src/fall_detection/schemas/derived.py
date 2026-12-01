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


ActivityWindowSeq = Annotated[StrictInt, Field(ge=0)]


class ActivityTransition(BaseModel):
    """A change of activity state. Transitions are stored, not one row per sample."""

    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion
    session_id: UUID
    ts_utc: UtcDatetime
    state: ActivityState
    window_start_seq: ActivityWindowSeq
    window_end_seq: ActivityWindowSeq

    @model_validator(mode="after")
    def _check_window(self):
        if self.window_end_seq < self.window_start_seq:
            raise ValueError("window_end_seq must not be earlier than window_start_seq")
        return self


NonNegativeSeq = Annotated[StrictInt, Field(ge=0)]


class SuspectedFallEvent(BaseModel):
    """A suspected-fall event tied to the window that produced it."""

    model_config = ConfigDict(extra="forbid")

    schema_version: SchemaVersion
    session_id: UUID
    ts_utc: UtcDatetime
    event_type: Literal["suspected_fall"]
    window_start_seq: NonNegativeSeq
    window_end_seq: NonNegativeSeq

    @model_validator(mode="after")
    def _check_window(self):
        if self.window_end_seq < self.window_start_seq:
            raise ValueError("window_end_seq must not be earlier than window_start_seq")
        return self
