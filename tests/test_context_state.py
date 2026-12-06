from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.state import ChangeTracker, ContextState, Update
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


def make_state() -> ContextState:
    return ContextState(
        (ContextDevice("dev-1", "wearer-1"),),
        ActivityThresholds(walking_from=0.6, running_from=4.5),
        window_s=2.0,
        offline_after_s=3.0,
    )


def sample(seq: int, device_id: str = "dev-1") -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=BOOT,
        seq=seq,
        ts_utc=T0 + timedelta(seconds=seq / 25),
        accel=AxisVector(x=0.0, y=0.0, z=9.81),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


def prediction(label: bool = True, score: float = 0.8) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=BOOT,
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=label,
        score=score,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def alert_event() -> FallAlertEvent:
    return FallAlertEvent(
        schema_version=1,
        alert_id=uuid4(),
        device_id="dev-1",
        status="open",
        opened_at=T0,
        acknowledged_at=None,
        prediction_count=1,
        peak_score=0.8,
        mode="real",
        changed_at=T0,
    )


def test_unknown_devices_are_ignored() -> None:
    state = make_state()
    assert not state.knows("other")
    assert state.on_telemetry(sample(0, "other"), received_at=0.0) == []


def test_first_sample_reports_online_and_unknown_activity() -> None:
    assert make_state().on_telemetry(sample(0), received_at=0.0) == [
        Update("dev-1", {"s": "online"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]


def test_activity_settles_after_a_full_window() -> None:
    state = make_state()
    updates = [state.on_telemetry(sample(seq), received_at=seq / 25) for seq in range(60)]
    assert updates[-1][-1] == Update("wearer-dev-1", {"a": "still"})


def test_prediction_and_alert_map_to_their_entities() -> None:
    state = make_state()
    [update] = state.on_prediction(prediction())
    assert update == Update("dev-1", {"f": True, "p": 0.8, "m": "lstm-base-w600-e19", "d": "real"})
    event = alert_event()
    [update] = state.on_alert(event)
    assert update.iot_id == "alert-dev-1"
    assert update.measures["i"] == str(event.alert_id)


def test_tick_marks_offline_once_and_resets_activity() -> None:
    state = make_state()
    state.on_telemetry(sample(0), received_at=0.0)
    assert state.tick(2.0) == []
    assert state.tick(3.5) == [
        Update("dev-1", {"s": "offline"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]
    assert state.tick(10.0) == []


def test_full_state_covers_every_known_value() -> None:
    state = make_state()
    assert state.full_state() == [
        Update("dev-1", {"s": "offline"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]
    state.on_telemetry(sample(0), received_at=0.0)
    state.on_prediction(prediction())
    state.on_alert(alert_event())
    ids = [u.iot_id for u in state.full_state()]
    assert ids == ["dev-1", "wearer-dev-1", "dev-1", "alert-dev-1"]


def test_change_tracker_passes_only_changes() -> None:
    tracker = ChangeTracker()
    assert tracker.filter(Update("d", {"s": "online", "p": 0.1})) == Update(
        "d", {"s": "online", "p": 0.1}
    )
    assert tracker.filter(Update("d", {"s": "online", "p": 0.1})) is None
    assert tracker.filter(Update("d", {"s": "online", "p": 0.2})) == Update("d", {"p": 0.2})
    tracker.reset()
    assert tracker.filter(Update("d", {"s": "online"})) == Update("d", {"s": "online"})
