"""Persisted telemetry sample (spec/02).

The composite primary key ``(device_id, boot_id, seq)`` is the deduplication
identity from spec/01: a repeated QoS 1 delivery must not create a second row.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Float, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from digitaltwin.db.base import Base


class TelemetrySampleRecord(Base):
    __tablename__ = "telemetry_sample"

    device_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    boot_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True)

    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # SI units: acceleration m/s², angular velocity rad/s.
    accel_x: Mapped[float] = mapped_column(Float)
    accel_y: Mapped[float] = mapped_column(Float)
    accel_z: Mapped[float] = mapped_column(Float)
    gyro_x: Mapped[float] = mapped_column(Float)
    gyro_y: Mapped[float] = mapped_column(Float)
    gyro_z: Mapped[float] = mapped_column(Float)

    schema_version: Mapped[int] = mapped_column(Integer)
