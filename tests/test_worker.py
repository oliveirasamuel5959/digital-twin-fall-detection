import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import event, select

from digitaltwin.config import Settings
from digitaltwin.detectors import build_detector
from digitaltwin.models.prediction import PredictionRecord
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.repositories.inference_repository import InferenceRepository
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample
from digitaltwin.worker import (
    drain_pending_outbox,
    process_available_windows,
    process_new_sample,
)

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
BASE_TIME = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def record(seq: int):
    return SimpleNamespace(
        device_id="sensor-a",
        boot_id=BOOT,
        seq=seq,
        event_time=BASE_TIME + timedelta(seconds=seq),
        accel_x=0.0,
        accel_y=0.0,
        accel_z=9.81,
        gyro_x=0.0,
        gyro_y=0.0,
        gyro_z=0.0,
    )


def sample(seq: int) -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id="sensor-a",
        boot_id=BOOT,
        seq=seq,
        ts_utc=BASE_TIME + timedelta(seconds=seq),
        accel=AxisVector(x=0.0, y=0.0, z=9.81),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


async def feed(session_factory, samples, window_size, stride=None):
    """Run samples through the worker's per-message path with real repositories."""
    sample_repository = SampleRepository(session_factory)
    inference_repository = InferenceRepository(session_factory)
    detector = build_detector("demo")
    for item in samples:
        await process_new_sample(
            sample_repository, inference_repository, detector, item, window_size, stride
        )


async def predicted_windows(session_factory):
    async with session_factory() as session:
        rows = await session.execute(
            select(
                PredictionRecord.device_id,
                PredictionRecord.window_start_seq,
                PredictionRecord.window_end_seq,
            ).order_by(PredictionRecord.device_id, PredictionRecord.window_start_seq)
        )
        return [tuple(row) for row in rows]


class FakeInferenceRepository:
    def __init__(self, samples=(), existing=()):
        self.samples = list(samples)
        self.existing = set(existing)
        self.saved = []
        self.pending = []
        self.delivered = []
        self.failures = []

    async def load_samples(self):
        return tuple(self.samples)

    async def load_stream_tail(self, device_id, boot_id, seq, model_version, stride):
        return tuple(self.samples)

    async def predicted_window_identities(self, model_version, stream=None):
        return self.existing

    async def save_prediction(self, result, topic, inference_ms=None):
        self.saved.append((result, topic))
        return True

    async def pending_outbox(self, limit=100):
        batch, self.pending = self.pending[:limit], self.pending[limit:]
        return tuple(batch)

    async def mark_delivered(self, outbox_id):
        self.delivered.append(outbox_id)

    async def record_publish_failure(self, outbox_id, error):
        self.failures.append((outbox_id, error))


class FakeSampleRepository:
    def __init__(self, inference_repository, inserted=True):
        self.inference_repository = inference_repository
        self.inserted = inserted

    async def insert(self, sample):
        self.inference_repository.samples.append(record(sample.seq))
        return self.inserted


class FakeClient:
    def __init__(self):
        self.published = []

    async def publish(self, topic, payload, qos):
        self.published.append((topic, payload, qos))


def test_real_detector_mode_fails_before_worker_connections_are_created():
    settings = Settings(_env_file=None, model_mode="real", model_path=None)
    with pytest.raises(ValueError, match="DIGITALTWIN_MODEL_PATH"):
        build_detector(settings.model_mode, settings)


async def test_recovery_processes_complete_windows_and_skips_partial_tail():
    repository = FakeInferenceRepository([record(seq) for seq in range(5)])

    count = await process_available_windows(repository, build_detector("demo"), window_size=2)

    assert count == 2
    assert [(result.window_start_seq, result.window_end_seq) for result, _ in repository.saved] == [
        (0, 1),
        (2, 3),
    ]
    assert all(result.mode == "demo" for result, _ in repository.saved)
    assert {topic for _, topic in repository.saved} == {"fall/v1/devices/sensor-a/inference"}


async def test_new_sample_is_persisted_before_windows_are_processed():
    repository = FakeInferenceRepository()
    sample_repository = FakeSampleRepository(repository)

    await process_new_sample(
        sample_repository,
        repository,
        build_detector("demo"),
        sample(0),
        window_size=2,
    )

    assert repository.samples[0].seq == 0
    assert repository.saved == []
    await process_new_sample(
        sample_repository,
        repository,
        build_detector("demo"),
        sample(1),
        window_size=2,
    )
    assert len(repository.saved) == 1


async def test_duplicate_sample_does_not_trigger_prediction_processing():
    repository = FakeInferenceRepository()
    sample_repository = FakeSampleRepository(repository, inserted=False)

    await process_new_sample(
        sample_repository,
        repository,
        build_detector("demo"),
        sample(0),
        window_size=2,
    )

    assert repository.saved == []


