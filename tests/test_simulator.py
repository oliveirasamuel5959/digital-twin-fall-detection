from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.simulator.generator import (
    SimulatorConfig,
    generate_run,
    is_fall_window,
)

BOOT_ID = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")


def make_cfg(**overrides) -> SimulatorConfig:
    defaults = {
        "device_id": "demo-esp32-01",
        "boot_id": BOOT_ID,
        "start_seq": 0,
        "start_utc": datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC),
        "sample_rate_hz": 50.0,
        "seed": 0,
        "n_windows": 3,
        "window_size": 100,
        "fall_every_n_windows": 3,
    }
    defaults.update(overrides)
    return SimulatorConfig(_env_file=None, **defaults)


def test_deterministic_same_seed():
    assert generate_run(make_cfg(seed=7)) == generate_run(make_cfg(seed=7))


def test_different_seed_different_values():
    assert generate_run(make_cfg(seed=1)).samples != generate_run(make_cfg(seed=2)).samples


def test_sample_count_and_contiguity():
    run = generate_run(make_cfg(n_windows=4, window_size=50))
    assert len(run.samples) == 200
    assert [s.seq for s in run.samples] == list(range(200))
    interval = run.samples[1].ts_utc - run.samples[0].ts_utc
    assert interval.total_seconds() == pytest.approx(0.02)


def test_labels_match_fall_pattern():
    run = generate_run(make_cfg(n_windows=6, fall_every_n_windows=3))
    assert len(run.window_labels) == 6
    assert [label.label for label in run.window_labels] == [
        True,
        False,
        False,
        True,
        False,
        False,
    ]
    assert run.window_labels[0].start_seq == 0
    assert run.window_labels[0].end_seq == 99


def test_label_bounds_track_windows():
    run = generate_run(make_cfg(n_windows=3, window_size=10, start_seq=100))
    assert run.window_labels[0].start_seq == 100
    assert run.window_labels[0].end_seq == 109
    assert run.window_labels[1].start_seq == 110


def test_ground_truth_never_on_wire_schema():
    assert "label" not in TelemetrySample.model_fields
    for sample in generate_run(make_cfg()).samples:
        assert "label" not in sample.model_dump()


def test_sample_json_round_trips():
    for sample in generate_run(make_cfg()).samples:
        assert TelemetrySample.model_validate_json(sample.model_dump_json()) == sample


@pytest.mark.parametrize(
    "bad",
    [
        {"n_windows": 0},
        {"window_size": 0},
        {"sample_rate_hz": 0.0},
        {"fall_every_n_windows": 0},
        {"start_seq": -1},
    ],
)
def test_invalid_config_rejected(bad):
    with pytest.raises(ValidationError):
        make_cfg(**bad)


def test_is_fall_window_pattern():
    assert is_fall_window(0, 3) is True
    assert is_fall_window(3, 3) is True
    assert is_fall_window(1, 3) is False
    assert is_fall_window(2, 3) is False
