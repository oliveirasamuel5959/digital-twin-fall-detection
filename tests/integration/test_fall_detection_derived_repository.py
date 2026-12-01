from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from fall_detection.models import FallActivityTransitionRecord, FallSuspectedFallEventRecord
from fall_detection.repositories.derived_repository import DerivedRepository
from fall_detection.repositories.session_repository import SessionRepository
from fall_detection.schemas import (
    ActivityState,
    ActivityTransition,
    Session,
    SuspectedFallEvent,
)

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


def live_session(session_id):
    return Session.model_validate(
        {
            "schema_version": 1,
            "session_id": session_id,
            "device_id": "wearer-01",
            "source": "real",
            "status": "running",
            "started_at": NOW,
        }
    )


def activity(session_id, state="walking", start=0, end=49):
    return ActivityTransition.model_validate(
        {
            "schema_version": 1,
            "session_id": session_id,
            "ts_utc": NOW,
            "state": state,
            "window_start_seq": start,
            "window_end_seq": end,
        }
    )


def fall_event(session_id, start=50, end=99):
    return SuspectedFallEvent.model_validate(
        {
            "schema_version": 1,
            "session_id": session_id,
            "ts_utc": NOW,
            "event_type": "suspected_fall",
            "window_start_seq": start,
            "window_end_seq": end,
        }
    )


@pytest.mark.asyncio
async def test_activity_transition_is_idempotent_per_session_window(fall_session_factory):
    session_id = uuid4()
    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, live_session(session_id))

    repository = DerivedRepository()
    async with fall_session_factory.begin() as db:
        assert await repository.record_activity(db, activity(session_id)) is True
    async with fall_session_factory.begin() as db:
        assert await repository.record_activity(db, activity(session_id)) is False
    async with fall_session_factory.begin() as db:
        assert await repository.record_activity(
            db, activity(session_id, state="running", start=50, end=99)
        ) is True

    async with fall_session_factory() as db:
        rows = (await db.execute(select(FallActivityTransitionRecord))).scalars().all()
        assert {row.state for row in rows} == {
            ActivityState.WALKING.value,
            ActivityState.RUNNING.value,
        }


@pytest.mark.asyncio
async def test_suspected_fall_event_is_idempotent_per_session_window(fall_session_factory):
    session_id = uuid4()
    async with fall_session_factory.begin() as db:
        await SessionRepository.create(db, live_session(session_id))

    repository = DerivedRepository()
    async with fall_session_factory.begin() as db:
        assert await repository.record_suspected_fall(db, fall_event(session_id)) is True
    async with fall_session_factory.begin() as db:
        assert await repository.record_suspected_fall(db, fall_event(session_id)) is False

    async with fall_session_factory() as db:
        rows = (await db.execute(select(FallSuspectedFallEventRecord))).scalars().all()
        assert len(rows) == 1
        assert rows[0].event_type == "suspected_fall"
        assert not hasattr(rows[0], "label")
