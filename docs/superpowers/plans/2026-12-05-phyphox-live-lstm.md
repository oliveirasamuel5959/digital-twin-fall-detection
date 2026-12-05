# Phyphox Live LSTM Inference Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A fall performed with an iPhone worn at the waist shows up, live, as an LSTM fall prediction in Grafana, verified by a bench run against the CSV baseline.

**Architecture:** The live path already exists: `digitaltwin-phyphox` polls Phyphox `/get` and publishes canonical telemetry; the worker in real mode windows (600/100) and scores it with the LSTM (ADR 0001). This plan adds two small pieces of code — an outage rule in the producer (skip one `seq` after more than 3 s without a published sample, so the worker's existing gap rule breaks the window) and a `digitaltwin-export` command that writes a stored boot back out in the collector CSV format — then runs the bench protocol from spec/05 and records the results. The worker, windowing, schemas and detector do not change.

**Tech Stack:** Python 3, asyncio, aiomqtt, SQLAlchemy (async, asyncpg), pytest + pytest-asyncio (`asyncio_mode = "auto"`), uv, Docker Compose, PostgreSQL, Grafana.

**Spec:** [spec/05-phyphox-mqtt-source.md](../../../spec/05-phyphox-mqtt-source.md) — sections *Rate and timing* (outage), *Live LSTM inference*, *Bench protocol*, *Done when*.

---

## Decisions this plan relies on (settled 2026-12-05)

- Transport stays HTTP polling; it is how the validated CSVs were captured (`fall-anomaly-detection/src/app/collector.py`).
- Poll target stays 20 ms. The CSVs' median spacing is 16–21 ms but they stall for ~1 s every few seconds; we measure, we do not imitate the stalls.
- Acceleration is forwarded with gravity. The collector's `AccY − 9.81` is irrelevant to the model because each window is standardized per feature (recorded in ADR 0001).
- Real-time = first prediction ~600 samples after start, then one per 100 samples. No push alerts.
- Wear position: waist, as in the recordings.
- Outage threshold: **more than 3 s** of receive time between consecutive published samples.
- Fall times during the bench run are hand-logged in bench notes, never stored as labels.

## Assumptions (check while executing)

- A local PostgreSQL with the `digitaltwin_test` database is available for the DB-backed tests (`tests/conftest.py`, `TEST_DATABASE_URL`). Start it with `docker compose up -d postgres` if the DB tests error with a connection failure.
- `received_at` in the producer is wall-clock (`datetime.now(UTC)`). A clock step forward of more than 3 s would cause one spurious window break; that is harmless and accepted. A backward step gives a negative gap and never skips.
- An exported CSV lists samples only; it does not carry `seq`. Replaying it renumbers `seq` contiguously, so a replay bridges any outage gap. The offline script has no notion of `seq` either, so this does not affect the comparison.

## File structure

| File | Change | Responsibility |
|---|---|---|
| `src/digitaltwin/producers/phyphox.py` | modify | `TelemetryProducer` gains the outage rule |
| `tests/test_phyphox_producer.py` | modify | outage tests |
| `src/digitaltwin/export.py` | create | `write_collector_csv`, `load_boot`, `main` (CLI `digitaltwin-export`) |
| `tests/test_export.py` | create | CSV format, round trip through `build_replay`, boot loading |
| `pyproject.toml` | modify | `digitaltwin-export` script entry |
| `.gitignore` | modify | ignore `data/bench/` (exported bench recordings stay local) |
| `docs/phyphox.md`, `data_flow.md`, `README.md` | modify | outage rule, export, real mode with the phone |
| `docs/bench/phyphox-live-lstm-<run-date>.md` | create (Task 5) | bench notes and results |

---

### Task 1: Producer outage rule

**Files:**
- Modify: `src/digitaltwin/producers/phyphox.py` (constants near the top; `TelemetryProducer`, currently around lines 295–329)
- Test: `tests/test_phyphox_producer.py` (append after `test_failed_poll_does_not_consume_sequence`, around line 435)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_phyphox_producer.py` (it already imports `json`, `timedelta`, `TelemetryProducer` and defines `READING`, `RECEIVED_AT`, `_RecordingPublish`, `_no_sleep`):

```python
def _published_seqs(publish: _RecordingPublish) -> list[int]:
    return [json.loads(payload)["seq"] for _, payload in publish.attempts]


async def test_outage_longer_than_three_seconds_skips_one_sequence_number():
    publish = _RecordingPublish()
    producer = TelemetryProducer(device_id="phyphox-iphone-01", publish=publish, sleep=_no_sleep)

    await producer.handle(READING, RECEIVED_AT)
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=3.5))
    await producer.handle(READING, RECEIVED_AT + timedelta(seconds=3.52))

    # The skipped number is a sequence gap, so the worker starts a new gap-free run.
    assert _published_seqs(publish) == [0, 2, 3]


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
```

- [ ] **Step 2: Run the tests to verify the first one fails**

Run: `uv run pytest tests/test_phyphox_producer.py -k "outage or three_seconds or retried_sample" -v`
Expected: `test_outage_longer_than_three_seconds_skips_one_sequence_number` FAILS with `assert [0, 1, 2] == [0, 2, 3]`; the other two PASS (they pin current behaviour).

- [ ] **Step 3: Implement the rule**

In `src/digitaltwin/producers/phyphox.py`, next to the existing `PUBLISH_RETRY_DELAY_S` constant, add:

```python
# More than this much receive time between two published samples is an outage:
# the next sample skips one sequence number so no inference window spans it.
# The validated CSV recordings contain ~1–1.5 s stalls, which must not break windows.
OUTAGE_GAP_S = 3.0
```

Replace the `TelemetryProducer` class with:

```python
@dataclass
class TelemetryProducer:
    """Turns successful polls into canonical samples with a stable identity.

    One boot ID per process. ``seq`` advances only after the broker acknowledges
    the publish; a failed publish is retried with the identical sample. After an
    outage (more than ``outage_gap_s`` between published samples) one sequence
    number is skipped, so the gap is visible to windowing.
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
                    "no sample published for %.1fs; skipping seq %d to break the window",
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
```

- [ ] **Step 4: Run the whole producer suite**

Run: `uv run pytest tests/test_phyphox_producer.py -v`
Expected: all tests PASS, including the three new ones and the existing `test_failed_poll_does_not_consume_sequence`.

- [ ] **Step 5: Confirm the worker side already breaks windows on a seq gap**

Run: `uv run pytest tests/test_windowing.py -k "gap" -v`
Expected: `test_sequence_gap_starts_a_new_run_without_bridging` and `test_overlapping_windows_restart_alignment_after_a_gap` PASS. No worker change is needed.

- [ ] **Step 6: Update the docs that state the old rule**

In `docs/phyphox.md`, in the **Identity** bullet under *What the data means*, append:

```markdown
 After an outage — more than 3 s without a published sample — the next sample skips one `seq`, so no inference window joins motion from before and after it. Shorter stalls keep `seq` contiguous.
```

In `data_flow.md`, line 9, replace `advance sequence after acknowledgement.` with:

```markdown
advance sequence after acknowledgement; after more than 3 s without a published sample, skip one sequence number so windowing sees a gap.
```

- [ ] **Step 7: Lint and commit**

Run: `uv run ruff check src tests && uv run ruff format --check src tests`
Expected: no errors.

```bash
git add src/digitaltwin/producers/phyphox.py tests/test_phyphox_producer.py docs/phyphox.md data_flow.md
git commit -m "feat: break inference windows after a Phyphox outage"
```

---

### Task 2: Export contract

**Files:**
- Create: `src/digitaltwin/export.py`
- Modify: `pyproject.toml` (`[project.scripts]`), `.gitignore`

- [ ] **Step 1: Write the module with signatures only**

Create `src/digitaltwin/export.py`:

```python
"""Export one stored boot as a collector-format CSV (spec/05).

