"""Persisted telemetry sample (detector input; carries no ground-truth fields).

Identity is ``(device_id, session_id, boot_id, seq)``. The ``(session_id, seq)`` index
supports window retrieval and the session-owned cascade.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from fall_detection.database import Base


class FallTelemetrySampleRecord(Base):
    __tablename__ = "fall_telemetry_sample"

    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("fall_session.session_id", ondelete="CASCADE"), primary_key=True
    )
    boot_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    accel_x: Mapped[float] = mapped_column(Float)
    accel_y: Mapped[float] = mapped_column(Float)
    accel_z: Mapped[float] = mapped_column(Float)
    gyro_x: Mapped[float] = mapped_column(Float)
    gyro_y: Mapped[float] = mapped_column(Float)
    gyro_z: Mapped[float] = mapped_column(Float)

    schema_version: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint("seq >= 0", name="seq_nonnegative"),
        Index("ix_fall_telemetry_sample_session_seq", "session_id", "seq"),
    )
