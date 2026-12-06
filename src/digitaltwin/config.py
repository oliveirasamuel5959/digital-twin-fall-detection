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

    # Avatar bridge (spec/07). Its own broker identity: it reads telemetry and inference.
    bridge_mqtt_username: str = "bridge"
    bridge_mqtt_password: str = ""
    bridge_host: str = "127.0.0.1"
    bridge_port: int = 8090
    bridge_static_dir: Path | None = Path("frontend/dist")
    # Follow this device only; unset follows the most recently active one.
    bridge_device_id: str | None = None
    # Activity estimate thresholds: std of |accel| in m/s², calibrated in ADR 0002.
    bridge_walking_from: float = 0.6
    bridge_running_from: float = 4.5
    bridge_activity_window_s: float = 2.0
    bridge_offline_after_s: float = 3.0

    # FIWARE context layer (spec/08). Activity thresholds are the bridge's (ADR 0002).
    context_mqtt_username: str = "context"
    context_mqtt_password: str = ""
    context_config_path: Path = Path("configs/context.yaml")
    context_offline_after_s: float = 3.0
    fiware_apikey: str = "falltwin"
    orion_url: str = "http://localhost:1026"
    iot_agent_url: str = "http://localhost:4041"
    # cygnus-ngsi 3.11.0's PostgreSQL source (CYGNUS_POSTGRESQL_SERVICE_PORT); admin API on 5080.
    cygnus_notify_url: str = "http://cygnus:5055/notify"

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
