"""Align the accelerometer and gyroscope streams on one fixed-rate grid (spec/05).

Phyphox samples each sensor on its own clock and rate (about 100 Hz on an iPhone). The
model was validated on ~26 Hz recordings, so the producer emits one six-axis sample every
``1 / rate_hz`` seconds of experiment time, each axis linearly interpolated between the two
nearest sensor readings. This is point sampling, like the validated recordings, with no
anti-alias filter.
"""

from __future__ import annotations

from collections import deque

Row = tuple[float, float, float, float]  # (experiment time s, x, y, z)
Values = tuple[float, float, float, float, float, float]


class Resampler:
    def __init__(self, rate_hz: float, max_gap_s: float) -> None:
        if rate_hz <= 0 or max_gap_s <= 0:
            raise ValueError("rate_hz and max_gap_s must be positive")
        self._period = 1.0 / rate_hz
        self._max_gap_s = max_gap_s
        self.reset()

    def reset(self) -> None:
        """Forget all buffered rows; the next grid starts where both sensors next have data."""
        self._acc: deque[Row] = deque()
        self._gyro: deque[Row] = deque()
        self._start: float | None = None
        self._k = 0
        self._last_acc: float | None = None
        self._last_gyro: float | None = None

    def push(self, acc: list[Row], gyro: list[Row]) -> tuple[list[tuple[float, Values]], bool]:
        """Add new rows; return the grid samples now complete and whether a gap broke the run.

        On a gap longer than ``max_gap_s`` in either sensor, rows from before it are dropped
        and the grid restarts after it: nothing is interpolated across a gap.
        """
        events = sorted([(row, True) for row in acc] + [(row, False) for row in gyro])
        out: list[tuple[float, Values]] = []
        broke = False
        for row, is_acc in events:
            last = self._last_acc if is_acc else self._last_gyro
            if last is not None and row[0] <= last:
                continue
            if last is not None and row[0] - last > self._max_gap_s:
                self.reset()
                broke = True
            if is_acc:
                self._acc.append(row)
                self._last_acc = row[0]
            else:
                self._gyro.append(row)
                self._last_gyro = row[0]
            out.extend(self._emit())
        return out, broke

    def _emit(self) -> list[tuple[float, Values]]:
        if not self._acc or not self._gyro:
            return []
        if self._start is None:
            self._start = max(self._acc[0][0], self._gyro[0][0])
        ready_until = min(self._acc[-1][0], self._gyro[-1][0])
        out = []
        while (t := self._start + self._k * self._period) <= ready_until + 1e-9:
            out.append((t, _interpolate(self._acc, t) + _interpolate(self._gyro, t)))
            self._k += 1
        # Keep only what the next grid point can still need: the last row at or before it.
        next_t = self._start + self._k * self._period
        for rows in (self._acc, self._gyro):
            while len(rows) > 1 and rows[1][0] <= next_t:
                rows.popleft()
        return out


def _interpolate(rows: deque[Row], t: float) -> tuple[float, float, float]:
    before = rows[0]
    for after in rows:
        if after[0] >= t:
            if after[0] == before[0]:
                return after[1], after[2], after[3]
            w = (t - before[0]) / (after[0] - before[0])
            w = min(max(w, 0.0), 1.0)
            return tuple(b + w * (a - b) for b, a in zip(before[1:], after[1:], strict=True))  # type: ignore[return-value]
        before = after
    return before[1], before[2], before[3]
