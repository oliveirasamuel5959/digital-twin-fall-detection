"""MQTT telemetry ingest worker: subscribe, validate, persist (spec/02, spec/06 step 3).

The worker consumes ``fall/v1/devices/+/telemetry``, rejects malformed or
mismatched messages, and persists accepted samples idempotently. Inference and
outbox draining arrive in a later phase.
"""

from __future__ import annotations

import asyncio
import logging

from aiomqtt import Client
from aiomqtt.exceptions import MqttError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from digitaltwin.config import Settings
from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.repositories.sample_repository import SampleRepository

logger = logging.getLogger(__name__)

TELEMETRY_SUB_TOPIC = "fall/v1/devices/+/telemetry"
RECONNECT_DELAY_S = 1.0


async def run(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    repo = SampleRepository(session_factory)

    while True:
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                username=settings.mqtt_username or None,
                password=settings.mqtt_password or None,
            ) as client:
                await client.subscribe(TELEMETRY_SUB_TOPIC, qos=1)
                logger.info("subscribed to %s", TELEMETRY_SUB_TOPIC)
                async for message in client.messages:
                    try:
                        sample = validate_telemetry_message(str(message.topic), message.payload)
                    except ValueError as exc:
                        logger.warning("rejected message on %s: %s", message.topic, exc)
                        continue
                    inserted = await repo.insert(sample)
                    if inserted:
                        logger.info(
                            "accepted sample device=%s boot=%s seq=%d",
                            sample.device_id,
                            sample.boot_id,
                            sample.seq,
                        )
                    else:
                        logger.info(
                            "ignored duplicate sample device=%s boot=%s seq=%d",
                            sample.device_id,
                            sample.boot_id,
                            sample.seq,
                        )
        except (MqttError, OSError) as exc:
            logger.warning("MQTT connection lost (%s); reconnecting in %ds", exc, RECONNECT_DELAY_S)
            await asyncio.sleep(RECONNECT_DELAY_S)


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()