The output is what ``digitaltwin-replay`` and the offline ``fall-anomaly-detection``
script read: ``timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ`` with ``timestamp`` in
epoch seconds, acceleration in m/s² exactly as stored (gravity included) and angular
velocity in rad/s. Sequence numbers are not written, so a replay of the file
renumbers them and does not reproduce outage gaps.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TextIO
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from digitaltwin.models.sample import TelemetrySampleRecord


def write_collector_csv(records: Iterable[TelemetrySampleRecord], handle: TextIO) -> int:
    """Write the header and one row per record, in the given order; return the row count."""
    raise NotImplementedError


async def load_boot(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    device_id: str,
    boot_id: UUID | None,
) -> list[TelemetrySampleRecord]:
    """Return one boot's samples ordered by ``seq``.

    ``boot_id=None`` selects the device's most recent boot (latest ``event_time``).
    Returns an empty list when nothing is stored.
    """
    raise NotImplementedError


def main(argv: list[str] | None = None) -> int:
    """CLI ``digitaltwin-export OUT [--device-id ID] [--boot-id UUID]``."""
    raise NotImplementedError
```

- [ ] **Step 2: Register the script and ignore bench exports**

In `pyproject.toml`, under `[project.scripts]`, after the `digitaltwin-replay` line add:

```toml
digitaltwin-export = "digitaltwin.export:main"
```

At the end of `.gitignore` add:

```gitignore
# Exported bench recordings (real-person motion data; kept local)
data/bench/
```

- [ ] **Step 3: Verify it imports**

Run: `uv sync && uv run python -c "import digitaltwin.export as e; print(e.write_collector_csv, e.load_boot, e.main)"`
Expected: three function reprs, no error.

- [ ] **Step 4: Commit**

```bash
git add src/digitaltwin/export.py pyproject.toml .gitignore uv.lock
git commit -m "feat: add digitaltwin-export contract"
```

---

### Task 3: Export boundary tests

**Files:**
- Create: `tests/test_export.py`

- [ ] **Step 1: Write the tests**

```python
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
    write_collector_csv(
        [record(0, 0.0, 9.81), record(1, 0.02, 9.7), record(2, 1.25, 9.9)], out
    )
    out.seek(0)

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
```

- [ ] **Step 2: Run them to verify they fail for the right reason**

Run: `uv run pytest tests/test_export.py -v`
Expected: every test FAILS with `NotImplementedError` (if the DB tests instead fail to connect, start Postgres: `docker compose up -d postgres`, and rerun).

- [ ] **Step 3: Commit**

```bash
git add tests/test_export.py
git commit -m "test: specify digitaltwin-export behaviour"
```

---

### Task 4: Export implementation

**Files:**
- Modify: `src/digitaltwin/export.py`

- [ ] **Step 1: Implement the three functions**

Replace the body of `src/digitaltwin/export.py` below the docstring with:

```python
from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import TextIO
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from digitaltwin.config import Settings
from digitaltwin.models.sample import TelemetrySampleRecord
from digitaltwin.replay import COLUMNS


