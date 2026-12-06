# State Machines — Fall-Detection Digital Twin

> Entity lifecycles. What states exist, how transitions happen, what guards them.

## Recording session

**States:** running, completed, interrupted
**Initial:** running or a terminal state, as supplied by the session contract.
**Transitions:**
- running → completed or interrupted through `SessionRepository.finish`.
- Terminal sessions cannot be finished again; `running` is not a valid finish target.
**Guards:** `ended_at` must not precede `started_at`; only one running session per device is enforced by the partial unique index; source/scenario and status/ended-time combinations are constrained by schema validation and the database.
**Source:** `src/fall_detection/schemas/session.py`, `src/fall_detection/models/session.py`, `src/fall_detection/repositories/session_repository.py`, `alembic/versions/0002_fall_detection_schema.py`.

## Outbox message

**States:** pending, delivered, failed
**Initial:** pending
**Transitions:**
- pending → delivered after the MQTT broker acknowledges publication.
- Publish failure records the attempt and error while leaving the message pending and retryable.
- No transition to failed is performed by current behavior.
**Source:** `src/digitaltwin/models/outbox.py:20-24`, `src/digitaltwin/models/outbox.py:37-49`, `src/digitaltwin/repositories/inference_repository.py`, `src/digitaltwin/publisher.py`.

## Inference window

**States:** no persisted lifecycle states
**Eligibility:** a window is eligible when it is complete, contiguous, belongs to one device and boot, and has no recorded prediction for the selected model identity. Incomplete/gapped windows are not inferred; after a gap, a new contiguous run may form a window.
**Source:** `src/digitaltwin/windowing.py`, `src/digitaltwin/worker.py`, `spec/03-windowing-and-inference.md:6-11`.

## Fall alert (bridge)

**States:** open, acknowledged
**Initial:** open, created by the first prediction with `label = true` for the followed device while no alert is open.
**Transitions:**
- open → open: further fall predictions attach (prediction count, peak score, last window end).
- open → acknowledged: `POST /api/alerts/{id}/ack`. Repeating it is a no-op; an unknown id is a 404.
**Guards:** normal predictions never close an alert. After an acknowledgement, a fall prediction from the same boot whose window starts at or before the acknowledged alert's last window end is the same fall and opens nothing. Alerts live in bridge memory only.
**Source:** `src/digitaltwin/bridge/alerts.py`, `spec/07-digital-twin-avatar.md`.

## FallAlert entity (Orion)

**States:** none, open, acknowledged (the `status` attribute of `urn:ngsi-ld:FallAlert:<device_id>`, one entity per device)
**Initial:** none, set by `fiware-provision` when it creates the entity (`predictionCount=0`, other attributes null).
**Transitions:**
- none → open: the first alert announcement for the device (`alertId`, `dateIssued` set).
- open → open: the alert is extended; `predictionCount` and `peakScore` change, `alertId` stays.
- open → acknowledged: acknowledgement in the avatar; `dateAcknowledged` set.
- acknowledged → open: a new alert, with a new `alertId`; `dateAcknowledged` is cleared (a `null` measure).
**Guards:** none of its own. The entity mirrors the bridge's fall alert (above) through the `context` service; Orion only stores what arrives. Because the bridge keeps alerts in memory and the alert topic is retained, a bridge restart with an alert open leaves `status=open` until the next alert or acknowledgement for that device.
**Source:** `src/digitaltwin/context/measures.py` (`alert_measures`), `src/digitaltwin/context/ngsi.py` (`initial_entities`), `spec/08-fiware-context.md`.

## Avatar pose (frontend)

**States:** offline, still, walking, running, falling, fallen
**Initial:** offline (no bridge snapshot yet).
**Transitions:**
- Any pose → falling when a snapshot carries an open fall alert and the pose is neither falling nor fallen.
- falling → fallen when the fall animation finishes.
- falling/fallen stay put while the alert is open, whatever the activity, device presence or bridge connection.
- Otherwise: offline when the bridge connection is lost, no device is followed or the device is offline; else still/walking/running from the activity estimate (`unknown` shows as still).
**Source:** `frontend/src/avatar/machine.ts`, `spec/07-digital-twin-avatar.md`.

## Phyphox stream (producer)

**States:** starting, streaming, paused
**Initial:** starting.
**Transitions:**
- starting → streaming once the newest timestamp of each sensor and the experiment session are read; history before that is never published.
- streaming → paused when a response has `status.measuring` not true; the run breaks and the time anchor is dropped.
- paused → streaming when readings arrive again; the first sample skips one `seq` and time is re-anchored.
- streaming/paused → starting on a session change or a backlog over 8 MiB; the next run breaks.
- A sensor gap over 3 s breaks the run without leaving streaming. Failed polls change no state.
**Source:** `src/digitaltwin/producers/phyphox.py`, `src/digitaltwin/producers/resample.py`, `spec/05-phyphox-mqtt-source.md`.
