"""Session creation and lifecycle persistence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from fall_detection.models.session import FallSessionRecord
from fall_detection.schemas import Session, SessionStatus


class SessionRepository:
    @staticmethod
    async def create(db: AsyncSession, contract: Session) -> FallSessionRecord:
        record = FallSessionRecord(
            session_id=contract.session_id,
            device_id=contract.device_id,
            source=contract.source.value,
            status=contract.status.value,
            started_at=contract.started_at,
            ended_at=contract.ended_at,
            scenario_id=contract.scenario_id,
            created_at=datetime.now(contract.started_at.tzinfo),
        )
        db.add(record)
        await db.flush()
        return record

    @staticmethod
    async def finish(
        db: AsyncSession,
        session_id: UUID,
        status: SessionStatus,
        ended_at: datetime,
    ) -> FallSessionRecord:
        if status is SessionStatus.RUNNING:
            raise ValueError("finish status must be completed or interrupted")
        record = await db.scalar(
            select(FallSessionRecord).where(FallSessionRecord.session_id == session_id)
        )
        if record is None:
            raise ValueError(f"unknown session_id: {session_id}")
        if record.status != SessionStatus.RUNNING.value:
            raise ValueError("only a running session can be finished")
        if ended_at < record.started_at:
            raise ValueError("ended_at must not be earlier than started_at")
        record.status = status.value
        record.ended_at = ended_at
        await db.flush()
        return record
