"""Detector output contract and explicit mode construction."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Literal, Protocol

from digitaltwin.config import DetectorMode
from digitaltwin.windowing import InferenceWindow


@dataclass(frozen=True)
class DetectorOutput:
    label: bool
    score: float
    model_version: str
    mode: Literal["demo", "real"]


class Detector(Protocol):
    @property
    def model_version(self) -> str: ...

    def predict(self, window: InferenceWindow) -> DetectorOutput: ...


class _DemoDetector:
    model_version = "demo-v1"

    def predict(self, window: InferenceWindow) -> DetectorOutput:
        peak = max(
            (sqrt(sum(value * value for value in row[3:])) for row in window.to_feature_matrix()),
            default=0.0,
        )
        score = min(peak / sqrt(3), 1.0)
        return DetectorOutput(
            label=score >= 0.5,
            score=score,
            model_version="demo-v1",
            mode="demo",
        )


def build_detector(mode: DetectorMode) -> Detector:
    if mode == "real":
        raise ValueError(
            "Real mode requires a configured model artifact and versioned manifest; "
            "no real detector adapter is available."
        )
    return _DemoDetector()