def write_collector_csv(records: Iterable[TelemetrySampleRecord], handle: TextIO) -> int:
    """Write the header and one row per record, in the given order; return the row count."""
    writer = csv.writer(handle)
    writer.writerow(COLUMNS)
    count = 0
    for r in records:
        writer.writerow(
            [
                f"{r.event_time.timestamp():.6f}",
                repr(r.accel_x),
                repr(r.accel_y),
                repr(r.accel_z),
                repr(r.gyro_x),
                repr(r.gyro_y),
                repr(r.gyro_z),
            ]
        )
        count += 1
    return count


async def load_boot(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    device_id: str,
    boot_id: UUID | None,
) -> list[TelemetrySampleRecord]:
    """Return one boot's samples ordered by ``seq``.

    ``boot_id=None`` selects the device's most recent boot (latest ``event_time``).
    Returns an empty list when nothing is stored.
    """
    async with session_factory() as session:
        if boot_id is None:
            boot_id = await session.scalar(
                select(TelemetrySampleRecord.boot_id)
                .where(TelemetrySampleRecord.device_id == device_id)
                .order_by(TelemetrySampleRecord.event_time.desc())
                .limit(1)
            )
            if boot_id is None:
                return []
        result = await session.scalars(
            select(TelemetrySampleRecord)
            .where(
                TelemetrySampleRecord.device_id == device_id,
                TelemetrySampleRecord.boot_id == boot_id,
            )
            .order_by(TelemetrySampleRecord.seq)
        )
        return list(result)


