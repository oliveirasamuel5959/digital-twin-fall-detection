from __future__ import annotations

import json
import logging
import urllib.error
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, unquote, urlsplit

import pytest
from aiomqtt import MqttError
from pydantic import ValidationError

from digitaltwin.ingest import validate_telemetry_message
from digitaltwin.producers.phyphox import (
    MAX_RESPONSE_BYTES,
    MqttPublisher,
    PhyphoxSettings,
    PhyphoxStream,
    ResponseTooLarge,
    StreamSample,
    TelemetryProducer,
    build_batch_url,
    build_latest_url,
    describe_error,
    fetch_get_sync,
    main,
    parse_batch_response,
    run_poll_loop,
)
from digitaltwin.topics import telemetry_topic

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
TIMES = {"acc_time": "acc_time", "gyro_time": "gyro_time"}


class FakePhone:
    """Answers ``/get`` like Phyphox: thresholds on time buffers, ``full``, or the last value."""

    def __init__(self, rate_hz: float = 50.0) -> None:
        self.rate_hz = rate_hz
        self.acc: list[tuple[float, float, float, float]] = []
        self.gyro: list[tuple[float, float, float, float]] = []
        self.session = "s1"
        self.measuring = True
        self.urls: list[str] = []
        self.fail_next: BaseException | None = None

    def record(self, start: float, end: float, *, gyro_offset: float = 0.003) -> None:
        """Record readings in experiment time [start, end): acc z = 9.81, gyro x = t."""
        n = round((end - start) * self.rate_hz)
        for i in range(n):
            t = start + i / self.rate_hz
            self.acc.append((t, 0.0, 0.0, 9.81))
            self.gyro.append((t + gyro_offset, t, 0.0, 0.0))

    async def fetch(self, url: str) -> bytes:
        self.urls.append(url)
        if self.fail_next is not None:
            exc, self.fail_next = self.fail_next, None
            raise exc
        query = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
        buffers = {}
        for rows, names in (
            (self.acc, ("acc_time", "accX", "accY", "accZ")),
            (self.gyro, ("gyro_time", "gyroX", "gyroY", "gyroZ")),
        ):
            for column, name in enumerate(names):
                if name not in query:
                    continue
                spec = unquote(query[name])
                if spec == "":
                    selected = rows[-1:]
                elif spec == "full":
                    selected = rows
                else:
                    threshold = float(spec.split("|")[0])
                    selected = [r for r in rows if r[0] > threshold]
                buffers[name] = {"buffer": [r[column] for r in selected]}
        return json.dumps(
            {"buffer": buffers, "status": {"session": self.session, "measuring": self.measuring}}
        ).encode()


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def make_stream(phone: FakePhone, clock: Clock | None = None) -> PhyphoxStream:
    return PhyphoxStream(base_url="http://phone", fetch=phone.fetch, now=clock or Clock())


# --- URLs and parsing --------------------------------------------------------------------


def test_latest_url_asks_only_for_the_newest_timestamps():
    assert build_latest_url("http://192.168.0.11/", "acc_time", "gyro_time") == (
        "http://192.168.0.11/get?acc_time&gyro_time"
    )


def test_batch_url_reads_every_axis_after_its_sensors_threshold():
    url = build_batch_url("http://phone", acc_after=1.5, gyro_after=None, **TIMES)
    assert url == (
        "http://phone/get?accX=1.5%7Cacc_time&accY=1.5%7Cacc_time&accZ=1.5%7Cacc_time"
        "&acc_time=1.5&gyroX=full&gyroY=full&gyroZ=full&gyro_time=full"
    )


def test_batch_url_keeps_full_float_precision():
    url = build_batch_url("http://phone", acc_after=74.64460183330812, gyro_after=1.0, **TIMES)
    assert "acc_time=74.64460183330812" in url


def _batch(acc_rows, gyro_rows, measuring=True):
    def buffers(rows, names):
        return {name: {"buffer": [r[i] for r in rows]} for i, name in enumerate(names)}

    return {
        "buffer": buffers(acc_rows, ("acc_time", "accX", "accY", "accZ"))
        | buffers(gyro_rows, ("gyro_time", "gyroX", "gyroY", "gyroZ")),
        "status": {"session": "s1", "measuring": measuring},
    }


