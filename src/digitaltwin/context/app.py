"""Context service (spec/08): MQTT twin messages → IoT Agent JSON measures, only on change.

Reads telemetry, predictions and the bridge's fall-alert announcements; publishes compact measures
to ``/json/<apikey>/<iot device id>/attrs``, which IoT Agent JSON turns into Orion updates.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable

from aiomqtt import Client, MqttError
from pydantic import ValidationError

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.config import Settings
from digitaltwin.context.config import load_devices
from digitaltwin.context.measures import attrs_topic
from digitaltwin.context.state import ChangeTracker, ContextState, Update
from digitaltwin.ingest import (
    validate_alert_message,
    validate_inference_message,
    validate_telemetry_message,
)
from digitaltwin.topics import ALERT_TOPIC, INFERENCE_TOPIC, TELEMETRY_TOPIC

logger = logging.getLogger(__name__)

SUBSCRIPTIONS = (
    TELEMETRY_TOPIC.format(device_id="+"),
    INFERENCE_TOPIC.format(device_id="+"),
    ALERT_TOPIC.format(device_id="+"),
)
RECONNECT_DELAY_S = 1.0
TICK_S = 0.5

Outgoing = list[tuple[str, str]]  # (MQTT topic, JSON payload)


class ContextService:
    def __init__(
        self, state: ContextState, *, apikey: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._state = state
        self._apikey = apikey
        self._clock = clock
        self._tracker = ChangeTracker()
        self._ignored: set[str] = set()

    def on_message(self, topic: str, payload: bytes | str) -> Outgoing:
        try:
            if topic.endswith("/telemetry"):
                sample = validate_telemetry_message(topic, payload)
                if not self._known(sample.device_id):
                    return []
                updates = self._state.on_telemetry(sample, received_at=self._clock())
            elif topic.endswith("/inference"):
                prediction = validate_inference_message(topic, payload)
                if not self._known(prediction.device_id):
                    return []
                updates = self._state.on_prediction(prediction)
            elif topic.endswith("/alert"):
                event = validate_alert_message(topic, payload)
                if not self._known(event.device_id):
                    return []
                updates = self._state.on_alert(event)
            else:
                return []
        except (ValueError, ValidationError) as exc:
            logger.warning("rejected message on %s: %s", topic, exc)
            return []
        except Exception:  # one bad message must not take the service down
            logger.exception("failed to handle message on %s; dropped", topic)
            return []
        return self._outgoing(updates)

    def tick(self) -> Outgoing:
        return self._outgoing(self._state.tick(self._clock()))

    def resync(self) -> Outgoing:
        """Forget what was sent and return the full current state (after every (re)connect)."""
        self._tracker.reset()
        return self._outgoing(self._state.full_state())

    def _known(self, device_id: str) -> bool:
        if self._state.knows(device_id):
            return True
        if device_id not in self._ignored:
            self._ignored.add(device_id)
            logger.info("ignoring %s: not in the context device map", device_id)
        return False

    def _outgoing(self, updates: list[Update]) -> Outgoing:
        out: Outgoing = []
        for update in updates:
            changed = self._tracker.filter(update)
            if changed is not None:
                out.append(
                    (attrs_topic(self._apikey, changed.iot_id), json.dumps(changed.measures))
                )
        return out


async def _publish(client: Client, outgoing: Outgoing) -> None:
    for topic, payload in outgoing:
        await client.publish(topic, payload, qos=1)


async def _tick_loop(service: ContextService, client: Client) -> None:
    while True:
        await asyncio.sleep(TICK_S)
        await _publish(client, service.tick())


async def _receive_loop(service: ContextService, client: Client) -> None:
    async for message in client.messages:
        await _publish(client, service.on_message(str(message.topic), message.payload))


async def serve(service: ContextService, client: Client) -> None:
    """One connection: resync, subscribe, then receive and tick together.

    The receiver and the ticker share a TaskGroup, so a failure in either ends the connection.
    """
    await _publish(client, service.resync())
    for topic in SUBSCRIPTIONS:
        await client.subscribe(topic, qos=1)
    logger.info("subscribed to %s", ", ".join(SUBSCRIPTIONS))
    async with asyncio.TaskGroup() as group:
        group.create_task(_tick_loop(service, client))
        group.create_task(_receive_loop(service, client))


async def run(service: ContextService, settings: Settings) -> None:
    while True:
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                username=settings.context_mqtt_username or None,
                password=settings.context_mqtt_password or None,
            ) as client:
                await serve(service, client)
        except (MqttError, OSError) as exc:
            logger.warning("MQTT connection lost (%s); reconnecting in %ds", exc, RECONNECT_DELAY_S)
        except ExceptionGroup as group:
            # TaskGroup wraps child failures; a plain disconnect is not worth a traceback.
            _, other = group.split((MqttError, OSError))
            if other is None:
                logger.warning(
                    "MQTT connection lost (%s); reconnecting in %ds", group, RECONNECT_DELAY_S
                )
            else:
                logger.exception("context service failed; reconnecting in %ds", RECONNECT_DELAY_S)
        except Exception:
            logger.exception("context service failed; reconnecting in %ds", RECONNECT_DELAY_S)
        # Whatever failed, the next connection starts with resync(), which resets the
        # ChangeTracker: measures marked "sent" but never published are republished.
        await asyncio.sleep(RECONNECT_DELAY_S)


def build_service(settings: Settings) -> ContextService:
    state = ContextState(
        load_devices(settings.context_config_path),
        ActivityThresholds(
            walking_from=settings.bridge_walking_from, running_from=settings.bridge_running_from
        ),
        window_s=settings.bridge_activity_window_s,
        offline_after_s=settings.context_offline_after_s,
    )
    return ContextService(state, apikey=settings.fiware_apikey)


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    asyncio.run(run(build_service(settings), settings))


if __name__ == "__main__":
    main()
