"""A paced, now-stamped simulator run is what makes rate and latency measurable (spec/09)."""

from datetime import UTC, datetime

from digitaltwin.simulator.cli import publish_samples
from digitaltwin.simulator.generator import SimulatorConfig, generate_run


class Recorder:
    def __init__(self):
        self.published = []

    async def publish(self, topic, payload, qos):
        self.published.append(payload)


async def test_realtime_publishing_waits_for_each_sample_time():
    run = generate_run(SimulatorConfig(sample_rate_hz=10, n_windows=1, window_size=4))
    slept: list[float] = []
    now = [100.0]

    async def sleep(delay):
        slept.append(round(delay, 3))
        now[0] += delay

    client = Recorder()
    await publish_samples(
        client, "t", run.samples, realtime=True, sleep=sleep, clock=lambda: now[0]
    )

    assert slept == [0.1, 0.1, 0.1]
    assert len(client.published) == 4


async def test_default_publishing_does_not_pace():
    run = generate_run(SimulatorConfig(n_windows=1, window_size=4))

    async def sleep(delay):
        raise AssertionError("must not sleep")

    await publish_samples(Recorder(), "t", run.samples, realtime=False, sleep=sleep)


def test_realtime_run_starts_now_unless_a_start_is_given(monkeypatch):
    from digitaltwin.simulator import cli

    seen = []

    async def fake_publish(cfg, settings, labels_out, realtime):
        seen.append(cfg.start_utc)

    monkeypatch.setattr(cli, "_publish", fake_publish)
    before = datetime.now(UTC)
    cli.main(["--realtime"])
    cli.main(["--realtime", "--start-utc", "2026-02-01T00:00:00+00:00"])

    assert seen[0] >= before
    assert seen[1] == datetime(2026, 2, 1, tzinfo=UTC)