def test_parser_returns_rows_per_sensor_with_newest_times():
    batch = parse_batch_response(
        _batch([(1.0, 0.1, 0.2, 9.8), (1.02, 0.1, 0.2, 9.8)], [(1.01, 0.0, 0.0, 0.5)]), **TIMES
    )
    assert batch.acc == [(1.0, 0.1, 0.2, 9.8), (1.02, 0.1, 0.2, 9.8)]
    assert batch.gyro == [(1.01, 0.0, 0.0, 0.5)]
    assert (batch.newest_acc_time, batch.newest_gyro_time) == (1.02, 1.01)
    assert batch.session == "s1" and batch.measuring is True


def test_parser_drops_non_finite_readings_but_still_advances_time():
    batch = parse_batch_response(
        _batch([(1.0, 0.1, None, 9.8), (1.02, 0.1, 0.2, 9.8)], []), **TIMES
    )
    assert batch.acc == [(1.02, 0.1, 0.2, 9.8)]
    assert batch.dropped == 1
    assert batch.newest_acc_time == 1.02


@pytest.mark.parametrize(
    "bad",
    [
        b"not json",
        b"[]",
        b'{"buffer": {}}',
        json.dumps({"status": {"measuring": True}}).encode(),
        json.dumps({**_batch([], []), "buffer": {"accX": {"buffer": []}}}).encode(),
        json.dumps(
            {
                **_batch([(1.0, 0.0, 0.0, 9.8)], []),
                "buffer": {**_batch([(1.0, 0.0, 0.0, 9.8)], [])["buffer"], "accY": {"buffer": []}},
            }
        ).encode(),
        b'{"buffer": {}, "status": {"measuring": true}, "x": NaN}',
    ],
)
def test_parser_rejects_malformed_responses(bad):
    with pytest.raises(ValueError):
        parse_batch_response(bad, **TIMES)


# --- Stream ------------------------------------------------------------------------------


async def test_stream_starts_from_now_and_ignores_history():
    phone = FakePhone()
    phone.record(0.0, 60.0)  # a minute recorded before the producer started
    stream = make_stream(phone)
    assert await stream.poll() == []
    assert phone.urls[0].endswith("/get?acc_time&gyro_time")
    assert await stream.poll() == []  # nothing new yet


async def test_stream_publishes_25_hz_from_50_hz_sensors():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.record(0.0, 2.0)
    samples = await stream.poll()
    assert 48 <= len(samples) <= 50
    gaps = {
        round((b.ts_utc - a.ts_utc).total_seconds(), 6)
        for a, b in zip(samples, samples[1:], strict=False)
    }
    assert gaps == {0.04}
    assert samples[0].values[2] == pytest.approx(9.81)
    assert samples[0].break_before is False


async def test_timestamps_are_sensor_time_anchored_at_first_receipt():
    phone = FakePhone()
    clock = Clock()
    stream = make_stream(phone, clock)
    await stream.poll()
    phone.record(10.0, 11.0)
    samples = await stream.poll()
    newest = phone.gyro[-1][0]
    # The newest reading is stamped with the receive time; older ones earlier by sensor time.
    for s in samples:
        t = s.values[3] + 0.003  # gyro x is its reading time minus the 3 ms gyro offset
        expected = T0 - timedelta(seconds=newest - t)
        assert abs((s.ts_utc - expected).total_seconds()) < 1e-3


async def test_consecutive_polls_continue_the_grid_without_duplicates():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    out: list[StreamSample] = []
    for second in range(3):
        phone.record(float(second), second + 1.0)
        out += await stream.poll()
    times = [s.ts_utc for s in out]
    assert times == sorted(set(times))
    assert len(out) >= 72
    assert not any(s.break_before for s in out)


async def test_a_failed_poll_loses_nothing():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.record(0.0, 1.0)
    first = await stream.poll()
    phone.record(1.0, 3.0)
    phone.fail_next = TimeoutError("timed out")
    with pytest.raises(TimeoutError):
        await stream.poll()
    second = await stream.poll()  # catches up from the same threshold
    gaps = {
        round((b.ts_utc - a.ts_utc).total_seconds(), 6)
        for a, b in zip(first + second, (first + second)[1:], strict=False)
    }
    assert gaps == {0.04}
    assert not any(s.break_before for s in second)


async def test_sensor_gap_over_three_seconds_breaks_the_run():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.record(0.0, 1.0)
    await stream.poll()
    phone.record(5.0, 6.0)
    samples = await stream.poll()
    assert samples[0].break_before is True
    assert not any(s.break_before for s in samples[1:])


