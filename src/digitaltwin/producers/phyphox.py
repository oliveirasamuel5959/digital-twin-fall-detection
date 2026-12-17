"""Phyphox HTTP producer for canonical motion telemetry (spec/05).

Each poll asks Phyphox Remote Access for every accelerometer and gyroscope reading recorded
since the previous poll (``/get?accX=<t>|acc_time&...``), so network stalls delay data but do
not lose it. The two sensors are aligned on a fixed-rate grid (25 Hz by default, see
``resample.py``) and each grid point is published as one canonical sample, timestamped with
the phone's sensor time mapped to UTC.
"""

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
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Self
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from aiomqtt import Client, MqttError
from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from digitaltwin.producers.resample import Resampler, Row, Values
from digitaltwin.schemas._common import validate_device_id
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample
from digitaltwin.topics import telemetry_topic

ACC_AXES: tuple[str, ...] = ("accX", "accY", "accZ")
GYRO_AXES: tuple[str, ...] = ("gyroX", "gyroY", "gyroZ")
# A catch-up after a long stall can be large (~9 KB per second of 50 Hz data). Beyond this
# the producer gives up on the backlog and restarts from the newest reading.
MAX_RESPONSE_BYTES = 8 << 20
RATE_LOG_INTERVAL_S = 10.0
PUBLISH_RETRY_DELAY_S = 1.0
# More than this much sensor time between two readings of one sensor is an outage: nothing is
# interpolated across it and one sequence number is skipped, so no inference window spans it.
OUTAGE_GAP_S = 3.0

log = logging.getLogger(__name__)

Fetch = Callable[[str], Awaitable[bytes]]
Publish = Callable[[str, str], Awaitable[None]]


class ResponseTooLarge(ValueError):
    pass


