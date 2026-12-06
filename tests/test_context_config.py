from __future__ import annotations

from pathlib import Path

import pytest

from digitaltwin.context.config import ContextDevice, load_devices

ROOT = Path(__file__).resolve().parents[1]


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "context.yaml"
    path.write_text(text)
    return path


def test_repository_config_loads() -> None:
    devices = load_devices(ROOT / "configs" / "context.yaml")
    assert ContextDevice("phyphox-iphone-01", "wearer-01") in devices
    assert ContextDevice("demo-esp32-01", "sim-wearer") in devices


@pytest.mark.parametrize(
    "text",
    [
        "devices: []\n",
        "",
        "devices:\n  - {device_id: a, wearer_id: w}\n  - {device_id: a, wearer_id: v}\n",
        "devices:\n  - {device_id: a, wearer_id: w}\n  - {device_id: b, wearer_id: w}\n",
        "devices:\n  - {device_id: 'a/b', wearer_id: w}\n",
        "devices:\n  - {device_id: a}\n",
    ],
)
def test_invalid_configs_are_rejected(tmp_path: Path, text: str) -> None:
    with pytest.raises((ValueError, KeyError)):
        load_devices(write(tmp_path, text))