async def test_pause_breaks_the_run_and_reanchors_time_on_resume():
    phone = FakePhone()
    clock = Clock()
    stream = make_stream(phone, clock)
    await stream.poll()
    phone.record(0.0, 1.0)
    await stream.poll()
    phone.measuring = False
    assert await stream.poll() == []
    # Experiment time continues where it stopped, but a minute of real time passed.
    clock.now = T0 + timedelta(minutes=1)
    phone.measuring = True
    phone.record(1.0, 2.0)
    samples = await stream.poll()
    assert samples[0].break_before is True
    assert samples[-1].ts_utc > T0 + timedelta(seconds=59)


async def test_session_change_restarts_from_now():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.record(0.0, 1.0)
    await stream.poll()
    phone.session = "s2"
    phone.acc, phone.gyro = [], []
    phone.record(0.0, 30.0)  # the new experiment's history is not replayed
    assert await stream.poll() == []
    assert await stream.poll() == []  # re-reads the newest timestamps
    phone.record(30.0, 31.0)
    samples = await stream.poll()
    assert samples and samples[0].break_before is True
    assert len(samples) <= 26


async def test_experiment_clock_reset_in_the_same_session_restarts_from_now():
    phone = FakePhone()
    clock = Clock()
    stream = make_stream(phone, clock)
    await stream.poll()
    phone.record(0.0, 10.0)
    await stream.poll()
    # The user stops and starts again: same session, but experiment time starts over at 0.
    phone.acc, phone.gyro = [], []
    phone.record(0.0, 1.0)
    assert await stream.poll() == []  # nothing is after the old threshold
    clock.now = T0 + timedelta(seconds=3)
    phone.record(1.0, 4.0)
    assert await stream.poll() == []  # stalled while measuring: restart
    assert await stream.poll() == []  # re-reads the newest timestamps
    assert phone.urls[-1].endswith("/get?acc_time&gyro_time")
    phone.record(4.0, 5.0)
    samples = await stream.poll()
    assert samples and samples[0].break_before is True


async def test_short_stall_while_measuring_does_not_restart():
    phone = FakePhone()
    clock = Clock()
    stream = make_stream(phone, clock)
    await stream.poll()
    phone.record(0.0, 1.0)
    await stream.poll()
    clock.now = T0 + timedelta(seconds=1)
    assert await stream.poll() == []
    phone.record(1.0, 2.0)
    samples = await stream.poll()
    assert samples and not any(s.break_before for s in samples)


async def test_oversized_backlog_restarts_from_now():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.fail_next = ResponseTooLarge("too large")
    with pytest.raises(ResponseTooLarge):
        await stream.poll()
    await stream.poll()
    assert phone.urls[-1].endswith("/get?acc_time&gyro_time")


async def test_empty_buffers_at_start_read_full_buffers_next():
    phone = FakePhone()
    stream = make_stream(phone)
    await stream.poll()
    phone.record(0.0, 1.0)
    samples = await stream.poll()
    assert "accX=full" in phone.urls[1]
    assert samples


# --- Poll loop ---------------------------------------------------------------------------


class LoopClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class ScriptedStream:
    def __init__(self, results) -> None:
        self.results = iter(results)

    async def poll(self):
        result = next(self.results)
        if isinstance(result, BaseException):
            raise result
        return result


def _sample(i: int, brk: bool = False) -> StreamSample:
    return StreamSample(T0 + timedelta(seconds=i * 0.04), (0.0, 0.0, 9.81, 0, 0, 0), brk)


async def test_poll_loop_publishes_every_sample_and_keeps_the_period():
    clock = LoopClock()
    got: list[StreamSample] = []

    async def on_sample(s):
        got.append(s)

    await run_poll_loop(
        period_s=0.1,
        stream=ScriptedStream([[_sample(0), _sample(1)], [], [_sample(2)]]),
        on_sample=on_sample,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        max_polls=3,
    )
    assert got == [_sample(0), _sample(1), _sample(2)]
    assert clock.sleeps == [0.1, 0.1, 0.1]


async def test_poll_loop_logs_an_outage_once_and_its_recovery(caplog):
    caplog.set_level(logging.INFO)
    clock = LoopClock()

    async def on_sample(_):
        return None

    failure = urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
    await run_poll_loop(
        period_s=0.1,
        stream=ScriptedStream([failure] * 5 + [[_sample(0)]]),
        on_sample=on_sample,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        max_polls=6,
    )
    messages = [r.getMessage() for r in caplog.records]
    failures = [m for m in messages if "poll failed" in m]
    assert len(failures) == 1
    assert "Connection refused" in failures[0]
    assert any("reachable again after 0.5s (5 failed polls)" in m for m in messages)


