from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from digitaltwin.bridge.activity import ActivityEstimator, ActivityThresholds, classify
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

THRESHOLDS = ActivityThresholds(walking_from=0.6, running_from=4.5)
T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


def sample(seq: int, magnitude_noise: float, rng: random.Random, rate_hz: float = 25.0):
    # Gravity on z plus vertical bounce whose std is ``magnitude_noise``.
    return TelemetrySample(
        schema_version=1,
        device_id="dev-1",
        boot_id=BOOT,
        seq=seq,
        ts_utc=T0 + timedelta(seconds=seq / rate_hz),
        accel=AxisVector(x=0.0, y=0.0, z=9.81 + rng.gauss(0.0, magnitude_noise)),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


@pytest.mark.parametrize(
    ("std", "expected"),
    [(0.0, "still"), (0.59, "still"), (0.6, "walking"), (4.49, "walking"), (4.5, "running")],
)
def test_classify_uses_half_open_thresholds(std: float, expected: str) -> None:
    assert classify(std, THRESHOLDS) == expected


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValueError):
        ActivityThresholds(walking_from=5.0, running_from=4.5)


@pytest.mark.parametrize(
    ("noise", "expected"), [(0.05, "still"), (2.0, "walking"), (8.0, "running")]
)
def test_estimator_reads_motion_intensity(noise: float, expected: str) -> None:
    rng = random.Random(7)
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    state = None
    for seq in range(100):
        state = estimator.add(sample(seq, noise, rng))
    assert state == expected


def test_estimator_is_unknown_until_it_has_a_full_window() -> None:
    rng = random.Random(1)
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    states = [estimator.add(sample(seq, 0.05, rng)) for seq in range(60)]
    assert states[0] == "unknown"
    assert states[40] == "unknown"  # 1.6 s of data
    assert states[-1] == "still"  # past 2 s


def test_estimator_forgets_samples_older_than_the_window() -> None:
    rng = random.Random(3)
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    for seq in range(100):
        estimator.add(sample(seq, 8.0, rng))
    state = None
    for seq in range(100, 160):  # 2.4 s of rest
        state = estimator.add(sample(seq, 0.05, rng))
    assert state == "still"


def test_new_boot_restarts_the_window() -> None:
    rng = random.Random(5)
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    for seq in range(100):
        estimator.add(sample(seq, 0.05, rng))
    other_boot = sample(0, 0.05, rng).model_copy(update={"boot_id": uuid4()})
    assert estimator.add(other_boot) == "unknown"


def test_magnitude_not_axis_drives_the_estimate() -> None:
    # A phone tilted 45° at rest still reads as still.
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    g = 9.81 / math.sqrt(2)
    state = None
    for seq in range(60):
        s = TelemetrySample(
            schema_version=1,
            device_id="dev-1",
            boot_id=BOOT,
            seq=seq,
            ts_utc=T0 + timedelta(seconds=seq / 25),
            accel=AxisVector(x=g, y=0.0, z=g),
            gyro=AxisVector(x=0.0, y=0.0, z=0.0),
        )
        state = estimator.add(s)
    assert state == "still"


def test_irregular_sample_spacing_does_not_flicker_to_unknown() -> None:
    # Phyphox-over-Wi-Fi delivers bursts: several samples can arrive without one ageing out.
    rng = random.Random(9)
    estimator = ActivityEstimator(THRESHOLDS, window_s=2.0)
    ts = T0
    states = []
    for seq in range(200):
        ts += timedelta(seconds=0.01 if seq % 3 else 0.2)
        states.append(estimator.add(sample(seq, 0.05, rng).model_copy(update={"ts_utc": ts})))
    assert "unknown" not in states[60:]
