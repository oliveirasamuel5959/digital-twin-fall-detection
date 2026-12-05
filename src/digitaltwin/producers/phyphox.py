"""Phyphox HTTP producer for canonical motion telemetry."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import http.client
import json
import logging
import math
import sys
import time
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Self
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from aiomqtt import Client, MqttError
from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from digitaltwin.schemas._common import validate_device_id
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample
from digitaltwin.topics import telemetry_topic

AXIS_BUFFER_KEYS: tuple[str, ...] = ("accX", "accY", "accZ", "gyroX", "gyroY", "gyroZ")
MAX_RESPONSE_BYTES = 1 << 20
RATE_LOG_INTERVAL_S = 10.0

log = logging.getLogger(__name__)

PUBLISH_RETRY_DELAY_S = 1.0
# More than this much receive time between two published samples is an outage:
# the next sample skips one sequence number so no inference window spans it.
# The validated CSV recordings contain ~1–1.5 s stalls, which must not break windows.
OUTAGE_GAP_S = 3.0

Fetch = Callable[[], Awaitable[bytes]]
Publish = Callable[[str, str], Awaitable[None]]
OnReading = Callable[["AxisReading", datetime], Awaitable[None]]


@dataclass(frozen=True)
class AxisReading:
    """The latest six Phyphox axis values, unchanged from the response."""

    accel_x: float
    accel_y: float
    accel_z: float
    gyro_x: float
    gyro_y: float
    gyro_z: float


class PhyphoxSettings(BaseSettings):
    """Settings for the optional Phyphox HTTP-to-MQTT producer."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="PHYPHOX_", extra="ignore")

    base_url: str
    device_id: str = "phyphox-iphone-01"
    poll_interval_s: float = Field(default=0.02, gt=0)
    http_timeout_s: float = Field(default=1.0, gt=0)
    mqtt_host: str = "localhost"
    mqtt_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_username: str = ""
    mqtt_password: str = Field(min_length=1)

    @field_validator("base_url")
    @classmethod
    def _check_base_url(cls, value: str) -> str:
        return _normalize_base_url(value)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, value: str) -> str:
        return validate_device_id(value)

    @model_validator(mode="after")
    def _default_username(self) -> Self:
        if not self.mqtt_username:
            self.mqtt_username = self.device_id
        return self