def test_describe_error_names_the_reason():
    exc = urllib.error.URLError(OSError(113, "No route to host"))
    assert "No route to host" in describe_error(exc)
    assert describe_error(TimeoutError()) == "TimeoutError"


def test_fetch_get_sync_passes_timeout_and_caps_body(monkeypatch):
    seen = {}

    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def read(self, n):
            seen["n"] = n
            return self.body[:n]

    def fake_urlopen(url, timeout):
        seen["timeout"] = timeout
        return Response(b"{}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert fetch_get_sync("http://phone/get", 2.0) == b"{}"
    assert seen == {"timeout": 2.0, "n": MAX_RESPONSE_BYTES + 1}

    monkeypatch.setattr(
        "urllib.request.urlopen", lambda url, timeout: Response(b"x" * (MAX_RESPONSE_BYTES + 1))
    )
    with pytest.raises(ResponseTooLarge):
        fetch_get_sync("http://phone/get", 2.0)


# --- Settings ----------------------------------------------------------------------------


def test_settings_defaults_and_validation():
    settings = PhyphoxSettings(
        _env_file=None, base_url="http://192.168.0.11:8080/", mqtt_password="local-placeholder"
    )
    assert settings.device_id == "phyphox-iphone-01"
    assert settings.mqtt_username == settings.device_id
    assert settings.poll_interval_s == pytest.approx(0.1)
    assert settings.output_rate_hz == pytest.approx(25.0)
    assert (settings.acc_time_buffer, settings.gyro_time_buffer) == ("acc_time", "gyro_time")
    assert settings.base_url == "http://192.168.0.11:8080"

    for overrides in (
        {"poll_interval_s": 0},
        {"output_rate_hz": 0},
        {"http_timeout_s": 0},
        {"mqtt_password": ""},
        {"device_id": "bad/id"},
        {"acc_time_buffer": "acc&time"},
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


# --- Producer and MQTT -------------------------------------------------------------------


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


def _seqs(publish: _RecordingPublish) -> list[int]:
    return [json.loads(payload)["seq"] for _, payload in publish.attempts]


async def test_producer_publishes_canonical_samples_with_increasing_seq():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)
    await producer.handle(_sample(0))
    await producer.handle(_sample(1))

    samples = [validate_telemetry_message(topic, payload) for topic, payload in publish.attempts]
    assert [topic for topic, _ in publish.attempts] == [telemetry_topic("phyphox-iphone-01")] * 2
    assert [s.seq for s in samples] == [0, 1]
    assert {s.boot_id for s in samples} == {producer.boot_id}
    assert samples[1].ts_utc == T0 + timedelta(seconds=0.04)
    assert samples[0].accel.z == 9.81  # passed through unchanged, no gravity removal


async def test_break_skips_one_sequence_number(caplog):
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)
    await producer.handle(_sample(0))
    await producer.handle(_sample(1, brk=True))
    await producer.handle(_sample(2))
    assert _seqs(publish) == [0, 2, 3]
    assert any("skipping seq 1" in r.getMessage() for r in caplog.records)


async def test_break_on_the_first_sample_skips_nothing():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)
    await producer.handle(_sample(0, brk=True))
    assert _seqs(publish) == [0]


async def test_producer_retries_failed_publish_with_identical_sample():
    publish = _RecordingPublish(fail_times=2)
    sleeps: list[float] = []

    async def record_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    producer = TelemetryProducer(
        device_id="phyphox-iphone-01", publish=publish, sleep=record_sleep, retry_delay_s=0.5
    )
    await producer.handle(_sample(0))
    assert len(publish.attempts) == 3
    assert len(set(publish.attempts)) == 1
    assert sleeps == [0.5, 0.5]
    assert producer.seq == 1


def test_each_producer_run_gets_a_new_boot_id():
    a = TelemetryProducer(device_id="phyphox-iphone-01", publish=_RecordingPublish())
    b = TelemetryProducer(device_id="phyphox-iphone-01", publish=_RecordingPublish())
    assert a.boot_id != b.boot_id


class _FakeMqttClient:
    """Only ``publish`` exists: any subscribe attempt would raise AttributeError."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.published: list[tuple[str, str, int, bool]] = []
        self.exited = False

    async def __aenter__(self):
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
    topic = "fall/v1/devices/phyphox-iphone-01/telemetry"

    with pytest.raises(MqttError):
        await publisher(topic, "{}")
    assert clients[0].exited

    await publisher(topic, "{}")
    await publisher(topic, "{}")
    assert clients[1].published == [(topic, "{}", 1, False)] * 2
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
    assert "secret-pw" not in err
