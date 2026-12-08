"""MQTT telemetry ingest, window inference, and outbox delivery worker."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Iterable
from uuid import uuid4

from aiomqtt import Client
from aiomqtt.exceptions import MqttError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from digitaltwin.config import Settings
from digitaltwin.detectors import Detector, build_detector
from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.publisher import publish_outbox_record
from digitaltwin.repositories.inference_repository import InferenceRepository
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.topics import inference_topic
from digitaltwin.windowing import complete_windows

logger = logging.getLogger(__name__)

TELEMETRY_SUB_TOPIC = "fall/v1/devices/+/telemetry"
RECONNECT_DELAY_S = 1.0


async def process_available_windows(
    repository: InferenceRepository,
    detector: Detector,
    window_size: int,
    stride: int | None = None,
) -> int:
    """Predict every unrecorded window in the whole history (startup recovery)."""
    samples = await repository.load_samples()
    existing = await repository.predicted_window_identities(detector.model_version)
    return await predict_windows(repository, detector, samples, existing, window_size, stride)


async def predict_windows(
    repository: InferenceRepository,
    detector: Detector,
    samples: Iterable[TelemetrySampleRecord],
    existing: set[tuple[str, object, int, int]],
    window_size: int,
    stride: int | None = None,
) -> int:
    windows = complete_windows(samples, window_size, stride)
    saved = 0
    for window in windows:
        identity = (window.device_id, window.boot_id, window.start_seq, window.end_seq)
        if identity in existing:
            continue
        # Model inference can take tens of milliseconds; keep the MQTT loop responsive.
        started = time.perf_counter()
        output = await asyncio.to_thread(detector.predict, window)
        inference_ms = (time.perf_counter() - started) * 1000
        result = InferenceResult(
            schema_version=1,
            prediction_id=uuid4(),
            device_id=window.device_id,
            boot_id=window.boot_id,
            window_start_seq=window.start_seq,
            window_end_seq=window.end_seq,
            window_start_utc=window.start_time,
            window_end_utc=window.end_time,
            label=output.label,
            score=output.score,
            model_version=output.model_version,
            mode=output.mode,
        )
        saved += await repository.save_prediction(
            result, inference_topic(window.device_id), inference_ms
        )
    return saved


async def process_new_sample(
    sample_repository: SampleRepository,
    inference_repository: InferenceRepository,
    detector: Detector,
    sample: TelemetrySample,
    window_size: int,
    stride: int | None = None,
) -> int:
    stride = window_size if stride is None else stride
    if not await sample_repository.insert(sample):
        return 0
    tail = await inference_repository.load_stream_tail(
        sample.device_id, sample.boot_id, sample.seq, detector.model_version, stride
    )
    if not tail:
        return 0
    existing = await inference_repository.predicted_window_identities(
        detector.model_version, stream=(sample.device_id, sample.boot_id, tail[0].seq)
    )
    return await predict_windows(
        inference_repository, detector, tail, existing, window_size, stride
    )


async def drain_pending_outbox(client: Client, repository: InferenceRepository) -> None:
    while records := await repository.pending_outbox():
        for record in records:
            await publish_outbox_record(client, repository, record)


async def run(settings: Settings) -> None:
    # Construct first so unsupported real mode fails before opening DB or MQTT connections.
    detector = build_detector(settings.model_mode, settings)
    logger.info(
        "detector %s: window %d samples, stride %d",
        detector.model_version,
        detector.window_size,
        detector.stride,
    )
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    sample_repository = SampleRepository(session_factory)
    inference_repository = InferenceRepository(session_factory)

    try:
        recovered = await process_available_windows(
            inference_repository, detector, detector.window_size, detector.stride
        )
        logger.info("recovered %d new inference windows", recovered)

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
                    await drain_pending_outbox(client, inference_repository)
                    async for message in client.messages:
                        try:
                            sample = validate_telemetry_message(
                                str(message.topic), message.payload
                            )
                        except ValueError as exc:
                            logger.warning("rejected message on %s: %s", message.topic, exc)
                            continue
                        count = await process_new_sample(
                            sample_repository,
                            inference_repository,
                            detector,
                            sample,
                            detector.window_size,
                            detector.stride,
                        )
                        if count:
                            logger.info("persisted %d new inference windows", count)
                        await drain_pending_outbox(client, inference_repository)
            except (MqttError, OSError) as exc:
                logger.warning(
                    "MQTT connection lost (%s); reconnecting in %ds", exc, RECONNECT_DELAY_S
                )
                await asyncio.sleep(RECONNECT_DELAY_S)
    finally:
        await engine.dispose()


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    asyncio.run(run(settings))


if __name__ == "__main__":
    main()
