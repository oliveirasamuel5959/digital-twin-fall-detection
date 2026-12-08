"""Load a bench's raw files and the database rows written while it ran."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

CONTEXT_TABLES = ("device", "person", "fallalert")
# Predictions recovered at worker start-up belong to an earlier run.
RECOVERY_MARGIN_S = 60.0


@dataclass
class Bench:
    name: str
    probe: list[dict[str, Any]]
    resources: list[dict[str, str]]
    commit: str
    labels: list[dict[str, Any]]
    onset_offsets: list[float]
    orion: dict[str, Any]

    @property
    def start(self) -> float:
        return min(r["recv_ns"] for r in self.probe) / 1e9

    @property
    def end(self) -> float:
        return max(r["recv_ns"] for r in self.probe) / 1e9


def _lines(path: Path) -> list[str]:
    return [line for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def load_bench(folder: Path) -> Bench:
    probe = [json.loads(line) for line in _lines(folder / "probe.jsonl")]
    if not probe:
        raise SystemExit(f"{folder}/probe.jsonl is missing or empty: nothing was recorded")
    resources = folder / "resources.csv"
    orion = folder / "orion.json"
    commit = _lines(folder / "commit.txt")
    return Bench(
        name=folder.resolve().name,
        probe=sorted(probe, key=lambda r: r["recv_ns"]),
        resources=list(csv.DictReader(_lines(resources))) if resources.exists() else [],
        commit=commit[0] if commit else "unknown",
        labels=[json.loads(line) for line in _lines(folder / "labels.jsonl")],
        onset_offsets=[float(line) for line in _lines(folder / "onsets.txt")],
        orion=json.loads(orion.read_text()) if orion.exists() else {},
    )


def _plain(row: Any) -> dict[str, Any]:
    return {k: v.timestamp() if isinstance(v, datetime) else v for k, v in row._mapping.items()}


async def load_rows(database_url: str, start: float, end: float) -> dict[str, list[dict[str, Any]]]:
    window = {
        "start": datetime.fromtimestamp(start - 1, UTC),
        "end": datetime.fromtimestamp(end + 1, UTC),
        "since": datetime.fromtimestamp(start - RECOVERY_MARGIN_S, UTC),
    }
    queries = {
        "samples": "SELECT device_id, boot_id, seq, event_time, received_at FROM telemetry_sample "
        "WHERE received_at BETWEEN :start AND :end ORDER BY device_id, boot_id, seq",
        "predictions": "SELECT * FROM prediction WHERE created_at BETWEEN :start AND :end "
        "AND window_end_utc >= :since ORDER BY created_at",
        "outbox": "SELECT prediction_id, created_at, delivered_at FROM outbox_message "
        "WHERE created_at BETWEEN :start AND :end",
    }
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            rows = {
                name: [_plain(r) for r in await connection.execute(text(sql), window)]
                for name, sql in queries.items()
            }
            rows["context"] = []
            for table in CONTEXT_TABLES:
                exists = await connection.scalar(
                    text("SELECT to_regclass(:name) IS NOT NULL"),
                    {"name": f"falldetection.{table}"},
                )
                if not exists:
                    continue
                result = await connection.execute(
                    text(
                        f"SELECT entityid, recvtimets, attrmd FROM falldetection.{table} "
                        "WHERE recvtimets::bigint BETWEEN :start AND :end"
                    ),
                    {"start": int(start * 1000), "end": int(end * 1000)},
                )
                rows["context"] += [_plain(r) | {"table": table} for r in result]
    finally:
        await engine.dispose()
    return rows
