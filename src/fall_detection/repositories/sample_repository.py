"""Idempotent telemetry sample persistence."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from fall_detection.models.sample import FallTelemetrySampleRecord
from fall_detection.models.session import FallSessionRecord
from fall_detection.schemas import TelemetrySample

_SAMPLE_KEY = ("device_id", "session_id", "boot_id", "seq")


class SampleRepository:
    async def insert(self, db: AsyncSession, sample: TelemetrySample) -> bool:
        """Persist sample once; return whether this call inserted a new row.

        The caller owns transaction boundaries so sample and derived records can
        later be committed atomically by the worker.
        """
        session_device_id = await db.scalar(
            select(FallSessionRecord.device_id).where(
                FallSessionRecord.session_id == sample.session_id
            )
        )
        if session_device_id is None:
            raise ValueError(f"unknown session_id: {sample.session_id}")
        if session_device_id != sample.device_id:
            raise ValueError("sample device_id does not match owning session")

        stmt = (
            pg_insert(FallTelemetrySampleRecord)
            .values(
                device_id=sample.device_id,
                session_id=sample.session_id,
                boot_id=sample.boot_id,
                seq=sample.seq,
                event_time=sample.ts_utc,
                received_at=datetime.now(UTC),
                accel_x=sample.accel.x,
                accel_y=sample.accel.y,
                accel_z=sample.accel.z,
                gyro_x=sample.gyro.x,
                gyro_y=sample.gyro.y,
                gyro_z=sample.gyro.z,
                schema_version=sample.schema_version,
            )
            .on_conflict_do_nothing(index_elements=_SAMPLE_KEY)
        )
        result = await db.execute(stmt)
        return result.rowcount > 0
