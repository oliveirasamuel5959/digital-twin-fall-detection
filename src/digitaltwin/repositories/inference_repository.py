"""Persistence operations for prediction recovery and reliable publication."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from digitaltwin.models.outbox import OutboxRecord, OutboxState
from digitaltwin.models.prediction import PredictionRecord
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.schemas.inference import InferenceResult


class InferenceRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def load_samples(self) -> tuple[TelemetrySampleRecord, ...]:
        async with self._session_factory() as session:
            result = await session.scalars(
                select(TelemetrySampleRecord).order_by(
                    TelemetrySampleRecord.device_id,
                    TelemetrySampleRecord.boot_id,
                    TelemetrySampleRecord.seq,
                )
            )
            return tuple(result.all())

    async def predicted_window_identities(
        self, model_version: str
    ) -> set[tuple[str, object, int, int]]:
        async with self._session_factory() as session:
            result = await session.execute(
                select(
                    PredictionRecord.device_id,
                    PredictionRecord.boot_id,
                    PredictionRecord.window_start_seq,
                    PredictionRecord.window_end_seq,
                ).where(PredictionRecord.model_version == model_version)
            )
            return set(result.all())

    async def save_prediction(self, result: InferenceResult, topic: str) -> bool:
        values = result.model_dump(exclude={"schema_version"})
        statement = (
            pg_insert(PredictionRecord)
            .values(**values, created_at=datetime.now(UTC))
            .on_conflict_do_nothing(
                index_elements=[
                    PredictionRecord.device_id,
                    PredictionRecord.boot_id,
                    PredictionRecord.window_start_seq,
                    PredictionRecord.window_end_seq,
                    PredictionRecord.model_version,
                ]
            )
            .returning(PredictionRecord.prediction_id)
        )
        async with self._session_factory() as session, session.begin():
            inserted_id = await session.scalar(statement)
            if inserted_id is None:
                return False
            session.add(
                OutboxRecord(
                    prediction_id=inserted_id,
                    topic=topic,
                    payload=result.model_dump_json(),
                    created_at=datetime.now(UTC),
                )
            )
        return True

    async def pending_outbox(self, limit: int = 100) -> tuple[OutboxRecord, ...]:
        async with self._session_factory() as session:
            result = await session.scalars(
                select(OutboxRecord)
                .where(OutboxRecord.state == OutboxState.PENDING.value)
                .order_by(OutboxRecord.id)
                .limit(limit)
            )
            return tuple(result.all())

    async def mark_delivered(self, outbox_id: int) -> None:
        now = datetime.now(UTC)
        async with self._session_factory() as session, session.begin():
            await session.execute(
                update(OutboxRecord)
                .where(OutboxRecord.id == outbox_id)
                .values(
                    state=OutboxState.DELIVERED.value,
                    last_attempt_at=now,
                    delivered_at=now,
                    last_error=None,
                )
            )

    async def record_publish_failure(self, outbox_id: int, error: str) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                update(OutboxRecord)
                .where(OutboxRecord.id == outbox_id)
                .values(
                    attempt_count=OutboxRecord.attempt_count + 1,
                    last_attempt_at=datetime.now(UTC),
                    last_error=error,
                    state=OutboxState.PENDING.value,
                )
            )
