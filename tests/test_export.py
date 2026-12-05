import csv
import io
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from digitaltwin.export import load_boot, main, write_collector_csv
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.replay import build_replay
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

DEVICE = "phyphox-iphone-01"
BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
LATER_BOOT = UUID("22222222-3333-4444-5555-666666666666")
T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def record(seq: int, offset_s: float, accel_y: float = 9.81) -> TelemetrySampleRecord:
    return TelemetrySampleRecord(
        device_id=DEVICE,
        boot_id=BOOT,
        seq=seq,
        event_time=T0 + timedelta(seconds=offset_s),
        received_at=T0,
        accel_x=0.1,
        accel_y=accel_y,
        accel_z=-0.3,
        gyro_x=0.01,
        gyro_y=-0.02,
        gyro_z=0.03,
        schema_version=1,
    )


def sample(boot_id: UUID, seq: int, at: datetime) -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=DEVICE,
        boot_id=boot_id,
        seq=seq,
        ts_utc=at,
        accel=AxisVector(x=0.1, y=9.81, z=-0.3),
        gyro=AxisVector(x=0.01, y=-0.02, z=0.03),
    )


def test_csv_has_collector_header_and_one_row_per_sample():
    out = io.StringIO()

    count = write_collector_csv([record(0, 0.0), record(1, 0.02)], out)

    lines = out.getvalue().splitlines()
    assert count == 2
    assert lines[0] == "timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ"
    assert len(lines) == 3


def test_exported_csv_replays_with_same_values_and_spacing():
    out = io.StringIO()
    write_collector_csv([record(0, 0.0, 9.81), record(1, 0.02, 9.7), record(2, 1.25, 9.9)], out)
    out.seek(0)
    first_row = next(csv.DictReader(io.StringIO(out.getvalue())))
    assert float(first_row["timestamp"]) == T0.timestamp()

    items = build_replay(
        csv.DictReader(out), device_id="demo-esp32-01", boot_id=LATER_BOOT, start_utc=T0
    )

    assert [round(item.offset_s, 6) for item in items] == [0.0, 0.02, 1.25]
    assert [item.sample.accel.y for item in items] == [9.81, 9.7, 9.9]  # gravity kept
    assert items[0].sample.gyro.z == 0.03


async def test_load_boot_defaults_to_latest_boot_ordered_by_seq(session_factory):
    repo = SampleRepository(session_factory)
    for seq in (1, 0):  # inserted out of order on purpose
        await repo.insert(sample(BOOT, seq, T0 + timedelta(seconds=seq)))
    for seq in (0, 1, 2):
        await repo.insert(sample(LATER_BOOT, seq, T0 + timedelta(minutes=5, seconds=seq)))

    latest = await load_boot(session_factory, device_id=DEVICE, boot_id=None)
    earlier = await load_boot(session_factory, device_id=DEVICE, boot_id=BOOT)

    assert {r.boot_id for r in latest} == {LATER_BOOT}
    assert [r.seq for r in latest] == [0, 1, 2]
    assert [r.seq for r in earlier] == [0, 1]


async def test_load_boot_returns_empty_when_device_has_no_telemetry(session_factory):
    assert await load_boot(session_factory, device_id="unknown-device-01", boot_id=None) == []


def test_cli_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])

    assert exc.value.code == 0
    assert "collector" in capsys.readouterr().out


def test_cli_reports_missing_telemetry_and_writes_nothing(tmp_path, monkeypatch, capsys):
    async def no_records(*args, **kwargs):
        return []

    monkeypatch.setattr("digitaltwin.export._load", no_records)
    target = tmp_path / "x.csv"

    assert main([str(target)]) == 1

    assert "no telemetry stored" in capsys.readouterr().err
    assert not target.exists()
