from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from digitaltwin.bridge.alerts import AlertBook, alert_event
from digitaltwin.schemas.inference import InferenceResult

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


def prediction(start: int, *, label: bool, score: float = 0.9, boot=BOOT) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=boot,
        window_start_seq=start,
        window_end_seq=start + 599,
        window_start_utc=T0 + timedelta(seconds=start / 25),
        window_end_utc=T0 + timedelta(seconds=(start + 599) / 25),
        label=label,
        score=score,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def test_normal_prediction_opens_nothing() -> None:
    book = AlertBook()
    assert book.on_prediction(prediction(0, label=False, score=0.1)) is False
    assert book.current is None


def test_one_fall_prediction_opens_an_alert() -> None:
    book = AlertBook()
    p = prediction(0, label=True, score=0.7)
    assert book.on_prediction(p) is True
    alert = book.current
    assert alert is not None
    assert alert.prediction_ids == (p.prediction_id,)
    assert alert.opened_at == p.window_end_utc
    assert alert.peak_score == 0.7
    assert alert.mode == "real"
    assert alert.acknowledged_at is None


def test_further_fall_predictions_attach_to_the_open_alert() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True, score=0.6))
    first_id = book.current.id
    assert book.on_prediction(prediction(100, label=True, score=0.95)) is True
    assert book.current.id == first_id
    assert len(book.current.prediction_ids) == 2
    assert book.current.peak_score == 0.95


def test_normal_prediction_does_not_close_an_open_alert() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    assert book.on_prediction(prediction(100, label=False, score=0.1)) is False
    assert book.current is not None


def test_acknowledge_closes_the_alert() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    alert_id = book.current.id
    acked = book.acknowledge(alert_id, at=T0 + timedelta(minutes=1))
    assert acked.acknowledged_at == T0 + timedelta(minutes=1)
    assert book.current is None


def test_acknowledge_is_idempotent() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    alert_id = book.current.id
    first = book.acknowledge(alert_id, at=T0)
    again = book.acknowledge(alert_id, at=T0 + timedelta(minutes=5))
    assert again.acknowledged_at == first.acknowledged_at


def test_acknowledging_an_unknown_alert_fails() -> None:
    book = AlertBook()
    with pytest.raises(KeyError):
        book.acknowledge(uuid4(), at=T0)


def test_overlapping_windows_of_an_acknowledged_fall_do_not_reopen_it() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))  # window 0..599
    book.acknowledge(book.current.id, at=T0)
    # Window 500..1099 still overlaps the acknowledged alert's last window.
    assert book.on_prediction(prediction(500, label=True)) is False
    assert book.current is None


def test_a_later_fall_opens_a_new_alert() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    first_id = book.current.id
    book.acknowledge(first_id, at=T0)
    assert book.on_prediction(prediction(600, label=True)) is True
    assert book.current.id != first_id


def test_a_new_boot_is_never_the_same_fall() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    book.acknowledge(book.current.id, at=T0)
    assert book.on_prediction(prediction(0, label=True, boot=uuid4())) is True


def test_alert_event_reflects_an_open_alert() -> None:
    book = AlertBook()
    first = prediction(0, label=True, score=0.8)
    book.on_prediction(first)
    event = alert_event(book.current, changed_at=T0)
    assert event.status == "open"
    assert event.alert_id == book.current.id
    assert event.prediction_count == 1
    assert event.peak_score == 0.8
    assert event.acknowledged_at is None
    assert event.opened_at == first.window_end_utc


def test_alert_event_reflects_an_acknowledged_alert() -> None:
    book = AlertBook()
    book.on_prediction(prediction(0, label=True))
    at = T0 + timedelta(minutes=1)
    closed = book.acknowledge(book.current.id, at=at)
    event = alert_event(closed, changed_at=at)
    assert event.status == "acknowledged"
    assert event.acknowledged_at == at
