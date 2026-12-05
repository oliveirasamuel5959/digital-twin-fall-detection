"""Replay a recorded sensor CSV as live telemetry over MQTT.

The CSV is the ``fall-anomaly-detection`` collector format:
``timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`` with ``timestamp`` in epoch seconds,
acceleration in m/s² and angular velocity in rad/s. Samples are published under a
fresh boot, re-stamped to start now, with the recording's own spacing between them.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import os
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from aiomqtt import Client

from digitaltwin.config import Settings
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample
from digitaltwin.topics import telemetry_topic

COLUMNS = ("timestamp", "AccX", "AccY", "AccZ", "GyroX", "GyroY", "GyroZ")


@dataclass(frozen=True)
class ReplayItem:
    offset_s: float
    sample: TelemetrySample


def build_replay(
    rows: Iterable[Mapping[str, str]], *, device_id: str, boot_id: UUID, start_utc: datetime
) -> list[ReplayItem]:
    """Map CSV rows to telemetry samples, seq 0.., shifted so the first row is ``start_utc``."""
    items: list[ReplayItem] = []
    first: float | None = None
    for seq, row in enumerate(rows):
        missing = [column for column in COLUMNS if column not in row]
        if missing:
            raise ValueError(f"CSV is missing columns: {', '.join(missing)}")
        timestamp = float(row["timestamp"])
        first = timestamp if first is None else first
        offset = timestamp - first
        items.append(
            ReplayItem(
                offset_s=offset,
                sample=TelemetrySample(
                    schema_version=1,
                    device_id=device_id,
                    boot_id=boot_id,
                    seq=seq,
                    ts_utc=start_utc + timedelta(seconds=offset),
                    accel=AxisVector(
                        x=float(row["AccX"]), y=float(row["AccY"]), z=float(row["AccZ"])
                    ),
                    gyro=AxisVector(
                        x=float(row["GyroX"]), y=float(row["GyroY"]), z=float(row["GyroZ"])
                    ),
                ),
            )
        )
    return items


async def publish_replay(
    items: list[ReplayItem], *, host: str, port: int, username: str, password: str, speed: float
) -> None:
    loop = asyncio.get_running_loop()
    async with Client(hostname=host, port=port, username=username, password=password) as client:
        started = loop.time()
        for item in items:
            delay = started + item.offset_s / speed - loop.time()
            if delay > 0:
                await asyncio.sleep(delay)
            await client.publish(
                telemetry_topic(item.sample.device_id), item.sample.model_dump_json(), qos=1
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay a sensor CSV as MQTT telemetry.")
    parser.add_argument("csv_path", type=Path)
    parser.add_argument(
        "--device-id",
        default=os.environ.get("SIMULATOR_MQTT_USERNAME", "demo-esp32-01"),
        help="device to publish as; it is also the MQTT username (broker ACL)",
    )
    parser.add_argument(
        "--password-env",
        default="SIMULATOR_MQTT_PASSWORD",
        help="environment variable holding the device's MQTT password",
    )
    parser.add_argument(
        "--speed", type=float, default=1.0, help="playback speed factor (1 = recorded timing)"
    )
    args = parser.parse_args(argv)
    if args.speed <= 0:
        parser.error("--speed must be positive")

    with args.csv_path.open(newline="") as handle:
        items = build_replay(
            csv.DictReader(handle),
            device_id=args.device_id,
            boot_id=uuid4(),
            start_utc=datetime.now(UTC),
        )
    if not items:
        parser.error("CSV has no rows")

    settings = Settings()
    password = os.environ.get(args.password_env, "demo-device-password")
    duration = items[-1].offset_s / args.speed
    print(
        f"replaying {len(items)} samples as {args.device_id} "
        f"(boot {items[0].sample.boot_id}) over {duration:.1f}s",
        file=sys.stderr,
    )
    asyncio.run(
        publish_replay(
            items,
            host=settings.mqtt_host,
            port=settings.mqtt_port,
            username=args.device_id,
            password=password,
            speed=args.speed,
        )
    )
    print("done", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
