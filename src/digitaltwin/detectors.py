"""Detector output contract and explicit mode construction."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Literal, Protocol

from digitaltwin.config import DetectorMode, Settings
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

    @property
    def window_size(self) -> int: ...

    @property
    def stride(self) -> int: ...

    def predict(self, window: InferenceWindow) -> DetectorOutput: ...


class _DemoDetector:
    model_version = "demo-v1"

    def __init__(self, window_size: int = 100) -> None:
        self.window_size = window_size
        self.stride = window_size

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


def build_detector(mode: DetectorMode, settings: Settings | None = None) -> Detector:
    settings = settings or Settings(_env_file=None)
    if mode == "real":
        if settings.model_path is None:
            raise ValueError(
                "Real mode requires a model artifact: set DIGITALTWIN_MODEL_PATH to the .h5 file."
            )
        # Imported here so demo mode never needs TensorFlow installed.
        from digitaltwin.lstm_detector import load_lstm_detector

        return load_lstm_detector(
            settings.model_path,
            window_size=settings.lstm_window_size,
            stride=settings.lstm_stride,
        )
    return _DemoDetector(settings.window_size)
