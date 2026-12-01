from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from fall_detection.models import FallSessionRecord, FallTelemetrySampleRecord
from fall_detection.repositories.sample_repository import SampleRepository
from fall_detection.repositories.session_repository import SessionRepository
from fall_detection.schemas import Session, SessionSource, SessionStatus, TelemetrySample

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
DEVICE_ID = "wearer-01"
SESSION_ID = uuid4()
BOOT_ID = uuid4()


def session_contract(**overrides) -> Session:
    values = {
        "schema_version": 1,
        "session_id": SESSION_ID,
        "device_id": DEVICE_ID,
        "source": SessionSource.REAL,
        "status": SessionStatus.RUNNING,
        "started_at": NOW,
        "ended_at": None,
        "scenario_id": None,
    }
    values.update(overrides)
    return Session.model_validate(values)


def sample_contract(**overrides) -> TelemetrySample:
    values = {
        "schema_version": 1,
        "device_id": DEVICE_ID,
        "session_id": SESSION_ID,
        "boot_id": BOOT_ID,
        "seq": 3,
        "ts_utc": NOW,
        "accel": {"x": 0.1, "y": -0.2, "z": 9.7},
        "gyro": {"x": 0.01, "y": 0.02, "z": -0.03},
    }
    values.update(overrides)
    return TelemetrySample.model_validate(values)


@pytest.mark.asyncio
async def test_session_repository_creates_running_session_in_callers_transaction(
    fall_session_factory,
):
    contract = session_contract()

    async with fall_session_factory() as db:
        record = await SessionRepository.create(db, contract)
        assert record.session_id == contract.session_id
        assert record.status == "running"
        assert record.ended_at is None
        await db.rollback()

    async with fall_session_factory() as db:
        assert await db.get(FallSessionRecord, contract.session_id) is None


@pytest.mark.asyncio
async def test_session_repository_finishes_session_in_callers_transaction(
    fall_session_factory,
):
    contract = session_contract()
    ended_at = NOW + timedelta(minutes=5)

    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, contract)

    async with fall_session_factory() as db:
        finished = await SessionRepository.finish(
            db, contract.session_id, SessionStatus.COMPLETED, ended_at
        )
        assert finished.status == "completed"
        assert finished.ended_at == ended_at
        await db.rollback()


@pytest.mark.asyncio
async def test_sample_repository_is_idempotent_and_sets_server_received_time(
    fall_session_factory,
):
    session = session_contract()
    sample = sample_contract()
    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, session)

    repository = SampleRepository()
    started = datetime.now(UTC)
    async with fall_session_factory.begin() as db:
        inserted = await repository.insert(db, sample)
    async with fall_session_factory.begin() as db:
        duplicate = await repository.insert(db, sample)

    async with fall_session_factory() as db:
        rows = (await db.execute(select(FallTelemetrySampleRecord))).scalars().all()
        assert len(rows) == 1
        stored = rows[0]
        assert stored.event_time == NOW
        assert stored.received_at >= started
        assert stored.accel_z == 9.7
        assert stored.gyro_y == 0.02
    assert inserted is True
    assert duplicate is False


@pytest.mark.asyncio
async def test_sample_repository_rejects_device_id_mismatched_to_session(
    fall_session_factory,
):
    session = session_contract()
    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, session)

    async with fall_session_factory.begin() as db:
        with pytest.raises(ValueError, match="device_id.*session"):
            await SampleRepository().insert(db, sample_contract(device_id="other-device"))


@pytest.mark.asyncio
async def test_sample_identity_includes_boot_id(fall_session_factory):
    session = session_contract()
    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, session)

    repository = SampleRepository()
    async with fall_session_factory.begin() as db:
        assert await repository.insert(db, sample_contract()) is True
    async with fall_session_factory.begin() as db:
        assert await repository.insert(db, sample_contract(boot_id=uuid4())) is True

    async with fall_session_factory() as db:
        rows = (await db.execute(select(FallTelemetrySampleRecord))).scalars().all()
        assert len(rows) == 2
