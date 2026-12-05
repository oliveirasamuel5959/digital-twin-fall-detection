from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.bridge.app import TwinHub, create_app, sse_events
from digitaltwin.bridge.twin import Twin
from digitaltwin.config import Settings
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_hub(clock: FakeClock | None = None) -> TwinHub:
    twin = Twin(
        ActivityThresholds(walking_from=0.6, running_from=4.5), window_s=2.0, offline_after_s=3.0
    )
    return TwinHub(twin, clock=clock or FakeClock(), wallclock=lambda: T0)


def telemetry_payload(seq: int, device_id: str = "dev-1") -> bytes:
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


def fall_payload(device_id: str = "dev-1") -> bytes:
    return (
        InferenceResult(
            schema_version=1,
            prediction_id=uuid4(),
            device_id=device_id,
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


def drain(queue: asyncio.Queue) -> dict:
    latest = None
    while not queue.empty():
        latest = queue.get_nowait()
    return latest


async def test_subscriber_gets_the_current_snapshot_first() -> None:
    hub = make_hub()
    queue = hub.subscribe()
    assert queue.get_nowait()["online"] is False


async def test_telemetry_and_fall_messages_reach_subscribers() -> None:
    hub = make_hub()
    queue = hub.subscribe()
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    assert drain(queue)["online"] is True
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    assert drain(queue)["alert"]["peak_score"] == 0.8


async def test_invalid_messages_are_dropped() -> None:
    hub = make_hub()
    queue = hub.subscribe()
    drain(queue)
    hub.on_message("fall/v1/devices/dev-1/telemetry", b"{not json")
    hub.on_message("fall/v1/devices/dev-2/inference", fall_payload("dev-1"))  # topic mismatch
    hub.on_message("fall/v1/other", b"{}")
    assert queue.empty()


async def test_tick_publishes_offline() -> None:
    clock = FakeClock()
    hub = make_hub(clock)
    queue = hub.subscribe()
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    clock.now = 10.0
    hub.tick()
    assert drain(queue)["online"] is False


async def test_slow_subscriber_keeps_only_the_latest_snapshot() -> None:
    hub = make_hub()
    queue = hub.subscribe()
    for seq in range(200):
        hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(seq))
    assert queue.qsize() == 1


async def test_sse_stream_formats_snapshots_and_keepalives() -> None:
    hub = make_hub()
    queue = hub.subscribe()
    stream = sse_events(queue, keepalive_s=0.01)
    first = await anext(stream)
    assert first.startswith("event: twin\ndata: ")
    assert json.loads(first.split("data: ", 1)[1])["device_id"] is None
    assert await anext(stream) == ": keepalive\n\n"
    await stream.aclose()


def test_ack_endpoint_closes_the_alert() -> None:
    hub = make_hub()
    app = create_app(Settings(bridge_static_dir=None), hub=hub, run_mqtt=False)
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    alert_id = hub.twin.snapshot()["alert"]["id"]
    with TestClient(app) as client:
        assert client.get("/api/twin").json()["alert"]["id"] == alert_id
        response = client.post(f"/api/alerts/{alert_id}/ack")
        assert response.status_code == 200
        assert response.json()["alert"] is None
        assert client.post(f"/api/alerts/{alert_id}/ack").status_code == 200  # idempotent
        assert client.post(f"/api/alerts/{uuid4()}/ack").status_code == 404
