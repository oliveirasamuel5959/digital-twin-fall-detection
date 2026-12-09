"""Latency figure of the PEL220 article (Section VI), built from the bench reports.

Reads data/bench/reports/<scenario>/metrics.csv and writes
docs/artigo/artigo-digitaltwin/figures/latencia.pdf.

    uv run python scripts/article_figures.py
"""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "data" / "bench" / "reports"
OUT = ROOT / "docs" / "artigo" / "artigo-digitaltwin" / "figures" / "latencia.pdf"

SCENARIOS = [
    ("2026-12-07-s1", "25 Hz\nref."),
    ("2026-12-07-s2-50hz-demo", "50 Hz\nref."),
    ("2026-12-07-s2-50hz-real", "50 Hz\nLSTM"),
    ("2026-12-07-s2-100hz-demo", "100 Hz\nref."),
    ("2026-12-07-s2-100hz-real-r1", "100 Hz\nLSTM*"),
]
PANELS = [("sensor to insert", "(a) sensor → banco"), ("pipeline latency", "(b) fim da janela → alerta")]
QUANTILES = [("p50", "p50", "#4C72B0"), ("p95", "p95", "#DD8452"), ("p99", "p99", "#C44E52")]


def row(scenario: str, name: str) -> dict[str, str]:
    with (REPORTS / scenario / "metrics.csv").open() as handle:
        for line in csv.DictReader(handle):
            if line["name"] == name:
                return line
    raise SystemExit(f"{scenario}: no row {name!r}")


def main() -> None:
    plt.rcParams.update({"font.size": 7, "font.family": "serif", "axes.linewidth": 0.6})
    figure, axes = plt.subplots(2, 1, figsize=(3.15, 3.3), sharex=True)
    width = 0.26
    for axis, (metric, title) in zip(axes, PANELS, strict=True):
        for k, (column, label, color) in enumerate(QUANTILES):
            values = [float(row(s, metric)[column]) for s, _ in SCENARIOS]
            positions = [i + (k - 1) * width for i in range(len(SCENARIOS))]
            axis.bar(positions, values, width, label=label, color=color)
        axis.set_yscale("log")
        axis.set_ylabel("ms")
        axis.set_title(title, fontsize=7, loc="left")
        axis.grid(axis="y", which="major", linewidth=0.3, color="0.8")
        axis.set_axisbelow(True)
    target = axes[1].axhline(500, color="0.2", linestyle="--", linewidth=0.7, label="alvo p95 = 500 ms")
    axes[1].set_xticks(range(len(SCENARIOS)), [label for _, label in SCENARIOS])
    handles = [*axes[0].get_legend_handles_labels()[0], target]
    axes[0].legend(handles=handles, fontsize=6, ncol=2, loc="upper left", frameon=False)
    figure.tight_layout(pad=0.3)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