class PhyphoxSettings(BaseSettings):
    """Settings for the optional Phyphox HTTP-to-MQTT producer."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="PHYPHOX_", extra="ignore")

    base_url: str
    device_id: str = "phyphox-iphone-01"
    poll_interval_s: float = Field(default=0.1, gt=0)
    http_timeout_s: float = Field(default=2.0, gt=0)
    output_rate_hz: float = Field(default=25.0, gt=0)
    acc_time_buffer: str = "acc_time"
    gyro_time_buffer: str = "gyro_time"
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

    @field_validator("acc_time_buffer", "gyro_time_buffer")
    @classmethod
    def _check_buffer_name(cls, value: str) -> str:
        if not value or not value.replace("_", "").isalnum():
            raise ValueError("buffer names may contain only letters, digits and '_'")
        return value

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


# --- Phyphox /get -----------------------------------------------------------------------


@dataclass(frozen=True)
class SensorBatch:
    """New readings from one ``/get`` response, in experiment time (seconds)."""

    session: str
    measuring: bool
    acc: list[Row]
    gyro: list[Row]
    newest_acc_time: float | None  # including rows dropped as non-finite
    newest_gyro_time: float | None
    dropped: int = 0


def build_latest_url(base_url: str, acc_time: str, gyro_time: str) -> str:
    """``/get`` for only the newest timestamp of each sensor, to start reading from now."""
    return f"{_normalize_base_url(base_url)}/get?{acc_time}&{gyro_time}"


def build_batch_url(
    base_url: str,
    *,
    acc_after: float | None,
    gyro_after: float | None,
    acc_time: str,
    gyro_time: str,
) -> str:
    """``/get`` for every reading after the given experiment times (``full`` when unknown).

    ``name=<t>|<time buffer>`` returns the values whose time is greater than ``t``.
    """

    def part(axes: tuple[str, ...], time_buffer: str, after: float | None) -> list[str]:
        if after is None:
            return [f"{name}=full" for name in (*axes, time_buffer)]
        threshold = repr(float(after))
        return [f"{name}={threshold}%7C{time_buffer}" for name in axes] + [
            f"{time_buffer}={threshold}"
        ]

    query = "&".join(part(ACC_AXES, acc_time, acc_after) + part(GYRO_AXES, gyro_time, gyro_after))
    return f"{_normalize_base_url(base_url)}/get?{query}"


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def _load_object(payload: bytes | str | Mapping[str, object]) -> Mapping[str, Any]:
    if isinstance(payload, (bytes, str)):
        try:
            data = json.loads(payload, parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
            raise ValueError("Phyphox response is not valid JSON") from exc
    else:
        data = payload
    if not isinstance(data, Mapping):
        raise ValueError("Phyphox response must be a JSON object")
    return data


def _status(data: Mapping[str, Any]) -> tuple[str, bool]:
    status = data.get("status")
    if not isinstance(status, Mapping):
        raise ValueError("Phyphox response is missing its status object")
    return str(status.get("session", "")), status.get("measuring") is True


def _series(buffers: Mapping[str, Any], name: str) -> list[Any]:
    entry = buffers.get(name)
    if not isinstance(entry, Mapping):
        raise ValueError(f"Phyphox response is missing buffer {name}")
    series = entry.get("buffer")
    if not isinstance(series, list):
        raise ValueError(f"Phyphox buffer {name} must be a list")
    return series


def _finite(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _rows(buffers: Mapping[str, Any], axes: tuple[str, ...], time_buffer: str):
    times = _series(buffers, time_buffer)
    columns = [_series(buffers, name) for name in axes]
    if any(len(column) != len(times) for column in columns):
        raise ValueError(f"Phyphox buffers for {time_buffer} have different lengths")
    rows: list[Row] = []
    dropped = 0
    newest: float | None = None
    for t, *xyz in zip(times, *columns, strict=True):
        if _finite(t):
            newest = float(t) if newest is None else max(newest, float(t))
        # Phyphox sends NaN and infinity as null; such a reading is dropped, not zero-filled.
        if _finite(t) and all(_finite(v) for v in xyz):
            rows.append((float(t), float(xyz[0]), float(xyz[1]), float(xyz[2])))
        else:
            dropped += 1
    return rows, newest, dropped


def parse_batch_response(
    payload: bytes | str | Mapping[str, object], *, acc_time: str, gyro_time: str
) -> SensorBatch:
    data = _load_object(payload)
    session, measuring = _status(data)
    buffers = data.get("buffer")
    if not isinstance(buffers, Mapping):
        raise ValueError("Phyphox response is missing its buffer object")
    acc, newest_acc, dropped_acc = _rows(buffers, ACC_AXES, acc_time)
    gyro, newest_gyro, dropped_gyro = _rows(buffers, GYRO_AXES, gyro_time)
    return SensorBatch(
        session=session,
        measuring=measuring,
        acc=acc,
        gyro=gyro,
        newest_acc_time=newest_acc,
        newest_gyro_time=newest_gyro,
        dropped=dropped_acc + dropped_gyro,
    )


def parse_latest_response(
    payload: bytes | str | Mapping[str, object], *, acc_time: str, gyro_time: str
) -> tuple[str, float | None, float | None]:
    """Session and newest timestamp of each sensor (``None`` while a buffer is empty)."""
    data = _load_object(payload)
    session, _ = _status(data)
    buffers = data.get("buffer")
    if not isinstance(buffers, Mapping):
        raise ValueError("Phyphox response is missing its buffer object")
    newest = []
    for name in (acc_time, gyro_time):
        series = _series(buffers, name)
        newest.append(float(series[-1]) if series and _finite(series[-1]) else None)
    return session, newest[0], newest[1]


def fetch_get_sync(url: str, timeout_s: float) -> bytes:
    """Blocking ``GET`` with a timeout and a body cap."""
    with urllib.request.urlopen(url, timeout=timeout_s) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise ResponseTooLarge("Phyphox response too large")
    return body


def make_http_fetch(timeout_s: float) -> Fetch:
    """Run the blocking fetch in a worker thread so the event loop stays free."""

    async def fetch(url: str) -> bytes:
        return await asyncio.to_thread(fetch_get_sync, url, timeout_s)

    return fetch


def describe_error(exc: BaseException) -> str:
    """Name the failure precisely enough to tell refused from unreachable from slow."""
    if isinstance(exc, urllib.error.URLError) and not isinstance(exc, urllib.error.HTTPError):
        return f"{type(exc).__name__}: {exc.reason}"
    return f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__


# --- Stream: Phyphox readings to fixed-rate samples -------------------------------------


@dataclass(frozen=True)
class StreamSample:
    ts_utc: datetime
    values: Values  # accel x/y/z (m/s²), gyro x/y/z (rad/s)
    break_before: bool  # a gap or pause precedes this sample


class PhyphoxStream:
    """Reads new Phyphox data on each ``poll`` and returns it as fixed-rate samples.

    Experiment time skips pauses, so it is mapped to UTC with an offset taken when data first
    arrives and re-taken after every pause or session change; those also break the run.
    """

    def __init__(
        self,
        *,
        base_url: str,
        fetch: Fetch,
        rate_hz: float = 25.0,
        acc_time: str = "acc_time",
        gyro_time: str = "gyro_time",
        outage_gap_s: float = OUTAGE_GAP_S,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._base_url = base_url
        self._fetch = fetch
        self._acc_time = acc_time
        self._gyro_time = gyro_time
        self._now = now
        self._resampler = Resampler(rate_hz, outage_gap_s)
        self._stall_s = outage_gap_s
        self._last_data_at: datetime | None = None
        self._started = False
        self._session: str | None = None
        self._acc_after: float | None = None
        self._gyro_after: float | None = None
        self._offset: timedelta | None = None
        self._pending_break = False
        self._paused = False

    async def poll(self) -> list[StreamSample]:
        """One request. Raises ``OSError``/``ValueError``/``HTTPException`` on a failed poll."""
        if not self._started:
            await self._start_from_newest()
            return []
        url = build_batch_url(
            self._base_url,
            acc_after=self._acc_after,
            gyro_after=self._gyro_after,
            acc_time=self._acc_time,
            gyro_time=self._gyro_time,
        )
        try:
            body = await self._fetch(url)
        except ResponseTooLarge:
            log.warning("phyphox backlog too large; dropping it and restarting from now")
            self._restart()
            raise
        received_at = self._now()
        batch = parse_batch_response(body, acc_time=self._acc_time, gyro_time=self._gyro_time)

        if batch.session != self._session:
            log.warning("phyphox experiment session changed; restarting from now")
            self._restart()
            return []
        if batch.dropped:
            log.warning("phyphox sent %d non-finite readings; dropped", batch.dropped)
        if self._clock_went_back(batch, received_at):
            log.warning(
                "phyphox measuring but no new readings for %.0fs (experiment time reset?); "
                "restarting from now",
                self._stall_s,
            )
            self._restart()
            return []
        if batch.newest_acc_time is not None:
            self._acc_after = batch.newest_acc_time
        if batch.newest_gyro_time is not None:
            self._gyro_after = batch.newest_gyro_time

        if (batch.acc or batch.gyro) and self._offset is None:
            times = (batch.newest_acc_time, batch.newest_gyro_time)
            newest = max(t for t in times if t is not None)
            self._offset = received_at - datetime.fromtimestamp(0, UTC) - timedelta(seconds=newest)
        grid, broke = self._resampler.push(batch.acc, batch.gyro)
        samples = []
        for t, values in grid:
            assert self._offset is not None
            samples.append(
                StreamSample(
                    ts_utc=datetime.fromtimestamp(0, UTC) + self._offset + timedelta(seconds=t),
                    values=values,
                    break_before=not samples and (broke or self._pending_break),
                )
            )
        if samples:
            self._pending_break = False
        elif broke:
            self._pending_break = True

        if not batch.measuring and not self._paused:
            log.warning("phyphox measurement paused; the next data starts a new run")
            self._paused = True
            self._resampler.reset()
            self._offset = None  # experiment time skips the pause: re-anchor on resume
            self._pending_break = True
        elif batch.measuring and self._paused:
            log.info("phyphox measurement resumed")
            self._paused = False
        return samples

    def _clock_went_back(self, batch: SensorBatch, received_at: datetime) -> bool:
        """True once a measuring phone has sent nothing new for ``stall_s``.

        A measuring phone always has newer readings, so this means its experiment time restarted
        below the threshold (the user cleared the data without changing the session).
        """
        has_new = batch.newest_acc_time is not None or batch.newest_gyro_time is not None
        if not batch.measuring or has_new:
            self._last_data_at = received_at
            return False
        if self._last_data_at is None:
            self._last_data_at = received_at
        return (received_at - self._last_data_at).total_seconds() >= self._stall_s

    async def _start_from_newest(self) -> None:
        body = await self._fetch(build_latest_url(self._base_url, self._acc_time, self._gyro_time))
        session, acc_after, gyro_after = parse_latest_response(
            body, acc_time=self._acc_time, gyro_time=self._gyro_time
        )
        self._session, self._acc_after, self._gyro_after = session, acc_after, gyro_after
        self._started = True

    def _restart(self) -> None:
        self._started = False
        self._last_data_at = None
        self._resampler.reset()
        self._offset = None
        self._pending_break = True


# --- Poll loop --------------------------------------------------------------------------


@dataclass
class PollStats:
    """Counters for the poll loop, reset at every rate log."""

    since: float
    published: int = 0
    failed_polls: int = 0


async def run_poll_loop(
    *,
    period_s: float,
    stream: PhyphoxStream,
    on_sample: Callable[[StreamSample], Awaitable[None]],
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    max_polls: int | None = None,
) -> None:
    """Poll every ``period_s`` (one request at a time) and publish every new sample.

    A failed poll loses nothing: the next one asks again from the same point.
    """
    stats = PollStats(since=monotonic())
    down_since: float | None = None
    down_polls = 0
    polls = 0
    while max_polls is None or polls < max_polls:
        started = monotonic()
        polls += 1
        try:
            samples = await stream.poll()
        except (OSError, http.client.HTTPException, ValueError) as exc:
            # OSError covers URLError, HTTPError, timeouts and connection resets.
            stats.failed_polls += 1
            down_polls += 1
            if down_since is None:
                down_since = started
                log.warning("phyphox poll failed (%s); retrying quietly", describe_error(exc))
            samples = None
        if samples is not None:
            if down_since is not None:
                log.info(
                    "phyphox reachable again after %.1fs (%d failed polls)",
                    started - down_since,
                    down_polls,
                )
                down_since, down_polls = None, 0
            for sample in samples:
                await on_sample(sample)
            stats.published += len(samples)

        current = monotonic()
        if current - stats.since >= RATE_LOG_INTERVAL_S:
            log.info(
                "phyphox: published %.1f samples/s, %d failed polls in the last %.0fs",
                stats.published / (current - stats.since),
                stats.failed_polls,
                current - stats.since,
            )
            stats = PollStats(since=current)
        delay = period_s - (current - started)
        if delay > 0:
            await sleep(delay)


# --- MQTT -------------------------------------------------------------------------------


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


def make_telemetry_sample(
    values: Values, *, device_id: str, boot_id: UUID, seq: int, ts_utc: datetime
) -> TelemetrySample:
    ax, ay, az, gx, gy, gz = values
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=boot_id,
        seq=seq,
        ts_utc=ts_utc,
        accel=AxisVector(x=ax, y=ay, z=az),
        gyro=AxisVector(x=gx, y=gy, z=gz),
    )


@dataclass
class TelemetryProducer:
    """Turns stream samples into canonical telemetry with a stable identity.

    One boot ID per process. ``seq`` advances only after the broker acknowledges the publish;
    a failed publish is retried with the identical sample. A sample marked ``break_before``
    skips one sequence number, so the gap is visible to windowing.
    """

    device_id: str
    publish: Publish
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    retry_delay_s: float = PUBLISH_RETRY_DELAY_S
    boot_id: UUID = field(default_factory=uuid4)
    seq: int = 0

    async def handle(self, sample: StreamSample) -> None:
        if sample.break_before and self.seq > 0:
            log.warning("gap in phyphox data; skipping seq %d to break the window", self.seq)
            self.seq += 1
        telemetry = make_telemetry_sample(
            sample.values,
            device_id=self.device_id,
            boot_id=self.boot_id,
            seq=self.seq,
            ts_utc=sample.ts_utc,
        )
        topic = telemetry_topic(self.device_id)
        payload = telemetry.model_dump_json()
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
        self.seq += 1


async def run_producer(settings: PhyphoxSettings) -> None:
    """Read the phone forever and publish fixed-rate telemetry."""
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
    stream = PhyphoxStream(
        base_url=settings.base_url,
        fetch=make_http_fetch(settings.http_timeout_s),
        rate_hz=settings.output_rate_hz,
        acc_time=settings.acc_time_buffer,
        gyro_time=settings.gyro_time_buffer,
    )
    log.info(
        "phyphox producer: device=%s boot_id=%s reading %s every %.0f ms, publishing %.0f Hz",
        settings.device_id,
        producer.boot_id,
        settings.base_url,
        settings.poll_interval_s * 1000,
        settings.output_rate_hz,
    )
    try:
        await run_poll_loop(
            period_s=settings.poll_interval_s, stream=stream, on_sample=producer.handle
        )
    finally:
        await publisher.close()


def main(argv: list[str] | None = None) -> int:
    """Start the Phyphox producer using ``PHYPHOX_*`` environment configuration."""
    argparse.ArgumentParser(
        prog="digitaltwin-phyphox",
        description=(
            "Read new Phyphox Remote Access data and publish fixed-rate canonical MQTT "
            "telemetry. Configured through PHYPHOX_* environment variables (see .env.example)."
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
