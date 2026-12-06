# FIWARE Context Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mirror the twin's context (device presence, wearer activity, latest prediction, fall alert) into FIWARE Orion through IoT Agent JSON, record its history with Cygnus in PostgreSQL, and show it on a new Grafana dashboard. All of it sits behind the Compose profile `fiware` and leaves the existing pipeline unchanged.

**Architecture:** A new MQTT consumer, `digitaltwin-context`, turns telemetry, predictions and the bridge's new alert announcements into compact IoT Agent JSON measures, and publishes a measure only when it changed. A one-shot provisioner creates the IoT Agent service group and devices, the initial Orion entities and three Cygnus subscriptions. Cygnus writes one PostgreSQL table per entity type into schema `falldetection`, and Grafana reads it as `grafana_reader`. Source of truth: `spec/08-fiware-context.md` and `docs/adr/0003-fiware-context-layer-beside-the-pipeline.md`.

**Tech Stack:** Python 3.13, Pydantic v2, aiomqtt, PyYAML, stdlib `urllib` (provisioner), pytest + pytest-asyncio; Orion 4.1.0, MongoDB 6.0, IoT Agent JSON 3.7.0, Cygnus NGSI 3.11.0 (PostgreSQL sink), PostgreSQL 16, Grafana 11.6, Mosquitto 2.

---

## Ground rules for the implementer

- Work on a branch: `git switch -c feat/fiware-context` before Task 1.
- Baseline before you start: `uv run pytest -q` → `350 passed, 1 skipped`. Every task ends with the full suite green (the count grows).
- Lint: `uv run ruff check src tests` and `uv run ruff format --check src tests` must pass before each commit.
- Commits are Conventional Commits and end with the attribution line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Never edit `grafana/dashboards/fall-detection.json`, the worker, or the windowing and detector code. ADR 0003 says the existing pipeline stays unchanged.
- The tenant is always `fiware-service: falldetection`, `fiware-servicepath: /`. The IoT Agent apikey is the fixed string `falltwin`; the Mosquitto ACL hard-codes it.

## File structure

| File | Status | Responsibility |
| --- | --- | --- |
| `src/digitaltwin/schemas/alert.py` | create | `FallAlertEvent`: the alert-announcement contract |
| `src/digitaltwin/schemas/__init__.py` | modify | export `FallAlertEvent` |
| `src/digitaltwin/topics.py` | modify | `ALERT_TOPIC`, `alert_topic`, `parse_alert_topic` |
| `src/digitaltwin/ingest.py` | modify | `validate_inference_message`, `validate_alert_message` (topic + payload) |
| `src/digitaltwin/bridge/alerts.py` | modify | `alert_event(FallAlert) -> FallAlertEvent` |
| `src/digitaltwin/bridge/twin.py` | modify | `Twin.alert` property |
| `src/digitaltwin/bridge/app.py` | modify | remember the latest alert event per device; `publish_alert_events` task |
| `src/digitaltwin/config.py` | modify | `context_*`, `fiware_apikey`, `orion_url`, `iot_agent_url`, `cygnus_notify_url` |
| `src/digitaltwin/context/__init__.py` | create | package docstring |
| `src/digitaltwin/context/config.py` | create | `ContextDevice`, `load_devices(path)` |
| `src/digitaltwin/context/measures.py` | create | tenant, entity ids, IoT ids, attribute tables, measure mappers, IoT topic |
| `src/digitaltwin/context/state.py` | create | `Update`, `ContextState` (pure, clock-injected), `ChangeTracker` |
| `src/digitaltwin/context/app.py` | create | `ContextService` (message → outgoing measures), MQTT loop, `main` |
| `src/digitaltwin/context/ngsi.py` | create | pure payload builders: service group, IoT devices, initial entities, subscriptions |
| `src/digitaltwin/context/provision.py` | create | idempotent provisioning over HTTP (`urllib`), `main` |
| `configs/context.yaml` | create | device → wearer map |
| `pyproject.toml` | modify | `digitaltwin-context`, `digitaltwin-fiware-provision` scripts |
| `docker/mosquitto/acl.conf` | modify | `bridge` writes alerts; new `context` and `iotagent` users |
| `scripts/gen-mosquitto-auth.sh` | modify | create the two new broker accounts |
| `docker/postgres/grafana-reader.sql` | modify | `cygnus` role, `falldetection` schema, reader grants |
| `docker-compose.yaml` | modify | `mongo-db`, `orion`, `iot-agent`, `cygnus`, `fiware-provision`, `context`; `mongo_data` volume |
| `.env.example` | modify | new accounts, ports, `CYGNUS_DB_PASSWORD` |
| `grafana/dashboards/fiware-context-history.json` | create | Context History dashboard (auto-provisioned by the existing provider) |
| `tests/test_alert_schema.py`, `tests/test_context_*.py`, `tests/test_fiware_acl.py` | create | unit tests |
| `tests/test_topics.py`, `tests/test_bridge_alerts.py`, `tests/test_bridge_app.py`, `tests/test_phyphox_acl.py` | modify | new and changed behaviour |
| `docs/guides/07-fiware-context.md`, `docs/fiware/requests.http` | create | how to run and inspect it, class-style request collection |
| `README.md`, `data_flow.md`, `state_machines.md`, `spec/README.md`, `spec/08-fiware-context.md`, `docs/guides/README.md`, `docs/architecture/architecture.drawio(.svg)` | modify | documentation |

---

### Task 1: Alert-announcement contract and topic

**Files:**
- Create: `src/digitaltwin/schemas/alert.py`
- Modify: `src/digitaltwin/schemas/__init__.py`, `src/digitaltwin/topics.py`, `src/digitaltwin/ingest.py`
- Test: `tests/test_alert_schema.py` (create), `tests/test_topics.py` (append)

- [ ] **Step 1: Write the contract (shape only, no callers yet)**

`src/digitaltwin/schemas/alert.py`:

```python
"""Pydantic contract for fall-alert announcements (MQTT alert topic, spec/08).

The bridge owns fall alerts (spec/07); this is its announcement of each change. A fall alert is no
more a confirmed fall than the predictions behind it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from digitaltwin.schemas._common import ensure_utc, validate_device_id, validate_schema_version
from digitaltwin.schemas.inference import DetectorMode

AlertStatus = Literal["open", "acknowledged"]


class FallAlertEvent(BaseModel):
    """The latest state of one fall alert, published retained on its device's alert topic."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: int
    alert_id: UUID
    device_id: str
    status: AlertStatus
    opened_at: datetime
    acknowledged_at: datetime | None
    prediction_count: int = Field(ge=1)
    peak_score: float
    mode: DetectorMode
    changed_at: datetime

    @field_validator("schema_version")
    @classmethod
    def _check_version(cls, v: int) -> int:
        return validate_schema_version(v)

    @field_validator("device_id")
    @classmethod
    def _check_device_id(cls, v: str) -> str:
        return validate_device_id(v)

    @field_validator("opened_at", "changed_at")
    @classmethod
    def _check_utc(cls, v: datetime) -> datetime:
        return ensure_utc(v)

    @field_validator("acknowledged_at")
    @classmethod
    def _check_optional_utc(cls, v: datetime | None) -> datetime | None:
        return None if v is None else ensure_utc(v)

    @model_validator(mode="after")
    def _check_acknowledgement(self) -> FallAlertEvent:
        if (self.status == "acknowledged") != (self.acknowledged_at is not None):
            raise ValueError("acknowledged_at is set exactly when status is 'acknowledged'")
        return self
```

In `src/digitaltwin/schemas/__init__.py`, export it:

```python
"""Pydantic validation contracts shared by the simulator, worker, and firmware."""

from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

__all__ = ["AxisVector", "TelemetrySample", "InferenceResult", "FallAlertEvent"]
```

Run: `uv run python -c "from digitaltwin.schemas import FallAlertEvent"`. Expected: no output, exit 0.

- [ ] **Step 2: Write the failing tests**

`tests/test_alert_schema.py`:

```python
from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from digitaltwin.ingest import validate_alert_message, validate_inference_message
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

T0 = datetime(2026, 12, 5, 17, 44, 49, tzinfo=UTC)


def event(**overrides) -> dict:
    data = {
        "schema_version": 1,
        "alert_id": str(uuid4()),
        "device_id": "phyphox-iphone-01",
        "status": "open",
        "opened_at": T0.isoformat(),
        "acknowledged_at": None,
        "prediction_count": 2,
        "peak_score": 0.93,
        "mode": "real",
        "changed_at": (T0 + timedelta(seconds=4)).isoformat(),
    }
    data.update(overrides)
    return data


def test_open_alert_is_valid() -> None:
    parsed = FallAlertEvent.model_validate(event())
    assert parsed.status == "open"
    assert parsed.acknowledged_at is None


def test_acknowledged_alert_needs_acknowledged_at() -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(status="acknowledged"))
    parsed = FallAlertEvent.model_validate(
        event(status="acknowledged", acknowledged_at=(T0 + timedelta(minutes=1)).isoformat())
    )
    assert parsed.acknowledged_at is not None


def test_open_alert_must_not_carry_acknowledged_at() -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(acknowledged_at=T0.isoformat()))


@pytest.mark.parametrize(
    "overrides",
    [
        {"schema_version": 2},
        {"device_id": "bad/id"},
        {"status": "closed"},
        {"prediction_count": 0},
        {"mode": "other"},
        {"opened_at": datetime(2026, 12, 5, 17, 0, tzinfo=timezone(timedelta(hours=1))).isoformat()},
        {"extra": 1},
    ],
)
def test_invalid_events_are_rejected(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        FallAlertEvent.model_validate(event(**overrides))


def test_validate_alert_message_checks_topic_and_device() -> None:
    payload = FallAlertEvent.model_validate(event()).model_dump_json()
    parsed = validate_alert_message("fall/v1/devices/phyphox-iphone-01/alert", payload)
    assert parsed.device_id == "phyphox-iphone-01"
    with pytest.raises(ValueError):
        validate_alert_message("fall/v1/devices/other/alert", payload)
    with pytest.raises(ValueError):
        validate_alert_message("fall/v1/devices/phyphox-iphone-01/inference", payload)


def test_validate_inference_message_checks_device() -> None:
    payload = InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=uuid4(),
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=True,
        score=0.8,
        model_version="lstm-base-w600-e19",
        mode="real",
    ).model_dump_json()
    assert validate_inference_message("fall/v1/devices/dev-1/inference", payload).label is True
    with pytest.raises(ValueError):
        validate_inference_message("fall/v1/devices/dev-2/inference", payload)
```

Append to `tests/test_topics.py`:

```python
from digitaltwin.topics import ALERT_TOPIC, alert_topic, parse_alert_topic  # noqa: E402


def test_alert_topic_round_trip():
    assert ALERT_TOPIC == "fall/v1/devices/{device_id}/alert"
    assert alert_topic("phyphox-iphone-01") == "fall/v1/devices/phyphox-iphone-01/alert"
    assert parse_alert_topic(alert_topic("abc-123")) == "abc-123"


@pytest.mark.parametrize(
    "topic",
    ["fall/v1/devices/x/telemetry", "fall/v1/devices//alert", "fall/v1/devices/a/b/alert"],
)
def test_parse_alert_topic_rejects(topic):
    with pytest.raises(ValueError):
        parse_alert_topic(topic)
```

(If ruff's isort complains about the import placement, move the import into the file's top import block instead of keeping the `noqa`.)

- [ ] **Step 3: Run the tests and confirm they fail**

Run: `uv run pytest tests/test_alert_schema.py tests/test_topics.py -q`
Expected: collection errors, `ImportError: cannot import name 'validate_alert_message'` and `cannot import name 'ALERT_TOPIC'`.

- [ ] **Step 4: Implement the topic and the validators**

In `src/digitaltwin/topics.py`, add next to the existing patterns and helpers:

```python
_ALERT_RE = re.compile(r"^fall/v1/devices/(?P<device_id>[^/]+)/alert$")

ALERT_TOPIC = "fall/v1/devices/{device_id}/alert"


def alert_topic(device_id: str) -> str:
    return ALERT_TOPIC.format(device_id=device_id)


def parse_alert_topic(topic: str) -> str:
    match = _ALERT_RE.fullmatch(topic)
    if match is None:
        raise ValueError(f"not an alert topic: {topic!r}")
    return match.group("device_id")
```

Replace `src/digitaltwin/ingest.py` with:

