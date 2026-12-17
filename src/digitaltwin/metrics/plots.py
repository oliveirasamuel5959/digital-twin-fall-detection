"""Plots P1–P11 of spec/09. Each is written only when its data exists."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

Runs = list[dict[str, Any]]


def _time(t: float) -> datetime:
    return datetime.fromtimestamp(t, UTC)


def _save(figure: plt.Figure, out: Path, name: str, caption: str) -> None:
    figure.text(0.01, 0.005, caption, fontsize=7, color="0.4")
    figure.tight_layout(rect=(0, 0.03, 1, 1))
    figure.savefig(out / f"{name}.png", dpi=150)
    plt.close(figure)


def _pooled(runs: Runs, hop: str) -> list[float]:
    return [v for run in runs for v in run["hops"].get(hop, [])]


def p1_rate(runs: Runs) -> plt.Figure | None:
    acquisition = runs[0]["acquisition"]
    if not acquisition["rate_bins"]:
        return None
    figure, axis = plt.subplots(figsize=(9, 3.5))
    times, rates = zip(*acquisition["rate_bins"], strict=True)
    axis.plot([_time(t) for t in times], rates, marker=".")
    axis.axhline(24, color="tab:red", linestyle="--", label="target 24 Hz")
    for t in acquisition["break_times"]:
        axis.axvline(_time(t), color="tab:orange", alpha=0.5)
    axis.set(title="Sample rate per 10 s bin", xlabel="time (UTC)", ylabel="Hz", ylim=0)
    axis.legend()
    return figure


def p2_intervals(runs: Runs) -> plt.Figure | None:
    grid = [v for r in runs for v in r["acquisition"]["intervals_ms"]]
    wire = [v for r in runs for v in r["acquisition"]["arrival_ms"]]
    if not grid and not wire:
        return None
    figure, axes = plt.subplots(1, 2, figsize=(9, 3.5))
    for axis, values, title in zip(
        axes, (grid, wire), ("Sensor-time interval", "Arrival interval"), strict=True
    ):
        axis.hist(values, bins=40)
        axis.set(title=title, xlabel="ms", ylabel="samples", yscale="log")
    return figure


def p3_bytes(runs: Runs) -> plt.Figure | None:
    volume = runs[0]["volume"]
    if not volume:
        return None
    figure, axis = plt.subplots(figsize=(8, 4))
    kinds = list(volume)
    payload = [volume[k]["payload_p50"] for k in kinds]
    axis.bar(kinds, payload, label="payload (median)")
    axis.bar(kinds, [volume[k]["overhead"] for k in kinds], bottom=payload, label="MQTT overhead")
    if runs[0]["ngsi"]:
        axis.bar(["NGSI entity"], [runs[0]["ngsi"]["normalized_bytes"]], label="NGSI normalized")
    axis.set(title="Cost of one message", ylabel="bytes")
    axis.legend()
    return figure


def p4_volume(runs: Runs) -> plt.Figure | None:
    volume = runs[0]["volume"]
    if not volume:
        return None
    figure, axis = plt.subplots(figsize=(8, 4))
    axis.bar(list(volume), [v["mb_per_hour"] for v in volume.values()])
    axis.set(title="Traffic per topic", ylabel="MB per hour")
    return figure


def p5_latency_ecdf(runs: Runs) -> plt.Figure | None:
    hops = {h: sorted(_pooled(runs, h)) for h in {h for r in runs for h in r["hops"]}}
    hops = {h: v for h, v in sorted(hops.items()) if v}
    if not hops:
        return None
    figure, axis = plt.subplots(figsize=(9, 4.5))
    for hop, values in hops.items():
        fractions = [(i + 1) / len(values) for i in range(len(values))]
        axis.step([max(v, 0.01) for v in values], fractions, where="post", label=hop)
    axis.axhline(0.95, color="0.5", linestyle=":", label="p95")
    axis.set(title="Latency per hop", xlabel="ms", ylabel="fraction of events", xscale="log")
    axis.legend(fontsize=8)
    return figure


def p6_latency_box(runs: Runs) -> plt.Figure | None:
    names = sorted({h for r in runs for h, v in r["hops"].items() if v})
    if not names:
        return None
    figure, axes = plt.subplots(len(names), 1, figsize=(9, 1.2 + 1.3 * len(names)), squeeze=False)
    for axis, hop in zip(axes[:, 0], names, strict=True):
        with_data = [r for r in runs if r["hops"].get(hop)]
        axis.boxplot(
            [r["hops"][hop] for r in with_data],
            orientation="horizontal",
            tick_labels=[r["name"] for r in with_data],
        )
        axis.set(title=hop, xlabel="ms")
    return figure


def p7_inference(runs: Runs) -> plt.Figure | None:
    by_mode: dict[str, list[float]] = {}
    for run in runs:
        for mode, values in run["inference_by_mode"].items():
            by_mode.setdefault(mode, []).extend(values)
    if not by_mode:
        return None
    figure, axis = plt.subplots(figsize=(8, 4))
    for mode, values in by_mode.items():
        axis.hist(values, bins=40, alpha=0.6, label=f"{mode} (N={len(values)})")
    axis.set(title="Inference time", xlabel="ms per window", ylabel="windows")
    axis.legend()
    return figure


def p8_detection(runs: Runs) -> plt.Figure | None:
    run = runs[0]
    if not run["detection"] or not run["scores"]:
        return None
    figure, axis = plt.subplots(figsize=(10, 4))
    times, scores, labels = zip(*run["scores"], strict=True)
    axis.plot([_time(t) for t in times], scores, marker=".", label="P(fall)")
    for t, _, label in run["scores"]:
        if label:
            axis.axvspan(_time(t - 0.5), _time(t + 0.5), color="tab:red", alpha=0.15)
    for onset, _ in run["detection"]["falls"]:
        axis.axvline(_time(onset), color="black", label="fall onset")
    for change in run["alerts"]:
        axis.axvline(_time(change), color="tab:red", linestyle="--", label="alert on screen")
    handles, names = axis.get_legend_handles_labels()
    unique = dict(zip(names, handles, strict=True))
    axis.legend(unique.values(), unique.keys())
    axis.set(title="Fall detection", xlabel="time (UTC)", ylabel="score", ylim=(0, 1.05))
    return figure


def p9_detection_latency(runs: Runs) -> plt.Figure | None:
    latencies = [v for r in runs if r["detection"] for v in r["detection"]["latencies_s"]]
    if not latencies:
        return None
    figure, axis = plt.subplots(figsize=(8, 4))
    axis.plot(range(1, len(latencies) + 1), latencies, "o")
    target = max(r["detection_target_s"] for r in runs if r["detection"])
    axis.axhline(target, color="tab:red", linestyle="--", label=f"target {target:.0f} s")
    axis.set(title="Detection latency", xlabel="detected fall", ylabel="s", ylim=0)
    axis.legend()
    return figure


def p10_rows(runs: Runs) -> plt.Figure | None:
    rows = runs[0]["rows_per_hour"]
    if not rows:
        return None
    figure, axis = plt.subplots(figsize=(8, 4))
    axis.bar(list(rows), list(rows.values()))
    axis.set(title="Cygnus history (raw samples via Orion: about 540,000/h)", ylabel="rows/hour")
    return figure


def p11_ram(runs: Runs) -> plt.Figure | None:
    with_data = [r for r in runs if r["resources"]]
    if not with_data:
        return None
    figure, axis = plt.subplots(figsize=(9, 5))
    containers = sorted({c for r in with_data for c in r["resources"]})
    bottom = [0.0] * len(with_data)
    for index, container in enumerate(containers):
        values = [r["resources"].get(container, {}).get("mem_mean", 0) for r in with_data]
        axis.bar(
            [r["name"] for r in with_data],
            values,
            bottom=bottom,
            label=container,
            color=plt.get_cmap("tab20")(index % 20),
        )
        bottom = [b + v for b, v in zip(bottom, values, strict=True)]
    axis.set(title="Memory per container (mean)", ylabel="MiB")
    axis.legend(fontsize=7, bbox_to_anchor=(1, 1), loc="upper left")
    return figure


PLOTS: dict[str, Callable[[Runs], plt.Figure | None]] = {
    "P1-rate": p1_rate,
    "P2-intervals": p2_intervals,
    "P3-bytes": p3_bytes,
    "P4-volume": p4_volume,
    "P5-latency-ecdf": p5_latency_ecdf,
    "P6-latency-box": p6_latency_box,
    "P7-inference": p7_inference,
    "P8-detection": p8_detection,
    "P9-detection-latency": p9_detection_latency,
    "P10-rows": p10_rows,
    "P11-ram": p11_ram,
}


def write_plots(runs: Runs, out: Path, caption: str) -> list[str]:
    written = []
    for name, draw in PLOTS.items():
        figure = draw(runs)
        if figure is not None:
            _save(figure, out, name, caption)
            written.append(name)
    return written
