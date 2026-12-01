"""Configuration for the fall-detection service."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

ENV_PREFIX = "FALL_DETECTION_"
CONFIG_DIR_ENV = f"{ENV_PREFIX}CONFIG_DIR"
DEFAULT_CONFIG_DIR = Path("configs")
SIMULATOR_FILE = "simulator.yaml"
DETECTOR_FILE = "detector.yaml"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Scenario(_StrictModel):
    description: str
    label: Literal["non_fall", "fall"]
    duration_seconds: float = Field(gt=0)
    seed: int = Field(ge=0)


class SimulatorScenarios(_StrictModel):
    stationary: Scenario
    walking: Scenario
    running: Scenario
    simulated_fall: Scenario


class SimulatorConfig(_StrictModel):
    sample_rate_hz: float = Field(gt=0)
    scenarios: SimulatorScenarios


class DetectorConfig(_StrictModel):
    mode: Literal["experimental_rules"]
    window_size: int = Field(ge=1)


def _read_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_simulator_config(path: Path) -> SimulatorConfig:
    return SimulatorConfig.model_validate(_read_yaml(path))


def load_detector_config(path: Path) -> DetectorConfig:
    return DetectorConfig.model_validate(_read_yaml(path))


class _YamlDefaultsSource(PydanticBaseSettingsSource):
    """Load non-secret defaults from YAML, beneath environment and dotenv values."""

    def get_field_value(self, field, field_name):
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        config_dir = Path(os.environ.get(CONFIG_DIR_ENV, DEFAULT_CONFIG_DIR))
        values: dict[str, Any] = {}
        simulator_path = config_dir / "simulator.yaml"
        detector_path = config_dir / "detector.yaml"
        if simulator_path.is_file():
            values["sample_rate_hz"] = load_simulator_config(simulator_path).sample_rate_hz
        if detector_path.is_file():
            values["window_size"] = load_detector_config(detector_path).window_size
        return values


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FALL_DETECTION_", extra="ignore")

    database_url: SecretStr = SecretStr("postgresql+asyncpg://localhost:5432/fall_detection")
    mqtt_host: str = "localhost"
    mqtt_port: int = Field(default=1883, ge=1, le=65535)
    mqtt_username: str = ""
    mqtt_password: SecretStr = SecretStr("")
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    sample_rate_hz: float = Field(default=50.0, gt=0)
    window_size: int = Field(default=50, ge=1)
    stale_after_seconds: float = Field(default=2.0, gt=0)
    interrupt_after_seconds: float = Field(default=30.0, gt=0)
    real_retention_days: int = Field(default=30, ge=1)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            _YamlDefaultsSource(settings_cls),
            file_secret_settings,
        )