```python
"""Inbound MQTT message validation: topic + payload -> validated contract (spec/01, spec/08)."""

from __future__ import annotations

from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample
from digitaltwin.topics import parse_alert_topic, parse_inference_topic, parse_telemetry_topic


def _check_device(topic_device: str, payload_device: str) -> None:
    if payload_device != topic_device:
        raise ValueError(
            f"topic/payload device_id mismatch: topic={topic_device!r} payload={payload_device!r}"
        )


def validate_telemetry_message(topic: str, payload: bytes | str) -> TelemetrySample:
    """Validate one inbound telemetry message, raising ``ValueError`` on any rejection.

    Rejections: not a telemetry topic, malformed JSON, an unsupported schema
    version or other contract violation, or a ``device_id`` that does not match
    the device segment of the topic.
    """
    device_id = parse_telemetry_topic(topic)
    sample = TelemetrySample.model_validate_json(payload)
    _check_device(device_id, sample.device_id)
    return sample


def validate_inference_message(topic: str, payload: bytes | str) -> InferenceResult:
    """Validate one inference message; same rejections as telemetry."""
    device_id = parse_inference_topic(topic)
    result = InferenceResult.model_validate_json(payload)
    _check_device(device_id, result.device_id)
    return result


def validate_alert_message(topic: str, payload: bytes | str) -> FallAlertEvent:
    """Validate one fall-alert announcement; same rejections as telemetry."""
    device_id = parse_alert_topic(topic)
    event = FallAlertEvent.model_validate_json(payload)
    _check_device(device_id, event.device_id)
    return event
```

Check that `tests/test_ingest.py` does not assert the exact old mismatch message: `grep -n "mismatch" tests/test_ingest.py`. The new message text is identical, so it should still match.

- [ ] **Step 5: Run the tests and confirm they pass**

Run: `uv run pytest -q`
Expected: all pass (350 + the new tests), 1 skipped.

- [ ] **Step 6: Commit**

```bash
git add src/digitaltwin/schemas/alert.py src/digitaltwin/schemas/__init__.py src/digitaltwin/topics.py src/digitaltwin/ingest.py tests/test_alert_schema.py tests/test_topics.py
git commit -m "feat: add the fall-alert announcement contract and topic"
```

---

### Task 2: Bridge announces alert changes

**Files:**
- Modify: `src/digitaltwin/bridge/alerts.py`, `src/digitaltwin/bridge/twin.py`, `src/digitaltwin/bridge/app.py`
- Test: `tests/test_bridge_alerts.py`, `tests/test_bridge_app.py` (append)

The alert logic does not change. The bridge only remembers the latest `FallAlertEvent` per device, and a task publishes it retained at QoS 1 whenever it changes. A topic only needs its latest state, so "latest wins" is correct, and after a reconnect it republishes everything.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_bridge_alerts.py` (reuse its existing helpers if it already has a prediction builder; otherwise this block is self-contained):

```python
from datetime import UTC, datetime, timedelta  # noqa: E402
from uuid import uuid4  # noqa: E402

from digitaltwin.bridge.alerts import AlertBook, alert_event  # noqa: E402
from digitaltwin.schemas.inference import InferenceResult  # noqa: E402

_T = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _fall(score: float = 0.8) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=uuid4(),
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=_T,
        window_end_utc=_T + timedelta(seconds=24),
        label=True,
        score=score,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def test_alert_event_reflects_an_open_alert() -> None:
    book = AlertBook()
    book.on_prediction(_fall(0.8))
    event = alert_event(book.current, changed_at=_T)
    assert event.status == "open"
    assert event.alert_id == book.current.id
    assert event.prediction_count == 1
    assert event.peak_score == 0.8
    assert event.acknowledged_at is None
    assert event.opened_at == _T + timedelta(seconds=24)


def test_alert_event_reflects_an_acknowledged_alert() -> None:
    book = AlertBook()
    book.on_prediction(_fall())
    closed = book.acknowledge(book.current.id, at=_T + timedelta(minutes=1))
    event = alert_event(closed, changed_at=_T + timedelta(minutes=1))
    assert event.status == "acknowledged"
    assert event.acknowledged_at == _T + timedelta(minutes=1)
```

Append to `tests/test_bridge_app.py`:

```python
from uuid import UUID  # noqa: E402

from digitaltwin.bridge.app import publish_alert_events  # noqa: E402


class FakeMqtt:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict, int, bool]] = []

    async def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.published.append((topic, json.loads(payload), qos, retain))


def test_alert_changes_are_remembered_latest_per_device() -> None:
    hub = make_hub()
    assert hub.latest_alert_events() == []
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    [opened] = hub.latest_alert_events()
    assert (opened.status, opened.prediction_count) == ("open", 1)
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    [extended] = hub.latest_alert_events()
    assert extended.prediction_count == 2
    hub.acknowledge(extended.alert_id)
    [acked] = hub.latest_alert_events()
    assert acked.status == "acknowledged"
    assert acked.acknowledged_at == T0


def test_repeated_ack_is_not_reannounced() -> None:
    hub = make_hub()
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    alert_id = hub.latest_alert_events()[0].alert_id
    hub.acknowledge(alert_id)
    [first] = hub.latest_alert_events()
    hub.acknowledge(alert_id)
    assert hub.latest_alert_events()[0] is first


async def test_alert_publisher_sends_retained_qos1_latest_state() -> None:
    hub = make_hub()
    client = FakeMqtt()
    task = asyncio.create_task(publish_alert_events(hub, client))
    hub.on_message("fall/v1/devices/dev-1/telemetry", telemetry_payload(0))
    hub.on_message("fall/v1/devices/dev-1/inference", fall_payload())
    await asyncio.sleep(0.01)
    topic, payload, qos, retain = client.published[-1]
    assert (topic, payload["status"], qos, retain) == ("fall/v1/devices/dev-1/alert", "open", 1, True)
    count = len(client.published)
    hub.acknowledge(UUID(payload["alert_id"]))
    await asyncio.sleep(0.01)
    assert len(client.published) == count + 1
    assert client.published[-1][1]["status"] == "acknowledged"
    task.cancel()
```

- [ ] **Step 2: Run and confirm failure**

Run: `uv run pytest tests/test_bridge_alerts.py tests/test_bridge_app.py -q`
Expected: `ImportError: cannot import name 'alert_event'` and `cannot import name 'publish_alert_events'`.

- [ ] **Step 3: Implement**

In `src/digitaltwin/bridge/alerts.py`, add these imports and the function below `class FallAlert`:

```python
from digitaltwin.schemas._common import SUPPORTED_SCHEMA_VERSION
from digitaltwin.schemas.alert import FallAlertEvent


def alert_event(alert: FallAlert, *, changed_at: datetime) -> FallAlertEvent:
    """The announcement of an alert's current state (spec/08)."""
    return FallAlertEvent(
        schema_version=SUPPORTED_SCHEMA_VERSION,
        alert_id=alert.id,
        device_id=alert.device_id,
        status="open" if alert.acknowledged_at is None else "acknowledged",
        opened_at=alert.opened_at,
        acknowledged_at=alert.acknowledged_at,
        prediction_count=len(alert.prediction_ids),
        peak_score=alert.peak_score,
        mode=alert.mode,
        changed_at=changed_at,
    )
```

In `src/digitaltwin/bridge/twin.py`, add this property to `Twin` after `acknowledge`:

```python
    @property
    def alert(self) -> FallAlert | None:
        """The open fall alert of the followed device, if any."""
        return self._alerts.current
```

In `src/digitaltwin/bridge/app.py`:

1. Imports: add `from digitaltwin.bridge.alerts import FallAlert, alert_event`, `from digitaltwin.ingest import validate_inference_message, validate_telemetry_message` (replacing the single `validate_telemetry_message` import), `from digitaltwin.schemas.alert import FallAlertEvent`, and `alert_topic` to the `digitaltwin.topics` import. Remove the now-unused `InferenceResult` and `parse_inference_topic` imports, and delete the private `_validate_inference_message` function (its behaviour now lives in `ingest.validate_inference_message`).
2. In `TwinHub.__init__`, after `self._subscribers = set()`:

```python
        self._alert_events: dict[str, FallAlertEvent] = {}
        self._alert_change = asyncio.Event()
```

3. Replace `on_message`, `acknowledge` and add the helpers:

```python
    def on_message(self, topic: str, payload: bytes | str) -> None:
        alert_changed = False
        try:
            if topic.endswith("/telemetry"):
                sample = validate_telemetry_message(topic, payload)
                changed = self.twin.on_telemetry(sample, received_at=self._clock())
            elif topic.endswith("/inference"):
                changed = self.twin.on_prediction(validate_inference_message(topic, payload))
                alert_changed = changed
            else:
                return
        except (ValueError, ValidationError) as exc:
            logger.warning("rejected message on %s: %s", topic, exc)
            return
        if alert_changed:
            self._announce(self.twin.alert)
        if changed:
            self._publish()

    def acknowledge(self, alert_id: UUID) -> Snapshot:
        current = self.twin.alert
        closed = self.twin.acknowledge(alert_id, at=self._wallclock())
        if current is not None and current.id == alert_id:
            self._announce(closed)
        self._publish()
        return self.twin.snapshot()

    def latest_alert_events(self) -> list[FallAlertEvent]:
        """The latest announcement per device, for the retained alert topic (spec/08)."""
        return list(self._alert_events.values())

    async def alert_changed(self) -> None:
        await self._alert_change.wait()
        self._alert_change.clear()

    def _announce(self, alert: FallAlert | None) -> None:
        if alert is None:
            return
        self._alert_events[alert.device_id] = alert_event(alert, changed_at=self._wallclock())
        self._alert_change.set()
```

4. Add this module-level coroutine after `sse_events`:

```python
async def publish_alert_events(hub: TwinHub, client: Any) -> None:
    """Publish each device's latest alert announcement, retained at QoS 1, whenever it changes.

    Only the latest state matters on a retained topic, so a new connection simply republishes it.
    """
    published: dict[str, FallAlertEvent] = {}
    while True:
        for event in hub.latest_alert_events():
            if published.get(event.device_id) != event:
                await client.publish(
                    alert_topic(event.device_id), event.model_dump_json(), qos=1, retain=True
                )
                published[event.device_id] = event
        await hub.alert_changed()
```

5. In `_mqtt_loop`, replace the body inside `async with Client(...) as client:` with:

```python
                for topic in SUBSCRIPTIONS:
                    await client.subscribe(topic, qos=0)
                logger.info("subscribed to %s", ", ".join(SUBSCRIPTIONS))
                alerts = asyncio.create_task(publish_alert_events(hub, client))
                try:
                    async for message in client.messages:
                        hub.on_message(str(message.topic), message.payload)
                finally:
                    alerts.cancel()
                    with contextlib.suppress(asyncio.CancelledError, MqttError):
                        await alerts
