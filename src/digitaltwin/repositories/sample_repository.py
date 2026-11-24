"""Idempotent telemetry-sample persistence (spec/02).

Insertion uses PostgreSQL ``ON CONFLICT DO NOTHING`` on the composite key so a
repeated QoS 1 delivery of the same ``(device_id, boot_id, seq)`` never creates
a second row.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.schemas.telemetry import TelemetrySample

_SAMPLE_KEY = ("device_id", "boot_id", "seq")


class SampleRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def insert(self, sample: TelemetrySample) -> bool:
        """Idempotently persist one sample.

        Returns ``True`` when the sample was newly inserted and ``False`` when
        it was already present (a duplicate delivery).
        """
        stmt = (
            pg_insert(TelemetrySampleRecord)
            .values(
                device_id=sample.device_id,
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
        async with self._session_factory() as session:
            result = await session.execute(stmt)
            await session.commit()
        return result.rowcount > 0
