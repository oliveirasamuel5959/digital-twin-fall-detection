"""Persisted derived outputs: activity transitions and suspected-fall events.

Both are idempotent by ``(session_id, window_start_seq, window_end_seq)``, which is the
primary key. Neither carries ground-truth fields.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from fall_detection.database import Base
from fall_detection.schemas import ActivityState


def _in_list(values) -> str:
    return ", ".join(f"'{value.value}'" for value in values)


def _window_checks() -> tuple[CheckConstraint, CheckConstraint, CheckConstraint]:
    # Names are short; the naming convention adds the ck_<table>_ prefix.
    return (
        CheckConstraint("window_start_seq >= 0", name="window_start_nonnegative"),
        CheckConstraint("window_end_seq >= 0", name="window_end_nonnegative"),
        CheckConstraint("window_end_seq >= window_start_seq", name="window_ordered"),
    )


class FallActivityTransitionRecord(Base):
    __tablename__ = "fall_activity_transition"

    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("fall_session.session_id", ondelete="CASCADE"), primary_key=True
    )
    window_start_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    window_end_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(16))

    __table_args__ = (
        CheckConstraint(
            f"state IN ({_in_list(ActivityState)})", name="state_valid"
        ),
        *_window_checks(),
    )


class FallSuspectedFallEventRecord(Base):
    __tablename__ = "fall_suspected_fall_event"

    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("fall_session.session_id", ondelete="CASCADE"), primary_key=True
    )
    window_start_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    window_end_seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    event_type: Mapped[str] = mapped_column(String(32))

    __table_args__ = (
        CheckConstraint("event_type = 'suspected_fall'", name="event_type_fixed"),
        *_window_checks(),
    )
