"""Percentile summaries, as reported for every latency and timing metric (spec/09)."""

from __future__ import annotations

from collections.abc import Iterable


def percentile(ordered: list[float], q: float) -> float:
    """Linear interpolation between the two nearest ranks (PostgreSQL's ``percentile_cont``)."""
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def summarize(values: Iterable[float]) -> dict[str, float] | None:
    ordered = sorted(values)
    if not ordered:
        return None
    return {
        "p50": percentile(ordered, 0.50),
        "p95": percentile(ordered, 0.95),
        "p99": percentile(ordered, 0.99),
        "max": ordered[-1],
        "mean": sum(ordered) / len(ordered),
        "n": len(ordered),
    }
