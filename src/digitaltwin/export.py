"""Export one stored boot as a collector-format CSV (spec/05).

The output is what ``digitaltwin-replay`` and the offline ``fall-anomaly-detection``
script read: ``timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`` with ``timestamp`` in
epoch seconds, acceleration in m/s² exactly as stored (gravity included) and angular
velocity in rad/s. Sequence numbers are not written, so a replay of the file
renumbers them and does not reproduce outage gaps.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TextIO
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from digitaltwin.models.sample import TelemetrySampleRecord


def write_collector_csv(records: Iterable[TelemetrySampleRecord], handle: TextIO) -> int:
    """Write the header and one row per record, in the given order; return the row count."""
    raise NotImplementedError


async def load_boot(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    device_id: str,
    boot_id: UUID | None,
) -> list[TelemetrySampleRecord]:
    """Return one boot's samples ordered by ``seq``.

    ``boot_id=None`` selects the device's most recent boot (latest ``event_time``).
    Returns an empty list when nothing is stored.
    """
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    """CLI ``digitaltwin-export OUT [--device-id ID] [--boot-id UUID]``."""
    raise NotImplementedError
