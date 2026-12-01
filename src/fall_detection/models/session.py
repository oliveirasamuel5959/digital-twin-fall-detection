"""Persisted recording session (schema contract for the Session Pydantic model).

Invariants enforced by the database:
- source and status take only the contract values;
- simulated sessions name a scenario, real sessions never do;
- running sessions have no ``ended_at``; completed and interrupted sessions do;
- ``ended_at`` is never before ``started_at``;
- a device has at most one running session (partial unique index).
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, String, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from fall_detection.database import Base
from fall_detection.schemas import SessionSource, SessionStatus


def _in_list(values) -> str:
    return ", ".join(f"'{value.value}'" for value in values)


class FallSessionRecord(Base):
    __tablename__ = "fall_session"

    session_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(f"source IN ({_in_list(SessionSource)})", name="source_valid"),
        CheckConstraint(f"status IN ({_in_list(SessionStatus)})", name="status_valid"),
        CheckConstraint(
            "(source = 'simulated' AND scenario_id IS NOT NULL) "
            "OR (source = 'real' AND scenario_id IS NULL)",
            name="source_scenario_consistent",
        ),
        CheckConstraint(
            "(status = 'running' AND ended_at IS NULL) "
            "OR (status IN ('completed', 'interrupted') AND ended_at IS NOT NULL)",
            name="status_ended_at_consistent",
        ),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ended_after_started",
        ),
        Index(
            "uq_fall_session_running_device",
            "device_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
            sqlite_where=text("status = 'running'"),
        ),
    )
