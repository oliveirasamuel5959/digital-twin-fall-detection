from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACL_PATH = ROOT / "docker" / "mosquitto" / "acl.conf"


def acl_for(username: str) -> set[tuple[str, str]]:
    permissions: set[tuple[str, str]] = set()
    current_user: str | None = None

    for raw_line in ACL_PATH.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("user "):
            current_user = line.removeprefix("user ").strip()
            continue
        if current_user == username and line.startswith("topic "):
            _, access, topic = line.split(maxsplit=2)
            permissions.add((access, topic))

    return permissions


def test_phyphox_producer_can_only_publish_its_canonical_telemetry() -> None:
    # Write-only: no inference publish and no read of any topic.
    assert acl_for("phyphox-iphone-01") == {
        ("write", "fall/v1/devices/phyphox-iphone-01/telemetry")
    }


def test_capture_identity_is_removed() -> None:
    lines = [line.strip() for line in ACL_PATH.read_text().splitlines()]
    assert "user phyphox-capture" not in lines
    assert acl_for("phyphox-capture") == set()
    assert "fall/v1/sources/phyphox" not in ACL_PATH.read_text()


def test_existing_worker_and_simulator_permissions_are_unchanged() -> None:
    assert acl_for("worker") == {
        ("read", "fall/v1/devices/+/telemetry"),
        ("write", "fall/v1/devices/+/inference"),
    }
    assert acl_for("demo-esp32-01") == {
        ("write", "fall/v1/devices/demo-esp32-01/telemetry"),
        ("read", "fall/v1/devices/demo-esp32-01/inference"),
    }


def test_phyphox_acl_blocks_are_not_duplicated() -> None:
    lines = [line.strip() for line in ACL_PATH.read_text().splitlines()]
    assert lines.count("user phyphox-iphone-01") == 1


def test_bridge_reads_telemetry_and_inference_and_announces_alerts() -> None:
    assert acl_for("bridge") == {
        ("read", "fall/v1/devices/+/telemetry"),
        ("read", "fall/v1/devices/+/inference"),
        ("write", "fall/v1/devices/+/alert"),
    }
