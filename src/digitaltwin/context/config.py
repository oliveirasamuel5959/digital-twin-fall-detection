"""Which devices the context layer mirrors, and whose they are (configs/context.yaml)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from digitaltwin.schemas._common import validate_device_id


@dataclass(frozen=True)
class ContextDevice:
    device_id: str
    wearer_id: str


def load_devices(path: Path) -> tuple[ContextDevice, ...]:
    """Read the device → wearer map; ids must be topic- and URN-safe and unique."""
    data = yaml.safe_load(path.read_text()) or {}
    devices = tuple(
        ContextDevice(
            device_id=validate_device_id(str(entry["device_id"])),
            wearer_id=validate_device_id(str(entry["wearer_id"])),
        )
        for entry in data.get("devices") or []
    )
    if not devices:
        raise ValueError(f"{path}: no devices configured")
    for field in ("device_id", "wearer_id"):
        values = [getattr(d, field) for d in devices]
        if len(set(values)) != len(values):
            raise ValueError(f"{path}: duplicate {field}")
    return devices
