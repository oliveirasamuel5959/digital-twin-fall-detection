from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest

from digitaltwin.windowing import InferenceWindow, complete_windows

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
OTHER_BOOT = UUID("22222222-3333-4444-5555-666666666666")
BASE_TIME = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def sample(device: str, boot: UUID, seq: int):
    return SimpleNamespace(
        device_id=device,
        boot_id=boot,
        seq=seq,
        event_time=BASE_TIME + timedelta(seconds=seq),
        accel_x=float(seq),
        accel_y=2.0,
        accel_z=3.0,
        gyro_x=4.0,
        gyro_y=5.0,
        gyro_z=6.0,
    )


def test_incomplete_stream_waits_for_more_samples():
    assert complete_windows([sample("sensor-a", BOOT, 0)], window_size=2) == ()


def test_complete_windows_are_fixed_size_non_overlapping_and_ordered():
    samples = [sample("sensor-a", BOOT, seq) for seq in range(5)]

    windows = complete_windows(samples, window_size=2)

    assert [(window.start_seq, window.end_seq) for window in windows] == [(0, 1), (2, 3)]
    assert windows[0].samples == tuple(samples[:2])
    assert windows[1].samples == tuple(samples[2:4])


def test_window_exposes_time_bounds_and_six_axis_feature_order():
    window = complete_windows([sample("sensor-a", BOOT, 7), sample("sensor-a", BOOT, 8)], 2)[0]

    assert window.start_time == BASE_TIME + timedelta(seconds=7)
    assert window.end_time == BASE_TIME + timedelta(seconds=8)
    assert window.to_feature_matrix() == (
        (7.0, 2.0, 3.0, 4.0, 5.0, 6.0),
        (8.0, 2.0, 3.0, 4.0, 5.0, 6.0),
    )


def test_sequence_gap_starts_a_new_run_without_bridging():
    samples = [sample("sensor-a", BOOT, seq) for seq in (0, 1, 3, 4)]

    windows = complete_windows(samples, window_size=2)

    assert [(window.start_seq, window.end_seq) for window in windows] == [(0, 1), (3, 4)]


@pytest.mark.parametrize(
    "samples",
    [
        [sample("sensor-a", BOOT, 0), sample("sensor-b", BOOT, 1)],
        [sample("sensor-a", BOOT, 0), sample("sensor-a", OTHER_BOOT, 1)],
    ],
)
def test_device_and_boot_boundaries_do_not_share_windows(samples):
    assert complete_windows(samples, window_size=2) == ()


def test_window_size_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        complete_windows([], window_size=0)


def test_stride_smaller_than_window_produces_overlapping_windows():
    samples = [sample("sensor-a", BOOT, seq) for seq in range(800)]

    windows = complete_windows(samples, window_size=600, stride=100)

    assert [(w.start_seq, w.end_seq) for w in windows] == [(0, 599), (100, 699), (200, 799)]


def test_overlapping_windows_restart_alignment_after_a_gap():
    samples = [sample("sensor-a", BOOT, seq) for seq in (*range(5), *range(6, 11))]

    windows = complete_windows(samples, window_size=3, stride=1)

    assert [(w.start_seq, w.end_seq) for w in windows] == [
        (0, 2),
        (1, 3),
        (2, 4),
        (6, 8),
        (7, 9),
        (8, 10),
    ]


def test_stride_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        complete_windows([], window_size=2, stride=0)


def test_inference_window_is_immutable():
    window = InferenceWindow("sensor-a", BOOT, (sample("sensor-a", BOOT, 0),))

    with pytest.raises(AttributeError):
        window.device_id = "sensor-b"
