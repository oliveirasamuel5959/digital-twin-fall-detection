from pathlib import Path

import pytest
from pydantic import ValidationError

from fall_detection.config import (
    Settings,
    load_detector_config,
    load_simulator_config,
)


@pytest.fixture(autouse=True)
def isolate_config(monkeypatch, tmp_path):
    monkeypatch.delenv("FALL_DETECTION_CONFIG_DIR", raising=False)
    for key in tuple(__import__("os").environ):
        if key.startswith("FALL_DETECTION_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("FALL_DETECTION_CONFIG_DIR", str(Path(__file__).parents[2] / "configs"))
    return tmp_path


def test_settings_load_expected_defaults():
    settings = Settings(_env_file=None)

    assert settings.sample_rate_hz == 50
    assert settings.window_size == 50
    assert settings.stale_after_seconds == 2
    assert settings.interrupt_after_seconds == 30
    assert settings.real_retention_days == 30
    assert settings.api_host == "127.0.0.1"


def test_environment_overrides_yaml_defaults(monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_SAMPLE_RATE_HZ", "25")
    monkeypatch.setenv("FALL_DETECTION_WINDOW_SIZE", "30")

    settings = Settings(_env_file=None)

    assert settings.sample_rate_hz == 25
    assert settings.window_size == 30


def test_yaml_configs_load_required_defaults():
    root = Path(__file__).parents[2] / "configs"

    simulator = load_simulator_config(root / "simulator.yaml")
    detector = load_detector_config(root / "detector.yaml")

    assert simulator.sample_rate_hz == 50
    assert set(simulator.scenarios.model_fields_set) == {
        "stationary",
        "walking",
        "running",
        "simulated_fall",
    }
    assert detector.window_size == 50
    assert detector.mode == "experimental_rules"


def test_yaml_rejects_unknown_fields(tmp_path):
    config_path = tmp_path / "detector.yaml"
    config_path.write_text("mode: experimental_rules\nwindow_size: 50\nmqtt_password: secret\n")

    with pytest.raises(ValidationError):
        load_detector_config(config_path)


def test_invalid_settings_are_rejected(monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_WINDOW_SIZE", "0")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
