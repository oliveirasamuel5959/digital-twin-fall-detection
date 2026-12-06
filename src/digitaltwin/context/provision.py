"""One-shot, idempotent FIWARE provisioning (spec/08): IoT Agent group and devices, initial Orion
entities, Cygnus subscriptions. Re-running it changes nothing that already exists."""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

from digitaltwin.config import Settings
from digitaltwin.context.config import ContextDevice, load_devices
from digitaltwin.context.ngsi import (
    TENANT_HEADERS,
    initial_entities,
    iot_devices,
    service_group,
    subscriptions,
)

logger = logging.getLogger(__name__)

# (method, url, JSON body or None, headers) -> (HTTP status, decoded body or None)
Send = Callable[[str, str, Any, dict[str, str]], tuple[int, Any]]


class ProvisionError(RuntimeError):
    pass


def http_send(method: str, url: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request_headers = dict(headers)
    if data is not None:
        # Orion rejects a Content-Type on bodiless GET/DELETE (Aula 06, X2): only with a body.
        request_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    text = raw.decode(errors="replace").strip()
    if not text:
        return status, None
    try:
        return status, json.loads(text)
    except json.JSONDecodeError:
        return status, text


def _expect(status: int, body: Any, ok: set[int], what: str) -> None:
    if status not in ok:
        raise ProvisionError(f"{what}: HTTP {status}: {body}")


def _already_exists(body: Any) -> bool:
    # Orion answers 422 both for an existing id and for an invalid entity: only the first is ok.
    return isinstance(body, dict) and "Already Exists" in str(body.get("description", ""))


def wait_until_up(
    send: Send,
    url: str,
    *,
    timeout_s: float = 180.0,
    interval_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    deadline = clock() + timeout_s
    while True:
        try:
            status, _ = send("GET", url, None, {})
            if status == 200:
                return
        except OSError:
            pass
        if clock() >= deadline:
            raise ProvisionError(f"{url} not up after {timeout_s:.0f}s")
        sleep(interval_s)


def provision(
    send: Send,
    *,
    orion_url: str,
    iot_agent_url: str,
    notify_url: str,
    apikey: str,
    devices: Sequence[ContextDevice],
) -> None:
    h = TENANT_HEADERS
    status, body = send("POST", f"{iot_agent_url}/iot/services", service_group(apikey), h)
    _expect(status, body, {201, 409}, "IoT Agent service group")
    for device in devices:
        # One device per request: a batch with one existing id is rejected whole (409).
        for iot_device in iot_devices(device, apikey):
            status, body = send(
                "POST", f"{iot_agent_url}/iot/devices", {"devices": [iot_device]}, h
            )
            _expect(status, body, {201, 409}, f"IoT Agent device {iot_device['device_id']}")
        for entity in initial_entities(device):
            status, body = send("POST", f"{orion_url}/v2/entities", entity, h)
            if not (status == 422 and _already_exists(body)):
                _expect(status, body, {201}, f"entity {entity['id']}")
    # Orion accepts duplicate subscriptions, so skip any whose description already exists.
    status, existing = send("GET", f"{orion_url}/v2/subscriptions?limit=1000", None, h)
    _expect(status, existing, {200}, "list subscriptions")
    known = {s.get("description") for s in existing or []}
    for subscription in subscriptions(notify_url):
        if subscription["description"] in known:
            continue
        status, body = send("POST", f"{orion_url}/v2/subscriptions", subscription, h)
        _expect(status, body, {201}, f"subscription {subscription['description']!r}")


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    devices = load_devices(settings.context_config_path)
    wait_until_up(http_send, f"{settings.orion_url}/version")
    wait_until_up(http_send, f"{settings.iot_agent_url}/iot/about")
    provision(
        http_send,
        orion_url=settings.orion_url,
        iot_agent_url=settings.iot_agent_url,
        notify_url=settings.cygnus_notify_url,
        apikey=settings.fiware_apikey,
        devices=devices,
    )
    logger.info("FIWARE provisioned for %d device(s)", len(devices))


if __name__ == "__main__":
    main()
