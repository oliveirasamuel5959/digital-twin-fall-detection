"""Deterministic seeded telemetry generator with window-level ground-truth labels (spec/01).

Ground-truth labels are evaluation metadata only: they are produced alongside the
samples but are never part of the MQTT telemetry payload.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

_GRAVITY_MPS2 = 9.81


class SimulatorConfig(BaseSettings):
    """Finite-run simulator configuration. Env overrides use the ``SIM_`` prefix."""

    model_config = SettingsConfigDict(env_prefix="SIM_", extra="forbid")

    device_id: str = "demo-esp32-01"
    boot_id: UUID = Field(default_factory=uuid4)
    start_seq: int = 0
    start_utc: datetime = Field(default_factory=lambda: datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC))
    sample_rate_hz: float = 50.0
    seed: int = 0
    n_windows: int = 3
    window_size: int = 100
    fall_every_n_windows: int = 3

    @field_validator("sample_rate_hz", "window_size", "n_windows", "fall_every_n_windows")
    @classmethod
    def _positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("must be positive")
        return v

    @field_validator("start_seq")
    @classmethod
    def _non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("start_seq must be non-negative")
        return v


class WindowLabel(BaseModel):
    """Evaluation-only ground truth for one complete window. Never published to MQTT."""

    model_config = ConfigDict(extra="forbid")

    window_index: int
    label: bool  # True = fall, False = normal
    start_seq: int
    end_seq: int


@dataclass(frozen=True)
class SimulationRun:
    samples: tuple[TelemetrySample, ...]
    window_labels: tuple[WindowLabel, ...]


def is_fall_window(window_index: int, fall_every_n_windows: int) -> bool:
    return window_index % fall_every_n_windows == 0


def _motion(rng: random.Random, fall: bool) -> tuple[float, float, float, float, float, float]:
    """Return (ax, ay, az, gx, gy, gz) in SI units for one sample."""
    if fall:
        # Fall transient: elevated acceleration and angular-velocity variance.
        return (
            rng.gauss(0.0, 2.0),
            rng.gauss(0.0, 2.0),
            rng.gauss(0.0, 2.0),
            rng.gauss(0.0, 1.5),
            rng.gauss(0.0, 1.5),
            rng.gauss(0.0, 1.5),
        )
    # At rest: ~1 g on z, small noise elsewhere.
    return (
        rng.gauss(0.0, 0.05),
        rng.gauss(0.0, 0.05),
        rng.gauss(_GRAVITY_MPS2, 0.05),
        rng.gauss(0.0, 0.01),
        rng.gauss(0.0, 0.01),
        rng.gauss(0.0, 0.01),
    )


def generate_run(cfg: SimulatorConfig) -> SimulationRun:
    """Produce ``n_windows * window_size`` deterministic samples plus window labels."""
    rng = random.Random(cfg.seed)
    samples: list[TelemetrySample] = []
    labels: list[WindowLabel] = []

    n_samples = cfg.n_windows * cfg.window_size
    interval = timedelta(seconds=1.0 / cfg.sample_rate_hz)
    ts = cfg.start_utc
    seq = cfg.start_seq

    for i in range(n_samples):
        window_index = i // cfg.window_size
        fall = is_fall_window(window_index, cfg.fall_every_n_windows)
        ax, ay, az, gx, gy, gz = _motion(rng, fall)
        samples.append(
            TelemetrySample(
                schema_version=1,
                device_id=cfg.device_id,
                boot_id=cfg.boot_id,
                seq=seq,
                ts_utc=ts,
                accel=AxisVector(x=ax, y=ay, z=az),
                gyro=AxisVector(x=gx, y=gy, z=gz),
            )
        )
        if (i + 1) % cfg.window_size == 0:
            labels.append(
                WindowLabel(
                    window_index=window_index,
                    label=fall,
                    start_seq=seq - cfg.window_size + 1,
                    end_seq=seq,
                )
            )
        seq += 1
        ts += interval

    return SimulationRun(tuple(samples), tuple(labels))
