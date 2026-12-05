from __future__ import annotations

import http.client
import json
import logging
import urllib.error
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from aiomqtt import MqttError
from pydantic import ValidationError

from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.producers.phyphox import (
    MAX_RESPONSE_BYTES,
    AxisReading,
    MqttPublisher,
    PhyphoxSettings,
    PollStats,
    TelemetryProducer,
    build_get_url,
    fetch_get_sync,
    main,
    make_telemetry_sample,
    parse_get_response,
    poll_once,
    run_poll_loop,
)
from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.topics import telemetry_topic

VALID_GET = {
    "buffer": {
        "accX": {"buffer": [1.25]},
        "accY": {"buffer": [-2.5]},
        "accZ": {"buffer": [9.75]},
        "gyroX": {"buffer": [0.1]},
        "gyroY": {"buffer": [-0.2]},
        "gyroZ": {"buffer": [0.3]},
    },
    "status": {"measuring": True},
}


def test_parser_uses_latest_value_from_each_required_buffer():
    payload = {
        "buffer": {
            key: {"buffer": [value - 1, value]}
            for key, value in zip(
                ("accX", "accY", "accZ", "gyroX", "gyroY", "gyroZ"),
                (1.25, -2.5, 9.75, 0.1, -0.2, 0.3),
                strict=True,
            )
        },
        "status": {"measuring": True},
    }

    reading = parse_get_response(payload)

    assert reading == AxisReading(1.25, -2.5, 9.75, 0.1, -0.2, 0.3)
    assert reading.accel_y == -2.5  # No fixed-axis gravity subtraction.


@pytest.mark.parametrize(
    "bad_payload",
    [
        {},
        {"buffer": None},
        {"buffer": {"accX": {"buffer": [1.0]}}},
        {"buffer": {**VALID_GET["buffer"], "accX": {"buffer": []}}},
        {"buffer": {**VALID_GET["buffer"], "accY": {"buffer": [None]}}},
        {"buffer": {**VALID_GET["buffer"], "accY": {"buffer": [True]}}},
        {"buffer": {**VALID_GET["buffer"], "accY": {"buffer": ["1.2"]}}},
        {"buffer": {**VALID_GET["buffer"], "gyroZ": {"buffer": [float("nan")]}}},
        {"buffer": {**VALID_GET["buffer"], "gyroZ": {"buffer": [float("inf")]}}},
        '{"buffer":{"accX":{"buffer":[NaN]}}}',
        '{"buffer":{"accX":{"buffer":[Infinity]}}}',
        '{"buffer":{"accX":{"buffer":[-Infinity]}}}',
        b"not json",
    ],
)
def test_parser_rejects_malformed_or_invalid_channels(bad_payload):
    with pytest.raises(ValueError):
        parse_get_response(bad_payload)


@pytest.mark.parametrize(
    "status",
    [
        pytest.param(None, id="status-missing"),
        pytest.param({"status": None}, id="status-none"),
        pytest.param({"status": {}}, id="measuring-missing"),
        pytest.param({"status": {"measuring": False}}, id="measuring-false"),
        pytest.param({"status": {"measuring": 1}}, id="measuring-int"),
        pytest.param({"status": {"measuring": "true"}}, id="measuring-string"),
    ],
)
def test_parser_rejects_responses_while_not_measuring(status):
    payload = {"buffer": VALID_GET["buffer"], **(status or {})}

    with pytest.raises(ValueError, match="not measuring|status"):
        parse_get_response(payload)


def test_parser_reports_paused_measurement_as_not_measuring():
    payload = {**VALID_GET, "status": {"measuring": False}}

    with pytest.raises(ValueError, match="not measuring"):
        parse_get_response(payload)


def test_mapping_builds_canonical_sample_at_receive_time():
    received_at = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    boot_id = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
    sample = make_telemetry_sample(
        AxisReading(1.0, -2.0, 9.81, 0.1, -0.2, 0.3),
        device_id="phyphox-iphone-01",
        boot_id=boot_id,
        seq=4,
        received_at=received_at,
    )

    assert sample.schema_version == 1
    assert sample.device_id == "phyphox-iphone-01"
    assert sample.boot_id == boot_id
    assert sample.seq == 4
    assert sample.ts_utc == received_at
    assert sample.accel.x == 1.0
    assert sample.accel.y == -2.0
    assert sample.accel.z == 9.81
    assert sample.gyro.x == 0.1
    assert TelemetrySample.model_validate_json(sample.model_dump_json()) == sample
    assert TelemetrySample.model_validate_json(sample.model_dump_json()) == sample


