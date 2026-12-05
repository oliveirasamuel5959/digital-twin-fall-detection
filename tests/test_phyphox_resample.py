from __future__ import annotations

import pytest

from digitaltwin.producers.resample import Resampler

# Rows are (experiment_time_s, x, y, z).


def stream(rate_hz: float, start: float, end: float, value=lambda t: (t, 2 * t, 3 * t)):
    rows, t = [], start
    while t <= end + 1e-9:
        rows.append((round(t, 6), *value(t)))
        t += 1 / rate_hz
    return rows


def test_outputs_a_fixed_25_hz_grid_from_100_hz_streams() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    out, broke = r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 1.0))
    times = [t for t, _ in out]
    assert broke is False
    assert times == pytest.approx([k * 0.04 for k in range(26)])


def test_values_are_linearly_interpolated_and_streams_are_aligned() -> None:
    # Accelerometer and gyroscope sample at different instants and rates.
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    acc = stream(100, 0.003, 1.0)
    gyro = stream(50, 0.011, 1.0, value=lambda t: (-t, 0.0, 1.0))
    out, _ = r.push(acc, gyro)
    t, values = out[3]
    assert t == pytest.approx(0.011 + 3 * 0.04)
    assert values == pytest.approx((t, 2 * t, 3 * t, -t, 0.0, 1.0))


def test_grid_starts_when_both_streams_have_data() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    out, _ = r.push(stream(100, 0.5, 1.0), stream(100, 0.0, 1.0))
    assert out[0][0] == pytest.approx(0.5)


def test_waits_for_the_slower_stream_and_continues_across_batches() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    first, _ = r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 0.5))
    assert first[-1][0] <= 0.5 + 1e-9
    second, _ = r.push([], stream(100, 0.51, 1.0))
    times = [t for t, _ in first + second]
    assert times == pytest.approx([k * 0.04 for k in range(26)])


def test_batches_split_anywhere_give_the_same_output() -> None:
    acc, gyro = stream(100, 0.0, 2.0), stream(97, 0.002, 2.0)
    whole, _ = Resampler(25, 3.0).push(acc, gyro)
    r = Resampler(25, 3.0)
    pieces = []
    for i in range(0, 200, 7):
        out, _ = r.push(acc[i : i + 7], [g for g in gyro if i / 100 <= g[0] < (i + 7) / 100])
        pieces += out
    assert [t for t, _ in pieces] == pytest.approx([t for t, _ in whole])
    assert [v for _, v in pieces] == pytest.approx([v for _, v in whole])


def test_a_sensor_gap_longer_than_max_gap_breaks_and_restarts_the_grid() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 1.0))
    out, broke = r.push(stream(100, 5.0, 6.0), stream(100, 5.0, 6.0))
    assert broke is True
    assert out[0][0] == pytest.approx(5.0)  # nothing is interpolated across the gap


def test_short_stall_is_bridged() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 1.0))
    out, broke = r.push(stream(100, 2.0, 3.0), stream(100, 2.0, 3.0))
    assert broke is False
    assert out[0][0] == pytest.approx(1.04)


def test_reset_forgets_buffered_rows() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 0.5))
    r.reset()
    out, _ = r.push(stream(100, 0.0, 0.2), stream(100, 0.0, 0.2))
    assert out[0][0] == pytest.approx(0.0)


def test_rows_not_after_the_previous_row_are_ignored() -> None:
    r = Resampler(rate_hz=25, max_gap_s=3.0)
    r.push(stream(100, 0.0, 1.0), stream(100, 0.0, 1.0))
    out, broke = r.push([(0.5, 9.0, 9.0, 9.0)], [(0.5, 9.0, 9.0, 9.0)])
    assert (out, broke) == ([], False)


def test_rate_must_be_positive() -> None:
    with pytest.raises(ValueError):
        Resampler(rate_hz=0, max_gap_s=3.0)
