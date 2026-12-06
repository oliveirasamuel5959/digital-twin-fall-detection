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


def test_context_reads_the_twin_and_writes_only_its_iot_agent_measures() -> None:
    assert acl_for("context") == {
        ("read", "fall/v1/devices/+/telemetry"),
        ("read", "fall/v1/devices/+/inference"),
        ("read", "fall/v1/devices/+/alert"),
        ("write", "/json/falltwin/+/attrs"),
    }


def test_iot_agent_is_confined_to_its_own_topic_namespace() -> None:
    # IoT Agent topics all start with "/" (an empty first level); the twin's start with "fall/".
    assert acl_for("iotagent") == {("read", "/#"), ("write", "/#")}
