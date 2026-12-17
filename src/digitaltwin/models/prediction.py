"""Persisted model prediction (spec/02, spec/03).

A prediction is a binary model claim about one input window, not a confirmed
fall. The unique constraint on ``(device_id, boot_id, window_start_seq,
window_end_seq, model_version)`` is the window/model identity that prevents
recovery from emitting duplicate predictions.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, DateTime, Float, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from digitaltwin.db.base import Base


class PredictionRecord(Base):
    __tablename__ = "prediction"
    __table_args__ = (
        UniqueConstraint(
            "device_id",
            "boot_id",
            "window_start_seq",
            "window_end_seq",
            "model_version",
            name="uq_prediction_window_model",
        ),
    )

    prediction_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(64))
    boot_id: Mapped[UUID] = mapped_column(Uuid)

    window_start_seq: Mapped[int] = mapped_column(BigInteger)
    window_end_seq: Mapped[int] = mapped_column(BigInteger)
    window_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    label: Mapped[bool] = mapped_column(Boolean)
    score: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(16))  # "demo" | "real"

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Wall time of detector.predict (spec/09); null for rows from before it was measured.
    inference_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
