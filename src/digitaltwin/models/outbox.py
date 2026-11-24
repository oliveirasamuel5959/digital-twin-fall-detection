"""Persisted outbox record for reliable prediction publication (spec/02).

A pending outbox row is written in the same transaction as its prediction and
drained by a separate publisher that marks it delivered only after the broker
acknowledges. ``state`` is a plain string; the valid values are documented by
:class:`OutboxState`.
"""

from __future__ import annotations

import enum
from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from digitaltwin.db.base import Base


class OutboxState(enum.StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class OutboxRecord(Base):
    __tablename__ = "outbox_message"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)

    prediction_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("prediction.prediction_id", ondelete="CASCADE")
    )
    topic: Mapped[str] = mapped_column(String(256))
    payload: Mapped[str] = mapped_column(Text)

    state: Mapped[str] = mapped_column(
        String(20),
        default=OutboxState.PENDING.value,
        server_default=OutboxState.PENDING.value,
        index=True,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