def _normalize_base_url(base_url: str) -> str:
    """Require a plain http(s) origin/path and drop any trailing slash."""
    parts = urlsplit(base_url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Phyphox base URL must be an http:// or https:// URL with a host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("Phyphox base URL must not contain credentials")
    if parts.query or parts.fragment:
        raise ValueError("Phyphox base URL must not contain a query or fragment")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def parse_get_response(payload: bytes | str | Mapping[str, object]) -> AxisReading:
    """Parse the latest finite value from each required Phyphox buffer."""
    if isinstance(payload, (bytes, str)):
        try:
            data = json.loads(payload, parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
            raise ValueError("Phyphox response is not valid JSON") from exc
    else:
        data = payload

    if not isinstance(data, Mapping):
        raise ValueError("Phyphox response must be a JSON object")
    status = data.get("status")
    if not isinstance(status, Mapping):
        raise ValueError("Phyphox response is missing its status object")
    if status.get("measuring") is not True:
        raise ValueError("Phyphox is not measuring")
    buffers = data.get("buffer")
    if not isinstance(buffers, Mapping):
        raise ValueError("Phyphox response is missing its buffer object")

    values: list[float] = []
    for key in AXIS_BUFFER_KEYS:
        entry = buffers.get(key)
        if not isinstance(entry, Mapping):
            raise ValueError(f"Phyphox response is missing buffer {key}")
        series = entry.get("buffer")
        if not isinstance(series, list) or not series:
            raise ValueError(f"Phyphox buffer {key} must contain at least one value")
        value = series[-1]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Phyphox buffer {key} latest value must be numeric")
        if not math.isfinite(value):
            raise ValueError(f"Phyphox buffer {key} latest value must be finite")
        values.append(float(value))

    return AxisReading(*values)


def make_telemetry_sample(
    reading: AxisReading, *, device_id: str, boot_id: UUID, seq: int, received_at: datetime
) -> TelemetrySample:
    """Map a Phyphox poll to canonical telemetry with approximate receive time."""
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=boot_id,
        seq=seq,
        ts_utc=received_at,
        accel=AxisVector(x=reading.accel_x, y=reading.accel_y, z=reading.accel_z),
        gyro=AxisVector(x=reading.gyro_x, y=reading.gyro_y, z=reading.gyro_z),
    )


def build_get_url(base_url: str) -> str:
    """Build the Phyphox ``/get`` URL for the six configured axis buffers.

    Phyphox expects flag-style buffer names (``?accX&accY...``), not key=value pairs.
    """
    return f"{_normalize_base_url(base_url)}/get?{'&'.join(AXIS_BUFFER_KEYS)}"


def fetch_get_sync(url: str, timeout_s: float) -> bytes:
    """Blocking ``GET`` with a timeout and a 1 MiB body cap."""
    with urllib.request.urlopen(url, timeout=timeout_s) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("Phyphox response too large")
    return body


def make_http_fetch(url: str, timeout_s: float) -> Fetch:
    """Run the blocking fetch in a worker thread so the event loop stays free."""

    async def fetch() -> bytes:
        return await asyncio.to_thread(fetch_get_sync, url, timeout_s)

    return fetch


async def poll_once(
    fetch: Fetch, now: Callable[[], datetime]
) -> tuple[AxisReading, datetime] | None:
    """Fetch and parse one ``/get`` response; ``None`` marks a failed poll.

    The receive time is taken right after the response arrives, before parsing,
    so it includes network and scheduling latency: it is not sensor event time.
    """
    try:
        body = await fetch()
    except (OSError, http.client.HTTPException, ValueError) as exc:
        # OSError covers URLError, HTTPError, timeouts and connection resets.
        log.warning("phyphox poll failed: %s", type(exc).__name__)
        return None
    received_at = now()
    try:
        return parse_get_response(body), received_at
    except ValueError as exc:
        log.warning("phyphox response rejected: %s", exc)
        return None


@dataclass
class PollStats:
    """Counters for the poll loop; the rate uses monotonic time."""

    started_at: float
    successes: int = 0
    failures: int = 0
    overruns: int = 0

    def success_rate_hz(self, *, now: float) -> float:
        elapsed = now - self.started_at
        return self.successes / elapsed if elapsed > 0 else 0.0


async def run_poll_loop(
    *,
    period_s: float,
    fetch: Fetch,
    on_reading: OnReading,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    max_polls: int | None = None,
) -> PollStats:
    """Poll on a fixed deadline grid, skipping (not replaying) missed deadlines.

    The period is a target only: a slow response or a slow publish costs whole
    periods, which are counted as overruns. Every successful poll is delivered,
    even when its values repeat the previous one.
    """
    stats = PollStats(started_at=monotonic())
    deadline = stats.started_at
    next_log = stats.started_at + RATE_LOG_INTERVAL_S
    polls = 0
    while max_polls is None or polls < max_polls:
        delay = deadline - monotonic()
        if delay > 0:
            await sleep(delay)
        result = await poll_once(fetch, now)
        polls += 1
        if result is None:
            stats.failures += 1
        else:
            stats.successes += 1
            await on_reading(*result)

        deadline += period_s
        current = monotonic()
        if current > deadline:
            missed = math.ceil((current - deadline) / period_s)
            stats.overruns += missed
            deadline += missed * period_s
        if current >= next_log:
            log.info(
                "phyphox polling: %.1f Hz achieved (%d ok, %d failed, %d overruns)",
                stats.success_rate_hz(now=current),
                stats.successes,
                stats.failures,
                stats.overruns,
            )
            next_log = current + RATE_LOG_INTERVAL_S
    return stats


class MqttPublisher:
    """Publish-only MQTT connection: QoS 1, not retained, reconnects lazily.

    A failed publish discards the connection and re-raises, so the caller
    decides whether to retry; the next call opens a fresh connection.
    """

    def __init__(self, client_factory: Callable[[], Any]) -> None:
        self._client_factory = client_factory
        self._client: Any | None = None

    async def __call__(self, topic: str, payload: str) -> None:
        if self._client is None:
            client = self._client_factory()
            await client.__aenter__()
            self._client = client
        try:
            await self._client.publish(topic, payload, qos=1, retain=False)
        except (MqttError, OSError):
            await self.close()
            raise

    async def close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            with contextlib.suppress(MqttError, OSError):
                await client.__aexit__(None, None, None)


@dataclass
class TelemetryProducer:
    """Turns successful polls into canonical samples with a stable identity.

    One boot ID per process. ``seq`` advances only after the broker acknowledges
    the publish; a failed publish is retried with the identical sample.
    After an outage (more than ``outage_gap_s`` between published samples) one
    sequence number is skipped, so the gap is visible to windowing.
    """

    device_id: str
    publish: Publish
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    retry_delay_s: float = PUBLISH_RETRY_DELAY_S
    outage_gap_s: float = OUTAGE_GAP_S
    boot_id: UUID = field(default_factory=uuid4)
    seq: int = 0
    last_received_at: datetime | None = None

    async def handle(self, reading: AxisReading, received_at: datetime) -> None:
        if self.last_received_at is not None:
            gap_s = (received_at - self.last_received_at).total_seconds()
            if gap_s > self.outage_gap_s:
                log.warning(
                    "no sample published for %.2fs; skipping seq %d to break the window",
                    gap_s,
                    self.seq,
                )
                self.seq += 1
        sample = make_telemetry_sample(
            reading,
            device_id=self.device_id,
            boot_id=self.boot_id,
            seq=self.seq,
            received_at=received_at,
        )
        topic = telemetry_topic(self.device_id)
        payload = sample.model_dump_json()
        while True:
            try:
                await self.publish(topic, payload)
                break
            except (MqttError, OSError) as exc:
                log.warning(
                    "publish of seq %d failed (%s); retrying in %.1fs",
                    self.seq,
                    type(exc).__name__,
                    self.retry_delay_s,
                )
                await self.sleep(self.retry_delay_s)
        self.last_received_at = received_at
        self.seq += 1


async def run_producer(settings: PhyphoxSettings) -> None:
    """Poll the phone forever and publish each successful poll as telemetry."""
    publisher = MqttPublisher(
        lambda: Client(
            hostname=settings.mqtt_host,
            port=settings.mqtt_port,
            # A device authenticates as itself: the broker ACL grants write
            # access only to the telemetry topic matching the username.
            username=settings.mqtt_username,
            password=settings.mqtt_password,
            max_concurrent_outgoing_calls=1,
        )
    )
    producer = TelemetryProducer(device_id=settings.device_id, publish=publisher)
    url = build_get_url(settings.base_url)
    log.info(
        "phyphox producer: device=%s boot_id=%s polling %s every %.0f ms (target only)",
        settings.device_id,
        producer.boot_id,
        url,
        settings.poll_interval_s * 1000,
    )
    try:
        await run_poll_loop(
            period_s=settings.poll_interval_s,
            fetch=make_http_fetch(url, settings.http_timeout_s),
            on_reading=producer.handle,
        )
    finally:
        await publisher.close()


def main(argv: list[str] | None = None) -> int:
    """Start the Phyphox producer using ``PHYPHOX_*`` environment configuration."""
    argparse.ArgumentParser(
        prog="digitaltwin-phyphox",
        description=(
            "Poll Phyphox Remote Access /get and publish canonical MQTT telemetry. "
            "Configured through PHYPHOX_* environment variables (see .env.example)."
        ),
    ).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        settings = PhyphoxSettings()
    except ValidationError as exc:
        # Report field and reason only: rejected inputs may hold credentials.
        for error in exc.errors(include_input=False, include_url=False):
            field_name = ".".join(str(part) for part in error["loc"]) or "settings"
            print(f"invalid PHYPHOX setting {field_name}: {error['msg']}", file=sys.stderr)
        return 2

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(run_producer(settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
