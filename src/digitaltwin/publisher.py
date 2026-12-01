"""QoS 1 publisher for durable inference outbox records."""

from __future__ import annotations

from typing import Protocol

from aiomqtt import Client

from digitaltwin.models.outbox import OutboxRecord


class InferenceRepository(Protocol):
    async def mark_delivered(self, outbox_id: int) -> None: ...

    async def record_publish_failure(self, outbox_id: int, error: str) -> None: ...


async def publish_outbox_record(
    client: Client,
    repository: InferenceRepository,
    record: OutboxRecord,
) -> None:
    try:
        await client.publish(record.topic, record.payload, qos=1)
    except Exception as exc:
        await repository.record_publish_failure(record.id, str(exc))
        raise
    await repository.mark_delivered(record.id)