async def _load(
    database_url: str, device_id: str, boot_id: UUID | None
) -> list[TelemetrySampleRecord]:
    engine = create_async_engine(database_url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        return await load_boot(factory, device_id=device_id, boot_id=boot_id)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    """CLI ``digitaltwin-export OUT [--device-id ID] [--boot-id UUID]``."""
    parser = argparse.ArgumentParser(
        prog="digitaltwin-export",
        description=(
            "Write one stored boot as a collector-format CSV "
            "(timestamp,AccX,AccY,AccZ,GyroX,GyroY,GyroZ)."
        ),
    )
    parser.add_argument("out", type=Path, help="CSV file to write")
    parser.add_argument("--device-id", default="phyphox-iphone-01")
    parser.add_argument(
        "--boot-id", type=UUID, default=None, help="default: the device's most recent boot"
    )
    args = parser.parse_args(argv)

    records = asyncio.run(_load(Settings().database_url, args.device_id, args.boot_id))
    if not records:
        print(f"no telemetry stored for {args.device_id}", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as handle:
        count = write_collector_csv(records, handle)
    print(f"wrote {count} samples of boot {records[0].boot_id} to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Keep the module docstring from Task 2 above the imports.

- [ ] **Step 2: Run the export tests**

Run: `uv run pytest tests/test_export.py -v`
Expected: 5 PASS.

- [ ] **Step 3: Run the full suite and lint**

Run: `uv run pytest && uv run ruff check src tests && uv run ruff format --check src tests`
Expected: all tests PASS, no lint errors.

- [ ] **Step 4: Smoke-test against the dev database with a replayed CSV**

With the stack up (README *Run the full pipeline*), replay a recording and export it back:

```bash
set -a; . ./.env; set +a
uv run digitaltwin-replay --speed 10 ../fall-anomaly-detection/sensor_output/sensor_data_fall_2.csv
uv run digitaltwin-export --device-id demo-esp32-01 data/bench/roundtrip-fall_2.csv
python3 -c "
import csv
a=list(csv.DictReader(open('../fall-anomaly-detection/sensor_output/sensor_data_fall_2.csv')))
b=list(csv.DictReader(open('data/bench/roundtrip-fall_2.csv')))
print(len(a), len(b), all(abs(float(x['AccY'])-float(y['AccY']))<1e-9 for x,y in zip(a,b)))"
```

Expected: `wrote 912 samples ...`, then `912 912 True`.

- [ ] **Step 5: Commit**

```bash
git add src/digitaltwin/export.py
git commit -m "feat: export a stored boot as a collector CSV"
```

---

### Task 5: Docs for the live phone path

**Files:**
- Modify: `docs/phyphox.md`, `README.md`

- [ ] **Step 1: `docs/phyphox.md`**

1. In *Inspect the results*, replace the sentence `Predictions are demo-model outputs, not confirmed falls.` with:
   `Predictions come from whichever detector the worker runs — the demo detector by default, the LSTM in real mode (README, *Real mode*). Either way they are model outputs, not confirmed falls.`
2. Add a section before *Troubleshooting*:

````markdown
## Live LSTM inference

Switch the worker to real mode (README, *Real mode: the LSTM detector*), wait for `subscribed to ...` in its logs, then start the producer. Wear the phone **at the waist**, as in the recordings the model was validated on.

- The first prediction appears about 600 samples after the producer starts (roughly 12–23 s), then one every 100 samples (roughly 2–4 s).
- After more than 3 s without a published sample the producer skips one `seq`, and the worker starts fresh windows; the first prediction after an outage again needs 600 samples.

Export a run to compare it with the offline script or replay it later (exports stay in the git-ignored `data/bench/`):

```bash
uv run digitaltwin-export data/bench/<name>.csv                 # most recent boot of phyphox-iphone-01
uv run digitaltwin-export --boot-id <uuid> data/bench/<name>.csv
```
````

- [ ] **Step 2: `README.md`**

In *Real mode: the LSTM detector*, at the end of step *3. Send telemetry*, add:

```markdown
To send live phone data instead, run the Phyphox producer ([docs/phyphox.md](docs/phyphox.md#live-lstm-inference)). `uv run digitaltwin-export <file.csv>` writes a stored boot back out in the same CSV format.
```

Also fix the stale note on README line 5 (`Only a **demo detector** exists today; the real model is not in the repository`) to:

```markdown
> Predictions are model outputs, not confirmed falls. The worker runs a demo detector by default and the trained LSTM in real mode; the model file itself lives in the `fall-anomaly-detection` repository (see [Real mode](#real-mode-the-lstm-detector)).
```

- [ ] **Step 3: Commit**

```bash
git add docs/phyphox.md README.md
git commit -m "docs: describe live LSTM inference from the phone"
```

---

### Task 6: Bench run (manual, with the iPhone)

This task is done by the operator with the phone. An agent prepares the notes file and runs the queries; it does not invent results.

**Files:**
- Create: `docs/bench/phyphox-live-lstm-<run-date>.md`

- [ ] **Step 1: Create the bench notes from this template**

```markdown
# Bench run: Phyphox live LSTM — <run-date>

Spec: spec/05 *Bench protocol* and *Done when*.

## Setup
- iPhone model / iOS version:
- Phyphox version / experiment name:
- Buffer names confirmed (accX..gyroZ): yes/no
- Wear position: waist — orientation (screen facing / top pointing):
- Network (Wi-Fi / hotspot):
- Worker: real mode, model lstm-base-w600-e19
- Producer: host (`uv run digitaltwin-phyphox`)

## Boots
| Step | boot_id | start (UTC) | end (UTC) |
|---|---|---|---|

## Fall log (operator, wall clock UTC, ±1 s)
| # | fall start | notes |
|---|---|---|

## Results
| Measure | Live | CSV baseline |
|---|---|---|
| Achieved rate (Hz) | | 26–29 mean, 47–62 median |
| Time one window covers (s) | | ~22 |
| Time to first prediction (s) | | n/a |
| Prediction interval (s) | | |
| Gravity axis at rest / |a| | | AccY |
| Seq gaps (outages) | | n/a |
| Falls detected (of 5) / latency | | |
| Fall predictions per minute, normal activity | | replay of sensor_data_normal.csv |

## Offline comparison
## Screen lock / restart observations
## Verdict against spec/05 *Done when*
```

- [ ] **Step 2: Start the stack in real mode and the producer on the host**

Follow README *Run the full pipeline* and *Real mode* steps 1–2; wait for `subscribed to fall/v1/devices/+/telemetry`. Then follow `docs/phyphox.md` sections 1–3 and run `uv run digitaltwin-phyphox` on the host. Record the startup `boot_id`.

- [ ] **Step 3: Protocol step 1 — at rest, 60 s**

Phone lying still. Then run the two queries in `docs/phyphox.md` *Inspect the results* and record: achieved rate from the producer's 10 s log lines, `g_estimate`, and the axis carrying gravity:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
  SELECT avg(accel_x), avg(accel_y), avg(accel_z) FROM (
    SELECT * FROM telemetry_sample WHERE device_id = '\''phyphox-iphone-01'\''
    ORDER BY event_time DESC LIMIT 200) recent;"'
```

Expected: |a| ≈ 9.81; one axis near ±9.81.

- [ ] **Step 4: Protocol steps 2–3 — normal activity 2 min, then 5 falls**

Phone at the waist. Walk, sit, stand for 2 min; note start/end UTC. Then 5 falls onto a mattress ≥ 30 s apart, ~5 s still after each; write each fall's start time in the fall log as it happens. Watch Grafana (device `phyphox-iphone-01`, last 15 min).

- [ ] **Step 5: Protocol step 4 — restart and screen lock**

Stop and restart the producer; record the new `boot_id`. Lock the screen for 20 s, unlock; record what the producer logs (failures, outage skip) and whether polling resumes.

- [ ] **Step 6: Measure from the database**

Open a SQL shell with `docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'` and run, per boot (replace `<boot>`):

```sql
SELECT count(*) AS samples,
       extract(epoch FROM max(event_time) - min(event_time)) AS seconds,
       count(*) / nullif(extract(epoch FROM max(event_time) - min(event_time)), 0) AS hz
FROM telemetry_sample WHERE boot_id = '<boot>';
```

Sequence gaps (outage skips):

```sql
SELECT seq, step FROM (
  SELECT seq, seq - lag(seq) OVER (ORDER BY seq) AS step
  FROM telemetry_sample WHERE boot_id = '<boot>') s
WHERE step > 1;
```

Predictions for the boot (time one window covers, interval, first prediction latency, fall labels):

```sql
SELECT window_start_seq, window_start_utc, window_end_utc,
       extract(epoch FROM window_end_utc - window_start_utc) AS window_s,
       score, label, created_at
FROM prediction
WHERE boot_id = '<boot>' AND mode = 'real'
ORDER BY window_start_seq;

SELECT extract(epoch FROM min(p.created_at) - min(t.event_time)) AS first_prediction_s
FROM prediction p JOIN telemetry_sample t ON t.boot_id = p.boot_id
WHERE p.boot_id = '<boot>' AND p.mode = 'real';
```

A fall counts as detected when some `label = true` window covers `[fall start, fall start + 2 s]` (2 s = fall plus impact, an assumption written in the notes) and that window is the first or second such window (one stride of slack). Latency = its `created_at` − (fall start + 2 s).

- [ ] **Step 7: CSV baseline for false falls**

Replay the normal recording through the same real-mode worker and count fall predictions per minute:

```bash
set -a; . ./.env; set +a
uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_normal.csv
```

```sql
SELECT count(*) FILTER (WHERE label) AS falls,
       extract(epoch FROM max(window_end_utc) - min(window_start_utc)) / 60 AS minutes
FROM prediction WHERE boot_id = '<replay boot>' AND mode = 'real';
```

Do the same for the live normal-activity interval (filter `window_start_utc` between its start/end). Live falls/min must be ≤ replay falls/min.

- [ ] **Step 8: Offline comparison**

```bash
uv run digitaltwin-export --boot-id <fall boot> data/bench/<run-date>-falls.csv
cp data/bench/<run-date>-falls.csv ../fall-anomaly-detection/sensor_output/
```

In `../fall-anomaly-detection/src/app/inference.py` line 44, point `load_data` at the copied file **temporarily**, run `make run-inference` there, record where its fall regions are relative to the live ones, then restore the file: `git -C ../fall-anomaly-detection checkout -- src/app/inference.py` and delete the copied CSV. Do not commit anything in that repository.

- [ ] **Step 9: Compose check**

Stop the host producer; run `docker compose --profile phyphox up -d phyphox-producer` and `docker compose logs -f phyphox-producer`. Record whether it reaches the phone and the achieved rate.

- [ ] **Step 10: Fill in the verdict and commit the notes only**

Complete *Results*, *Offline comparison*, *Screen lock / restart* and *Verdict*. Exported CSVs stay in `data/bench/` (git-ignored).

```bash
git add docs/bench/phyphox-live-lstm-<run-date>.md
git commit -m "docs: record Phyphox live LSTM bench run"
```

---

### Task 7: Close out

**Files:**
- Modify: `spec/05-phyphox-mqtt-source.md`, `docs/phyphox.md`

- [ ] **Step 1: Only if the verdict passes every *Done when* item**

- In `docs/phyphox.md`, replace the **Status** callout with: `> **Status:** verified on a real iPhone on <run-date> — see [the bench notes](bench/phyphox-live-lstm-<run-date>.md).` and replace the *Verify on a real iPhone* section body with a link to the same notes.
- In spec/05, rename `### iPhone bench checks (pending until verified on a device)` to `### iPhone bench checks (verified <run-date>, see docs/bench/)`.

If any item fails, leave both as pending and write in the bench notes which item failed and the measured value; that becomes the input to the next planning session (likely candidates: resampling, the saved training scaler — ADR 0001 *Future work*).

- [ ] **Step 2: Commit**

```bash
git add spec/05-phyphox-mqtt-source.md docs/phyphox.md
git commit -m "docs: mark Phyphox live source as bench-verified"
```