def test_mapping_rejects_invalid_device_sequence_or_receive_time():
    reading = AxisReading(0.0, 0.0, 9.81, 0.0, 0.0, 0.0)
    valid = {
        "reading": reading,
        "boot_id": UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f"),
        "received_at": datetime(2026, 12, 2, tzinfo=UTC),
    }
    for overrides in (
        {"device_id": "invalid/device", "seq": 0},
        {"device_id": "phyphox-iphone-01", "seq": -1},
        {
            "device_id": "phyphox-iphone-01",
            "seq": 0,
            "received_at": datetime(2026, 12, 2),
        },
        {
            "device_id": "phyphox-iphone-01",
            "seq": 0,
            "received_at": datetime.fromisoformat("2026-12-02T00:00:00+02:00"),
        },
    ):
        args = valid | overrides
        with pytest.raises((ValueError, ValidationError)):
            make_telemetry_sample(**args)


def test_settings_defaults_and_validates_poll_configuration():
    settings = PhyphoxSettings(
        _env_file=None,
        base_url="http://192.168.0.11:8080/",
        mqtt_password="local-placeholder",
    )

    assert settings.device_id == "phyphox-iphone-01"
    assert settings.mqtt_username == settings.device_id
    assert settings.poll_interval_s == pytest.approx(0.02)
    assert settings.http_timeout_s > 0
    assert settings.mqtt_port == 1883
    assert settings.base_url == "http://192.168.0.11:8080"

    for overrides in (
        {"poll_interval_s": 0},
        {"poll_interval_s": -0.02},
        {"http_timeout_s": 0},
        {"mqtt_password": ""},
        {"device_id": "bad/id"},
        {"base_url": "ftp://192.168.0.11:8080"},
        {"base_url": "192.168.0.11:8080"},
        {"base_url": "http://user:pw@192.168.0.11:8080"},
        {"base_url": "http://192.168.0.11:8080/#frag"},
        {"base_url": "http://192.168.0.11:8080/?x=1"},
    ):
        with pytest.raises(ValidationError):
            PhyphoxSettings(
                **(
                    {
                        "_env_file": None,
                        "base_url": "http://192.168.0.11:8080",
                        "mqtt_password": "local-placeholder",
                    }
                    | overrides
                )
            )


def test_build_get_url_uses_exact_buffer_names_and_normalizes_slash():
    assert build_get_url("http://192.168.0.11:8080/") == (
        "http://192.168.0.11:8080/get?accX&accY&accZ&gyroX&gyroY&gyroZ"
    )
    assert build_get_url("https://phone.local:8080/phyphox") == (
        "https://phone.local:8080/phyphox/get?accX&accY&accZ&gyroX&gyroY&gyroZ"
    )


RECEIVED_AT = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


def _fetch_returning(body: bytes):
    async def fetch() -> bytes:
        return body

    return fetch


def _fetch_raising(exc: BaseException):
    async def fetch() -> bytes:
        raise exc

    return fetch


def _clock_must_not_run() -> datetime:
    raise AssertionError("receive time must not be taken for a failed poll")


async def test_poll_once_returns_reading_stamped_at_receive_time():
    result = await poll_once(_fetch_returning(json.dumps(VALID_GET).encode()), lambda: RECEIVED_AT)

    assert result == (AxisReading(1.25, -2.5, 9.75, 0.1, -0.2, 0.3), RECEIVED_AT)


@pytest.mark.parametrize(
    "exc",
    [
        TimeoutError("timed out"),
        urllib.error.URLError("no route"),
        urllib.error.HTTPError("http://x/get", 503, "busy", None, None),
        ConnectionResetError("reset"),
        http.client.IncompleteRead(b""),
    ],
)
async def test_poll_once_turns_transport_errors_into_failed_poll(exc):
    assert await poll_once(_fetch_raising(exc), _clock_must_not_run) is None


@pytest.mark.parametrize(
    "body",
    [b"not json", b"{}", json.dumps({"buffer": {"accX": {"buffer": []}}}).encode()],
)
async def test_poll_once_rejects_invalid_bodies_without_telemetry(body):
    # Receive time is taken before parsing; a bad body still yields no reading.
    assert await poll_once(_fetch_returning(body), lambda: RECEIVED_AT) is None


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body
        self.closed = False
        self.read_limit: int | None = None

    def read(self, amt: int) -> bytes:
        self.read_limit = amt
        return self._body[:amt]

    def __enter__(self):
        return self

    def __exit__(self, *exc_info) -> None:
        self.closed = True


def test_fetch_get_sync_passes_timeout_and_caps_body(monkeypatch):
    calls = {}
    response = _FakeResponse(b"{}")

    def fake_urlopen(url, timeout):
        calls.update(url=url, timeout=timeout)
        return response

    monkeypatch.setattr("digitaltwin.producers.phyphox.urllib.request.urlopen", fake_urlopen)

    assert fetch_get_sync("http://phone:8080/get?accX", 0.5) == b"{}"
    assert calls == {"url": "http://phone:8080/get?accX", "timeout": 0.5}
    assert response.read_limit == MAX_RESPONSE_BYTES + 1
    assert response.closed


