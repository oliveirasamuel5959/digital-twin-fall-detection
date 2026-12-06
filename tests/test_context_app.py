from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from aiomqtt import MqttError

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.context import app as context_app
from digitaltwin.context.app import ContextService, serve
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.state import ContextState
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_service(clock: FakeClock | None = None) -> ContextService:
    state = ContextState(
        (ContextDevice("dev-1", "wearer-1"),),
        ActivityThresholds(walking_from=0.6, running_from=4.5),
        window_s=2.0,
        offline_after_s=3.0,
    )
    return ContextService(state, apikey="falltwin", clock=clock or FakeClock())


def telemetry(seq: int, device_id: str = "dev-1") -> bytes:
    return (
        TelemetrySample(
            schema_version=1,
            device_id=device_id,
            boot_id=BOOT,
            seq=seq,
            ts_utc=T0 + timedelta(seconds=seq / 25),
            accel=AxisVector(x=0.0, y=0.0, z=9.81),
            gyro=AxisVector(x=0.0, y=0.0, z=0.0),
        )
        .model_dump_json()
        .encode()
    )


def inference() -> bytes:
    return (
        InferenceResult(
            schema_version=1,
            prediction_id=uuid4(),
            device_id="dev-1",
            boot_id=BOOT,
            window_start_seq=0,
            window_end_seq=599,
            window_start_utc=T0,
            window_end_utc=T0 + timedelta(seconds=24),
            label=True,
            score=0.8,
            model_version="lstm-base-w600-e19",
            mode="real",
        )
        .model_dump_json()
        .encode()
    )


def alert() -> bytes:
    return (
        FallAlertEvent(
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
        .model_dump_json()
        .encode()
    )


def decoded(out: list[tuple[str, str]]) -> list[tuple[str, dict]]:
    return [(topic, json.loads(payload)) for topic, payload in out]


def test_telemetry_publishes_presence_and_activity_once() -> None:
    service = make_service()
    assert decoded(service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))) == [
        ("/json/falltwin/dev-1/attrs", {"s": "online"}),
        ("/json/falltwin/wearer-dev-1/attrs", {"a": "unknown"}),
    ]
    assert service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(1)) == []


def test_prediction_publishes_device_measures() -> None:
    out = decoded(make_service().on_message("fall/v1/devices/dev-1/inference", inference()))
    assert out == [
        (
            "/json/falltwin/dev-1/attrs",
            {"f": True, "p": 0.8, "m": "lstm-base-w600-e19", "d": "real"},
        )
    ]


def test_alert_publishes_alert_measures() -> None:
    [(topic, measures)] = decoded(make_service().on_message("fall/v1/devices/dev-1/alert", alert()))
    assert topic == "/json/falltwin/alert-dev-1/attrs"
    assert measures["st"] == "open" and measures["ak"] is None


def test_invalid_and_unknown_messages_publish_nothing() -> None:
    service = make_service()
    assert service.on_message("fall/v1/devices/dev-1/telemetry", b"{not json") == []
    assert service.on_message("fall/v1/devices/dev-2/inference", inference()) == []
    assert service.on_message("fall/v1/devices/other/telemetry", telemetry(0, "other")) == []
    assert service.on_message("fall/v1/other", b"{}") == []


def test_tick_publishes_offline() -> None:
    clock = FakeClock()
    service = make_service(clock)
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    clock.now = 5.0
    assert decoded(service.tick()) == [
        ("/json/falltwin/dev-1/attrs", {"s": "offline"}),
    ]  # activity was already "unknown", so only presence changed


def test_resync_republishes_the_full_state() -> None:
    service = make_service()
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    assert decoded(service.resync()) == [
        ("/json/falltwin/dev-1/attrs", {"s": "online"}),
        ("/json/falltwin/wearer-dev-1/attrs", {"a": "unknown"}),
    ]


class FakeMessage:
    def __init__(self, topic: str, payload: bytes) -> None:
        self.topic = topic
        self.payload = payload


class FakeClient:
    def __init__(self, messages: list[FakeMessage], *, fail_publish_after: int | None = None):
        self.events: list[tuple] = []
        self._messages = messages
        self._fail_after = fail_publish_after
        self._published = 0
        self.messages = self._iterate()

    async def _iterate(self):
        for message in self._messages:
            yield message
        await asyncio.sleep(3600)  # stay connected, like a real broker session

    async def publish(self, topic: str, payload: str, qos: int = 0) -> None:
        if self._fail_after is not None and self._published >= self._fail_after:
            raise RuntimeError("publish failed")
        self._published += 1
        self.events.append(("publish", topic, payload))

    async def subscribe(self, topic: str, qos: int = 0) -> None:
        self.events.append(("subscribe", topic))


