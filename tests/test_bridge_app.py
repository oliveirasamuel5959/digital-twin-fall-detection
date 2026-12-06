from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.bridge.app import TwinHub, create_app, publish_alert_events, sse_events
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


class FakeMqtt:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict, int, bool]] = []

    async def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.published.append((topic, json.loads(payload), qos, retain))


def test_alert_changes_are_remembered_latest_per_device() -> None:
    hub = make_hub()
    assert hub.latest_alert_events() == []
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    [opened] = hub.latest_alert_events()
    assert (opened.status, opened.prediction_count) == ("open", 1)
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    [extended] = hub.latest_alert_events()
    assert extended.prediction_count == 2
    hub.acknowledge(extended.alert_id)
    [acked] = hub.latest_alert_events()
    assert acked.status == "acknowledged"
    assert acked.acknowledged_at == T0


def test_repeated_ack_is_not_reannounced() -> None:
    hub = make_hub()
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    alert_id = hub.latest_alert_events()[0].alert_id
    hub.acknowledge(alert_id)
    [first] = hub.latest_alert_events()
    hub.acknowledge(alert_id)
    assert hub.latest_alert_events()[0] is first


async def wait_for(predicate, timeout: float = 1.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        assert asyncio.get_running_loop().time() < deadline, "timed out"
        await asyncio.sleep(0.005)


async def stop(task: asyncio.Task) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def open_alert(hub: TwinHub) -> None:
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())


async def test_alert_publisher_sends_retained_qos1_latest_state() -> None:
    hub = make_hub()
    client = FakeMqtt()
    task = asyncio.create_task(publish_alert_events(hub, client))
    open_alert(hub)
    await wait_for(lambda: len(client.published) == 1)
    topic, payload, qos, retain = client.published[-1]
    assert (topic, payload["status"], qos, retain) == (
        "fall/v1/devices/dev-1/alert",
        "open",
        1,
        True,
    )
    hub.acknowledge(UUID(payload["alert_id"]))
    await wait_for(lambda: len(client.published) == 2)
    assert client.published[-1][1]["status"] == "acknowledged"
    await stop(task)


class FlakyMqtt(FakeMqtt):
    def __init__(self) -> None:
        super().__init__()
        self.failures = 1

    async def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> None:
        if self.failures:
            self.failures -= 1
            raise RuntimeError("broker refused")
        await super().publish(topic, payload, qos, retain)


async def test_alert_publisher_survives_a_failed_publish(caplog) -> None:
    hub = make_hub()
    client = FlakyMqtt()
    task = asyncio.create_task(publish_alert_events(hub, client))
    await asyncio.sleep(0)  # let the publisher start waiting, so the failure is not retried at once
    with caplog.at_level("WARNING"):
        open_alert(hub)
        await wait_for(lambda: "alert publish failed for dev-1" in caplog.text)
    assert client.published == []
    assert not task.done()
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    await wait_for(lambda: len(client.published) == 1)
    assert client.published[0][1]["prediction_count"] == 2
    await stop(task)


async def test_alert_publisher_republishes_latest_after_reconnect() -> None:
    hub = make_hub()
    open_alert(hub)
    first, second = FakeMqtt(), FakeMqtt()
    task = asyncio.create_task(publish_alert_events(hub, first))
    await wait_for(lambda: len(first.published) == 1)
    await stop(task)
    task = asyncio.create_task(publish_alert_events(hub, second))
    await wait_for(lambda: len(second.published) == 1)
    assert second.published[0][1] == first.published[0][1]
    await stop(task)