def test_fetch_get_sync_rejects_oversized_response(monkeypatch):
    response = _FakeResponse(b"x" * (MAX_RESPONSE_BYTES + 1))
    monkeypatch.setattr(
        "digitaltwin.producers.phyphox.urllib.request.urlopen", lambda url, timeout: response
    )

    with pytest.raises(ValueError, match="too large"):
        fetch_get_sync("http://phone:8080/get", 1.0)
    assert response.closed


class _FakeClock:
    """Monotonic clock that advances only when the loop sleeps or a fetch takes time."""

    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


async def test_poll_loop_skips_missed_deadlines_instead_of_catching_up():
    clock = _FakeClock()
    fetch_times: list[float] = []
    durations = iter([0.005, 0.065, 0.005])  # second poll overruns three 20 ms periods
    body = json.dumps(VALID_GET).encode()

    async def fetch() -> bytes:
        fetch_times.append(clock.now)
        clock.now += next(durations)
        return body

    received: list[tuple[AxisReading, datetime]] = []

    async def on_reading(reading, received_at):
        received.append((reading, received_at))

    stats = await run_poll_loop(
        period_s=0.02,
        fetch=fetch,
        on_reading=on_reading,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: RECEIVED_AT + timedelta(seconds=clock.now),
        max_polls=3,
    )

    # Polls start on the 20 ms grid; the slow poll skips to the next future
    # deadline (t0+0.100) rather than firing back-to-back catch-up polls.
    assert fetch_times == pytest.approx([100.0, 100.02, 100.10])
    assert stats.successes == 3
    assert stats.failures == 0
    assert stats.overruns == 3
    # Identical axis values are not deduplicated: every successful poll is delivered.
    assert [r for r, _ in received] == [received[0][0]] * 3
    assert [t for _, t in received] == sorted({t for _, t in received})


async def test_poll_loop_counts_failures_and_reports_rate_from_monotonic_time():
    clock = _FakeClock()
    bodies = iter([json.dumps(VALID_GET).encode(), b"bad", json.dumps(VALID_GET).encode()])

    async def fetch() -> bytes:
        return next(bodies)

    delivered = []

    async def on_reading(reading, received_at):
        delivered.append(reading)

    stats = await run_poll_loop(
        period_s=0.02,
        fetch=fetch,
        on_reading=on_reading,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: RECEIVED_AT,
        max_polls=3,
    )

    assert len(delivered) == 2
    assert (stats.successes, stats.failures) == (2, 1)
    assert stats.success_rate_hz(now=stats.started_at + 0.04) == pytest.approx(50.0)


def test_poll_stats_rate_is_zero_before_time_elapses():
    assert PollStats(started_at=5.0).success_rate_hz(now=5.0) == 0.0


READING = AxisReading(1.25, -2.5, 9.75, 0.1, -0.2, 0.3)


class _RecordingPublish:
    """Fake publish seam: fails the first ``fail_times`` calls, records every attempt."""

    def __init__(self, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.attempts: list[tuple[str, str]] = []

    async def __call__(self, topic: str, payload: str) -> None:
        self.attempts.append((topic, payload))
        if len(self.attempts) <= self.fail_times:
            raise MqttError("broker down")


async def _no_sleep(_seconds: float) -> None:
    return None


async def test_producer_publishes_canonical_samples_with_increasing_seq():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)

    # Identical readings are still separate successful polls with distinct seq.
    await producer.handle(READING, RECEIVED_AT)
    await producer.handle(READING, RECEIVED_AT + timedelta(milliseconds=20))

    samples = [validate_telemetry_message(topic, payload) for topic, payload in publish.attempts]
    assert [topic for topic, _ in publish.attempts] == [telemetry_topic("phyphox-iphone-01")] * 2
    assert [sample.seq for sample in samples] == [0, 1]
    assert {sample.boot_id for sample in samples} == {producer.boot_id}
    assert samples[0].ts_utc == RECEIVED_AT
    assert samples[0].accel.z == 9.75  # passed through unchanged, no gravity removal
    assert producer.seq == 2


async def test_producer_retries_failed_publish_with_identical_sample():
    publish = _RecordingPublish(fail_times=2)
    sleeps: list[float] = []

    async def record_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    producer = TelemetryProducer(
        device_id="phyphox-iphone-01", publish=publish, sleep=record_sleep, retry_delay_s=0.5
    )
    await producer.handle(READING, RECEIVED_AT)

    assert len(publish.attempts) == 3
    assert len(set(publish.attempts)) == 1  # same topic, boot_id, seq, timestamp and payload
    assert sleeps == [0.5, 0.5]
    assert producer.seq == 1  # sequence advances only after the acknowledged publish


