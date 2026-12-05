from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from digitaltwin.replay import build_replay

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
START = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def row(timestamp: float, value: float) -> dict[str, str]:
    return {
        "timestamp": str(timestamp),
        "AccX": str(value),
        "AccY": "-9.8",
        "AccZ": "0.5",
        "GyroX": "0.1",
        "GyroY": "0.2",
        "GyroZ": "0.3",
    }


def test_rows_become_sequenced_samples_restamped_from_start():
    items = build_replay(
        [row(1778958562.0, 1.0), row(1778958562.04, 2.0)],
        device_id="demo-esp32-01",
        boot_id=BOOT,
        start_utc=START,
    )

    assert [item.sample.seq for item in items] == [0, 1]
    assert [item.offset_s for item in items] == pytest.approx([0.0, 0.04])
    assert items[1].sample.ts_utc == START + timedelta(seconds=items[1].offset_s)
    assert items[1].sample.accel.x == 2.0
    assert (items[0].sample.gyro.x, items[0].sample.gyro.z) == (0.1, 0.3)
    assert {item.sample.boot_id for item in items} == {BOOT}


def test_missing_columns_are_rejected():
    bad = row(1.0, 1.0)
    del bad["GyroZ"]

    with pytest.raises(ValueError, match="GyroZ"):
        build_replay([bad], device_id="demo-esp32-01", boot_id=BOOT, start_utc=START)
