import pytest
from pydantic import ValidationError

from digitaltwin.config import Settings


def test_defaults(monkeypatch):
    for key in (
        "DIGITALTWIN_MQTT_HOST",
        "DIGITALTWIN_DATABASE_URL",
        "DIGITALTWIN_MODEL_MODE",
    ):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None)
    assert settings.mqtt_host == "localhost"
    assert settings.mqtt_port == 1883
    assert settings.model_mode == "demo"
    assert settings.window_size == 100
    assert settings.sample_rate_hz == 50.0


def test_cygnus_notify_url_defaults_to_the_postgresql_source_port(monkeypatch):
    # cygnus-ngsi 3.11.0 serves the PostgreSQL sink's /notify on 5055, not 5054 (verified live).
    monkeypatch.delenv("DIGITALTWIN_CYGNUS_NOTIFY_URL", raising=False)
    assert Settings(_env_file=None).cygnus_notify_url == "http://cygnus:5055/notify"


def test_env_override(monkeypatch):
    monkeypatch.setenv("DIGITALTWIN_MODEL_MODE", "real")
    monkeypatch.setenv("DIGITALTWIN_WINDOW_SIZE", "250")
    settings = Settings(_env_file=None)
    assert settings.model_mode == "real"
    assert settings.window_size == 250


@pytest.mark.parametrize("value", ["lstm", "nonsense"])
def test_invalid_mode_rejected(monkeypatch, value):
    monkeypatch.setenv("DIGITALTWIN_MODEL_MODE", value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    "key,value", [("DIGITALTWIN_WINDOW_SIZE", "0"), ("DIGITALTWIN_SAMPLE_RATE_HZ", "-1")]
)
def test_non_positive_window_config_rejected(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