```

6. Update the module docstring's first line to: `"""Avatar bridge: subscribes to telemetry and inference over MQTT, pushes twin state, announces alerts (spec/07, spec/08).`

- [ ] **Step 4: Run and confirm pass**

Run: `uv run pytest -q`
Expected: all pass, including every existing `tests/test_bridge_*.py` test unchanged.

- [ ] **Step 5: Commit**

```bash
git add src/digitaltwin/bridge tests/test_bridge_alerts.py tests/test_bridge_app.py
git commit -m "feat: announce fall-alert changes from the bridge on a retained MQTT topic"
```

---

### Task 3: Broker identities

**Files:**
- Modify: `docker/mosquitto/acl.conf`, `scripts/gen-mosquitto-auth.sh`, `.env.example`, `tests/test_phyphox_acl.py`
- Test: `tests/test_fiware_acl.py` (create)

- [ ] **Step 1: Write the failing tests**

`tests/test_fiware_acl.py`:

```python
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
```

In `tests/test_phyphox_acl.py`, replace `test_bridge_only_reads_telemetry_and_inference` with:

```python
def test_bridge_reads_telemetry_and_inference_and_announces_alerts() -> None:
    assert acl_for("bridge") == {
        ("read", "fall/v1/devices/+/telemetry"),
        ("read", "fall/v1/devices/+/inference"),
        ("write", "fall/v1/devices/+/alert"),
    }
```

- [ ] **Step 2: Run and confirm failure**

Run: `uv run pytest tests/test_fiware_acl.py tests/test_phyphox_acl.py -q`
Expected: 3 failures (empty sets for `context` and `iotagent`, and `bridge` missing the write).

- [ ] **Step 3: Implement**

In `docker/mosquitto/acl.conf`, add to the `bridge` block (after its two read lines):

```
topic write fall/v1/devices/+/alert
```

and append:

```
# FIWARE context service (spec/08): reads the twin, publishes IoT Agent JSON measures.
# "falltwin" is the IoT Agent apikey (it routes, it does not authenticate).
user context
topic read fall/v1/devices/+/telemetry
topic read fall/v1/devices/+/inference
topic read fall/v1/devices/+/alert
topic write /json/falltwin/+/attrs

# IoT Agent JSON (spec/08): its topics all live under the empty first level ("/...").
user iotagent
topic read /#
topic write /#
```

Change the bridge block's comment line to `# Avatar bridge (spec/07): reads telemetry and predictions; announces fall alerts (spec/08).`

In `scripts/gen-mosquitto-auth.sh`, after the `BRIDGE_PASS=` line add:

```bash
CONTEXT_USER="${CONTEXT_MQTT_USERNAME:-context}"
CONTEXT_PASS="${CONTEXT_MQTT_PASSWORD:-context-dev-password}"
IOTA_USER="${IOTA_MQTT_USERNAME:-iotagent}"
IOTA_PASS="${IOTA_MQTT_PASSWORD:-iotagent-dev-password}"
```

and after the `mosquitto_passwd -b /work/passwd.new '${BRIDGE_USER}' ...` line add:

```bash
         mosquitto_passwd -b /work/passwd.new '${CONTEXT_USER}' '${CONTEXT_PASS}' && \
         mosquitto_passwd -b /work/passwd.new '${IOTA_USER}' '${IOTA_PASS}' && \
```

Update the final `echo` to list `${CONTEXT_USER}, ${IOTA_USER}` too.

In `.env.example`, after the bridge block add:

```bash
# FIWARE context layer (spec/08, profile "fiware"): broker accounts for the context service and
# the IoT Agent, the Cygnus database password, and loopback ports for Orion and the IoT Agent.
CONTEXT_MQTT_USERNAME=context
CONTEXT_MQTT_PASSWORD=context-dev-password
IOTA_MQTT_USERNAME=iotagent
IOTA_MQTT_PASSWORD=iotagent-dev-password
CYGNUS_DB_PASSWORD=replace-with-a-local-cygnus-password
ORION_PORT=1026
IOTA_NORTH_PORT=4041
```

- [ ] **Step 4: Run and confirm pass**

Run: `uv run pytest -q && bash -n scripts/gen-mosquitto-auth.sh`
Expected: all pass; `bash -n` prints nothing.

- [ ] **Step 5: Commit**

```bash
git add docker/mosquitto/acl.conf scripts/gen-mosquitto-auth.sh .env.example tests/test_fiware_acl.py tests/test_phyphox_acl.py
git commit -m "feat: add broker identities for the context service and the IoT Agent"
```

---

### Task 4: Context contracts: settings, device map, measures

**Files:**
- Create: `src/digitaltwin/context/__init__.py`, `src/digitaltwin/context/config.py`, `src/digitaltwin/context/measures.py`, `configs/context.yaml`
- Modify: `src/digitaltwin/config.py`
- Test: `tests/test_context_config.py`, `tests/test_context_measures.py`

- [ ] **Step 1: Write the contracts**

`src/digitaltwin/context/__init__.py`:

```python
"""FIWARE context layer (spec/08): mirrors the twin's context into Orion through IoT Agent JSON."""
```

`src/digitaltwin/context/config.py`:

```python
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
```

`configs/context.yaml`:

```yaml
# FIWARE context layer (spec/08): devices mirrored into Orion and the wearer each one belongs to.
# Every device here is provisioned in the IoT Agent with three entities (Device, Person, FallAlert).
devices:
  - device_id: phyphox-iphone-01
    wearer_id: wearer-01
  - device_id: demo-esp32-01
    wearer_id: sim-wearer
```

`src/digitaltwin/context/measures.py`:

```python
"""NGSI names, IoT Agent ids and the compact measures the context service publishes (spec/08)."""

from __future__ import annotations

from digitaltwin.bridge.activity import Activity
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

FIWARE_SERVICE = "falldetection"
FIWARE_SERVICE_PATH = "/"

Measures = dict[str, str | float | bool | None]

# (object_id on the wire, NGSI attribute name, NGSI type) per entity type.
DEVICE_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("s", "deviceState", "Text"),
    ("f", "fallDetected", "Boolean"),
    ("p", "fallScore", "Number"),
    ("m", "modelVersion", "Text"),
    ("d", "detectorMode", "Text"),
)
PERSON_ATTRS: tuple[tuple[str, str, str], ...] = (("a", "activity", "Text"),)
ALERT_ATTRS: tuple[tuple[str, str, str], ...] = (
    ("i", "alertId", "Text"),
    ("st", "status", "Text"),
    ("oi", "dateIssued", "DateTime"),
    ("ak", "dateAcknowledged", "DateTime"),
    ("n", "predictionCount", "Number"),
    ("pk", "peakScore", "Number"),
)


def device_entity_id(device_id: str) -> str:
    return f"urn:ngsi-ld:Device:{device_id}"


def person_entity_id(wearer_id: str) -> str:
    return f"urn:ngsi-ld:Person:{wearer_id}"


def alert_entity_id(device_id: str) -> str:
    return f"urn:ngsi-ld:FallAlert:{device_id}"


def wearer_iot_id(device_id: str) -> str:
    return f"wearer-{device_id}"


def alert_iot_id(device_id: str) -> str:
    return f"alert-{device_id}"


def attrs_topic(apikey: str, iot_id: str) -> str:
    return f"/json/{apikey}/{iot_id}/attrs"


def presence_measures(online: bool) -> Measures:
    return {"s": "online" if online else "offline"}


def prediction_measures(p: InferenceResult) -> Measures:
    return {"f": p.label, "p": p.score, "m": p.model_version, "d": p.mode}


def activity_measures(activity: Activity) -> Measures:
    return {"a": activity}


def alert_measures(e: FallAlertEvent) -> Measures:
    return {
        "i": str(e.alert_id),
        "st": e.status,
        "oi": e.opened_at.isoformat(),
        "ak": None if e.acknowledged_at is None else e.acknowledged_at.isoformat(),
        "n": e.prediction_count,
        "pk": e.peak_score,
    }
```

In `src/digitaltwin/config.py`, add after the bridge block (before `log_level`):

```python
    # FIWARE context layer (spec/08). Activity thresholds are the bridge's (ADR 0002).
    context_mqtt_username: str = "context"
    context_mqtt_password: str = ""
    context_config_path: Path = Path("configs/context.yaml")
    context_offline_after_s: float = 3.0
    fiware_apikey: str = "falltwin"
    orion_url: str = "http://localhost:1026"
    iot_agent_url: str = "http://localhost:4041"
    cygnus_notify_url: str = "http://cygnus:5054/notify"
```

Run: `uv run python -c "import digitaltwin.context.measures, digitaltwin.context.config"`. Expected: exit 0.

- [ ] **Step 2: Write the failing tests**

`tests/test_context_config.py`:

```python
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
```

`tests/test_context_measures.py`:

```python
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.context.measures import (
    ALERT_ATTRS,
    DEVICE_ATTRS,
    PERSON_ATTRS,
    activity_measures,
    alert_entity_id,
    alert_iot_id,
    alert_measures,
    attrs_topic,
    device_entity_id,
    person_entity_id,
    prediction_measures,
    presence_measures,
    wearer_iot_id,
)
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def prediction() -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=uuid4(),
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=True,
        score=0.8,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def alert(status: str = "open") -> FallAlertEvent:
    return FallAlertEvent(
        schema_version=1,
        alert_id=uuid4(),
        device_id="dev-1",
        status=status,
        opened_at=T0,
        acknowledged_at=T0 + timedelta(minutes=1) if status == "acknowledged" else None,
        prediction_count=2,
        peak_score=0.93,
        mode="real",
        changed_at=T0,
    )


def object_ids(table) -> set[str]:
    return {object_id for object_id, _, _ in table}


def test_ids_and_topic() -> None:
    assert device_entity_id("dev-1") == "urn:ngsi-ld:Device:dev-1"
    assert person_entity_id("wearer-1") == "urn:ngsi-ld:Person:wearer-1"
    assert alert_entity_id("dev-1") == "urn:ngsi-ld:FallAlert:dev-1"
    assert wearer_iot_id("dev-1") == "wearer-dev-1"
    assert alert_iot_id("dev-1") == "alert-dev-1"
    assert attrs_topic("falltwin", "dev-1") == "/json/falltwin/dev-1/attrs"


def test_measures_use_only_provisioned_object_ids() -> None:
    assert set(presence_measures(True)) | set(prediction_measures(prediction())) <= object_ids(
        DEVICE_ATTRS
    )
    assert set(activity_measures("walking")) <= object_ids(PERSON_ATTRS)
    assert set(alert_measures(alert())) == object_ids(ALERT_ATTRS)


def test_measure_values_keep_json_types() -> None:
    assert presence_measures(False) == {"s": "offline"}
    assert prediction_measures(prediction()) == {
        "f": True,
        "p": 0.8,
        "m": "lstm-base-w600-e19",
        "d": "real",
    }
    open_alert = alert_measures(alert())
    assert open_alert["st"] == "open" and open_alert["ak"] is None and open_alert["n"] == 2
    acked = alert_measures(alert("acknowledged"))
    assert acked["ak"] == (T0 + timedelta(minutes=1)).isoformat()
