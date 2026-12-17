"""``digitaltwin-metrics-report``: bench folders plus PostgreSQL to summary, CSV and plots.

One folder reports one run. Several folders (the repetitions of a scenario, or scenarios to
compare) give each metric's median across them and side-by-side plots (spec/09).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from digitaltwin.config import Settings
from digitaltwin.metrics import compute
from digitaltwin.metrics.data import Bench, load_bench, load_rows
from digitaltwin.metrics.stats import summarize

STATS = ("p50", "p95", "p99", "max", "mean", "n")
FIELDS = ("name", "unit", "value", *STATS, "target", "result")
BIASES = (
    "`ts_utc` is sensor time anchored to the host clock at the producer's first poll; the anchor's "
    "network delay shifts every hop that starts at `event_time` or `window_end_utc`.",
    "`received_at` is database insert time, not MQTT arrival time.",
    "The producer resamples onto a fixed grid, so sensor-time intervals are narrow by "
    "construction.",
    "Live fall onsets come from a key press (about 0.5 s).",
    "Pipeline latency is measured on fall predictions only: the others do not change the screen.",
    "The first prediction of each run is discarded as model warm-up.",
)
TARGET_ROWS_PER_HOUR = 5000


def metric(name, unit, values=None, *, value=None, target="", passes=None) -> dict[str, Any]:
    row: dict[str, Any] = {"name": name, "unit": unit, "value": value, "target": target}
    stats = summarize(values) if values is not None else None
    row.update(stats or dict.fromkeys(STATS))
    measured = row if stats else value
    if passes is None or measured is None:
        row["result"] = ""
    else:
        row["result"] = "pass" if passes(measured) else "fail"
    return row


def _onsets(bench: Bench, samples: list[dict]) -> list[float]:
    """Real fall onsets: key presses, else simulator labels, else offsets noted for a replay."""
    markers = [r["recv_ns"] / 1e9 for r in bench.probe if r["kind"] == "marker"]
    if markers:
        return markers
    by_seq = {s["seq"]: s["event_time"] for s in samples}
    if bench.labels:
        return [
            by_seq[w["start_seq"]]
            for w in bench.labels
            if w["label"] and w["start_seq"] in by_seq
        ]
    if bench.onset_offsets and samples:
        first = min(s["event_time"] for s in samples)
        return [first + offset for offset in bench.onset_offsets]
    return []


def _ngsi(orion_url: str, attrs_payload: float) -> dict[str, float] | None:
    sizes = {}
    for form, query in (("normalized", ""), ("keyvalues", "?options=keyValues")):
        request = urllib.request.Request(
            f"{orion_url}/v2/entities{query}",
            headers={"Fiware-Service": "falldetection", "Fiware-ServicePath": "/"},
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                entities = json.load(response)
        except (OSError, ValueError):
            return None
        if not entities:
            return None
        sizes[f"{form}_bytes"] = median(len(json.dumps(e).encode()) for e in entities)
    return sizes | {"amplification": sizes["normalized_bytes"] / attrs_payload}


def analyse(bench: Bench, rows: dict[str, list[dict]], orion_url: str | None) -> dict[str, Any]:
    samples, predictions = rows["samples"], rows["predictions"]
    duration = compute.active_duration(bench.probe)
    warm = predictions[1:]  # the first call compiles the model
    by_id = {str(p["prediction_id"]): p for p in predictions}
    acquisition = compute.acquisition(samples, bench.probe)
    volume = compute.topic_volume(bench.probe, duration)
    arrivals = compute.messages(bench.probe, "inference")
    lag = compute.context_lag(rows["context"])

    hops = {
        "sensor to insert": [(s["received_at"] - s["event_time"]) * 1000 for s in samples],
        "window close to prediction": [
            (p["created_at"] - p["window_end_utc"]) * 1000 for p in warm
        ],
        "outbox delay": [
            (o["delivered_at"] - o["created_at"]) * 1000
            for o in rows["outbox"]
            if o["delivered_at"]
        ],
        "prediction to probe (MQTT)": [
            (r["recv_ns"] / 1e9 - by_id[r["prediction_id"]]["created_at"]) * 1000
            for r in arrivals
            if r["prediction_id"] in by_id
        ],
        "pipeline latency": [
            v * 1000 for v in compute.pipeline_latency(bench.probe, warm)
        ],
        "context to Cygnus": [v * 1000 for v in lag],
    }

    inference_by_mode: dict[str, list[float]] = defaultdict(list)
    for p in warm:
        if p.get("inference_ms") is not None:
            inference_by_mode[p["mode"]].append(p["inference_ms"])
    inference = [v for values in inference_by_mode.values() for v in values]

    spans = [p["window_end_utc"] - p["window_start_utc"] for p in predictions]
    gaps = [b["created_at"] - a["created_at"] for a, b in zip(warm, warm[1:], strict=False)]
    window_s = median(spans) if spans else 0.0
    stride_s = median(gaps) if gaps else window_s
    target_s = window_s + stride_s
    changes = [t for t, _ in compute.alert_changes(bench.probe)]
    onsets = _onsets(bench, samples)
    # S4 is all normal activity, so it is scored even though it has no onset.
    scored = bool(onsets) or "-s4" in bench.name
    detection = compute.detection(changes, onsets, target_s + 2, duration) if scored else None

    rows_per_hour: dict[str, float] = defaultdict(float)
    for row in rows["context"]:
        rows_per_hour[row["table"]] += 3600 / duration
    ngsi = (
        _ngsi(orion_url, volume["attrs"]["payload_p50"])
        if orion_url and "attrs" in volume
        else None
    )
    resources = compute.resources(bench.resources)

    metrics = [
        metric(
            "Achieved sample rate",
            "Hz",
            value=acquisition["rate_hz"] and round(acquisition["rate_hz"], 2),
            target=">= 24",
            passes=lambda v: v >= 24,
        ),
        metric("Inter-sample interval", "ms", acquisition["intervals_ms"]),
        metric("Arrival interval", "ms", acquisition["arrival_ms"]),
        metric("Breaks", "count", value=acquisition["breaks"]),
        metric("Duplicate telemetry", "count", value=acquisition["duplicates"]),
        metric("Received / expected", "ratio", value=acquisition["received_ratio"]),
    ]
    for kind, cost in volume.items():
        for key, unit in (
            ("payload_p50", "B"),
            ("payload_max", "B"),
            ("overhead", "B"),
            ("payload_share", "ratio"),
            ("msg_per_s", "msg/s"),
            ("mb_per_hour", "MB/h"),
        ):
            metrics.append(metric(f"{kind} {key}", unit, value=cost[key]))
    for hop, values in hops.items():
        if hop == "pipeline latency":
            metrics.append(
                metric(hop, "ms", values, target="p95 < 500", passes=lambda s: s["p95"] < 500)
            )
        else:
            metrics.append(metric(hop, "ms", values))
    real = "real" in inference_by_mode
    metrics += [
        metric(
            "Inference time",
            "ms",
            inference,
            target="p95 < 100" if real else "",
            passes=(lambda s: s["p95"] < 100) if real else None,
        ),
        metric("Throughput", "windows/s", value=len(predictions) / duration),
        metric("Prediction interval", "s", gaps),
    ]
    if predictions and samples:
        first = min(s["event_time"] for s in samples)
        metrics.append(
            metric("Time to first prediction", "s", value=predictions[0]["created_at"] - first)
        )
    if detection:
        metrics += [
            metric("Fall recall", "ratio", value=detection["recall"]),
            metric("False alerts", "alerts/h", value=detection["false_alerts_per_hour"]),
            metric(
                "Detection latency",
                "s",
                detection["latencies_s"],
                target=f"max <= {target_s:.0f}",
                passes=lambda s: s["max"] <= target_s,
            ),
        ]
    for table, per_hour in rows_per_hour.items():
        metrics.append(metric(f"Cygnus {table} rows", "rows/h", value=per_hour))
    if rows_per_hour:
        metrics.append(
            metric(
                "Cygnus rows total",
                "rows/h",
                value=sum(rows_per_hour.values()),
                target=f"<= {TARGET_ROWS_PER_HOUR}",
                passes=lambda v: v <= TARGET_ROWS_PER_HOUR,
            )
        )
    if bench.orion:
        for table, lost in compute.notification_loss(bench.orion, rows["context"]).items():
            metrics.append(
                metric(
                    f"{table} notifications lost",
                    "count",
                    value=lost,
                    target="0",
                    passes=lambda v: v <= 0,
                )
            )
    if ngsi:
        metrics.append(metric("NGSI amplification", "x", value=ngsi["amplification"]))
    for container, use in resources.items():
        metrics.append(metric(f"{container} memory", "MiB", value=use["mem_mean"]))
        metrics.append(metric(f"{container} CPU", "%", value=use["cpu_mean"]))
    if resources:
        total = sum(use["mem_mean"] for use in resources.values())
        metrics.append(metric("Total memory", "MiB", value=total))

    return {
        "name": bench.name,
        "commit": bench.commit,
        "models": sorted({f"{p['mode']} ({p['model_version']})" for p in predictions}),
        "duration_s": duration,
        "metrics": metrics,
        "acquisition": acquisition,
        "volume": volume,
        "ngsi": ngsi,
        "hops": hops,
        "inference_by_mode": dict(inference_by_mode),
        "scores": [(p["window_end_utc"], p["score"], p["label"]) for p in predictions],
        "detection": detection,
        "detection_target_s": target_s,
        "alerts": changes,
        "rows_per_hour": dict(rows_per_hour),
        "resources": resources,
    }


def combine(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each metric's median across runs; N is summed and any failing run fails it."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    for run in runs:
        for row in run["metrics"]:
            grouped[row["name"]].append(row)
    combined = []
    for rows in grouped.values():
        row = dict(rows[0])
        for key in ("value", *STATS):
            values = [r[key] for r in rows if r[key] is not None]
            row[key] = None if not values else sum(values) if key == "n" else median(values)
        results = {r["result"] for r in rows}
        row["result"] = "fail" if "fail" in results else "pass" if "pass" in results else ""
        combined.append(row)
    return combined


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.3g}" if abs(value) < 100 else f"{value:,.0f}"
    return str(value)


def _summary(runs: list[dict], metrics: list[dict], plots: list[str]) -> str:
    lines = ["# Metrics report", "", "## Runs", "", "| Run | Commit | Detector | Duration (s) |"]
    lines.append("| --- | --- | --- | --- |")
    lines += [
        f"| {r['name']} | {r['commit']} | {', '.join(r['models']) or 'no predictions'} "
        f"| {r['duration_s']:.0f} |"
        for r in runs
    ]
    lines += ["", "## Resultados medidos", ""]
    if len(runs) > 1:
        lines += [f"Median across {len(runs)} runs; N is the total.", ""]
    lines.append("| " + " | ".join(FIELDS) + " |")
    lines.append("|" + " --- |" * len(FIELDS))
    lines += ["| " + " | ".join(_cell(m[f]) for f in FIELDS) + " |" for m in metrics]
    lines += ["", "An empty cell means the run produced no data for it.", "", "## Plots", ""]
    lines += [f"![{p}]({p}.png)" for p in plots]
    lines += ["", "## Known biases", ""] + [f"- {b}" for b in BIASES]
    return "\n".join(lines) + "\n"


async def build_report(
    folders: list[Path], out: Path, database_url: str, orion_url: str | None
) -> None:
    from digitaltwin.metrics.plots import write_plots

    runs = []
    for folder in folders:
        bench = load_bench(folder)
        rows = await load_rows(database_url, bench.start, bench.end)
        runs.append(analyse(bench, rows, orion_url))
    out.mkdir(parents=True, exist_ok=True)
    metrics = combine(runs)
    caption = (
        f"{', '.join(r['name'] for r in runs)} | commit "
        f"{', '.join(sorted({r['commit'] for r in runs}))}"
    )
    plots = write_plots(runs, out, caption)
    with (out / "metrics.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(metrics)
    (out / "summary.md").write_text(_summary(runs, metrics, plots))


def main(argv: list[str] | None = None) -> int:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Build the metrics report (spec/09).")
    parser.add_argument("benches", nargs="+", type=Path, help="folders under data/bench/")
    parser.add_argument(
        "--out",
        type=Path,
        help="default: docs/bench/<name>, without -r<n> when several runs are combined",
    )
    parser.add_argument("--orion-url", default=settings.orion_url)
    args = parser.parse_args(argv)
    name = args.benches[0].resolve().name
    if len(args.benches) > 1:
        name = re.sub(r"-r\d+$", "", name)
    out = args.out or Path("docs/bench") / name
    asyncio.run(build_report(args.benches, out, settings.database_url, args.orion_url))
    print(f"wrote {out}/summary.md", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
