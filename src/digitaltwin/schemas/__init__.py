"""Pydantic validation contracts shared by the simulator, worker, and firmware."""

from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

__all__ = ["AxisVector", "TelemetrySample", "InferenceResult"]