```

- [ ] **Step 3: Run**

Run: `uv run pytest tests/test_context_config.py tests/test_context_measures.py -q`
Expected: PASS. The contract is the implementation here (pure data and mapping functions), so these tests pin it. If any fail, fix the contract, not the tests.

- [ ] **Step 4: Full suite, lint, commit**

```bash
uv run pytest -q && uv run ruff check src tests && uv run ruff format --check src tests
git add src/digitaltwin/context src/digitaltwin/config.py configs/context.yaml tests/test_context_config.py tests/test_context_measures.py
git commit -m "feat(context): add the context device map, NGSI names and measure mapping"
```

---

### Task 5: Context state and change tracking

**Files:**
- Create: `src/digitaltwin/context/state.py`
- Test: `tests/test_context_state.py`

- [ ] **Step 1: Write the interface (signatures only)**

`src/digitaltwin/context/state.py`:

```python
"""Per-device twin context and change tracking for the context service (spec/08).

Pure and clock-injected: callers pass receive times (monotonic seconds), so it is testable.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from digitaltwin.bridge.activity import Activity, ActivityEstimator, ActivityThresholds
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.measures import Measures
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import TelemetrySample


@dataclass(frozen=True)
class Update:
    """Measures for one IoT Agent device (one Orion entity)."""

    iot_id: str
    measures: Measures


class ContextState:
    def __init__(
        self,
        devices: Sequence[ContextDevice],
        thresholds: ActivityThresholds,
        *,
        window_s: float,
        offline_after_s: float,
    ) -> None:
        raise NotImplementedError

    def knows(self, device_id: str) -> bool:
        raise NotImplementedError

    def on_telemetry(self, sample: TelemetrySample, *, received_at: float) -> list[Update]:
        raise NotImplementedError

    def on_prediction(self, prediction: InferenceResult) -> list[Update]:
        raise NotImplementedError

    def on_alert(self, event: FallAlertEvent) -> list[Update]:
        raise NotImplementedError

    def tick(self, now: float) -> list[Update]:
        raise NotImplementedError

    def full_state(self) -> list[Update]:
        raise NotImplementedError


class ChangeTracker:
    """Remembers what each IoT device was last sent and lets only changed measures through."""

    def __init__(self) -> None:
        self._sent: dict[str, Measures] = {}

    def filter(self, update: Update) -> Update | None:
        raise NotImplementedError

    def reset(self) -> None:
        raise NotImplementedError
```

Run: `uv run python -c "import digitaltwin.context.state"`. Expected: exit 0.

- [ ] **Step 2: Write the failing boundary tests**

`tests/test_context_state.py`:

```python
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.state import ChangeTracker, ContextState, Update
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


def make_state() -> ContextState:
    return ContextState(
        (ContextDevice("dev-1", "wearer-1"),),
        ActivityThresholds(walking_from=0.6, running_from=4.5),
        window_s=2.0,
        offline_after_s=3.0,
    )


def sample(seq: int, device_id: str = "dev-1") -> TelemetrySample:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=BOOT,
        seq=seq,
        ts_utc=T0 + timedelta(seconds=seq / 25),
        accel=AxisVector(x=0.0, y=0.0, z=9.81),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    )


def prediction(label: bool = True, score: float = 0.8) -> InferenceResult:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=BOOT,
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=label,
        score=score,
        model_version="lstm-base-w600-e19",
        mode="real",
    )


def alert_event() -> FallAlertEvent:
    return FallAlertEvent(
        schema_version=1,
        alert_id=uuid4(),
        device_id="dev-1",
        status="open",
        opened_at=T0,
        acknowledged_at=None,
        prediction_count=1,
        peak_score=0.8,
        mode="real",
        changed_at=T0,
    )


def test_unknown_devices_are_ignored() -> None:
    state = make_state()
    assert not state.knows("other")
    assert state.on_telemetry(sample(0, "other"), received_at=0.0) == []


def test_first_sample_reports_online_and_unknown_activity() -> None:
    assert make_state().on_telemetry(sample(0), received_at=0.0) == [
        Update("dev-1", {"s": "online"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]


def test_activity_settles_after_a_full_window() -> None:
    state = make_state()
    updates = [state.on_telemetry(sample(seq), received_at=seq / 25) for seq in range(60)]
    assert updates[-1][-1] == Update("wearer-dev-1", {"a": "still"})


def test_prediction_and_alert_map_to_their_entities() -> None:
    state = make_state()
    [update] = state.on_prediction(prediction())
    assert update == Update(
        "dev-1", {"f": True, "p": 0.8, "m": "lstm-base-w600-e19", "d": "real"}
    )
    event = alert_event()
    [update] = state.on_alert(event)
    assert update.iot_id == "alert-dev-1"
    assert update.measures["i"] == str(event.alert_id)


def test_tick_marks_offline_once_and_resets_activity() -> None:
    state = make_state()
    state.on_telemetry(sample(0), received_at=0.0)
    assert state.tick(2.0) == []
    assert state.tick(3.5) == [
        Update("dev-1", {"s": "offline"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]
    assert state.tick(10.0) == []


def test_full_state_covers_every_known_value() -> None:
    state = make_state()
    assert state.full_state() == [
        Update("dev-1", {"s": "offline"}),
        Update("wearer-dev-1", {"a": "unknown"}),
    ]
    state.on_telemetry(sample(0), received_at=0.0)
    state.on_prediction(prediction())
    state.on_alert(alert_event())
    ids = [u.iot_id for u in state.full_state()]
    assert ids == ["dev-1", "wearer-dev-1", "dev-1", "alert-dev-1"]


def test_change_tracker_passes_only_changes() -> None:
    tracker = ChangeTracker()
    assert tracker.filter(Update("d", {"s": "online", "p": 0.1})) == Update(
        "d", {"s": "online", "p": 0.1}
    )
    assert tracker.filter(Update("d", {"s": "online", "p": 0.1})) is None
    assert tracker.filter(Update("d", {"s": "online", "p": 0.2})) == Update("d", {"p": 0.2})
    tracker.reset()
    assert tracker.filter(Update("d", {"s": "online"})) == Update("d", {"s": "online"})
```

- [ ] **Step 3: Run and confirm failure**

Run: `uv run pytest tests/test_context_state.py -q`
Expected: every test fails with `NotImplementedError`.

- [ ] **Step 4: Implement**

Replace the two classes' bodies in `src/digitaltwin/context/state.py` (keep `Update` and the imports; add the imports shown):

```python
from digitaltwin.context.measures import (
    Measures,
    activity_measures,
    alert_iot_id,
    alert_measures,
    prediction_measures,
    presence_measures,
    wearer_iot_id,
)


@dataclass
class _Device:
    device_id: str
    estimator: ActivityEstimator
    online: bool = False
    last_received: float | None = None
    activity: Activity = "unknown"
    prediction: InferenceResult | None = None
    alert: FallAlertEvent | None = field(default=None)


class ContextState:
    def __init__(
        self,
        devices: Sequence[ContextDevice],
        thresholds: ActivityThresholds,
        *,
        window_s: float,
        offline_after_s: float,
    ) -> None:
        self._thresholds = thresholds
        self._window_s = window_s
        self._offline_after_s = offline_after_s
        self._devices = {
            d.device_id: _Device(d.device_id, ActivityEstimator(thresholds, window_s))
            for d in devices
        }

    def knows(self, device_id: str) -> bool:
        return device_id in self._devices

    def on_telemetry(self, sample: TelemetrySample, *, received_at: float) -> list[Update]:
        d = self._devices.get(sample.device_id)
        if d is None:
            return []
        d.last_received = received_at
        d.online = True
        d.activity = d.estimator.add(sample)
        return [self._presence(d), self._activity(d)]

    def on_prediction(self, prediction: InferenceResult) -> list[Update]:
        d = self._devices.get(prediction.device_id)
        if d is None:
            return []
        d.prediction = prediction
        return [Update(d.device_id, prediction_measures(prediction))]

    def on_alert(self, event: FallAlertEvent) -> list[Update]:
        d = self._devices.get(event.device_id)
        if d is None:
            return []
        d.alert = event
        return [Update(alert_iot_id(d.device_id), alert_measures(event))]

    def tick(self, now: float) -> list[Update]:
        updates: list[Update] = []
        for d in self._devices.values():
            if not d.online or d.last_received is None:
                continue
            if now - d.last_received <= self._offline_after_s:
                continue
            d.online = False
            d.activity = "unknown"
            d.estimator = ActivityEstimator(self._thresholds, self._window_s)
            updates += [self._presence(d), self._activity(d)]
        return updates

    def full_state(self) -> list[Update]:
        updates: list[Update] = []
        for d in self._devices.values():
            updates += [self._presence(d), self._activity(d)]
            if d.prediction is not None:
                updates.append(Update(d.device_id, prediction_measures(d.prediction)))
            if d.alert is not None:
                updates.append(Update(alert_iot_id(d.device_id), alert_measures(d.alert)))
        return updates

    @staticmethod
    def _presence(d: _Device) -> Update:
        return Update(d.device_id, presence_measures(d.online))

    @staticmethod
    def _activity(d: _Device) -> Update:
        return Update(wearer_iot_id(d.device_id), activity_measures(d.activity))


class ChangeTracker:
    """Remembers what each IoT device was last sent and lets only changed measures through."""

    def __init__(self) -> None:
        self._sent: dict[str, Measures] = {}

    def filter(self, update: Update) -> Update | None:
        sent = self._sent.setdefault(update.iot_id, {})
        changed = {k: v for k, v in update.measures.items() if k not in sent or sent[k] != v}
        if not changed:
            return None
        sent.update(changed)
        return Update(update.iot_id, changed)

    def reset(self) -> None:
        self._sent.clear()
```

- [ ] **Step 5: Run and confirm pass**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add src/digitaltwin/context/state.py tests/test_context_state.py
git commit -m "feat(context): track per-device twin context and publish only changes"
```

---

### Task 6: Context service (MQTT in, IoT Agent measures out)

**Files:**
- Create: `src/digitaltwin/context/app.py`
- Modify: `pyproject.toml`
- Test: `tests/test_context_app.py`

- [ ] **Step 1: Write the interface**

`src/digitaltwin/context/app.py`, shape first:

```python
"""Context service (spec/08): MQTT twin messages → IoT Agent JSON measures, only on change."""

from __future__ import annotations

import time
from collections.abc import Callable

from digitaltwin.context.state import ContextState

Outgoing = list[tuple[str, str]]  # (MQTT topic, JSON payload)


class ContextService:
    def __init__(
        self, state: ContextState, *, apikey: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        raise NotImplementedError

    def on_message(self, topic: str, payload: bytes | str) -> Outgoing:
        raise NotImplementedError

    def tick(self) -> Outgoing:
        raise NotImplementedError

    def resync(self) -> Outgoing:
        """Forget what was sent and return the full current state (after every (re)connect)."""
        raise NotImplementedError
```

- [ ] **Step 2: Write the failing tests**

`tests/test_context_app.py`:

```python
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.context.app import ContextService
from digitaltwin.context.config import ContextDevice
from digitaltwin.context.state import ContextState
from digitaltwin.schemas.alert import FallAlertEvent
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample

T0 = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
BOOT = uuid4()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def make_service(clock: FakeClock | None = None) -> ContextService:
    state = ContextState(
        (ContextDevice("dev-1", "wearer-1"),),
        ActivityThresholds(walking_from=0.6, running_from=4.5),
        window_s=2.0,
        offline_after_s=3.0,
    )
    return ContextService(state, apikey="falltwin", clock=clock or FakeClock())


def telemetry(seq: int, device_id: str = "dev-1") -> bytes:
    return TelemetrySample(
        schema_version=1,
        device_id=device_id,
        boot_id=BOOT,
        seq=seq,
        ts_utc=T0 + timedelta(seconds=seq / 25),
        accel=AxisVector(x=0.0, y=0.0, z=9.81),
        gyro=AxisVector(x=0.0, y=0.0, z=0.0),
    ).model_dump_json().encode()


def inference() -> bytes:
    return InferenceResult(
        schema_version=1,
        prediction_id=uuid4(),
        device_id="dev-1",
        boot_id=BOOT,
        window_start_seq=0,
        window_end_seq=599,
        window_start_utc=T0,
        window_end_utc=T0 + timedelta(seconds=24),
        label=True,
        score=0.8,
        model_version="lstm-base-w600-e19",
        mode="real",
    ).model_dump_json().encode()


def alert() -> bytes:
    return FallAlertEvent(
        schema_version=1,
        alert_id=uuid4(),
        device_id="dev-1",
        status="open",
        opened_at=T0,
        acknowledged_at=None,
        prediction_count=1,
        peak_score=0.8,
        mode="real",
        changed_at=T0,
    ).model_dump_json().encode()


def decoded(out: list[tuple[str, str]]) -> list[tuple[str, dict]]:
    return [(topic, json.loads(payload)) for topic, payload in out]


def test_telemetry_publishes_presence_and_activity_once() -> None:
    service = make_service()
    assert decoded(service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))) == [
        ("/json/falltwin/dev-1/attrs", {"s": "online"}),
        ("/json/falltwin/wearer-dev-1/attrs", {"a": "unknown"}),
    ]
    assert service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(1)) == []


def test_prediction_publishes_device_measures() -> None:
    out = decoded(make_service().on_message("fall/v1/devices/dev-1/inference", inference()))
    assert out == [
        (
            "/json/falltwin/dev-1/attrs",
            {"f": True, "p": 0.8, "m": "lstm-base-w600-e19", "d": "real"},
        )
    ]


def test_alert_publishes_alert_measures() -> None:
    [(topic, measures)] = decoded(
        make_service().on_message("fall/v1/devices/dev-1/alert", alert())
    )
    assert topic == "/json/falltwin/alert-dev-1/attrs"
    assert measures["st"] == "open" and measures["ak"] is None


def test_invalid_and_unknown_messages_publish_nothing() -> None:
    service = make_service()
    assert service.on_message("fall/v1/devices/dev-1/telemetry", b"{not json") == []
    assert service.on_message("fall/v1/devices/dev-2/inference", inference()) == []
    assert service.on_message("fall/v1/devices/other/telemetry", telemetry(0, "other")) == []
    assert service.on_message("fall/v1/other", b"{}") == []


def test_tick_publishes_offline() -> None:
    clock = FakeClock()
    service = make_service(clock)
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    clock.now = 5.0
    assert decoded(service.tick()) == [
        ("/json/falltwin/dev-1/attrs", {"s": "offline"}),
    ]  # activity was already "unknown", so only presence changed


def test_resync_republishes_the_full_state() -> None:
    service = make_service()
    service.on_message("fall/v1/devices/dev-1/telemetry", telemetry(0))
    assert decoded(service.resync()) == [
        ("/json/falltwin/dev-1/attrs", {"s": "online"}),
        ("/json/falltwin/wearer-dev-1/attrs", {"a": "unknown"}),
    ]
```

- [ ] **Step 3: Run and confirm failure**

Run: `uv run pytest tests/test_context_app.py -q`
Expected: failures with `NotImplementedError`.

- [ ] **Step 4: Implement**

Replace `src/digitaltwin/context/app.py` with:

```python
"""Context service (spec/08): MQTT twin messages → IoT Agent JSON measures, only on change.

Reads telemetry, predictions and the bridge's fall-alert announcements; publishes compact measures
to ``/json/<apikey>/<iot device id>/attrs``, which IoT Agent JSON turns into Orion updates.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable

from aiomqtt import Client, MqttError
from pydantic import ValidationError

from digitaltwin.bridge.activity import ActivityThresholds
from digitaltwin.config import Settings
from digitaltwin.context.config import load_devices
from digitaltwin.context.measures import attrs_topic
from digitaltwin.context.state import ChangeTracker, ContextState, Update
from digitaltwin.ingest import (
    validate_alert_message,
    validate_inference_message,
    validate_telemetry_message,
)
from digitaltwin.topics import ALERT_TOPIC, INFERENCE_TOPIC, TELEMETRY_TOPIC

logger = logging.getLogger(__name__)

SUBSCRIPTIONS = (
    TELEMETRY_TOPIC.format(device_id="+"),
    INFERENCE_TOPIC.format(device_id="+"),
    ALERT_TOPIC.format(device_id="+"),
)
RECONNECT_DELAY_S = 1.0
TICK_S = 0.5

Outgoing = list[tuple[str, str]]  # (MQTT topic, JSON payload)


