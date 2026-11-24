from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select

from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

BOOT_ID = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
OTHER_BOOT_ID = UUID("22222222-3333-4444-5555-666666666666")


def make_sample(
    device_id: str = "demo-esp32-01", boot_id: UUID = BOOT_ID, seq: int = 0
) -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=boot_id,
        seq=seq,
        ts_utc=datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC),
        accel=AxisVector(x=0.1, y=0.2, z=9.8),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


async def _count(session_factory, device_id: str, boot_id: UUID) -> int:
    async with session_factory() as session:
        result = await session.execute(
            select(func.count())
            .select_from(TelemetrySampleRecord)
            .where(
                TelemetrySampleRecord.device_id == device_id,
                TelemetrySampleRecord.boot_id == boot_id,
            )
        )
        return result.scalar_one()


async def test_insert_persists_row(session_factory):
    repo = SampleRepository(session_factory)
    assert await repo.insert(make_sample()) is True
    assert await _count(session_factory, "demo-esp32-01", BOOT_ID) == 1


async def test_duplicate_insert_is_idempotent(session_factory):
    repo = SampleRepository(session_factory)
    sample = make_sample()
    assert await repo.insert(sample) is True
    assert await repo.insert(sample) is False
    assert await _count(session_factory, "demo-esp32-01", BOOT_ID) == 1


async def test_gap_samples_all_persisted(session_factory):
    """Persistence is a faithful log: gaps are stored, not dropped (windowing decides later)."""
    repo = SampleRepository(session_factory)
    for seq in (0, 1, 5):
        assert await repo.insert(make_sample(seq=seq)) is True
    assert await _count(session_factory, "demo-esp32-01", BOOT_ID) == 3


async def test_reboot_creates_second_stream(session_factory):
    repo = SampleRepository(session_factory)
    assert await repo.insert(make_sample(boot_id=BOOT_ID, seq=0)) is True
    assert await repo.insert(make_sample(boot_id=OTHER_BOOT_ID, seq=0)) is True
    assert await _count(session_factory, "demo-esp32-01", BOOT_ID) == 1
    assert await _count(session_factory, "demo-esp32-01", OTHER_BOOT_ID) == 1


async def test_different_device_is_independent(session_factory):
    repo = SampleRepository(session_factory)
    assert await repo.insert(make_sample(device_id="demo-esp32-01", seq=0)) is True
    assert await repo.insert(make_sample(device_id="demo-esp32-02", seq=0)) is True
    assert await _count(session_factory, "demo-esp32-01", BOOT_ID) == 1
    assert await _count(session_factory, "demo-esp32-02", BOOT_ID) == 1


async def test_row_preserves_values_and_sets_received_at(session_factory):
    repo = SampleRepository(session_factory)
    sample = make_sample(seq=7)
    await repo.insert(sample)
    async with session_factory() as session:
        row = await session.get(TelemetrySampleRecord, ("demo-esp32-01", BOOT_ID, 7))
    assert row is not None
    assert row.accel_x == 0.1
    assert row.accel_z == 9.8
    assert row.gyro_x == 0.0
    assert row.schema_version == 1
    assert row.event_time == sample.ts_utc
    assert row.received_at is not None
