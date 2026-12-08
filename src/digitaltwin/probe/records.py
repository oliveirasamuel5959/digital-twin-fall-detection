"""One JSONL record per observed event. ``recv_ns`` is host wall-clock time (``time.time_ns``)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from typing import Any


def _decode(payload: bytes | str) -> tuple[str, dict[str, Any]]:
    text = payload.decode(errors="replace") if isinstance(payload, bytes) else payload
    try:
        body = json.loads(text)
    except ValueError:
        body = {}
    return text, body if isinstance(body, dict) else {}


def _record(
    kind: str, topic: str | None, payload: bytes | str, recv_ns: int
) -> dict[str, Any]:
    text, body = _decode(payload)
    return {
        "kind": kind,
        "recv_ns": recv_ns,
        "topic": topic,
        "bytes": len(payload if isinstance(payload, bytes) else payload.encode()),
        "device_id": body.get("device_id"),
        "seq": body.get("seq"),
        "window_end_utc": body.get("window_end_utc"),
        "prediction_id": body.get("prediction_id"),
        "payload": text,
    }


def mqtt_record(topic: str, payload: bytes, recv_ns: int, retain: bool = False) -> dict[str, Any]:
    record = _record("mqtt", topic, payload, recv_ns)
    if retain:
        record["retain"] = True  # an old message replayed on subscribe, not traffic of this run
    return record


def sse_record(data: str, recv_ns: int) -> dict[str, Any]:
    return _record("sse", None, data, recv_ns)


def sse_data(lines: Iterable[bytes]) -> Iterator[str]:
    """The ``data:`` payloads of a Server-Sent Events stream."""
    for line in lines:
        if line.startswith(b"data:"):
            yield line[5:].strip().decode()


def marker_record(recv_ns: int) -> dict[str, Any]:
    return {"kind": "marker", "label": "fall_onset", "recv_ns": recv_ns}
