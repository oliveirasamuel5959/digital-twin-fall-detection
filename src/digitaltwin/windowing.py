"""Pure construction of contiguous inference windows from persisted samples."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from digitaltwin.models.sample import TelemetrySampleRecord


@dataclass(frozen=True)
class InferenceWindow:
    device_id: str
    boot_id: UUID
    samples: tuple[TelemetrySampleRecord, ...]

    @property
    def start_seq(self) -> int:
        return self.samples[0].seq

    @property
    def end_seq(self) -> int:
        return self.samples[-1].seq

    @property
    def start_time(self) -> datetime:
        return self.samples[0].event_time

    @property
    def end_time(self) -> datetime:
        return self.samples[-1].event_time

    def to_feature_matrix(self) -> tuple[tuple[float, ...], ...]:
        return tuple(
            (
                sample.accel_x,
                sample.accel_y,
                sample.accel_z,
                sample.gyro_x,
                sample.gyro_y,
                sample.gyro_z,
            )
            for sample in self.samples
        )


def complete_windows(
    samples: Iterable[TelemetrySampleRecord], window_size: int, stride: int | None = None
) -> tuple[InferenceWindow, ...]:
    """Cut each gap-free run into windows of ``window_size`` starting every ``stride`` samples.

    ``stride`` defaults to ``window_size`` (non-overlapping windows).
    """
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    step = window_size if stride is None else stride
    if step <= 0:
        raise ValueError("stride must be positive")

    windows: list[InferenceWindow] = []
    run: list[TelemetrySampleRecord] = []

    def flush() -> None:
        for start in range(0, len(run) - window_size + 1, step):
            chunk = tuple(run[start : start + window_size])
            windows.append(InferenceWindow(chunk[0].device_id, chunk[0].boot_id, chunk))

    previous: TelemetrySampleRecord | None = None
    for sample in samples:
        if previous is not None and (
            sample.device_id != previous.device_id
            or sample.boot_id != previous.boot_id
            or sample.seq != previous.seq + 1
        ):
            flush()
            run.clear()
        run.append(sample)
        previous = sample

    flush()
    return tuple(windows)