async def test_existing_prediction_identity_is_not_inferred_again_on_recovery():
    existing = {("sensor-a", BOOT, 0, 1)}
    repository = FakeInferenceRepository([record(0), record(1)], existing=existing)

    count = await process_available_windows(repository, build_detector("demo"), window_size=2)

    assert count == 0
    assert repository.saved == []


async def test_outbox_drain_publishes_until_pending_rows_are_empty():
    repository = FakeInferenceRepository()
    first = SimpleNamespace(id=1, topic="topic/one", payload="one")
    second = SimpleNamespace(id=2, topic="topic/two", payload="two")
    repository.pending = [first, second]
    client = FakeClient()

    await drain_pending_outbox(client, repository)

    assert client.published == [("topic/one", "one", 1), ("topic/two", "two", 1)]
    assert repository.delivered == [1, 2]
    assert repository.pending == []


async def test_work_per_new_sample_does_not_grow_with_stored_history(session_factory):
    history = [sample(seq) for seq in range(40)]
    other_stream = [sample(seq).model_copy(update={"device_id": "sensor-b"}) for seq in range(3)]
    await feed(session_factory, other_stream + history, window_size=4)

    loaded = []

    def count_load(record, context):
        loaded.append(record.seq)

    event.listen(TelemetrySampleRecord, "load", count_load)
    try:
        await feed(session_factory, [sample(seq) for seq in range(40, 44)], window_size=4)
    finally:
        event.remove(TelemetrySampleRecord, "load", count_load)

    # Each of the four messages may read its own unfinished window, nothing older.
    assert sorted(loaded) == [40, 40, 40, 40, 41, 41, 41, 42, 42, 43]
    assert (await predicted_windows(session_factory))[-1] == ("sensor-a", 40, 43)


async def test_windows_restart_after_a_gap(session_factory):
    await feed(session_factory, [sample(seq) for seq in (0, 1, 2, 4, 5, 6, 7)], window_size=2)

    assert await predicted_windows(session_factory) == [
        ("sensor-a", 0, 1),
        ("sensor-a", 4, 5),
        ("sensor-a", 6, 7),
    ]


async def test_late_sample_completes_a_window_older_than_the_latest_prediction(session_factory):
    await feed(session_factory, [sample(seq) for seq in (0, 2, 3, 1)], window_size=2)

    assert await predicted_windows(session_factory) == [
        ("sensor-a", 0, 1),
        ("sensor-a", 2, 3),
    ]


async def test_overlapping_windows_are_emitted_once_each_as_samples_arrive(session_factory):
    await feed(session_factory, [sample(seq) for seq in range(12)], window_size=6, stride=2)

    assert await predicted_windows(session_factory) == [
        ("sensor-a", 0, 5),
        ("sensor-a", 2, 7),
        ("sensor-a", 4, 9),
        ("sensor-a", 6, 11),
    ]


async def test_overlapping_per_sample_work_is_bounded_by_the_window(session_factory):
    await feed(session_factory, [sample(seq) for seq in range(40)], window_size=6, stride=2)

    loaded = []

    def count_load(record, context):
        loaded.append(record.seq)

    event.listen(TelemetrySampleRecord, "load", count_load)
    try:
        await feed(session_factory, [sample(40)], window_size=6, stride=2)
    finally:
        event.remove(TelemetrySampleRecord, "load", count_load)

    # The last window ending before 40 is (34, 39); the next one starts at 36.
    assert sorted(loaded) == [36, 37, 38, 39, 40]


async def test_overlapping_recovery_matches_incremental_processing(session_factory):
    await feed(session_factory, [sample(seq) for seq in range(12)], window_size=6, stride=2)
    incremental = await predicted_windows(session_factory)

    count = await process_available_windows(
        InferenceRepository(session_factory), build_detector("demo"), window_size=6, stride=2
    )

    assert count == 0
    assert await predicted_windows(session_factory) == incremental


async def test_each_prediction_records_how_long_the_detector_took(session_factory):
    class SlowDetector:
        model_version = "slow-v1"

        def predict(self, window):
            time.sleep(0.02)
            return build_detector("demo").predict(window).__class__(
                label=False, score=0.1, model_version=self.model_version, mode="demo"
            )

    sample_repository = SampleRepository(session_factory)
    for seq in range(4):
        await sample_repository.insert(sample(seq))

    await process_available_windows(InferenceRepository(session_factory), SlowDetector(), 4)

    async with session_factory() as session:
        elapsed = (await session.scalars(select(PredictionRecord.inference_ms))).one()
    assert 20 <= elapsed < 1000
