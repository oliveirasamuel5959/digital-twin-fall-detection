from __future__ import annotations

from typing import Any

import pytest

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.provision import ProvisionError, provision, wait_until_up

DEVICES = (ContextDevice("dev-1", "wearer-1"),)
TENANT = {"fiware-service": "falldetection", "fiware-servicepath": "/"}
# Orion's answer to POST /v2/entities for an id that already exists.
ALREADY_EXISTS = {"error": "Unprocessable", "description": "Already Exists"}


class FakeFiware:
    def __init__(
        self,
        status: dict[tuple[str, str], int] | None = None,
        subs=(),
        bodies: dict[tuple[str, str], Any] | None = None,
    ) -> None:
        self.status = status or {}
        self.bodies = bodies or {}
        self.subs = list(subs)
        self.calls: list[tuple[str, str, Any, dict[str, str]]] = []

    def __call__(self, method: str, url: str, body: Any, headers: dict[str, str]):
        self.calls.append((method, url, body, headers))
        if method == "GET" and "/v2/subscriptions" in url:
            return 200, self.subs
        path = url.split("//", 1)[1].split("/", 1)[1]
        key = (method, "/" + path)
        return self.status.get(key, 201), self.bodies.get(key)


def run(fake: FakeFiware) -> None:
    provision(
        fake,
        orion_url="http://orion:1026",
        iot_agent_url="http://iot-agent:4041",
        notify_url="http://cygnus:5055/notify",
        apikey="falltwin",
        devices=DEVICES,
    )


def test_first_run_creates_everything_in_the_tenant() -> None:
    fake = FakeFiware()
    run(fake)
    posts = [(m, u.split("://", 1)[1]) for m, u, _, _ in fake.calls if m == "POST"]
    assert posts.count(("POST", "iot-agent:4041/iot/services")) == 1
    assert posts.count(("POST", "iot-agent:4041/iot/devices")) == 3
    assert posts.count(("POST", "orion:1026/v2/entities")) == 3
    assert posts.count(("POST", "orion:1026/v2/subscriptions")) == 3
    assert all(h == TENANT for _, _, _, h in fake.calls)
    device_bodies = [b for m, u, b, _ in fake.calls if m == "POST" and u.endswith("/iot/devices")]
    assert all(b["devices"][0]["apikey"] == "falltwin" for b in device_bodies)


def test_second_run_accepts_existing_objects_and_skips_known_subscriptions() -> None:
    fake = FakeFiware(
        status={
            ("POST", "/iot/services"): 409,
            ("POST", "/iot/devices"): 409,
            ("POST", "/v2/entities"): 422,
        },
        bodies={("POST", "/v2/entities"): ALREADY_EXISTS},
        subs=[
            {"description": "Device history"},
            {"description": "Wearer activity history"},
            {"description": "Fall alert history"},
        ],
    )
    run(fake)
    assert not [u for m, u, _, _ in fake.calls if m == "POST" and u.endswith("/v2/subscriptions")]


def test_unexpected_status_fails_loudly() -> None:
    with pytest.raises(ProvisionError, match="HTTP 500"):
        run(FakeFiware(status={("POST", "/v2/entities"): 500}))


def test_entity_422_other_than_already_exists_fails_with_the_body() -> None:
    invalid = {"error": "Unprocessable", "description": "Invalid characters in attribute type"}
    fake = FakeFiware(
        status={("POST", "/v2/entities"): 422}, bodies={("POST", "/v2/entities"): invalid}
    )
    with pytest.raises(ProvisionError, match="HTTP 422.*Invalid characters"):
        run(fake)


def test_wait_until_up_retries_then_succeeds() -> None:
    answers = iter([OSError("refused"), (503, None), (200, {"version": "4.1.0"})])

    def send(method, url, body, headers):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    sleeps: list[float] = []
    wait_until_up(send, "http://orion:1026/version", sleep=sleeps.append, clock=lambda: 0.0)
    assert len(sleeps) == 2


def test_wait_until_up_gives_up() -> None:
    now = iter([0.0, 0.0, 200.0])

    def send(method, url, body, headers):
        raise OSError("refused")

    with pytest.raises(ProvisionError, match="not up"):
        wait_until_up(
            send, "http://orion:1026/version", sleep=lambda s: None, clock=lambda: next(now)
        )
