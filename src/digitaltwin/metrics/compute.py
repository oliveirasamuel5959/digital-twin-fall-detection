"""Pure metric definitions of spec/09. Times are epoch seconds unless a name says otherwise."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime
from statistics import median
from typing import Any

Row = Mapping[str, Any]
RATE_BIN_S = 10.0
_UNITS = {"B": 1 / 1024**2, "KiB": 1 / 1024, "MiB": 1.0, "GiB": 1024.0}


def _streams(samples: Iterable[Row]) -> list[list[Row]]:
    streams: dict[tuple, list[Row]] = defaultdict(list)
    for row in samples:
        streams[row["device_id"], row["boot_id"]].append(row)
    return [sorted(rows, key=lambda r: r["seq"]) for rows in streams.values()]


def _payload(record: Row) -> dict[str, Any]:
    try:
        body = json.loads(record["payload"])
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def topic_kind(topic: str) -> str:
    return "attrs" if topic.startswith("/json/") else topic.rsplit("/", 1)[-1]


def messages(probe: Iterable[Row], kind: str | None = None) -> list[Row]:
    """MQTT messages of the run; retained replays from before it are left out."""
    return [
        r
        for r in probe
        if r["kind"] == "mqtt"
        and not r.get("retain")
        and (kind is None or topic_kind(r["topic"]) == kind)
    ]


def acquisition(samples: list[Row], probe: list[Row]) -> dict[str, Any]:
    intervals, bins, breaks = [], [], []
    gaps, span, expected = 0, 0.0, 0.0
    for stream in _streams(samples):
        times = [r["event_time"] for r in stream]
        steps = []
        for previous, current in zip(stream, stream[1:], strict=False):
            if current["seq"] - previous["seq"] == 1:
                steps.append(current["event_time"] - previous["event_time"])
            else:
                breaks.append(current["event_time"])
        intervals += [s * 1000 for s in steps]
        if steps:
            duration = times[-1] - times[0]
            gaps += len(stream) - 1
            span += duration
            expected += duration / median(steps) + 1
        counts: dict[int, int] = defaultdict(int)
        for t in times:
            counts[int((t - times[0]) // RATE_BIN_S)] += 1
        # The last bin of a stream is partial, so it would understate the rate.
        last = max(counts)
        bins += [(times[0] + i * RATE_BIN_S, n / RATE_BIN_S) for i, n in counts.items() if i < last]
        if last == 0 and steps:  # a stream shorter than one bin is rated over its own duration
            bins.append((times[0], (len(times) - 1) / (times[-1] - times[0])))

    seen: set[tuple] = set()
    duplicates, arrivals = 0, defaultdict(list)
    for record in messages(probe, "telemetry"):
        identity = (record["device_id"], _payload(record).get("boot_id"), record["seq"])
        duplicates += identity in seen
        seen.add(identity)
        arrivals[record["device_id"]].append(record["recv_ns"] / 1e6)
    jitter = [b - a for ms in arrivals.values() for a, b in zip(ms, ms[1:], strict=False)]

    return {
        "rate_hz": gaps / span if span else None,
        "rate_bins": sorted(bins),
        "intervals_ms": intervals,
        "arrival_ms": jitter,
        "breaks": len(breaks),
        "break_times": breaks,
        "duplicates": duplicates,
        "received_ratio": len(samples) / expected if expected else None,
    }


def active_duration(probe: list[Row]) -> float:
    """First to last telemetry message: the workload, without the idle time around it."""
    arrivals = [r["recv_ns"] for r in messages(probe, "telemetry")] or [r["recv_ns"] for r in probe]
    return max((max(arrivals) - min(arrivals)) / 1e9, 1e-9)


def topic_volume(probe: list[Row], duration_s: float) -> dict[str, dict[str, float]]:
    by_kind: dict[str, list[Row]] = defaultdict(list)
    for record in messages(probe):
        by_kind[topic_kind(record["topic"])].append(record)
    volume = {}
    for kind, records in by_kind.items():
        sizes = [r["bytes"] for r in records]
        # QoS 1 publish: fixed header 2, topic length 2 + topic, packet id 2; then PUBACK 4.
        overheads = [2 + 2 + len(r["topic"].encode()) + 2 + 4 for r in records]
        total = sum(sizes) + sum(overheads)
        volume[kind] = {
            "payload_p50": median(sizes),
            "payload_max": max(sizes),
            "overhead": median(overheads),
            "payload_share": sum(sizes) / total,
            "msg_per_s": len(records) / duration_s,
            "mb_per_hour": total * 3600 / duration_s / 1e6,
        }
    return volume


def alert_changes(probe: list[Row]) -> list[tuple[float, str]]:
    """When the screen showed a new fall alert, or one more prediction on the open one."""
    changes: list[tuple[float, str]] = []
    seen: dict[str, int] | None = None
    for record in probe:
        if record["kind"] != "sse":
            continue
        snapshot = _payload(record)
        alert = snapshot.get("alert")
        if seen is None:  # whatever was already open when recording began is not an arrival
            seen = {alert["id"]: alert["prediction_count"]} if alert else {}
        elif alert and alert["prediction_count"] > seen.get(alert["id"], 0):
            seen[alert["id"]] = alert["prediction_count"]
            changes.append((record["recv_ns"] / 1e9, snapshot.get("device_id")))
    return changes


def pipeline_latency(probe: list[Row], predictions: list[Row]) -> list[float]:
    """Screen arrival minus the window's last sample, for the predictions that change the screen."""
    pending = sorted((p for p in predictions if p["label"]), key=lambda p: p["created_at"])
    latencies = []
    for arrived, device in alert_changes(probe):
        ready = [p for p in pending if p["device_id"] == device and p["created_at"] <= arrived]
        if ready:
            latencies.append(arrived - ready[-1]["window_end_utc"])
            pending.remove(ready[-1])
    return latencies


