"""Application configuration via environment variables and an optional .env file.

Environment variables are prefixed with ``DIGITALTWIN_`` (e.g. ``DIGITALTWIN_MQTT_HOST``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DetectorMode = Literal["demo", "real"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DIGITALTWIN_", extra="ignore")

    # MQTT broker
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str = ""
    mqtt_password: str = ""

    # PostgreSQL (async driver)
    database_url: str = "postgresql+asyncpg://digitaltwin:digitaltwin@localhost:5432/digitaltwin"

    # Model / windowing. Demo mode windows by window_size (stride = window_size);
    # real mode runs the Keras LSTM at model_path with the lstm_* window spec.
    model_mode: DetectorMode = "demo"
    window_size: int = 100
    sample_rate_hz: float = 50.0
    model_path: Path | None = None
    lstm_window_size: int = 600
    lstm_stride: int = 100

    log_level: str = "INFO"

    @field_validator("window_size", "lstm_window_size", "lstm_stride")
    @classmethod
    def _check_window_size(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("window sizes and stride must be positive")
        return v

    @field_validator("sample_rate_hz")
    @classmethod
    def _check_sample_rate(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("sample_rate_hz must be positive")
        return v
