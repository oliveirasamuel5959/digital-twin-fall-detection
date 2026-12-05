"""Activity estimate: a coarse still/walking/running reading from raw telemetry (ADR 0002).

This is a heuristic, not a model output, and it never touches fall alerts.
"""

from __future__ import annotations

import math
import statistics
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from digitaltwin.schemas.telemetry import TelemetrySample

Activity = Literal["unknown", "still", "walking", "running"]


@dataclass(frozen=True)
class ActivityThresholds:
    """Std of |acceleration| (m/s²) at which walking and running start; both bounds inclusive."""

    walking_from: float
    running_from: float

    def __post_init__(self) -> None:
        if not 0 < self.walking_from < self.running_from:
            raise ValueError("thresholds must satisfy 0 < walking_from < running_from")


def classify(magnitude_std: float, thresholds: ActivityThresholds) -> Activity:
    if magnitude_std >= thresholds.running_from:
        return "running"
    if magnitude_std >= thresholds.walking_from:
        return "walking"
    return "still"


class ActivityEstimator:
    """Rolling estimate over the last ``window_s`` seconds of one boot's samples.

    It reports ``unknown`` until the buffered samples span the whole window, and starts
    over when the boot changes.
    """

    def __init__(self, thresholds: ActivityThresholds, window_s: float = 2.0) -> None:
        if window_s <= 0:
            raise ValueError("window_s must be positive")
        self._thresholds = thresholds
        self._window = timedelta(seconds=window_s)
        self._boot: UUID | None = None
        self._samples: deque[tuple[datetime, float]] = deque()
        # Set once a sample has aged out, i.e. the buffer has spanned a full window this boot.
        self._covers_window = False

    def add(self, sample: TelemetrySample) -> Activity:
        if sample.boot_id != self._boot:
            self._boot = sample.boot_id
            self._samples.clear()
            self._covers_window = False
        a = sample.accel
        self._samples.append((sample.ts_utc, math.sqrt(a.x * a.x + a.y * a.y + a.z * a.z)))

        oldest_kept = sample.ts_utc - self._window
        while self._samples and self._samples[0][0] < oldest_kept:
            self._samples.popleft()
            self._covers_window = True
        if not self._covers_window or len(self._samples) < 2:
            return "unknown"
        return classify(statistics.pstdev(m for _, m in self._samples), self._thresholds)