class ContextService:
    def __init__(
        self, state: ContextState, *, apikey: str, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._state = state
        self._apikey = apikey
        self._clock = clock
        self._tracker = ChangeTracker()
        self._ignored: set[str] = set()

    def on_message(self, topic: str, payload: bytes | str) -> Outgoing:
        try:
            if topic.endswith("/telemetry"):
                sample = validate_telemetry_message(topic, payload)
                if not self._known(sample.device_id):
                    return []
                updates = self._state.on_telemetry(sample, received_at=self._clock())
            elif topic.endswith("/inference"):
                prediction = validate_inference_message(topic, payload)
                if not self._known(prediction.device_id):
                    return []
                updates = self._state.on_prediction(prediction)
            elif topic.endswith("/alert"):
                event = validate_alert_message(topic, payload)
                if not self._known(event.device_id):
                    return []
                updates = self._state.on_alert(event)
            else:
                return []
        except (ValueError, ValidationError) as exc:
            logger.warning("rejected message on %s: %s", topic, exc)
            return []
        return self._outgoing(updates)

    def tick(self) -> Outgoing:
        return self._outgoing(self._state.tick(self._clock()))

    def resync(self) -> Outgoing:
        """Forget what was sent and return the full current state (after every (re)connect)."""
        self._tracker.reset()
        return self._outgoing(self._state.full_state())

    def _known(self, device_id: str) -> bool:
        if self._state.knows(device_id):
            return True
        if device_id not in self._ignored:
            self._ignored.add(device_id)
            logger.info("ignoring %s: not in the context device map", device_id)
        return False

    def _outgoing(self, updates: list[Update]) -> Outgoing:
        out: Outgoing = []
        for update in updates:
            changed = self._tracker.filter(update)
            if changed is not None:
                out.append((attrs_topic(self._apikey, changed.iot_id), json.dumps(changed.measures)))
        return out


async def _publish(client: Client, outgoing: Outgoing) -> None:
    for topic, payload in outgoing:
        await client.publish(topic, payload, qos=1)


async def _tick_loop(service: ContextService, client: Client) -> None:
    while True:
        await asyncio.sleep(TICK_S)
        await _publish(client, service.tick())


async def run(service: ContextService, settings: Settings) -> None:
    while True:
        try:
            async with Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
                username=settings.context_mqtt_username or None,
                password=settings.context_mqtt_password or None,
            ) as client:
                await _publish(client, service.resync())
                for topic in SUBSCRIPTIONS:
                    await client.subscribe(topic, qos=1)
                logger.info("subscribed to %s", ", ".join(SUBSCRIPTIONS))
                ticker = asyncio.create_task(_tick_loop(service, client))
                try:
                    async for message in client.messages:
                        await _publish(client, service.on_message(str(message.topic), message.payload))
                finally:
                    ticker.cancel()
                    with contextlib.suppress(asyncio.CancelledError, MqttError):
                        await ticker
        except (MqttError, OSError) as exc:
            logger.warning("MQTT connection lost (%s); reconnecting in %ds", exc, RECONNECT_DELAY_S)
            await asyncio.sleep(RECONNECT_DELAY_S)


def build_service(settings: Settings) -> ContextService:
    state = ContextState(
        load_devices(settings.context_config_path),
        ActivityThresholds(
            walking_from=settings.bridge_walking_from, running_from=settings.bridge_running_from
        ),
        window_s=settings.bridge_activity_window_s,
        offline_after_s=settings.context_offline_after_s,
    )
    return ContextService(state, apikey=settings.fiware_apikey)


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    asyncio.run(run(build_service(settings), settings))


if __name__ == "__main__":
    main()
```

In `pyproject.toml` `[project.scripts]`, add:

```toml
digitaltwin-context = "digitaltwin.context.app:main"
```

Run `uv sync` so the script is installed.

- [ ] **Step 5: Run and confirm pass**

Run: `uv run pytest -q && uv run ruff check src tests && uv run ruff format --check src tests`
Expected: all pass. (Ruff may reflow long lines; run `uv run ruff format src tests` and re-run.)

- [ ] **Step 6: Commit**

```bash
git add src/digitaltwin/context/app.py pyproject.toml uv.lock tests/test_context_app.py
git commit -m "feat(context): add the context service publishing IoT Agent JSON measures"
```

---

### Task 7: NGSI payloads and idempotent provisioning

**Files:**
- Create: `src/digitaltwin/context/ngsi.py`, `src/digitaltwin/context/provision.py`
- Modify: `pyproject.toml`
- Test: `tests/test_context_ngsi.py`, `tests/test_context_provision.py`

Subscriptions use **no throttling**. With Orion's throttling, a change inside the throttle interval is **discarded** rather than delayed (Aula 07, measured), so a quick `walking → still` would leave `walking` in the history. Volume is already bounded because the context service only publishes changes. This refines the grilling decision Q13 (throttling 1); record it in spec/08 (Task 10).

- [ ] **Step 1: Write the payload builders (pure)**

`src/digitaltwin/context/ngsi.py`:

```python
"""NGSI-v2 and IoT Agent payloads for the context layer (spec/08). Pure: no I/O."""

from __future__ import annotations

from typing import Any

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.measures import (
    ALERT_ATTRS,
    DEVICE_ATTRS,
    FIWARE_SERVICE,
    FIWARE_SERVICE_PATH,
    PERSON_ATTRS,
    alert_entity_id,
    alert_iot_id,
    device_entity_id,
    person_entity_id,
    wearer_iot_id,
)

TENANT_HEADERS = {"fiware-service": FIWARE_SERVICE, "fiware-servicepath": FIWARE_SERVICE_PATH}
IOT_RESOURCE = "/iot/json"

Json = dict[str, Any]
```

Then add the builders below the constants:

```python
def _attributes(table: tuple[tuple[str, str, str], ...]) -> list[Json]:
    return [{"object_id": o, "name": n, "type": t} for o, n, t in table]


def _ref(name: str, entity_id: str) -> Json:
    return {"name": name, "type": "Relationship", "value": entity_id}


def service_group(apikey: str) -> Json:
    return {"services": [{"apikey": apikey, "entity_type": "Thing", "resource": IOT_RESOURCE}]}


def iot_devices(device: ContextDevice) -> list[Json]:
    """Three IoT Agent devices per configured device: one per Orion entity."""
    d = device.device_id
    return [
        {
            "device_id": d,
            "entity_name": device_entity_id(d),
            "entity_type": "Device",
            "transport": "MQTT",
            "attributes": _attributes(DEVICE_ATTRS),
            "static_attributes": [{"name": "wearPosition", "type": "Text", "value": "waist"}],
        },
        {
            "device_id": wearer_iot_id(d),
            "entity_name": person_entity_id(device.wearer_id),
            "entity_type": "Person",
            "transport": "MQTT",
            "attributes": _attributes(PERSON_ATTRS),
            "static_attributes": [_ref("refDevice", device_entity_id(d))],
        },
        {
            "device_id": alert_iot_id(d),
            "entity_name": alert_entity_id(d),
            "entity_type": "FallAlert",
            "transport": "MQTT",
            "attributes": _attributes(ALERT_ATTRS),
            "static_attributes": [
                _ref("refDevice", device_entity_id(d)),
                _ref("refPerson", person_entity_id(device.wearer_id)),
            ],
        },
    ]


def _attr(type_: str, value: Any) -> Json:
    return {"type": type_, "value": value}


def initial_entities(device: ContextDevice) -> list[Json]:
    """The three entities with their before-any-traffic values (provisioning alone creates none)."""
    d, w = device.device_id, device.wearer_id
    return [
        {
            "id": device_entity_id(d),
            "type": "Device",
            "deviceState": _attr("Text", "offline"),
            "fallDetected": _attr("Boolean", None),
            "fallScore": _attr("Number", None),
            "modelVersion": _attr("Text", None),
            "detectorMode": _attr("Text", None),
            "wearPosition": _attr("Text", "waist"),
        },
        {
            "id": person_entity_id(w),
            "type": "Person",
            "activity": _attr("Text", "unknown"),
            "refDevice": _attr("Relationship", device_entity_id(d)),
        },
        {
            "id": alert_entity_id(d),
            "type": "FallAlert",
            "alertId": _attr("Text", None),
            "status": _attr("Text", "none"),
            "dateIssued": _attr("DateTime", None),
            "dateAcknowledged": _attr("DateTime", None),
            "predictionCount": _attr("Number", 0),
            "peakScore": _attr("Number", None),
            "refDevice": _attr("Relationship", device_entity_id(d)),
            "refPerson": _attr("Relationship", person_entity_id(w)),
        },
    ]


SUBSCRIBED = (
    ("Device history", "Device", DEVICE_ATTRS),
    ("Wearer activity history", "Person", PERSON_ATTRS),
    ("Fall alert history", "FallAlert", ALERT_ATTRS),
)


def subscriptions(notify_url: str) -> list[Json]:
    """One Cygnus subscription per entity type; only measured attributes, no throttling."""
    out = []
    for description, entity_type, table in SUBSCRIBED:
        attrs = [name for _, name, _ in table]
        out.append(
            {
                "description": description,
                "subject": {
                    "entities": [{"idPattern": ".*", "type": entity_type}],
                    "condition": {"attrs": attrs},
                },
                "notification": {
                    "http": {"url": notify_url},
                    "attrs": attrs,
                    "attrsFormat": "normalized",
                },
            }
        )
    return out
```

- [ ] **Step 2: Write the provisioner interface**

`src/digitaltwin/context/provision.py`:

```python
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
    raise NotImplementedError


