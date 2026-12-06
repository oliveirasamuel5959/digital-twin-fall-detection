"""Per-device twin context and change tracking for the context service (spec/08).

Pure and clock-injected: callers pass receive times (monotonic seconds), so it is testable.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from digitaltwin.bridge.activity import Activity, ActivityEstimator, ActivityThresholds
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.measures import (
    Measures,
    activity_measures,
    alert_iot_id,
    alert_measures,
    prediction_measures,
    presence_measures,
    wearer_iot_id,
)
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample


@dataclass(frozen=True)
class Update:
    """Measures for one IoT Agent device (one Orion entity)."""

    iot_id: str
    measures: Measures


@dataclass
class _Device:
    device_id: str
    estimator: ActivityEstimator
    online: bool = False
    last_received: float | None = None
    activity: Activity = "unknown"
    prediction: InferenceResult | None = None
    alert: FallAlertEvent | None = field(default=None)


class ContextState:
    def __init__(
        self,
        devices: Sequence[ContextDevice],
        thresholds: ActivityThresholds,
        *,
        window_s: float,
        offline_after_s: float,
    ) -> None:
        self._thresholds = thresholds
        self._window_s = window_s
        self._offline_after_s = offline_after_s
        self._devices = {
            d.device_id: _Device(d.device_id, ActivityEstimator(thresholds, window_s))
            for d in devices
        }

    def knows(self, device_id: str) -> bool:
        return device_id in self._devices

    def on_telemetry(self, sample: TelemetrySample, *, received_at: float) -> list[Update]:
        d = self._devices.get(sample.device_id)
        if d is None:
            return []
        d.last_received = received_at
        d.online = True
        d.activity = d.estimator.add(sample)
        return [self._presence(d), self._activity(d)]

    def on_prediction(self, prediction: InferenceResult) -> list[Update]:
        d = self._devices.get(prediction.device_id)
        if d is None:
            return []
        d.prediction = prediction
        return [Update(d.device_id, prediction_measures(prediction))]

    def on_alert(self, event: FallAlertEvent) -> list[Update]:
        d = self._devices.get(event.device_id)
        if d is None:
            return []
        d.alert = event
        return [Update(alert_iot_id(d.device_id), alert_measures(event))]

    def tick(self, now: float) -> list[Update]:
        updates: list[Update] = []
        for d in self._devices.values():
            if not d.online or d.last_received is None:
                continue
            if now - d.last_received <= self._offline_after_s:
                continue
            d.online = False
            d.activity = "unknown"
            d.estimator = ActivityEstimator(self._thresholds, self._window_s)
            updates += [self._presence(d), self._activity(d)]
        return updates

    def full_state(self) -> list[Update]:
        updates: list[Update] = []
        for d in self._devices.values():
            updates += [self._presence(d), self._activity(d)]
            if d.prediction is not None:
                updates.append(Update(d.device_id, prediction_measures(d.prediction)))
            if d.alert is not None:
                updates.append(Update(alert_iot_id(d.device_id), alert_measures(d.alert)))
        return updates

    @staticmethod
    def _presence(d: _Device) -> Update:
        return Update(d.device_id, presence_measures(d.online))

    @staticmethod
    def _activity(d: _Device) -> Update:
        return Update(wearer_iot_id(d.device_id), activity_measures(d.activity))


class ChangeTracker:
    """Remembers what each IoT device was last sent and lets only changed measures through."""

    def __init__(self) -> None:
        self._sent: dict[str, Measures] = {}

    def filter(self, update: Update) -> Update | None:
        sent = self._sent.setdefault(update.iot_id, {})
        changed = {k: v for k, v in update.measures.items() if k not in sent or sent[k] != v}
        if not changed:
            return None
        sent.update(changed)
        return Update(update.iot_id, changed)

    def reset(self) -> None:
        self._sent.clear()
