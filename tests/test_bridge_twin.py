from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.bridge.twin import Twin
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
THRESHOLDS = ActivityThresholds(walking_from=0.6, running_from=4.5)
BOOT = uuid4()
RNG = random.Random(0)


def telemetry(seq: int, device_id: str = "dev-1", noise: float = 0.05) -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=BOOT,
        seq=seq,
        ts_utc=T0 + timedelta(seconds=seq / 25),
        accel=AxisVector(x=0.0, y=0.0, z=9.81 + RNG.gauss(0.0, noise)),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


def fall(device_id: str = "dev-1", start: int = 0) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id=device_id,
        boot_id=BOOT,
        window_start_seq=start,
        window_end_seq=start + 599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=True,
        score=0.9,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def make(device_id: str | None = None) -> Twin:
    return Twin(THRESHOLDS, window_s=2.0, offline_after_s=3.0, device_id=device_id)


def feed(twin: Twin, n: int, *, device_id: str = "dev-1", noise: float = 0.05, at: float = 0.0):
    for seq in range(n):
        twin.on_telemetry(telemetry(seq, device_id, noise), received_at=at + seq / 25)


def test_starts_offline_with_no_device() -> None:
    snap = make().snapshot()
    assert snap == {"device_id": None, "online": False, "activity": "unknown", "alert": None}


def test_follows_the_first_device_that_sends_telemetry() -> None:
    twin = make()
    feed(twin, 80)
    snap = twin.snapshot()
    assert snap["device_id"] == "dev-1"
    assert snap["online"] is True
    assert snap["activity"] == "still"


def test_configured_device_ignores_other_devices() -> None:
    twin = make("dev-2")
    feed(twin, 80, device_id="dev-1")
    assert twin.snapshot()["device_id"] == "dev-2"
    assert twin.snapshot()["online"] is False
    assert twin.on_prediction(fall("dev-1")) is False


def test_goes_offline_after_three_silent_seconds() -> None:
    twin = make()
    feed(twin, 10)  # last sample received at 0.36 s
    assert twin.tick(now=3.0) is False
    assert twin.tick(now=3.5) is True
    assert twin.snapshot()["online"] is False
    assert twin.snapshot()["activity"] == "unknown"


def test_follows_another_device_once_the_current_one_is_offline() -> None:
    twin = make()
    feed(twin, 10)
    twin.on_telemetry(telemetry(0, "dev-2"), received_at=1.0)
    assert twin.snapshot()["device_id"] == "dev-1"  # still online
    twin.tick(now=5.0)
    twin.on_telemetry(telemetry(0, "dev-2"), received_at=5.0)
    assert twin.snapshot()["device_id"] == "dev-2"


def test_an_open_alert_pins_the_device_even_when_offline() -> None:
    twin = make()
    feed(twin, 10)
    twin.on_prediction(fall())
    twin.tick(now=10.0)
    twin.on_telemetry(telemetry(0, "dev-2"), received_at=10.0)
    snap = twin.snapshot()
    assert snap["device_id"] == "dev-1"
    assert snap["alert"] is not None


def test_fall_prediction_opens_an_alert_in_the_snapshot() -> None:
    twin = make()
    feed(twin, 10)
    assert twin.on_prediction(fall()) is True
    alert = twin.snapshot()["alert"]
    assert alert["prediction_count"] == 1
    assert alert["peak_score"] == 0.9
    assert alert["mode"] == "real"
    assert alert["opened_at"] == "2026-12-05T12:00:24+00:00"


def test_acknowledge_clears_the_alert() -> None:
    twin = make()
    feed(twin, 10)
    twin.on_prediction(fall())
    alert_id = twin.snapshot()["alert"]["id"]
    twin.acknowledge(UUID(alert_id), at=T0)
    assert twin.snapshot()["alert"] is None


def test_activity_change_is_reported_once() -> None:
    twin = make()
    changes = [twin.on_telemetry(telemetry(seq), received_at=seq / 25) for seq in range(80)]
    # unknown -> still happens once; the device appearing is the first change.
    assert sum(changes) == 2
