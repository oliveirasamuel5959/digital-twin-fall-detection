"""Persistence operations for prediction recovery and reliable publication."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, update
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

    async def load_stream_tail(
        self, device_id: str, boot_id: UUID, seq: int, model_version: str, stride: int
    ) -> tuple[TelemetrySampleRecord, ...]:
        """Load one stream from where the window after the last one predicted before ``seq`` starts.

        That is ``stride`` samples after the start of the last window ending before ``seq``
        (just after its end when windows do not overlap). Only these samples can form a window
        that the new sample changes.
        """
        last_start = (
            select(PredictionRecord.window_start_seq)
            .where(
                PredictionRecord.device_id == device_id,
                PredictionRecord.boot_id == boot_id,
                PredictionRecord.model_version == model_version,
                PredictionRecord.window_end_seq < seq,
            )
            .order_by(PredictionRecord.window_end_seq.desc())
            .limit(1)
            .scalar_subquery()
        )
        async with self._session_factory() as session:
            result = await session.scalars(
                select(TelemetrySampleRecord)
                .where(
                    TelemetrySampleRecord.device_id == device_id,
                    TelemetrySampleRecord.boot_id == boot_id,
                    TelemetrySampleRecord.seq >= func.coalesce(last_start + stride, 0),
                )
                .order_by(TelemetrySampleRecord.seq)
            )
            return tuple(result.all())

    async def predicted_window_identities(
        self, model_version: str, stream: tuple[str, UUID, int] | None = None
    ) -> set[tuple[str, object, int, int]]:
        """Recorded windows; ``stream`` is ``(device_id, boot_id, first_seq)`` to limit them."""
        conditions = [PredictionRecord.model_version == model_version]
        if stream is not None:
            device_id, boot_id, first_seq = stream
            conditions += [
                PredictionRecord.device_id == device_id,
                PredictionRecord.boot_id == boot_id,
                PredictionRecord.window_start_seq >= first_seq,
            ]
        async with self._session_factory() as session:
            result = await session.execute(
                select(
                    PredictionRecord.device_id,
                    PredictionRecord.boot_id,
                    PredictionRecord.window_start_seq,
                    PredictionRecord.window_end_seq,
                ).where(*conditions)
            )
            return set(result.all())

    async def save_prediction(
        self, result: InferenceResult, topic: str, inference_ms: float | None = None
    ) -> bool:
        values = result.model_dump(exclude={"schema_version"})
        statement = (
            pg_insert(PredictionRecord)
            .values(**values, created_at=datetime.now(UTC), inference_ms=inference_ms)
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