def detection(
    changes: list[float], onsets: list[float], horizon_s: float, duration_s: float
) -> dict[str, Any]:
    """Score alert changes against real fall onsets; ``horizon_s`` is how long a fall may count."""
    onsets = sorted(onsets)
    explained: set[float] = set()
    falls = []
    for index, onset in enumerate(onsets):
        end = onset + horizon_s
        if index + 1 < len(onsets):
            end = min(end, onsets[index + 1])
        hits = [t for t in changes if onset <= t < end]
        explained.update(hits)
        falls.append((onset, min(hits) if hits else None))
    false_alerts, previous = 0, None
    for t in sorted(set(changes) - explained):
        false_alerts += previous is None or t - previous > horizon_s
        previous = t
    normal_hours = max(duration_s - len(onsets) * horizon_s, 0) / 3600
    latencies = [hit - onset for onset, hit in falls if hit is not None]
    return {
        "falls": falls,
        "recall": len(latencies) / len(onsets) if onsets else None,
        "latencies_s": latencies,
        "false_alerts": false_alerts,
        "false_alerts_per_hour": false_alerts / normal_hours if normal_hours else None,
    }


def _mib(text: str) -> float:
    number, unit = re.fullmatch(r"\s*([\d.]+)\s*([KMG]?i?B)\s*", text).groups()
    return float(number) * _UNITS[unit]


def resources(rows: Iterable[Row]) -> dict[str, dict[str, float]]:
    memory, cpu = defaultdict(list), defaultdict(list)
    for row in rows:
        memory[row["container"]].append(_mib(row["mem_usage"].split("/")[0]))
        cpu[row["container"]].append(float(row["cpu_percent"].rstrip("%")))
    return {
        name: {
            "mem_mean": sum(values) / len(values),
            "mem_max": max(values),
            "cpu_mean": sum(cpu[name]) / len(cpu[name]),
            "cpu_max": max(cpu[name]),
        }
        for name, values in memory.items()
    }


def context_lag(rows: Iterable[Row]) -> list[float]:
    """Cygnus receive time minus the newest IoT Agent TimeInstant in each notification.

    A notification also repeats unchanged attributes, which keep their older stamps.
    """
    newest: dict[tuple, float] = {}
    for row in rows:
        try:
            metadata = json.loads(row["attrmd"] or "[]")
        except ValueError:
            continue
        for item in metadata:
            if item.get("name") == "TimeInstant":
                key = (row["table"], row.get("entityid"), int(row["recvtimets"]))
                stamped = datetime.fromisoformat(item["value"]).timestamp()
                newest[key] = max(stamped, newest.get(key, stamped))
    return [key[2] / 1000 - stamped for key, stamped in newest.items()]


def notification_loss(orion: Row, rows: Iterable[Row]) -> dict[str, int]:
    """Notifications Orion sent during the run minus those Cygnus stored, per entity table."""
    stored: dict[str, set] = defaultdict(set)
    for row in rows:
        stored[row["table"]].add((row.get("entityid"), row["recvtimets"]))
    before = {s["id"]: s["notification"].get("timesSent", 0) for s in orion.get("before") or []}
    loss = {}
    for subscription in orion.get("after") or []:
        table = subscription["subject"]["entities"][0].get("type", "").lower()
        if not table:
            continue
        sent = subscription["notification"].get("timesSent", 0) - before.get(subscription["id"], 0)
        loss[table] = sent - len(stored[table])
    return loss
