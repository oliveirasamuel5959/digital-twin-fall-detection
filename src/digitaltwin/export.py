"""Export one stored boot as a collector-format CSV (spec/05).

The output is what ``digitaltwin-replay`` and the offline ``fall-anomaly-detection``
script read: ``timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`` with ``timestamp`` in
epoch seconds, acceleration in m/s² exactly as stored (gravity included) and angular
velocity in rad/s. Sequence numbers are not written, so a replay of the file
renumbers them and does not reproduce outage gaps.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import TextIO
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from digitaltwin.config import Settings
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.replay import COLUMNS


def write_collector_csv(records: Iterable[TelemetrySampleRecord], handle: TextIO) -> int:
    """Write the header and one row per record, in the given order; return the row count."""
    writer = csv.writer(handle)
    writer.writerow(COLUMNS)
    count = 0
    for r in records:
        writer.writerow(
            [
                f"{r.event_time.timestamp():.6f}",
                repr(r.accel_x),
                repr(r.accel_y),
                repr(r.accel_z),
                repr(r.gyro_x),
                repr(r.gyro_y),
                repr(r.gyro_z),
            ]
        )
        count += 1
    return count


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
    async with session_factory() as session:
        if boot_id is None:
            boot_id = await session.scalar(
                select(TelemetrySampleRecord.boot_id)
                .where(TelemetrySampleRecord.device_id == device_id)
                .order_by(
                    TelemetrySampleRecord.event_time.desc(),
                    TelemetrySampleRecord.received_at.desc(),
                )
                .limit(1)
            )
            if boot_id is None:
                return []
        result = await session.scalars(
            select(TelemetrySampleRecord)
            .where(
                TelemetrySampleRecord.device_id == device_id,
                TelemetrySampleRecord.boot_id == boot_id,
            )
            .order_by(TelemetrySampleRecord.seq)
        )
        return list(result)


async def _load(
    database_url: str, device_id: str, boot_id: UUID | None
) -> list[TelemetrySampleRecord]:
    engine = create_async_engine(database_url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        return await load_boot(factory, device_id=device_id, boot_id=boot_id)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """CLI ``digitaltwin-export OUT [--device-id ID] [--boot-id UUID]``."""
    parser = argparse.ArgumentParser(
        prog="digitaltwin-export",
        description=(
            "Write one stored boot as a collector-format CSV "
            "(timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ)."
        ),
    )
    parser.add_argument("out", type=Path, help="CSV file to write")
    parser.add_argument("--device-id", default="phyphox-iphone-01")
    parser.add_argument(
        "--boot-id", type=UUID, default=None, help="default: the device's most recent boot"
    )
    args = parser.parse_args(argv)

    records = asyncio.run(_load(Settings().database_url, args.device_id, args.boot_id))
    if not records:
        where = f"{args.device_id} boot {args.boot_id}" if args.boot_id else args.device_id
        print(f"no telemetry stored for {where}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as handle:
        count = write_collector_csv(records, handle)
    print(f"wrote {count} samples of boot {records[0].boot_id} to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
