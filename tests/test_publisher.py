from datetime import UTC, datetime
from uuid import UUID

import pytest

from digitaltwin.models.outbox import OutboxRecord
from digitaltwin.publisher import publish_outbox_record


class FakeClient:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.published = []

    async def publish(self, topic, payload, qos):
        self.published.append((topic, payload, qos))
        if self.error is not None:
            raise self.error


class FakeRepository:
    def __init__(self):
        self.delivered = []
        self.failures = []

    async def mark_delivered(self, outbox_id):
        self.delivered.append(outbox_id)

    async def record_publish_failure(self, outbox_id, error):
        self.failures.append((outbox_id, error))


def outbox_record():
    return OutboxRecord(
        id=12,
        prediction_id=UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f"),
        topic="fall/v1/devices/sensor-a/inference",
        payload='{"prediction_id":"stable-id"}',
        state="pending",
        attempt_count=0,
        created_at=datetime.now(UTC),
    )


async def test_publish_waits_for_qos_one_then_marks_outbox_delivered():
    client = FakeClient()
    repository = FakeRepository()
    record = outbox_record()

    await publish_outbox_record(client, repository, record)

    assert client.published == [(record.topic, record.payload, 1)]
    assert repository.delivered == [record.id]
    assert repository.failures == []


async def test_publish_failure_is_recorded_and_propagated_without_marking_delivered():
    client = FakeClient(RuntimeError("broker unavailable"))
    repository = FakeRepository()
    record = outbox_record()

    with pytest.raises(RuntimeError, match="broker unavailable"):
        await publish_outbox_record(client, repository, record)

    assert repository.delivered == []
    assert repository.failures == [(record.id, "broker unavailable")]