async def test_failed_poll_does_not_consume_sequence():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)
    bodies = iter([b"bad", json.dumps(VALID_GET).encode()])

    async def fetch() -> bytes:
        return next(bodies)

    clock = _FakeClock()
    await run_poll_loop(
        period_s=0.02,
        fetch=fetch,
        on_reading=producer.handle,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: RECEIVED_AT,
        max_polls=2,
    )

    assert [json.loads(payload)["seq"] for _, payload in publish.attempts] == [0]


async def test_paused_measurement_poll_publishes_nothing():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)
    paused = {**VALID_GET, "status": {"measuring": False}}
    bodies = iter([json.dumps(paused).encode(), json.dumps(VALID_GET).encode()])

    async def fetch() -> bytes:
        return next(bodies)

    clock = _FakeClock()
    await run_poll_loop(
        period_s=0.02,
        fetch=fetch,
        on_reading=producer.handle,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        now=lambda: RECEIVED_AT,
        max_polls=2,
    )

    assert [json.loads(payload)["seq"] for _, payload in publish.attempts] == [0]


def _published_seqs(publish: _RecordingPublish) -> list[int]:
    return [json.loads(payload)["seq"] for _, payload in publish.attempts]


async def test_outage_longer_than_three_seconds_skips_one_sequence_number(caplog):
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)

    await producer.handle(READING, RECEIVED_AT)
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=3.5))
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=3.52))

    # The skipped number is a sequence gap, so the worker starts a new gap-free run.
    assert _published_seqs(publish) == [0, 2, 3]
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "skipping seq 1" in warnings[0].getMessage()


async def test_gap_of_three_seconds_or_less_keeps_sequence_contiguous():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)

    await producer.handle(READING, RECEIVED_AT)
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=3.0))
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=4.5))

    # Stalls like the ~1–1.5 s ones in the validated CSVs must not break windows.
    assert _published_seqs(publish) == [0, 1, 2]


async def test_publish_retry_keeps_the_sequence_number_of_the_retried_sample():
    publish = _RecordingPublish(fail_times=5)
    producer = TelemetryProducer(
        device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep, retry_delay_s=1.0
    )

    await producer.handle(READING, RECEIVED_AT)
    await producer.handle(READING, RECEIVED_AT + timedelta(milliseconds=20))

    assert _published_seqs(publish) == [0] * 6 + [1]


def test_each_producer_run_gets_a_new_boot_id():
    a = TelemetryProducer(device_id="phyphox-iphone-01", publish=_RecordingPublish())
    b = TelemetryProducer(device_id="phyphox-iphone-01", publish=_RecordingPublish())
    assert a.boot_id != b.boot_id


class _FakeMqttClient:
    """Only ``publish`` exists: any subscribe attempt would raise AttributeError."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.published: list[tuple[str, str, int, bool]] = []
        self.entered = False
        self.exited = False

    async def __aenter__(self):
        self.entered = True
        return self

    async def __aexit__(self, *exc_info) -> None:
        self.exited = True

    async def publish(self, topic: str, payload: str, *, qos: int, retain: bool) -> None:
        if self.fail:
            raise MqttError("connection lost")
        self.published.append((topic, payload, qos, retain))


async def test_mqtt_publisher_uses_qos1_non_retained_and_reconnects_after_error():
    clients = [_FakeMqttClient(fail=True), _FakeMqttClient()]
    made = iter(clients)
    publisher = MqttPublisher(client_factory=lambda: next(made))

    with pytest.raises(MqttError):
        await publisher("fall/v1/devices/phyphox-iphone-01/telemetry", "{}")
    assert clients[0].exited  # the broken connection is discarded

    await publisher("fall/v1/devices/phyphox-iphone-01/telemetry", "{}")
    await publisher("fall/v1/devices/phyphox-iphone-01/telemetry", "{}")
    assert (
        clients[1].published
        == [("fall/v1/devices/phyphox-iphone-01/telemetry", "{}", 1, False)] * 2
    )

    await publisher.close()
    assert clients[1].exited


def test_cli_help_exits_zero_with_description(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])

    assert excinfo.value.code == 0
    assert "Phyphox" in capsys.readouterr().out


def test_cli_rejects_invalid_settings_before_any_connection(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("no HTTP or MQTT connection may be created")

    monkeypatch.setattr("digitaltwin.producers.phyphox.Client", forbidden)
    monkeypatch.setattr("digitaltwin.producers.phyphox.make_http_fetch", forbidden)
    monkeypatch.setenv("PHYPHOX_BASE_URL", "http://user:secret-pw@192.168.0.11:8080")
    monkeypatch.setenv("PHYPHOX_MQTT_PASSWORD", "local-placeholder")

    assert main([]) == 2
    err = capsys.readouterr().err
    assert "base_url" in err
    assert "secret-pw" not in err  # rejected input is never echoed
