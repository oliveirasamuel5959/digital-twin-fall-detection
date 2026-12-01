from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from fall_detection.config import (
    Settings,
    load_detector_config,
    load_simulator_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_CONFIG_DIR = REPO_ROOT / "configs"
ENV_EXAMPLE = REPO_ROOT / ".env.example"
SCENARIO_NAMES = {"stationary", "walking", "running", "simulated_fall"}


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
    assert settings.mqtt_host == "localhost"
    assert settings.mqtt_port == 1883
    assert settings.mqtt_username == ""
    assert settings.mqtt_password.get_secret_value() == ""


def test_default_database_url_carries_no_credentials():
    url = make_url(Settings(_env_file=None).database_url.get_secret_value())
    assert url.drivername == "postgresql+asyncpg"
    assert url.password is None
    assert url.username is None


def test_secret_values_are_not_leaked_by_repr(monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_MQTT_PASSWORD", "s3cret-value")
    monkeypatch.setenv(
        "FALL_DETECTION_DATABASE_URL", "postgresql+asyncpg://u:db-s3cret@host:5432/db"
    )
    settings = Settings(_env_file=None)
    rendered = repr(settings)
    assert "s3cret-value" not in rendered
    assert "db-s3cret" not in rendered
    assert settings.mqtt_password.get_secret_value() == "s3cret-value"


def test_env_overrides_broker_and_api_settings(monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_MQTT_HOST", "broker.internal")
    monkeypatch.setenv("FALL_DETECTION_MQTT_PORT", "8883")
    monkeypatch.setenv("FALL_DETECTION_MQTT_USERNAME", "fall-worker")
    monkeypatch.setenv("FALL_DETECTION_MQTT_PASSWORD", "pw")
    monkeypatch.setenv("FALL_DETECTION_API_HOST", "127.0.0.2")
    monkeypatch.setenv("FALL_DETECTION_API_PORT", "9000")
    monkeypatch.setenv("FALL_DETECTION_REAL_RETENTION_DAYS", "7")
    monkeypatch.setenv("FALL_DETECTION_STALE_AFTER_SECONDS", "1.5")
    monkeypatch.setenv("FALL_DETECTION_INTERRUPT_AFTER_SECONDS", "45")

    settings = Settings(_env_file=None)

    assert settings.mqtt_host == "broker.internal"
    assert settings.mqtt_port == 8883
    assert settings.mqtt_username == "fall-worker"
    assert settings.mqtt_password.get_secret_value() == "pw"
    assert settings.api_host == "127.0.0.2"
    assert settings.api_port == 9000
    assert settings.real_retention_days == 7
    assert settings.stale_after_seconds == 1.5
    assert settings.interrupt_after_seconds == 45


def test_credentials_can_come_from_dotenv_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "FALL_DETECTION_MQTT_USERNAME=from-dotenv\nFALL_DETECTION_MQTT_PASSWORD=dotenv-pw\n"
    )
    settings = Settings(_env_file=env_file)
    assert settings.mqtt_username == "from-dotenv"
    assert settings.mqtt_password.get_secret_value() == "dotenv-pw"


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
    assert set(simulator.scenarios.model_fields_set) == SCENARIO_NAMES
    assert simulator.scenarios.simulated_fall.label == "fall"
    assert simulator.scenarios.simulated_fall.description == (
        "Synthetic fall-like motion for pipeline testing, not a validated signature."
    )
    assert simulator.scenarios.simulated_fall.duration_seconds == 10
    assert simulator.scenarios.simulated_fall.seed == 4
    assert set(simulator.scenarios.simulated_fall.model_fields_set) == {
        "description",
        "label",
        "duration_seconds",
        "seed",
    }
    assert detector.window_size == 50
    assert detector.mode == "experimental_rules"
    assert set(yaml.safe_load((root / "detector.yaml").read_text())) == {"mode", "window_size"}


def test_yaml_defaults_override_code_defaults(tmp_path, monkeypatch):
    simulator = yaml.safe_load((REPO_CONFIG_DIR / "simulator.yaml").read_text())
    simulator["sample_rate_hz"] = 40
    simulator_path = tmp_path / "simulator.yaml"
    simulator_path.write_text(yaml.safe_dump(simulator))
    (tmp_path / "detector.yaml").write_text(
        "mode: experimental_rules\nwindow_size: 25\n"
    )
    monkeypatch.setenv("FALL_DETECTION_CONFIG_DIR", str(tmp_path))

    settings = Settings(_env_file=None)

    assert settings.sample_rate_hz == 40
    assert settings.window_size == 25


def test_missing_yaml_files_fall_back_to_code_defaults(tmp_path, monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_CONFIG_DIR", str(tmp_path))

    settings = Settings(_env_file=None)

    assert settings.sample_rate_hz == 50
    assert settings.window_size == 50


def test_yaml_rejects_unknown_fields(tmp_path):
    config_path = tmp_path / "detector.yaml"
    config_path.write_text("mode: experimental_rules\nwindow_size: 50\nmqtt_password: secret\n")

    with pytest.raises(ValidationError):
        load_detector_config(config_path)


def test_invalid_yaml_simulator_rate_is_rejected(tmp_path):
    for invalid_rate in ("0", "-50"):
        text = (REPO_CONFIG_DIR / "simulator.yaml").read_text().replace(
            "sample_rate_hz: 50", f"sample_rate_hz: {invalid_rate}"
        )
        path = tmp_path / "simulator.yaml"
        path.write_text(text)
        with pytest.raises(ValidationError):
            load_simulator_config(path)


def test_scenario_duration_must_be_positive(tmp_path):
    data = yaml.safe_load((REPO_CONFIG_DIR / "simulator.yaml").read_text())
    data["scenarios"]["walking"]["duration_seconds"] = 0
    path = tmp_path / "simulator.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValidationError):
        load_simulator_config(path)


def test_environment_example_documents_legacy_and_prototype_prefixes():
    keys = {
        line.split("=", 1)[0].lstrip("#").strip()
        for line in ENV_EXAMPLE.read_text().splitlines()
        if "=" in line.lstrip("#").strip()
    }
    assert {key for key in keys if key.startswith("FALL_DETECTION_")}
    assert {key for key in keys if key.startswith("DIGITALTWIN_")}
    assert {key for key in keys if key.startswith("SIM_")}

    fields = set(Settings.model_fields)
    for key in keys:
        if key.startswith("FALL_DETECTION_"):
            assert key.removeprefix("FALL_DETECTION_").lower() in fields


def test_invalid_settings_are_rejected(monkeypatch):
    monkeypatch.setenv("FALL_DETECTION_WINDOW_SIZE", "0")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
