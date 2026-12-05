from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select

from digitaltwin.models.outbox import OutboxRecord, OutboxState
from digitaltwin.models.prediction import PredictionRecord
from digitaltwin.repositories.inference_repository import InferenceRepository
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
TOPIC = "fall/v1/devices/sensor-a/inference"


def telemetry(seq: int, device_id: str = "sensor-a") -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=BOOT,
        seq=seq,
        ts_utc=datetime(2026, 1, 15, 12, 0, seq, tzinfo=UTC),
        accel=AxisVector(x=0.1, y=0.2, z=9.8),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


def inference_result(start_seq: int = 0) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="sensor-a",
        boot_id=BOOT,
        window_start_seq=start_seq,
        window_end_seq=start_seq + 1,
        window_start_utc=datetime(2026, 1, 15, 12, 0, start_seq, tzinfo=UTC),
        window_end_utc=datetime(2026, 1, 15, 12, 0, start_seq + 1, tzinfo=UTC),
        label=False,
        score=0.1,
        model_version="demo-v1",
        mode="demo",
    )


async def test_load_samples_returns_ordered_persisted_samples(session_factory):
    sample_repo = SampleRepository(session_factory)
    for seq in (3, 0, 2):
        await sample_repo.insert(telemetry(seq))

    records = await InferenceRepository(session_factory).load_samples()

    assert [(record.device_id, record.seq) for record in records] == [
        ("sensor-a", 0),
        ("sensor-a", 2),
        ("sensor-a", 3),
    ]


async def test_saving_prediction_atomically_creates_serialized_pending_outbox(session_factory):
    repository = InferenceRepository(session_factory)
    result = inference_result()

    inserted = await repository.save_prediction(result, TOPIC)

    assert inserted is True
    async with session_factory() as session:
        prediction = await session.get(PredictionRecord, result.prediction_id)
        outbox = await session.scalar(
            select(OutboxRecord).where(OutboxRecord.prediction_id == result.prediction_id)
        )
    assert prediction is not None
    assert outbox is not None
    assert outbox.topic == TOPIC
    assert outbox.state == OutboxState.PENDING
    assert outbox.payload == result.model_dump_json()


async def test_existing_prediction_windows_are_loaded_for_recovery(session_factory):
    repository = InferenceRepository(session_factory)
    result = inference_result()
    await repository.save_prediction(result, TOPIC)

    identities = await repository.predicted_window_identities("demo-v1")

    assert identities == {("sensor-a", BOOT, 0, 1)}


async def test_duplicate_window_and_model_does_not_create_prediction_or_outbox(session_factory):
    repository = InferenceRepository(session_factory)
    first = inference_result()

    assert await repository.save_prediction(first, TOPIC) is True
    duplicate = first.model_copy(update={"prediction_id": uuid4(), "score": 0.9})

    assert await repository.save_prediction(duplicate, TOPIC) is False
    async with session_factory() as session:
        prediction_count = await session.scalar(select(func.count()).select_from(PredictionRecord))
        outbox_count = await session.scalar(select(func.count()).select_from(OutboxRecord))
    assert prediction_count == 1
    assert outbox_count == 1


async def test_pending_outbox_is_ordered_and_limited(session_factory):
    repository = InferenceRepository(session_factory)
    results = [inference_result(seq) for seq in (0, 2, 4)]
    for result in results:
        assert await repository.save_prediction(result, TOPIC)

    pending = await repository.pending_outbox(limit=2)

    assert [record.prediction_id for record in pending] == [
        result.prediction_id for result in results[:2]
    ]


async def test_mark_delivered_records_acknowledged_state(session_factory):
    repository = InferenceRepository(session_factory)
    await repository.save_prediction(inference_result(), TOPIC)
    record = (await repository.pending_outbox())[0]

    await repository.mark_delivered(record.id)

    async with session_factory() as session:
        delivered = await session.get(OutboxRecord, record.id)
    assert delivered.state == OutboxState.DELIVERED
    assert delivered.delivered_at is not None
    assert delivered.last_attempt_at is not None


async def test_publish_failure_increments_attempt_and_remains_retryable(session_factory):
    repository = InferenceRepository(session_factory)
    await repository.save_prediction(inference_result(), TOPIC)
    record = (await repository.pending_outbox())[0]

    await repository.record_publish_failure(record.id, "broker unavailable")

    async with session_factory() as session:
        failed_attempt = await session.get(OutboxRecord, record.id)
    assert failed_attempt.state == OutboxState.PENDING
    assert failed_attempt.attempt_count == 1
    assert failed_attempt.last_error == "broker unavailable"
    assert failed_attempt.last_attempt_at is not None
    assert len(await repository.pending_outbox()) == 1


async def test_prediction_identities_can_be_limited_to_the_recent_part_of_a_stream(session_factory):
    repository = InferenceRepository(session_factory)
    for result in (
        inference_result(0),
        inference_result(2),
        inference_result(2).model_copy(update={"prediction_id": uuid4(), "device_id": "sensor-b"}),
    ):
        assert await repository.save_prediction(result, TOPIC)

    identities = await repository.predicted_window_identities(
        "demo-v1", stream=("sensor-a", BOOT, 2)
    )

    assert identities == {("sensor-a", BOOT, 2, 3)}
