"""Avatar bridge: subscribes to telemetry and inference over MQTT and pushes twin state (spec/07).

Browsers get one Server-Sent Events stream of whole snapshots (``GET /api/events``) and acknowledge
fall alerts with ``POST /api/alerts/{id}/ack``. The built frontend is served from ``/``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from aiomqtt import Client, MqttError
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.bridge.twin import Twin
from digitaltwin.config import Settings
from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.topics import INFERENCE_TOPIC, TELEMETRY_TOPIC, parse_inference_topic

logger = logging.getLogger(__name__)

SUBSCRIPTIONS = (
    TELEMETRY_TOPIC.format(device_id="+"),
    INFERENCE_TOPIC.format(device_id="+"),
)
RECONNECT_DELAY_S = 1.0
TICK_S = 0.5
KEEPALIVE_S = 15.0

Snapshot = dict[str, Any]


class TwinHub:
    """Owns the twin and fans its snapshots out to subscribers, latest-wins per subscriber."""

    def __init__(
        self,
        twin: Twin,
        *,
        clock: Callable[[], float] = time.monotonic,
        wallclock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.twin = twin
        self._clock = clock
        self._wallclock = wallclock
        self._subscribers: set[asyncio.Queue[Snapshot]] = set()

    def subscribe(self) -> asyncio.Queue[Snapshot]:
        queue: asyncio.Queue[Snapshot] = asyncio.Queue(maxsize=1)
        queue.put_nowait(self.twin.snapshot())
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Snapshot]) -> None:
        self._subscribers.discard(queue)

    def on_message(self, topic: str, payload: bytes | str) -> None:
        try:
            if topic.endswith("/telemetry"):
                sample = validate_telemetry_message(topic, payload)
                changed = self.twin.on_telemetry(sample, received_at=self._clock())
            elif topic.endswith("/inference"):
                changed = self.twin.on_prediction(_validate_inference_message(topic, payload))
            else:
                return
        except (ValueError, ValidationError) as exc:
            logger.warning("rejected message on %s: %s", topic, exc)
            return
        if changed:
            self._publish()

    def tick(self) -> None:
        if self.twin.tick(self._clock()):
            self._publish()

    def acknowledge(self, alert_id: UUID) -> Snapshot:
        self.twin.acknowledge(alert_id, at=self._wallclock())
        self._publish()
        return self.twin.snapshot()

    def _publish(self) -> None:
        snapshot = self.twin.snapshot()
        for queue in self._subscribers:
            if queue.full():
                queue.get_nowait()  # a slow viewer only needs the latest state
            queue.put_nowait(snapshot)


def _validate_inference_message(topic: str, payload: bytes | str) -> InferenceResult:
    device_id = parse_inference_topic(topic)
    result = InferenceResult.model_validate_json(payload)
    if result.device_id != device_id:
        raise ValueError(f"topic/payload device_id mismatch: {device_id!r} vs {result.device_id!r}")
    return result


async def sse_events(
    queue: asyncio.Queue[Snapshot], keepalive_s: float = KEEPALIVE_S
) -> AsyncIterator[str]:
    while True:
        try:
            snapshot = await asyncio.wait_for(queue.get(), timeout=keepalive_s)
        except TimeoutError:
            yield ": keepalive\n\n"
            continue
        yield f"event: twin\ndata: {json.dumps(snapshot)}\n\n"


async def _mqtt_loop(hub: TwinHub, settings: Settings) -> None:
    while True:
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                username=settings.bridge_mqtt_username or None,
                password=settings.bridge_mqtt_password or None,
            ) as client:
                for topic in SUBSCRIPTIONS:
                    await client.subscribe(topic, qos=0)
                logger.info("subscribed to %s", ", ".join(SUBSCRIPTIONS))
                async for message in client.messages:
                    hub.on_message(str(message.topic), message.payload)
        except (MqttError, OSError) as exc:
            logger.warning("MQTT connection lost (%s); reconnecting in %ds", exc, RECONNECT_DELAY_S)
            await asyncio.sleep(RECONNECT_DELAY_S)


async def _tick_loop(hub: TwinHub) -> None:
    while True:
        await asyncio.sleep(TICK_S)
        hub.tick()


def build_hub(settings: Settings) -> TwinHub:
    thresholds = ActivityThresholds(
        walking_from=settings.bridge_walking_from, running_from=settings.bridge_running_from
    )
    twin = Twin(
        thresholds,
        window_s=settings.bridge_activity_window_s,
        offline_after_s=settings.bridge_offline_after_s,
        device_id=settings.bridge_device_id or None,
    )
    return TwinHub(twin)


def create_app(settings: Settings, *, hub: TwinHub | None = None, run_mqtt: bool = True) -> FastAPI:
    hub = hub or build_hub(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        tasks = [asyncio.create_task(_tick_loop(hub))]
        if run_mqtt:
            tasks.append(asyncio.create_task(_mqtt_loop(hub, settings)))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="Digital twin bridge", lifespan=lifespan)

    @app.get("/api/twin")
    async def twin() -> Snapshot:
        return hub.twin.snapshot()

    @app.get("/api/events")
    async def events() -> StreamingResponse:
        queue = hub.subscribe()

        async def stream() -> AsyncIterator[str]:
            try:
                async for chunk in sse_events(queue):
                    yield chunk
            finally:
                hub.unsubscribe(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/alerts/{alert_id}/ack")
    async def acknowledge(alert_id: UUID) -> Snapshot:
        try:
            return hub.acknowledge(alert_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="no such fall alert") from None

    static_dir = settings.bridge_static_dir
    if static_dir is not None and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
    elif static_dir is not None:
        logger.warning("frontend not built: %s missing; serving the API only", static_dir)

    return app


def main() -> None:
    import uvicorn

    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    uvicorn.run(create_app(settings), host=settings.bridge_host, port=settings.bridge_port)


if __name__ == "__main__":
    main()
