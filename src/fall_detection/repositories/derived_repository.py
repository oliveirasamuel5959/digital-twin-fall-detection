"""Idempotent persistence for Python-derived activity and suspected-fall outputs."""

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from fall_detection.models.derived import (
    FallActivityTransitionRecord,
    FallSuspectedFallEventRecord,
)
from fall_detection.schemas import ActivityTransition, SuspectedFallEvent

_WINDOW_KEY = ("session_id", "window_start_seq", "window_end_seq")


class DerivedRepository:
    async def record_activity(
        self, db: AsyncSession, transition: ActivityTransition
    ) -> bool:
        statement = (
            pg_insert(FallActivityTransitionRecord)
            .values(
                session_id=transition.session_id,
                window_start_seq=transition.window_start_seq,
                window_end_seq=transition.window_end_seq,
                occurred_at=transition.ts_utc,
                state=transition.state.value,
            )
            .on_conflict_do_nothing(index_elements=_WINDOW_KEY)
        )
        result = await db.execute(statement)
        return result.rowcount > 0

    async def record_suspected_fall(
        self, db: AsyncSession, suspected_fall: SuspectedFallEvent
    ) -> bool:
        if suspected_fall.window_start_seq is None or suspected_fall.window_end_seq is None:
            raise ValueError("persisted suspected-fall events require a complete source window")
        statement = (
            pg_insert(FallSuspectedFallEventRecord)
            .values(
                session_id=suspected_fall.session_id,
                window_start_seq=suspected_fall.window_start_seq,
                window_end_seq=suspected_fall.window_end_seq,
                occurred_at=suspected_fall.ts_utc,
                event_type=suspected_fall.event_type,
            )
            .on_conflict_do_nothing(index_elements=_WINDOW_KEY)
        )
        result = await db.execute(statement)
        return result.rowcount > 0
