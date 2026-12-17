"""Finite-run simulator CLI: publish deterministic telemetry to MQTT (spec/01).

Ground-truth labels are written to stderr (or ``--labels-out``) as evaluation
metadata and never appear in the MQTT telemetry payload.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from aiomqtt import Client
from aiomqtt.exceptions import MqttError

from digitaltwin.config import Settings
from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.simulator.generator import SimulatorConfig, generate_run
from digitaltwin.topics import telemetry_topic

MAX_CONNECT_ATTEMPTS = 30
CONNECT_RETRY_DELAY_S = 1.0


async def publish_samples(
    client: Client,
    topic: str,
    samples: Sequence[TelemetrySample],
    *,
    realtime: bool,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Publish in order; ``realtime`` holds each sample until its own time comes (spec/09)."""
    started = clock()
    for sample in samples:
        if realtime:
            delay = started + (sample.ts_utc - samples[0].ts_utc).total_seconds() - clock()
            if delay > 0:
                await sleep(delay)
        await client.publish(topic, sample.model_dump_json(), qos=1)


async def _publish(
    cfg: SimulatorConfig, settings: Settings, labels_out: str | None, realtime: bool
) -> None:
    run = generate_run(cfg)
    topic = telemetry_topic(cfg.device_id)

    for attempt in range(1, MAX_CONNECT_ATTEMPTS + 1):
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                # A device authenticates as itself: the broker ACL grants
                # write access only to the topic matching the username.
                username=cfg.device_id,
                password=settings.mqtt_password or None,
            ) as client:
                await publish_samples(client, topic, run.samples, realtime=realtime)
            print(f"published {len(run.samples)} samples to {topic}", file=sys.stderr)
            break
        except (MqttError, OSError) as exc:
            if attempt == MAX_CONNECT_ATTEMPTS:
                raise
            print(
                f"broker not ready ({exc}); retry {attempt}/{MAX_CONNECT_ATTEMPTS}",
                file=sys.stderr,
            )
            await asyncio.sleep(CONNECT_RETRY_DELAY_S)

    if labels_out:
        Path(labels_out).write_text(
            "".join(label.model_dump_json() + "\n" for label in run.window_labels)
        )
        print(
            f"wrote {len(run.window_labels)} ground-truth window labels to {labels_out}",
            file=sys.stderr,
        )
    else:
        for label in run.window_labels:
            print(f"ground-truth {label.model_dump_json()}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    cfg = SimulatorConfig()
    parser = argparse.ArgumentParser(description="Publish deterministic telemetry to MQTT.")
    parser.add_argument("--device-id", default=cfg.device_id)
    parser.add_argument("--boot-id", default=str(cfg.boot_id))
    parser.add_argument("--start-seq", type=int, default=cfg.start_seq)
    parser.add_argument(
        "--start-utc", default=None, help="ISO-8601 start time (else SIM_START_UTC)"
    )
    parser.add_argument("--sample-rate-hz", type=float, default=cfg.sample_rate_hz)
    parser.add_argument("--seed", type=int, default=cfg.seed)
    parser.add_argument("--n-windows", type=int, default=cfg.n_windows)
    parser.add_argument("--window-size", type=int, default=cfg.window_size)
    parser.add_argument("--fall-every-n-windows", type=int, default=cfg.fall_every_n_windows)
    parser.add_argument(
        "--labels-out", default=None, help="write ground-truth labels as JSONL (never to MQTT)"
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="publish at the sample rate and stamp from now, for rate and latency measurements",
    )
    args = parser.parse_args(argv)

    cfg = SimulatorConfig(
        device_id=args.device_id,
        boot_id=UUID(args.boot_id),
        start_seq=args.start_seq,
        start_utc=datetime.fromisoformat(args.start_utc)
        if args.start_utc
        else datetime.now(UTC)
        if args.realtime
        else cfg.start_utc,
        sample_rate_hz=args.sample_rate_hz,
        seed=args.seed,
        n_windows=args.n_windows,
        window_size=args.window_size,
        fall_every_n_windows=args.fall_every_n_windows,
    )

    settings = Settings()
    asyncio.run(_publish(cfg, settings, args.labels_out, args.realtime))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
