"""Simulator ground truth for offline evaluation only.

Physically separate from detector-facing models: no detector table references this one,
and nothing here is published or used as a prediction.
"""

from __future__ import annotations

import enum
import uuid
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from fall_detection.database import Base


class GroundTruthLabel(enum.StrEnum):
    FALL = "fall"
    NON_FALL = "non_fall"


class FallSimulationGroundTruthRecord(Base):
    __tablename__ = "fall_simulation_ground_truth"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("fall_session.session_id", ondelete="CASCADE")
    )
    window_start_seq: Mapped[int] = mapped_column(BigInteger)
    window_end_seq: Mapped[int] = mapped_column(BigInteger)
    label: Mapped[str] = mapped_column(String(16))
    scenario_id: Mapped[str] = mapped_column(String(128))

    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "window_start_seq",
            "window_end_seq",
            name="uq_fall_simulation_ground_truth_window",
        ),
        CheckConstraint(
            "label IN ('fall', 'non_fall')", name="label_valid"
        ),
        CheckConstraint("window_start_seq >= 0", name="window_start_nonnegative"),
        CheckConstraint("window_end_seq >= 0", name="window_end_nonnegative"),
        CheckConstraint("window_end_seq >= window_start_seq", name="window_ordered"),
    )
