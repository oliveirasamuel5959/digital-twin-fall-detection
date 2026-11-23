"""Application configuration via environment variables and an optional .env file.

Environment variables are prefixed with ``DIGITALTWIN_`` (e.g. ``DIGITALTWIN_MQTT_HOST``).
"""

from __future__ import annotations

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

    # Model / windowing. Demo mode uses these; real mode reads the model manifest.
    model_mode: DetectorMode = "demo"
    window_size: int = 100
    sample_rate_hz: float = 50.0

    log_level: str = "INFO"

    @field_validator("window_size")
    @classmethod
    def _check_window_size(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("window_size must be positive")
        return v

    @field_validator("sample_rate_hz")
    @classmethod
    def _check_sample_rate(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("sample_rate_hz must be positive")
        return v
