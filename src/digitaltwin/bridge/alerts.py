"""Fall alerts: opened by a fall prediction, latched until a person acknowledges them (spec/07).

A fall alert is no more a confirmed fall than the predictions behind it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid4

from digitaltwin.schemas._common import SUPPORTED_SCHEMA_VERSION
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import DetectorMode, InferenceResult


@dataclass(frozen=True)
class FallAlert:
    id: UUID
    device_id: str
    boot_id: UUID
    opened_at: datetime  # end of the first fall window
    prediction_ids: tuple[UUID, ...]
    peak_score: float
    mode: DetectorMode
    last_window_end_seq: int
    acknowledged_at: datetime | None = None


def alert_event(alert: FallAlert, *, changed_at: datetime) -> FallAlertEvent:
    """The announcement of an alert's current state (spec/08)."""
    return FallAlertEvent(
        schema_version=SUPPORTED_SCHEMA_VERSION,
        alert_id=alert.id,
        device_id=alert.device_id,
        status="open" if alert.acknowledged_at is None else "acknowledged",
        opened_at=alert.opened_at,
        acknowledged_at=alert.acknowledged_at,
        prediction_count=len(alert.prediction_ids),
        peak_score=alert.peak_score,
        mode=alert.mode,
        changed_at=changed_at,
    )


class AlertBook:
    """Alert state for one device: at most one open alert, plus the last closed one."""

    def __init__(self) -> None:
        self._open: FallAlert | None = None
        self._closed: FallAlert | None = None

    @property
    def current(self) -> FallAlert | None:
        return self._open

    def on_prediction(self, p: InferenceResult) -> bool:
        """Apply one prediction; return whether the open alert changed."""
        if not p.label:
            return False
        if self._open is not None:
            self._open = replace(
                self._open,
                prediction_ids=(*self._open.prediction_ids, p.prediction_id),
                peak_score=max(self._open.peak_score, p.score),
                last_window_end_seq=max(self._open.last_window_end_seq, p.window_end_seq),
            )
            return True
        if self._belongs_to_closed_alert(p):
            return False
        self._open = FallAlert(
            id=uuid4(),
            device_id=p.device_id,
            boot_id=p.boot_id,
            opened_at=p.window_end_utc,
            prediction_ids=(p.prediction_id,),
            peak_score=p.score,
            mode=p.mode,
            last_window_end_seq=p.window_end_seq,
        )
        return True

    def acknowledge(self, alert_id: UUID, *, at: datetime) -> FallAlert:
        """Close the alert; acknowledging an already-closed alert returns it unchanged."""
        if self._open is not None and self._open.id == alert_id:
            self._closed = replace(self._open, acknowledged_at=at)
            self._open = None
            return self._closed
        if self._closed is not None and self._closed.id == alert_id:
            return self._closed
        raise KeyError(alert_id)

    def _belongs_to_closed_alert(self, p: InferenceResult) -> bool:
        # Overlapping windows mean one fall is flagged by several predictions; those arriving after
        # the acknowledgement still overlap the closed alert's windows and are the same fall.
        closed = self._closed
        return (
            closed is not None
            and closed.boot_id == p.boot_id
            and p.window_start_seq <= closed.last_window_end_seq
        )
