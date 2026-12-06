"""Twin state for the one device the avatar follows: presence, activity estimate and fall alert.

Pure and clock-injected: callers pass receive times (monotonic seconds) so it is testable.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from digitaltwin.bridge.activity import Activity, ActivityEstimator, ActivityThresholds
from digitaltwin.bridge.alerts import AlertBook, FallAlert
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample


class Twin:
    def __init__(
        self,
        thresholds: ActivityThresholds,
        *,
        window_s: float,
        offline_after_s: float,
        device_id: str | None = None,
    ) -> None:
        self._thresholds = thresholds
        self._window_s = window_s
        self._offline_after_s = offline_after_s
        self._pinned = device_id is not None
        self._device_id = device_id
        self._last_received: float | None = None
        self._online = False
        self._activity: Activity = "unknown"
        self._estimator = ActivityEstimator(thresholds, window_s)
        self._alerts = AlertBook()

    def on_telemetry(self, sample: TelemetrySample, *, received_at: float) -> bool:
        """Apply one sample; return whether the snapshot changed."""
        changed = False
        if sample.device_id != self._device_id:
            if not self._may_follow(sample.device_id):
                return False
            self._follow(sample.device_id)
            changed = True
        self._last_received = received_at
        if not self._online:
            self._online = True
            changed = True
        activity = self._estimator.add(sample)
        if activity != self._activity:
            self._activity = activity
            changed = True
        return changed

    def on_prediction(self, prediction: InferenceResult) -> bool:
        if prediction.device_id != self._device_id:
            return False
        return self._alerts.on_prediction(prediction)

    def tick(self, now: float) -> bool:
        """Mark the device offline once it has been silent too long; return whether that changed."""
        if not self._online or self._last_received is None:
            return False
        if now - self._last_received <= self._offline_after_s:
            return False
        self._online = False
        self._activity = "unknown"
        self._estimator = ActivityEstimator(self._thresholds, self._window_s)
        return True

    def acknowledge(self, alert_id: UUID, *, at: datetime) -> FallAlert:
        return self._alerts.acknowledge(alert_id, at=at)

    @property
    def alert(self) -> FallAlert | None:
        """The open fall alert of the followed device, if any."""
        return self._alerts.current

    def snapshot(self) -> dict[str, Any]:
        alert = self._alerts.current
        return {
            "device_id": self._device_id,
            "online": self._online,
            "activity": self._activity,
            "alert": None
            if alert is None
            else {
                "id": str(alert.id),
                "opened_at": alert.opened_at.isoformat(),
                "peak_score": alert.peak_score,
                "mode": alert.mode,
                "prediction_count": len(alert.prediction_ids),
            },
        }

    def _may_follow(self, device_id: str) -> bool:
        # Switch only when unpinned, the current device is silent and no fall alert is open:
        # a phone that dies after a fall must keep its alert on screen.
        return not self._pinned and not self._online and self._alerts.current is None

    def _follow(self, device_id: str) -> None:
        self._device_id = device_id
        self._activity = "unknown"
        self._estimator = ActivityEstimator(self._thresholds, self._window_s)
        self._alerts = AlertBook()