def wait_until_up(
    send: Send,
    url: str,
    *,
    timeout_s: float = 180.0,
    interval_s: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    raise NotImplementedError


def provision(
    send: Send,
    *,
    orion_url: str,
    iot_agent_url: str,
    notify_url: str,
    apikey: str,
    devices: Sequence[ContextDevice],
) -> None:
    raise NotImplementedError
```

- [ ] **Step 3: Write the failing tests**

`tests/test_context_ngsi.py`:

```python
from __future__ import annotations

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.ngsi import initial_entities, iot_devices, subscriptions

DEVICE = ContextDevice("phyphox-iphone-01", "wearer-01")
FORBIDDEN = set('<>"\'=;()')


def test_three_iot_devices_one_per_entity() -> None:
    devices = iot_devices(DEVICE)
    assert [(d["device_id"], d["entity_name"], d["entity_type"]) for d in devices] == [
        ("phyphox-iphone-01", "urn:ngsi-ld:Device:phyphox-iphone-01", "Device"),
        ("wearer-phyphox-iphone-01", "urn:ngsi-ld:Person:wearer-01", "Person"),
        ("alert-phyphox-iphone-01", "urn:ngsi-ld:FallAlert:phyphox-iphone-01", "FallAlert"),
    ]


def test_relationships_point_from_child_to_parent() -> None:
    _, person, alert = iot_devices(DEVICE)
    assert person["static_attributes"] == [
        {"name": "refDevice", "type": "Relationship",
         "value": "urn:ngsi-ld:Device:phyphox-iphone-01"}
    ]
    assert {a["name"] for a in alert["static_attributes"]} == {"refDevice", "refPerson"}


def test_initial_entities_are_well_formed_ngsi() -> None:
    entities = initial_entities(DEVICE)
    assert [e["type"] for e in entities] == ["Device", "Person", "FallAlert"]
    for entity in entities:
        assert entity["id"].startswith("urn:ngsi-ld:")
        for name, attr in entity.items():
            if name in ("id", "type"):
                continue
            assert set(attr) == {"type", "value"}
            if isinstance(attr["value"], str):
                assert not FORBIDDEN & set(attr["value"]), (name, attr["value"])


def test_one_subscription_per_type_to_cygnus() -> None:
    subs = subscriptions("http://cygnus:5054/notify")
    assert [s["subject"]["entities"][0]["type"] for s in subs] == ["Device", "Person", "FallAlert"]
    for s in subs:
        assert s["notification"]["http"]["url"] == "http://cygnus:5054/notify"
        assert s["notification"]["attrsFormat"] == "normalized"
        assert s["subject"]["condition"]["attrs"] == s["notification"]["attrs"]
        assert "TimeInstant" not in s["notification"]["attrs"]
        assert "throttling" not in s
```

`tests/test_context_provision.py`:

```python
from __future__ import annotations

from typing import Any

import pytest

from digitaltwin.context.config import ContextDevice
from digitaltwin.context.provision import ProvisionError, provision, wait_until_up

DEVICES = (ContextDevice("dev-1", "wearer-1"),)
TENANT = {"fiware-service": "falldetection", "fiware-servicepath": "/"}


class FakeFiware:
    def __init__(self, status: dict[tuple[str, str], int] | None = None, subs=()) -> None:
        self.status = status or {}
        self.subs = list(subs)
        self.calls: list[tuple[str, str, Any, dict[str, str]]] = []

    def __call__(self, method: str, url: str, body: Any, headers: dict[str, str]):
        self.calls.append((method, url, body, headers))
        if method == "GET" and "/v2/subscriptions" in url:
            return 200, self.subs
        path = url.split("//", 1)[1].split("/", 1)[1]
        return self.status.get((method, "/" + path), 201), None


def run(fake: FakeFiware) -> None:
    provision(
        fake,
        orion_url="http://orion:1026",
        iot_agent_url="http://iot-agent:4041",
        notify_url="http://cygnus:5054/notify",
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


def test_second_run_accepts_existing_objects_and_skips_known_subscriptions() -> None:
    fake = FakeFiware(
        status={
            ("POST", "/iot/services"): 409,
            ("POST", "/iot/devices"): 409,
            ("POST", "/v2/entities"): 422,
        },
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
        wait_until_up(send, "http://orion:1026/version", sleep=lambda s: None, clock=lambda: next(now))
```

- [ ] **Step 4: Run and confirm failure**

Run: `uv run pytest tests/test_context_ngsi.py tests/test_context_provision.py -q`
Expected: the ngsi tests pass (pure builders); the provision tests fail with `NotImplementedError`.

- [ ] **Step 5: Implement the provisioner**

Replace the three `raise NotImplementedError` bodies in `provision.py` and add `main`:

```python
def http_send(method: str, url: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    request_headers = dict(headers)
    if data is not None:
        # Orion rejects a Content-Type on bodiless GET/DELETE (Aula 06, X2): only send it with a body.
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
        for iot_device in iot_devices(device):
            status, body = send("POST", f"{iot_agent_url}/iot/devices", {"devices": [iot_device]}, h)
            _expect(status, body, {201, 409}, f"IoT Agent device {iot_device['device_id']}")
        for entity in initial_entities(device):
            status, body = send("POST", f"{orion_url}/v2/entities", entity, h)
            _expect(status, body, {201, 422}, f"entity {entity['id']}")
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
```

In `pyproject.toml` `[project.scripts]` add `digitaltwin-fiware-provision = "digitaltwin.context.provision:main"` and run `uv sync`.

- [ ] **Step 6: Run and confirm pass**

Run: `uv run pytest -q && uv run ruff check src tests && uv run ruff format --check src tests`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add src/digitaltwin/context/ngsi.py src/digitaltwin/context/provision.py pyproject.toml uv.lock tests/test_context_ngsi.py tests/test_context_provision.py
git commit -m "feat(context): add idempotent FIWARE provisioning of devices, entities and subscriptions"
```

---

### Task 8: Compose, PostgreSQL grants, and the live checks

This task is mostly infrastructure, and it is where the four "To verify during implementation" items in spec/08 get settled. Record each result in the spec (Task 10).

**Files:**
- Modify: `docker-compose.yaml`, `docker/postgres/grafana-reader.sql`

- [ ] **Step 1: Pull the pinned images (fails fast on a wrong tag)**

```bash
docker pull mongo:6.0 && docker pull quay.io/fiware/orion:4.1.0 \
  && docker pull quay.io/fiware/iotagent-json:3.7.0 && docker pull quay.io/fiware/cygnus-ngsi:3.11.0
```

Expected: four `Status:` lines, no `manifest unknown`. If a tag is missing on quay.io, try the same tag on Docker Hub (`fiware/orion:4.1.0` …), note which registry worked, and use it below.

- [ ] **Step 2: Extend the database setup**

Append to `docker/postgres/grafana-reader.sql` and change its first comment line to `-- Provision the read-only Grafana role and Cygnus's history schema on every Compose startup.`:

```sql
-- FIWARE context history (spec/08): Cygnus writes only into schema falldetection, as its own role;
-- Grafana may read whatever Cygnus creates there. Runs without the fiware profile too (empty schema).
\getenv cygnus_db_password CYGNUS_DB_PASSWORD

SELECT format('CREATE ROLE cygnus LOGIN')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cygnus')
\gexec

ALTER ROLE cygnus PASSWORD :'cygnus_db_password';
GRANT CONNECT ON DATABASE :"database_name" TO cygnus;
CREATE SCHEMA IF NOT EXISTS falldetection AUTHORIZATION cygnus;
GRANT USAGE ON SCHEMA falldetection TO grafana_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA falldetection TO grafana_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE cygnus IN SCHEMA falldetection
  GRANT SELECT ON TABLES TO grafana_reader;
```

In `docker-compose.yaml`, under `grafana-db-setup.environment`, add:

```yaml
      CYGNUS_DB_PASSWORD: ${CYGNUS_DB_PASSWORD:-cygnus-dev-password}
```

- [ ] **Step 3: Add the FIWARE services**

Append to `services:` in `docker-compose.yaml` (before `volumes:`):

```yaml
  # --- FIWARE context layer (spec/08): opt-in with --profile fiware --------------------------
  mongo-db:
    image: mongo:6.0
    profiles: ["fiware"]
    restart: unless-stopped
    volumes:
      - mongo_data:/data/db
    healthcheck:
      test: ["CMD", "mongosh", "--quiet", "--eval", "db.adminCommand('ping').ok"]
      interval: 5s
      timeout: 5s
      retries: 12

  orion:
    image: quay.io/fiware/orion:4.1.0
    profiles: ["fiware"]
    restart: unless-stopped
    depends_on:
      mongo-db:
        condition: service_healthy
    command: ["-dbURI", "mongodb://mongo-db:27017", "-logLevel", "INFO"]
    ports:
      - "127.0.0.1:${ORION_PORT:-1026}:1026"

  iot-agent:
    image: quay.io/fiware/iotagent-json:3.7.0
    profiles: ["fiware"]
    restart: unless-stopped
    depends_on:
      mongo-db:
        condition: service_healthy
      mosquitto:
        condition: service_healthy
      orion:
        condition: service_started
    ports:
      - "127.0.0.1:${IOTA_NORTH_PORT:-4041}:4041"
    environment:
      IOTA_CB_HOST: orion
      IOTA_CB_PORT: "1026"
      IOTA_CB_NGSI_VERSION: v2
      IOTA_NORTH_PORT: "4041"
      IOTA_PROVIDER_URL: http://iot-agent:4041
      IOTA_REGISTRY_TYPE: mongodb
      IOTA_MONGO_HOST: mongo-db
      IOTA_MONGO_PORT: "27017"
      IOTA_MONGO_DB: iotagentjson
      IOTA_DEFAULT_RESOURCE: /iot/json
      IOTA_TIMESTAMP: "true"
      IOTA_AUTOCAST: "true"
      IOTA_MQTT_HOST: mosquitto
      IOTA_MQTT_PORT: "1883"
      IOTA_MQTT_USERNAME: ${IOTA_MQTT_USERNAME:-iotagent}
      IOTA_MQTT_PASSWORD: ${IOTA_MQTT_PASSWORD:-iotagent-dev-password}
      IOTA_MQTT_QOS: "1"
      IOTA_LOG_LEVEL: INFO

  cygnus:
    image: quay.io/fiware/cygnus-ngsi:3.11.0
    profiles: ["fiware"]
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
      grafana-db-setup:
        condition: service_completed_successfully
    environment:
      CYGNUS_POSTGRESQL_HOST: postgres
      CYGNUS_POSTGRESQL_PORT: "5432"
      CYGNUS_POSTGRESQL_DATABASE: ${POSTGRES_DB:-digitaltwin}
      CYGNUS_POSTGRESQL_USER: cygnus
      CYGNUS_POSTGRESQL_PASS: ${CYGNUS_DB_PASSWORD:-cygnus-dev-password}
      CYGNUS_POSTGRESQL_DATA_MODEL: dm-by-entity-type
      CYGNUS_POSTGRESQL_ATTR_PERSISTENCE: row
      CYGNUS_POSTGRESQL_ENABLE_LOWERCASE: "true"
      CYGNUS_POSTGRESQL_ENABLE_ENCODING: "false"
      CYGNUS_LOG_LEVEL: INFO

  # One-shot: IoT Agent group and devices, initial entities, Cygnus subscriptions (idempotent).
  fiware-provision:
    build: .
    profiles: ["fiware"]
    depends_on:
      orion:
        condition: service_started
      iot-agent:
        condition: service_started
    environment:
      DIGITALTWIN_ORION_URL: http://orion:1026
      DIGITALTWIN_IOT_AGENT_URL: http://iot-agent:4041
      DIGITALTWIN_CYGNUS_NOTIFY_URL: ${CYGNUS_NOTIFY_URL:-http://cygnus:5054/notify}
      DIGITALTWIN_CONTEXT_CONFIG_PATH: /config/context.yaml
    volumes:
      - ./configs/context.yaml:/config/context.yaml:ro
    command: ["digitaltwin-fiware-provision"]
    restart: "no"

  # Twin context → IoT Agent JSON measures, only on change (spec/08).
  context:
    build: .
    profiles: ["fiware"]
    depends_on:
      mosquitto:
        condition: service_healthy
      fiware-provision:
        condition: service_completed_successfully
    environment:
      DIGITALTWIN_MQTT_HOST: mosquitto
      DIGITALTWIN_MQTT_PORT: "1883"
      DIGITALTWIN_CONTEXT_MQTT_USERNAME: ${CONTEXT_MQTT_USERNAME:-context}
      DIGITALTWIN_CONTEXT_MQTT_PASSWORD: ${CONTEXT_MQTT_PASSWORD:-context-dev-password}
      DIGITALTWIN_CONTEXT_CONFIG_PATH: /config/context.yaml
    volumes:
      - ./configs/context.yaml:/config/context.yaml:ro
    command: ["digitaltwin-context"]
    restart: unless-stopped
```

Add `mongo_data:` under the top-level `volumes:`.

Run: `docker compose config --quiet && docker compose --profile fiware config --services`
Expected: no error; the second command lists the six new services plus the existing ones.

- [ ] **Step 4: Prove the default stack is unchanged (acceptance 1)**

```bash
docker compose config --services | sort > /tmp/claude-1000/s/197005558143/scratchpad/services-after.txt
git stash -- docker-compose.yaml && docker compose config --services | sort > /tmp/claude-1000/s/197005558143/scratchpad/services-before.txt; git stash pop
diff /tmp/claude-1000/s/197005558143/scratchpad/services-before.txt /tmp/claude-1000/s/197005558143/scratchpad/services-after.txt
```

Expected: no diff.

- [ ] **Step 5: Regenerate broker accounts and start the stack**

```bash
grep -q CYGNUS_DB_PASSWORD .env || cat >> .env <<'EOF'
CONTEXT_MQTT_PASSWORD=context-dev-password
IOTA_MQTT_PASSWORD=iotagent-dev-password
CYGNUS_DB_PASSWORD=cygnus-dev-password
EOF
./scripts/gen-mosquitto-auth.sh && docker compose restart mosquitto
docker compose --profile fiware up -d --build
docker compose --profile fiware ps
docker compose logs fiware-provision
```

Expected: `fiware-provision` exited 0 and logged `FIWARE provisioned for 2 device(s)`; `orion`, `iot-agent`, `cygnus` and `context` are `running`; `docker compose logs iot-agent | grep -i -E "error|denied"` shows no MQTT subscription or authorisation errors. If the IoT Agent rejects `IOTA_MQTT_QOS`, remove that line and note it.

- [ ] **Step 6: Settle the open Cygnus facts (spec/08 "To verify")**

1. **Notification port.** Run:
   ```bash
   docker compose --profile fiware run --rm --no-deps fiware-provision python - <<'EOF'
   import urllib.request
   for port in (5050, 5054):
       try:
           urllib.request.urlopen(urllib.request.Request(f"http://cygnus:{port}/notify", data=b"{}", method="POST",
               headers={"Content-Type": "application/json", "fiware-service": "falldetection", "fiware-servicepath": "/"}), timeout=3)
           print(port, "answers")
       except urllib.error.HTTPError as e:
           print(port, "answers HTTP", e.code)
       except Exception as e:
           print(port, "no:", e)
   EOF
   ```
   Expected: one port answers (any HTTP code) and the other refuses. If it is 5050, set `CYGNUS_NOTIFY_URL=http://cygnus:5050/notify` as the Compose default and in `Settings.cygnus_notify_url`, then delete the three subscriptions (`curl -X DELETE` each id from `GET /v2/subscriptions`, tenant headers) and re-run `docker compose --profile fiware run --rm fiware-provision`.
2. **Schema creation privilege.** `docker compose logs cygnus | grep -i -E "permission denied|create schema"`. If Cygnus fails with *permission denied for database*, add `GRANT CREATE ON DATABASE :"database_name" TO cygnus;` to the SQL with the comment `-- Cygnus runs CREATE SCHEMA IF NOT EXISTS, which PostgreSQL checks against the database even when the schema exists.`, re-run `docker compose up -d grafana-db-setup`, and restart `cygnus`.
3. **Table names and column types:** see Step 8.

- [ ] **Step 7: Drive the data path with the simulator (acceptance 3, 4)**

```bash
H='-H fiware-service:falldetection -H fiware-servicepath:/'
curl -s $H 'http://127.0.0.1:4041/iot/devices' | python3 -m json.tool | grep -c '"device_id"'   # expect 6
curl -s $H 'http://127.0.0.1:1026/v2/entities?options=keyValues&limit=100' | python3 -m json.tool
docker compose --profile simulator run --rm simulator \
  digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Device:demo-esp32-01?options=keyValues' | python3 -m json.tool
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Person:sim-wearer?options=keyValues' | python3 -m json.tool
sleep 4
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Device:demo-esp32-01?attrs=deviceState&options=keyValues'
```

Expected: 6 IoT devices; before the run, 6 entities (2 × Device/Person/FallAlert) with `deviceState=offline`, `activity=unknown`, `status=none`. After the run, `Device:demo-esp32-01` has `fallDetected`, a `fallScore`, `modelVersion` starting with `demo`, `detectorMode=demo` and a recent `TimeInstant`; `Person:sim-wearer.activity` is not `unknown` if the run lasted over 2 s; ~4 s later `deviceState` is `offline`. **Null check:** `FallAlert` still shows `dateAcknowledged: null`; if the IoT Agent rejected `"ak": null` (look for an error in `docker compose logs iot-agent`), change `alert_measures` to omit `ak` when `None`, update `test_measure_values_keep_json_types` and the spec, and re-run.

- [ ] **Step 8: Check the history and the grants (acceptance 6, open facts 2–3)**

```bash
curl -s $H 'http://127.0.0.1:1026/v2/subscriptions' | python3 -m json.tool | grep -E '"description"|"timesSent"|"lastSuccessCode"|"failsCounter"'
docker compose exec postgres psql -U digitaltwin -d digitaltwin -c '\dt falldetection.*' -c '\d falldetection.device' \
  -c "SELECT attrname, count(*) FROM falldetection.device GROUP BY 1 ORDER BY 1"
docker compose exec -e PGPASSWORD="$(grep ^GRAFANA_DB_PASSWORD .env | cut -d= -f2)" postgres \
  psql -h 127.0.0.1 -U grafana_reader -d digitaltwin -c 'SELECT count(*) FROM falldetection.device' \
  -c 'DELETE FROM falldetection.device'
```

Expected: three subscriptions, each with `lastSuccessCode: 200` and `timesSent ≥ 1`; tables `device`, `person`, `fallalert` (lowercase, no prefix; if named differently, e.g. `x002fxffffdevice` or `_device`, record the real names: Task 9's SQL must use them); columns `recvtimets, recvtime, fiwareservicepath, entityid, entitytype, attrname, attrtype, attrvalue, attrmd`; `grafana_reader` counts rows and gets `permission denied` on `DELETE`.

- [ ] **Step 9: Alerts mirror the avatar (acceptance 5)**

With the fiware profile running and a simulator run that produces a fall prediction (the default demo run does), open <http://127.0.0.1:8090>. While the alert banner shows: `curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:FallAlert:demo-esp32-01?options=keyValues'` → `status: open`, `alertId` equal to the banner's alert. Click **Acknowledge** and repeat → `status: acknowledged`, `dateAcknowledged` set. Also check `docker compose exec mosquitto mosquitto_sub -h 127.0.0.1 -p 1884 -t 'fall/v1/devices/+/alert' -v -C 1 -W 5` prints the retained acknowledged event. (Port 1884 is the broker's local listener used by its health check; if it rejects you, use `-p 1883 -u bridge -P <bridge password>`.)

- [ ] **Step 10: Commit**

```bash
git add docker-compose.yaml docker/postgres/grafana-reader.sql
git commit -m "feat: add the FIWARE profile with Orion, IoT Agent JSON, Cygnus and provisioning"
```

(If Steps 6–7 changed Python defaults or the SQL, include those files and say so in the commit body.)

---

### Task 9: Grafana "Context History" dashboard

**Files:**
- Create: `grafana/dashboards/fiware-context-history.json`
- Test: `tests/test_context_dashboard.py`

Use the table names confirmed in Task 8 Step 8. The SQL below assumes `falldetection.device`, `.person` and `.fallalert` with lowercase columns holding text.

- [ ] **Step 1: Write the failing test**

`tests/test_context_dashboard.py`:

```python
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARDS = ROOT / "grafana" / "dashboards"


def load(name: str) -> dict:
    return json.loads((DASHBOARDS / name).read_text())


def test_context_dashboard_reads_only_the_cygnus_schema() -> None:
    dashboard = load("fiware-context-history.json")
    assert dashboard["uid"] == "fall-detection-fiware-context"
    assert dashboard["uid"] != load("fall-detection.json")["uid"]
    panels = dashboard["panels"]
    assert len(panels) == 5
    queries = [t["rawSql"] for p in panels for t in p["targets"]]
    queries += [v["query"] for v in dashboard["templating"]["list"]]
    for sql in queries:
        assert "falldetection." in sql
        assert "telemetry_sample" not in sql
        assert "FROM prediction" not in sql
    assert {p["datasource"]["uid"] for p in panels} == {"digitaltwin-postgres"}
```

Run: `uv run pytest tests/test_context_dashboard.py -q`. Expected: FAIL, `FileNotFoundError`.

- [ ] **Step 2: Write the dashboard**

`grafana/dashboards/fiware-context-history.json`:

```json
{
  "annotations": { "list": [] },
  "description": "Context history recorded by Cygnus from the Orion subscriptions of the FIWARE profile (spec/08). Needs: docker compose --profile fiware up. Predictions and alerts are model outputs, not confirmed falls.",
  "editable": false,
  "fiscalYearStartMonth": 0,
  "graphTooltip": 1,
  "id": null,
  "links": [],
  "liveNow": false,
  "refresh": "5s",
  "schemaVersion": 39,
  "tags": ["fall-detection", "fiware", "cygnus"],
  "time": { "from": "now-1h", "to": "now" },
  "timepicker": {},
  "timezone": "browser",
  "title": "Fall Detection — Context History (FIWARE)",
  "uid": "fall-detection-fiware-context",
  "version": 1,
  "weekStart": "",
  "templating": {
    "list": [
      {
        "name": "device",
        "label": "Device",
        "type": "query",
        "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
        "query": "SELECT DISTINCT substring(entityid FROM 'urn:ngsi-ld:Device:(.*)') AS __text, substring(entityid FROM 'urn:ngsi-ld:Device:(.*)') AS __value FROM falldetection.device ORDER BY 1",
        "definition": "SELECT DISTINCT substring(entityid FROM 'urn:ngsi-ld:Device:(.*)') AS __text, substring(entityid FROM 'urn:ngsi-ld:Device:(.*)') AS __value FROM falldetection.device ORDER BY 1",
        "refresh": 2,
        "includeAll": false,
        "multi": false,
        "hide": 0,
        "options": [],
        "regex": ""
      },
      {
        "name": "wearer",
        "label": "Wearer",
        "type": "query",
        "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
        "query": "SELECT DISTINCT substring(entityid FROM 'urn:ngsi-ld:Person:(.*)') AS __text, substring(entityid FROM 'urn:ngsi-ld:Person:(.*)') AS __value FROM falldetection.person ORDER BY 1",
        "definition": "SELECT DISTINCT substring(entityid FROM 'urn:ngsi-ld:Person:(.*)') AS __text, substring(entityid FROM 'urn:ngsi-ld:Person:(.*)') AS __value FROM falldetection.person ORDER BY 1",
        "refresh": 2,
        "includeAll": false,
        "multi": false,
        "hide": 0,
        "options": [],
        "regex": ""
      }
    ]
  },
  "panels": [
    {
      "id": 1,
      "type": "state-timeline",
      "title": "When was the device online?",
      "description": "Device.deviceState history: online after telemetry, offline after 3 s of silence.",
      "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
      "gridPos": { "h": 5, "w": 12, "x": 0, "y": 0 },
      "fieldConfig": {
        "defaults": {
          "mappings": [
            { "type": "value", "options": {
              "online": { "text": "Online", "color": "#2a9d8f", "index": 0 },
              "offline": { "text": "Offline", "color": "#8d99ae", "index": 1 } } }
          ],
          "color": { "mode": "thresholds" },
          "thresholds": { "mode": "absolute", "steps": [ { "color": "#8d99ae", "value": null } ] }
        },
        "overrides": []
      },
      "options": { "showValue": "never", "mergeValues": true, "rowHeight": 0.8, "legend": { "showLegend": false } },
      "targets": [
        {
          "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
          "format": "time_series",
          "rawQuery": true,
          "refId": "A",
          "rawSql": "SELECT to_timestamp(recvtimets::bigint / 1000.0) AS time, attrvalue AS \"Presence\" FROM falldetection.device WHERE attrname = 'deviceState' AND entityid = 'urn:ngsi-ld:Device:${device}' AND $__timeFilter(to_timestamp(recvtimets::bigint / 1000.0)) ORDER BY 1"
        }
      ]
    },
    {
      "id": 2,
      "type": "state-timeline",
      "title": "What was the wearer doing?",
      "description": "Person.activity history: the activity estimate (ADR 0002), a heuristic, not a model output.",
      "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
      "gridPos": { "h": 5, "w": 12, "x": 12, "y": 0 },
      "fieldConfig": {
        "defaults": {
          "mappings": [
            { "type": "value", "options": {
              "unknown": { "text": "Unknown", "color": "#8d99ae", "index": 0 },
              "still": { "text": "Still", "color": "#457b9d", "index": 1 },
              "walking": { "text": "Walking", "color": "#2a9d8f", "index": 2 },
              "running": { "text": "Running", "color": "#e9c46a", "index": 3 } } }
          ],
          "color": { "mode": "thresholds" },
          "thresholds": { "mode": "absolute", "steps": [ { "color": "#8d99ae", "value": null } ] }
        },
        "overrides": []
      },
      "options": { "showValue": "never", "mergeValues": true, "rowHeight": 0.8, "legend": { "showLegend": false } },
      "targets": [
        {
          "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
          "format": "time_series",
          "rawQuery": true,
          "refId": "A",
          "rawSql": "SELECT to_timestamp(recvtimets::bigint / 1000.0) AS time, attrvalue AS \"Activity\" FROM falldetection.person WHERE attrname = 'activity' AND entityid = 'urn:ngsi-ld:Person:${wearer}' AND $__timeFilter(to_timestamp(recvtimets::bigint / 1000.0)) ORDER BY 1"
        }
      ]
    },
    {
      "id": 3,
      "type": "timeseries",
      "title": "How did the fall score evolve?",
      "description": "Device.fallScore history: the latest prediction's score, one point per prediction. Not a confirmed fall.",
      "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
      "gridPos": { "h": 8, "w": 16, "x": 0, "y": 5 },
      "fieldConfig": {
        "defaults": {
          "min": 0,
          "max": 1,
          "unit": "percentunit",
          "color": { "mode": "fixed", "fixedColor": "#e63946" },
          "custom": { "drawStyle": "line", "lineInterpolation": "stepAfter", "lineWidth": 1, "fillOpacity": 10, "showPoints": "always", "pointSize": 4 }
        },
        "overrides": []
      },
      "options": { "legend": { "showLegend": false }, "tooltip": { "mode": "single" } },
      "targets": [
        {
          "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
          "format": "time_series",
          "rawQuery": true,
          "refId": "A",
          "rawSql": "SELECT to_timestamp(recvtimets::bigint / 1000.0) AS time, attrvalue::numeric AS \"P(fall)\" FROM falldetection.device WHERE attrname = 'fallScore' AND attrvalue ~ '^-?[0-9]+(\\.[0-9]+)?([eE][-+]?[0-9]+)?$' AND entityid = 'urn:ngsi-ld:Device:${device}' AND $__timeFilter(to_timestamp(recvtimets::bigint / 1000.0)) ORDER BY 1"
        }
      ]
    },
    {
      "id": 4,
      "type": "stat",
      "title": "Is there an open fall alert?",
      "description": "FallAlert.status now: open until a person acknowledges it in the avatar.",
      "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
      "gridPos": { "h": 8, "w": 8, "x": 16, "y": 5 },
      "fieldConfig": {
        "defaults": {
          "mappings": [
            { "type": "value", "options": {
              "open": { "text": "Fall alert open", "color": "#e63946", "index": 0 },
              "acknowledged": { "text": "Acknowledged", "color": "#2a9d8f", "index": 1 },
              "none": { "text": "No alert", "color": "#2a9d8f", "index": 2 } } }
          ],
          "color": { "mode": "thresholds" },
          "thresholds": { "mode": "absolute", "steps": [ { "color": "#2a9d8f", "value": null } ] }
        },
        "overrides": []
      },
      "options": { "colorMode": "background", "graphMode": "none", "textMode": "value", "reduceOptions": { "calcs": ["lastNotNull"], "fields": "/^Status$/", "values": false } },
      "targets": [
        {
          "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
          "format": "table",
          "rawQuery": true,
          "refId": "A",
          "rawSql": "SELECT attrvalue AS \"Status\" FROM falldetection.fallalert WHERE attrname = 'status' AND entityid = 'urn:ngsi-ld:FallAlert:${device}' ORDER BY recvtimets::bigint DESC LIMIT 1"
        }
      ]
    },
    {
      "id": 5,
      "type": "table",
      "title": "Which fall alerts happened?",
      "description": "Each alert's latest recorded state, from the FallAlert history (one row per alertId).",
      "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
      "gridPos": { "h": 8, "w": 24, "x": 0, "y": 13 },
      "fieldConfig": { "defaults": {}, "overrides": [] },
      "options": { "showHeader": true },
      "targets": [
        {
          "datasource": { "type": "postgres", "uid": "digitaltwin-postgres" },
          "format": "table",
          "rawQuery": true,
          "refId": "A",
          "rawSql": "WITH n AS (SELECT recvtimets::bigint AS ts, max(attrvalue) FILTER (WHERE attrname = 'alertId') AS alert_id, max(attrvalue) FILTER (WHERE attrname = 'status') AS status, max(attrvalue) FILTER (WHERE attrname = 'dateIssued') AS issued, max(attrvalue) FILTER (WHERE attrname = 'dateAcknowledged') AS acknowledged, max(attrvalue) FILTER (WHERE attrname = 'predictionCount') AS windows, max(attrvalue) FILTER (WHERE attrname = 'peakScore') AS peak FROM falldetection.fallalert WHERE entityid = 'urn:ngsi-ld:FallAlert:${device}' AND $__timeFilter(to_timestamp(recvtimets::bigint / 1000.0)) GROUP BY recvtimets), latest AS (SELECT DISTINCT ON (alert_id) * FROM n WHERE alert_id IS NOT NULL AND alert_id NOT IN ('', 'null') ORDER BY alert_id, ts DESC) SELECT issued AS \"Issued\", status AS \"Status\", NULLIF(acknowledged, 'null') AS \"Acknowledged\", windows AS \"Windows\", peak AS \"Peak P(fall)\", alert_id AS \"Alert\" FROM latest ORDER BY issued DESC"
        }
      ]
    }
  ]
}
```

- [ ] **Step 3: Run the test**

Run: `uv run pytest tests/test_context_dashboard.py -q && python3 -m json.tool grafana/dashboards/fiware-context-history.json > /dev/null`
Expected: PASS; valid JSON.

- [ ] **Step 4: Check it live (acceptance 7)**

```bash
docker compose restart grafana
```

Open <http://127.0.0.1:3000>, folder **Fall Detection**, dashboard **Fall Detection — Context History (FIWARE)**, with device `demo-esp32-01` and wearer `sim-wearer`, time range covering the Task 8 run. Expected: all five panels render data and none shows a query error. A *Data is missing a number field* error means a cast is missing. If a panel errors, use **Inspect → Query** to read the SQL error, fix the JSON, and re-check.

- [ ] **Step 5: Commit**

```bash
git add grafana/dashboards/fiware-context-history.json tests/test_context_dashboard.py
git commit -m "feat: add the FIWARE context-history Grafana dashboard"
```

---

### Task 10: Documentation

**Files:**
- Create: `docs/guides/07-fiware-context.md`, `docs/fiware/requests.http`
- Modify: `spec/08-fiware-context.md`, `spec/README.md`, `README.md`, `data_flow.md`, `state_machines.md`, `docs/guides/README.md`, `docs/architecture/architecture.drawio` (+ exported SVG)

- [ ] **Step 1: Bring spec/08 in line with what was built**

In `spec/08-fiware-context.md`:
- Replace the "To verify during implementation" list with a "Verified on the pinned images" list that states each Task 8 Step 6/8 result (port, table names, column types, whether `CREATE ON DATABASE` was needed, whether `"ak": null` was accepted).
- In "Subscriptions → Cygnus", replace `throttling: 1` with "no throttling", and add the reason: Orion discards (not delays) changes inside the throttling interval, so a quick activity change would leave a stale value in the history.
- In the Compose table paragraph, replace the health-check sentence with: "`mongo-db` has a health check; `fiware-provision` waits (up to 180 s) for Orion `GET /version` and the IoT Agent `GET /iot/about` before provisioning, and `context` starts after it completes."
- Change the volume estimate to: "Orion sends every attribute listed in `notification.attrs`, so each Device notification writes five rows: about 4,500 rows/h per device at one prediction every 4 s, plus a few rows for presence, activity and alerts."
- Under "Known limitations", add: "The alert topic is retained, and bridge alerts are not persisted. If the bridge restarts while an alert is open, Orion keeps `status=open` until the next alert or acknowledgement for that device."

- [ ] **Step 2: Guide and request collection**

`docs/guides/07-fiware-context.md`: write sections **What it adds** (two sentences and the spec/08 diagram link), **Start it** (commands from Task 8 Steps 5 and 7), **Inspect it step by step** (the "debug hop by hop" table from Aula 06 adapted to these names: containers → `docker compose --profile fiware ps`; broker → `mosquitto_sub -t '/json/falltwin/#'`; IoT Agent knows the devices → `GET :4041/iot/devices`; entity updated → `GET :1026/v2/entities/...`; subscriptions healthy → `GET :1026/v2/subscriptions` `lastSuccessCode`; rows written → `psql ... falldetection.device`), **Dashboard** (name and variables), **Remove a device** (`DELETE :4041/iot/devices/<id>` ×3 and `DELETE :1026/v2/entities/<urn>` ×3, tenant headers), **Stop** (`docker compose --profile fiware stop`; `down -v` deletes Mongo and history). Use the exact commands from Task 8. Add it to `docs/guides/README.md` and to the README "Next / Guide" table as "7. FIWARE context layer".

`docs/fiware/requests.http` (VS Code REST Client / JetBrains HTTP format, mirroring the class Postman steps):

```http
@orion = http://127.0.0.1:1026
@iota = http://127.0.0.1:4041
@service = falldetection
@path = /

### 1. Orion is up
GET {{orion}}/version

### 2. IoT Agent service group
GET {{iota}}/iot/services
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 3. IoT Agent devices (three per configured device)
GET {{iota}}/iot/devices
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 4. All entities, compact
GET {{orion}}/v2/entities?options=keyValues&limit=100
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 5. The wearer of a device (relationship child → parent)
GET {{orion}}/v2/entities?type=Person&q=refDevice==urn:ngsi-ld:Device:phyphox-iphone-01&options=keyValues
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 6. Devices whose latest prediction flags a fall
GET {{orion}}/v2/entities?type=Device&q=fallDetected==true&attrs=fallScore,modelVersion&options=keyValues
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 7. Open fall alerts
GET {{orion}}/v2/entities?type=FallAlert&q=status==open&options=keyValues
fiware-service: {{service}}
fiware-servicepath: {{path}}

### 8. Subscriptions and their delivery status (timesSent, lastSuccessCode, failsCounter)
GET {{orion}}/v2/subscriptions
fiware-service: {{service}}
fiware-servicepath: {{path}}
```

Then check: `grep -c '^###' docs/fiware/requests.http` → `8`.

- [ ] **Step 3: Project docs**

- `README.md`: in **Status**, replace the `FIWARE / Orion / Cygnus | Out of scope for this runtime` row with `FIWARE context layer | Implemented behind --profile fiware: Orion, IoT Agent JSON, Cygnus → PostgreSQL ([spec/08](spec/08-fiware-context.md), [ADR 0003](docs/adr/0003-fiware-context-layer-beside-the-pipeline.md))`. In the services table, add rows for `mongo-db`, `orion` (`127.0.0.1:1026`), `iot-agent` (`127.0.0.1:4041`), `cygnus`, `fiware-provision` (one-shot) and `context`, all "Starts with `--profile fiware`". After the bridge paragraph, add one paragraph: "With `--profile fiware`, the **context** service mirrors each configured device's presence, its wearer's activity, the latest prediction and the fall alert into Orion through IoT Agent JSON. Cygnus records their history in PostgreSQL schema `falldetection`, shown on the *Context History (FIWARE)* dashboard. Raw telemetry never enters Orion ([ADR 0003](docs/adr/0003-fiware-context-layer-beside-the-pipeline.md))." Under **Repository layout**, add `context/  FIWARE context service and provisioning (spec/08)` under `src/digitaltwin/`. Under **Data model**, add one sentence on the `falldetection` schema (Cygnus-owned, one table per entity type, readable by `grafana_reader`).
- `data_flow.md`: add two sections in the file's format. **"Twin context to Orion (FIWARE profile)"**: source `fall/v1/devices/+/{telemetry,inference,alert}`; sink `/json/falltwin/<iot id>/attrs` → IoT Agent → Orion entities; transformations: presence, activity, latest prediction and alert per configured device, changed measures only, full resync on (re)connect; shapes `TelemetrySample`/`InferenceResult`/`FallAlertEvent` → `Update` → measures JSON → NGSI-v2 attributes; source files `src/digitaltwin/context/`. **"Context history to Grafana"**: Orion subscriptions → Cygnus `:5054/notify` (or the verified port) → `falldetection.{device,person,fallalert}` rows → Grafana. Extend the existing "Twin state to the avatar" section with one line: alert changes are also published retained on `fall/v1/devices/{id}/alert`.
- `state_machines.md`: add a "FallAlert entity (Orion)" state machine in the file's existing format: `none → open` (first alert announcement), `open → open` (extended: count/peak change), `open → acknowledged` (avatar acknowledgement), `acknowledged → open` (a new alert, new `alertId`). Add a note that the entity mirrors the bridge's alert and has no transitions of its own.
- `spec/README.md`: in "Implementation status", add: "The FIWARE context layer (spec/08) is implemented behind the `fiware` Compose profile."

- [ ] **Step 4: Architecture diagram**

Open `docs/architecture/architecture.drawio` in draw.io (desktop or <https://app.diagrams.net>). Inside the Docker Compose group, add a dashed sub-group labelled **"profile: fiware"** containing boxes `context` (digitaltwin-context), `iot-agent` (IoT Agent JSON 3.7), `orion` (Orion 4.1 + `mongo-db`), `cygnus` (Cygnus 3.11), and `fiware-provision` (one-shot, dashed). Add the edges Mosquitto → context ("telemetry, inference, alert"), context → Mosquitto ("/json/falltwin/…/attrs"), Mosquitto → iot-agent, iot-agent → orion ("NGSI-v2"), orion → cygnus ("3 subscriptions"), cygnus → PostgreSQL ("schema falldetection"), and bridge → Mosquitto ("alert, retained"). Add blue port badges `127.0.0.1:1026` (Orion) and `127.0.0.1:4041` (IoT Agent). Save, then run `scripts/export-architecture.sh` and check that `docs/architecture/architecture.drawio.svg` changed (`git diff --stat docs/architecture`).

- [ ] **Step 5: Verify links and commit**

Run: `grep -o '](\([^)]*\.md\)' README.md docs/guides/*.md spec/*.md | sed 's/.*](//' | sort -u` and make sure each target exists relative to its file.

```bash
git add README.md data_flow.md state_machines.md spec docs
git commit -m "docs: document the FIWARE context layer, its guide, requests and architecture"
```

---

### Task 11: Final verification against spec/08 acceptance

- [ ] **Step 1: Unit suite and lint**

Run: `uv run pytest -q && uv run ruff check src tests && uv run ruff format --check src tests`
Expected: all pass, 1 skipped (the LSTM model test). Record the pass count.

- [ ] **Step 2: Profile off (acceptance 1)**

```bash
docker compose --profile fiware down
docker compose up -d --build
docker compose ps --services --filter status=running
docker compose --profile simulator run --rm simulator digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

Expected: the running services are exactly `mosquitto postgres worker bridge grafana`. The simulator run produces predictions (`docker compose logs worker | grep -c published` ≥ 1) and the avatar behaves as in spec/07.

- [ ] **Step 3: Profile on, idempotent re-provisioning (acceptance 3)**

```bash
docker compose --profile fiware up -d
docker compose --profile fiware run --rm fiware-provision
curl -s -H 'fiware-service: falldetection' -H 'fiware-servicepath: /' 'http://127.0.0.1:1026/v2/subscriptions' | python3 -c "import json,sys; print(len(json.load(sys.stdin)))"
```

Expected: the second provisioning exits 0; still `3` subscriptions.

- [ ] **Step 4: Acceptance 4–7**

Re-run Task 8 Steps 7–9 and Task 9 Step 4 on this final build, and tick each acceptance item in a short checklist in the PR description.

- [ ] **Step 5: Volume bound (acceptance 8), only if a live Phyphox session is available**

After a live Phyphox session in real mode of N minutes:
`docker compose exec postgres psql -U digitaltwin -d digitaltwin -c "SELECT (SELECT count(*) FROM falldetection.device) + (SELECT count(*) FROM falldetection.person) + (SELECT count(*) FROM falldetection.fallalert) AS rows"`.
Expected: under about 80 rows per minute (≈ 4,500/h + activity and presence changes). If no live session is available, say so in the PR instead of claiming it.

- [ ] **Step 6: Hand off**

Use superpowers:finishing-a-development-branch to open the PR. Do not merge.