async def test_serve_publishes_resync_before_subscribing_then_messages() -> None:
    service = make_service()
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    client = FakeClient([FakeMessage("fall/v1/devices/dev-1/inference", inference())])
    task = asyncio.create_task(serve(service, client))
    await asyncio.sleep(0.05)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    kinds = [e[0] for e in client.events]
    assert kinds[:2] == ["publish", "publish"]
    assert "subscribe" in kinds and kinds.index("subscribe") == 2
    last = client.events[-1]
    assert last[0] == "publish" and json.loads(last[2])["f"] is True


async def test_serve_raises_when_the_ticker_publish_fails(monkeypatch) -> None:
    monkeypatch.setattr("digitaltwin.context.app.TICK_S", 0.01)
    clock = FakeClock()
    service = make_service(clock)
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    clock.now = 5.0  # the next tick has an offline measure to publish
    client = FakeClient([], fail_publish_after=2)  # resync (2 measures) succeeds
    with pytest.raises(BaseException) as info:  # noqa: PT011
        await asyncio.wait_for(serve(service, client), timeout=2)
    assert not isinstance(info.value, asyncio.TimeoutError)


def test_handler_failure_is_logged_and_dropped(monkeypatch, caplog) -> None:
    service = make_service()

    def boom(*_args, **_kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(service._state, "on_telemetry", boom)
    with caplog.at_level("ERROR"):
        assert service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0)) == []
    assert "boom" in caplog.text


def test_unknown_device_is_logged_once(caplog) -> None:
    service = make_service()
    with caplog.at_level("INFO"):
        service.on_message("fall/v1/devices/other/telemetry", telemetry(0, "other"))
        service.on_message("fall/v1/devices/other/telemetry", telemetry(1, "other"))
    assert caplog.text.count("not in the context device map") == 1


class _Stop(BaseException):
    """Ends run()'s endless loop from the fake sleep."""


class _FakeClient:
    def __init__(self, **_kwargs: object) -> None:
        pass

    async def __aenter__(self) -> _FakeClient:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None


def _patch_run(monkeypatch: pytest.MonkeyPatch, serve_error: BaseException, stop_after: int = 2):
    sleeps: list[float] = []

    async def fake_serve(_service: object, _client: object) -> None:
        raise serve_error

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)
        if len(sleeps) >= stop_after:
            raise _Stop

    monkeypatch.setattr(context_app, "Client", _FakeClient)
    monkeypatch.setattr(context_app, "serve", fake_serve)
    monkeypatch.setattr(context_app.asyncio, "sleep", fake_sleep)
    return sleeps


SETTINGS = SimpleNamespace(
    mqtt_host="h", mqtt_port=1883, context_mqtt_username="u", context_mqtt_password="p"
)


async def test_run_logs_one_line_warning_for_wrapped_mqtt_error(monkeypatch, caplog):
    error = ExceptionGroup("tg", [MqttError("gone")])
    sleeps = _patch_run(monkeypatch, error)
    with caplog.at_level(logging.WARNING), pytest.raises(_Stop):
        await context_app.run(make_service(), SETTINGS)
    assert len(sleeps) == 2  # reconnected after the first failure
    records = [r for r in caplog.records if r.name == context_app.logger.name]
    assert records and all(r.levelno == logging.WARNING and not r.exc_info for r in records)


async def test_run_logs_traceback_for_unexpected_error_and_reconnects(monkeypatch, caplog):
    sleeps = _patch_run(monkeypatch, RuntimeError("boom"))
    with caplog.at_level(logging.WARNING), pytest.raises(_Stop):
        await context_app.run(make_service(), SETTINGS)
    assert len(sleeps) == 2
    assert any(r.levelno == logging.ERROR and r.exc_info for r in caplog.records)


async def test_run_logs_traceback_when_group_holds_a_non_mqtt_leaf(monkeypatch, caplog):
    _patch_run(monkeypatch, ExceptionGroup("tg", [MqttError("x"), RuntimeError("boom")]))
    with caplog.at_level(logging.WARNING), pytest.raises(_Stop):
        await context_app.run(make_service(), SETTINGS)
    assert any(r.levelno == logging.ERROR and r.exc_info for r in caplog.records)


async def test_run_lets_cancellation_propagate(monkeypatch):
    sleeps = _patch_run(monkeypatch, asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await context_app.run(make_service(), SETTINGS)
    assert sleeps == []
