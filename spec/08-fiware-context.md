# FIWARE Context Layer

Purpose: specify how the twin's context reaches FIWARE. The context is device presence, the wearer's activity, the latest prediction and fall alerts. It goes to Orion through IoT Agent JSON, and Cygnus records its history in PostgreSQL for a Grafana dashboard. This meets the PEL220 milestones: an NGSI-v2 data model with at least three entity types (Aula 07) and a dashboard fed by Cygnus from the group's own subscription (Aula 08). See [ADR 0003](../docs/adr/0003-fiware-context-layer-beside-the-pipeline.md).

The layer is **additive and opt-in**. With the Compose profile `fiware` off, every existing service, contract and test behaves as before. The only change outside the profile is the bridge's new alert publication (below), which is harmless when nobody subscribes.

## Data path

```mermaid
flowchart LR
  tel[fall/v1/devices/+/telemetry] --> ctx[digitaltwin-context]
  inf[fall/v1/devices/+/inference] --> ctx
  alr[fall/v1/devices/+/alert] --> ctx
  bridge[bridge] -->|alert changes| alr
  ctx -->|/json/APIKEY/ID/attrs| iota[IoT Agent JSON]
  iota -->|NGSI-v2 upsert| orion[Orion + MongoDB]
  orion -->|3 subscriptions| cygnus[Cygnus PostgreSQL sink]
  cygnus --> pg[(PostgreSQL schema falldetection)]
  pg --> grafana[Grafana: Context History dashboard]
```

Raw telemetry never enters Orion. It stays in `telemetry_sample` (spec/02).

## Compose services (profile `fiware`)

| Service | Image | Role | Host port |
| --- | --- | --- | --- |
| `mongo-db` | `mongo:6.0` | Orion's and the IoT Agent's store | none |
| `orion` | `quay.io/fiware/orion:4.1.0` | Context broker, NGSI-v2 | `127.0.0.1:1026` |
| `iot-agent` | `quay.io/fiware/iotagent-json:3.7.0` | MQTT `/json/…` → Orion; MQTT identity `iotagent` | `127.0.0.1:4041` (north/admin) |
| `cygnus` | `quay.io/fiware/cygnus-ngsi:3.11.0` | Orion notifications → PostgreSQL sink, port 5054 (admin 5084) | none |
| `fiware-provision` | small script image | One-shot: service group, devices, subscriptions | n/a |
| `context` | this repo's image | `digitaltwin-context` | none |

Images are pinned by tag. Health checks: Orion `GET /version`, IoT Agent `GET /iot/about`, Cygnus admin `GET :5084/v1/version`. `fiware-provision` runs after those three are healthy, and `context` runs after `fiware-provision` completes.

## Tenant

Everything uses `fiware-service: falldetection` and `fiware-servicepath: /`, in every writer, the IoT Agent service group, the subscriptions and the queries. A wrong tenant returns an empty list and no error.

## Data model (NGSI-v2)

Ids are `urn:ngsi-ld:<Type>:<id>`. Types and attributes are in English, camelCase, with SI units in `unitCode` metadata where they apply. Relationships point from child to parent with a `ref` prefix.

| Entity | Id | Attribute | Type | Origin | Written by |
| --- | --- | --- | --- | --- | --- |
| `Device` (SDM *Device*) | `urn:ngsi-ld:Device:<device_id>` | `deviceState` | Text `online`/`offline` | measured (presence) | context |
| | | `fallDetected` | Boolean | measured (latest prediction label) | context |
| | | `fallScore` | Number, 0–1 | measured (latest prediction score) | context |
| | | `modelVersion` | Text | measured | context |
| | | `detectorMode` | Text `demo`/`real` | measured | context |
| | | `wearPosition` | Text `waist` | static | provisioning |
| | | `TimeInstant` | DateTime | added by the IoT Agent | IoT Agent |
| `Person` (the wearer) | `urn:ngsi-ld:Person:<wearer_id>` | `activity` | Text `unknown`/`still`/`walking`/`running` | calculated (ADR 0002) | context |
| | | `refDevice` | Relationship → Device | static | provisioning |
| `FallAlert` (after SDM *Alert*) | `urn:ngsi-ld:FallAlert:<device_id>` | `alertId` | Text (the bridge's alert id) | external (bridge) | context |
| | | `status` | Text `open`/`acknowledged` | external (bridge) | context |
| | | `dateIssued` | DateTime | external (bridge) | context |
| | | `dateAcknowledged` | DateTime | external (bridge) | context |
| | | `predictionCount` | Number | external (bridge) | context |
| | | `peakScore` | Number, 0–1 | external (bridge) | context |
| | | `refDevice`, `refPerson` | Relationship | static | provisioning |

**There is one `FallAlert` entity per device, holding its latest alert.** Orion keeps the present: the current or most recent alert, told apart by `alertId`. The history of every alert is in Cygnus. One entity per alert would need runtime IoT Agent provisioning, and Cygnus table names would run past PostgreSQL's 63-character limit. *(Refines the grilling decision Q8, which proposed one entity per alert.)*

**Predictions are not entities.** One arrives every ~4 s. The latest one lives on `Device`, and Cygnus keeps the series.

**Lifecycle:** `fiware-provision` creates all three entities when it provisions them and never deletes them. The context service only updates attributes. Removing a device means deleting its IoT Agent device and the three entities by hand (documented in the guide).

### Wearer and device configuration

`configs/context.yaml` lists the provisioned devices:

```yaml
devices:
  - device_id: phyphox-iphone-01
    wearer_id: wearer-01
  - device_id: demo-esp32-01
    wearer_id: sim-wearer
```

Telemetry from a device that is not listed is ignored by the context service and logged once.

## IoT Agent provisioning

One service group: `apikey` = `FIWARE_APIKEY` (from `.env`), `resource: /iot/json`, `cbroker: http://orion:1026`, tenant as above. The apikey only routes messages; it does not authenticate them (Aula 06). For each configured device, three IoT Agent devices are provisioned, one per entity:

| IoT device id | Entity | Measures (object_id → attribute) | Static attributes |
| --- | --- | --- | --- |
| `<device_id>` | `Device` | `s`→`deviceState`, `f`→`fallDetected`, `p`→`fallScore`, `m`→`modelVersion`, `d`→`detectorMode` | `wearPosition` |
| `wearer-<device_id>` | `Person` | `a`→`activity` | `refDevice` |
| `alert-<device_id>` | `FallAlert` | `i`→`alertId`, `st`→`status`, `oi`→`dateIssued`, `ak`→`dateAcknowledged`, `n`→`predictionCount`, `pk`→`peakScore` | `refDevice`, `refPerson` |

Numbers and booleans are sent as JSON numbers and booleans, never as quoted strings (Aula 06, pitfall 3). The provisioner then sends one initial measure per entity: `deviceState=offline`, `activity=unknown`, `status=none`. This makes the entities exist before any traffic (Aula 06: provisioning alone does not create the entity). Provisioning is idempotent: a 409 counts as success.

## Context service (`digitaltwin-context`)

Read-only consumer of `fall/v1/devices/+/{telemetry,inference,alert}` with the MQTT identity `context`. For every configured device it keeps:

- **presence**: `online` after telemetry arrives, and `offline` after `context_offline_after_s` (3 s, the bridge's rule) of silence, judged by receive time;
- **activity estimate**: the bridge's estimator (`digitaltwin.bridge.activity`, reused, not copied), with the same reset to `unknown` when offline;
- **latest prediction**: the fields of the most recent `InferenceResult`;
- **latest alert**: the most recent `FallAlertEvent`.

It publishes to `/json/<apikey>/<iot device id>/attrs` at QoS 1 **only the measures whose value changed** since the last publish to that IoT device. There is no heartbeat. Each prediction publishes `p` (and the other prediction fields that changed). The activity is published when the estimate's class changes. Invalid inbound payloads are logged and dropped, as in the worker. Context state is in memory. On startup the service publishes the full current values once it has them, so Orion converges after a restart.

## Bridge change: alert announcements

The bridge publishes every change to its open fall alert (opened, extended by another fall prediction, acknowledged) to `fall/v1/devices/{device_id}/alert` at QoS 1, **retained**, so a restarted context service gets the latest alert at once. The payload is a new versioned contract `FallAlertEvent` in `src/digitaltwin/schemas/alert.py`:

```json
{"schema_version": 1, "alert_id": "…uuid…", "device_id": "phyphox-iphone-01",
 "status": "open", "opened_at": "2026-12-05T17:44:49+00:00", "acknowledged_at": null,
 "prediction_count": 2, "peak_score": 0.93, "mode": "real",
 "changed_at": "2026-12-05T17:44:53+00:00"}
```

The alert logic (spec/07) does not change. A failed publish is logged and does not affect the avatar. Like the bridge, the announcements cover only the device the bridge follows (known limitation, ADR 0003).

## Broker identities (ACL additions)

| User | Read | Write |
| --- | --- | --- |
| `bridge` | (unchanged) | `fall/v1/devices/+/alert` |
| `context` | `fall/v1/devices/+/telemetry`, `…/inference`, `…/alert` | `/json/<apikey>/+/attrs` |
| `iotagent` | `/json/+/+/attrs`, `/json/+/+/cmdexe` | `/+/+/cmd` |

`scripts/gen-mosquitto-auth.sh` creates the two new accounts.

## Subscriptions → Cygnus

`fiware-provision` creates three subscriptions, one per type, each with `idPattern: ".*"`. Each notifies `http://cygnus:5054/notify` (service name, never `localhost`) with `attrsFormat: normalized` and `throttling: 1`. `condition.attrs` and `notification.attrs` both list only the type's measured attributes:

| Subscription | Type | Attributes |
| --- | --- | --- |
| `Device history` | `Device` | `deviceState`, `fallDetected`, `fallScore`, `modelVersion`, `detectorMode` |
| `Wearer activity history` | `Person` | `activity` |
| `Fall alert history` | `FallAlert` | `alertId`, `status`, `dateIssued`, `dateAcknowledged`, `predictionCount`, `peakScore` |

Orion notifies only when a value changes, so an unchanged measure adds no row. Expected volume per device at 25 Hz in real mode: one prediction every 4 s. That means up to about 900 Device notifications an hour, each with only its changed attributes, plus a few rows for activity and alerts. Orion has no notification queue, so a notification sent while Cygnus is down is lost. The tables are a context history, not the system of record.

## Cygnus → PostgreSQL

- PostgreSQL sink: `CYGNUS_POSTGRESQL_HOST=postgres`, `…_DATABASE=${POSTGRES_DB}`, `…_USER=cygnus`, `…_PASS=${CYGNUS_DB_PASSWORD}`, `…_DATA_MODEL=dm-by-entity-type`, `…_ATTR_PERSISTENCE=row`, `…_ENABLE_LOWERCASE=true`, `…_ENABLE_ENCODING=false`.
- Schema `falldetection` (= tenant). Tables `device`, `person` and `fallalert` (one per type). Row columns: `recvtimets`, `recvtime`, `fiwareservicepath`, `entityid`, `entitytype`, `attrname`, `attrtype`, `attrvalue`, `attrmd`, with values stored as text.
- `grafana-db-setup` runs **without** the profile. It creates the `cygnus` login role and the schema `falldetection` owned by it, and it grants `grafana_reader` `USAGE` on the schema plus `ALTER DEFAULT PRIVILEGES FOR ROLE cygnus IN SCHEMA falldetection GRANT SELECT ON TABLES`. Grafana therefore reads Cygnus's tables without seeing anything else of theirs. With the profile off, the schema is just empty. `cygnus` gets no access to the runtime tables.

### To verify during implementation

These come from Cygnus documentation for `master`, not from the 3.11.0 image. Confirm each on the pinned image and update this spec:

1. The PostgreSQL sink's notification port (5054) and admin port when it is the only sink enabled.
2. The table name with `dm-by-entity-type` + lowercase at service path `/` (expected `device`, not `x002fxffffdevice` or `_device`).
3. The column types (expected text) and whether `recvtimets` needs `::bigint`.
4. Whether Cygnus runs `CREATE SCHEMA IF NOT EXISTS`, which in PostgreSQL needs `CREATE` on the database even when the schema exists. If it does, grant it to `cygnus` and record why.

## Grafana: "Fall Detection — Context History (FIWARE)"

A new provisioned dashboard on the existing PostgreSQL datasource, with a device variable over `falldetection.device.entityid`. The existing *Fall Detection Observability* dashboard is unchanged.

| Question | Panel | Source |
| --- | --- | --- |
| When was the device online? | State timeline | `device`, `attrname = 'deviceState'` |
| What was the wearer doing? | State timeline | `person`, `attrname = 'activity'` |
| How did the fall score evolve? | Time series, 0–1 | `device`, `attrname = 'fallScore'`, `attrvalue::numeric` |
| Is there an open alert now? | Stat | latest `fallalert` `status` per entity |
| Which alerts happened? | Table | `fallalert` rows pivoted per `alertId`: issued, acknowledged, count, peak |

Time is `to_timestamp(recvtimets::bigint / 1000.0)`; numbers need an explicit cast (Aula 07: without it, *Data is missing a number field*).

## Running

```bash
./scripts/gen-mosquitto-auth.sh                 # adds the context and iotagent accounts
docker compose --profile fiware up -d --build   # provisioning runs once, then context starts
curl -s 'http://127.0.0.1:1026/v2/entities?options=keyValues' \
  -H 'fiware-service: falldetection' -H 'fiware-servicepath: /'
```

A request collection with the class-style steps (entities, IoT Agent devices, subscriptions and their status) is in `docs/fiware/`. The guide is `docs/guides/07-fiware-context.md`.

## Acceptance

1. **Unchanged without the profile:** `docker compose up -d` starts the same services as before. The existing test suite passes. A simulator run gives the same predictions and avatar behaviour as spec/06 and spec/07.
2. **Unit tests** (`tests/test_context_*.py`, `tests/test_alert_schema.py`, the bridge tests): change detection publishes only changed measures; prediction, presence, activity and alert map to the right measures and types; `FallAlertEvent` validates; the bridge publishes one event per alert change.
3. **Provisioning is idempotent:** running `fiware-provision` twice succeeds. `GET :4041/iot/devices` lists three IoT devices per configured device, and `GET /v2/entities` lists `Device`, `Person` and `FallAlert` for each one before any telemetry.
4. **Context reaches Orion:** during a simulator run in demo mode, `Device:demo-esp32-01` shows `deviceState=online` and then `fallDetected=true` with a fall window's score. `Person:sim-wearer` shows an activity other than `unknown`. About 3 s after the run ends, `deviceState=offline`.
5. **Alerts mirror the avatar:** a fall prediction makes `FallAlert:<device>` `status=open` with the bridge's `alertId`. Acknowledging in the avatar makes it `acknowledged` with `dateAcknowledged` set.
6. **History is recorded:** each subscription shows `lastSuccessCode: 200` and a growing `timesSent`. `falldetection.device`, `.person` and `.fallalert` have rows from the run, `grafana_reader` can `SELECT` them and cannot write to them.
7. **Dashboard:** after a run, all five panels show data for the selected device without query errors.
8. **Volume bound:** an hour of live Phyphox in real mode adds at most a few thousand rows to the `falldetection` tables, compared with ~540,000 if raw samples had been routed through Orion.

## Known limitations

- Orion and Cygnus have no delivery queue, so history rows can be lost while Cygnus is down. Telemetry and predictions are not affected.
- Fall alerts reach Orion only for the device the bridge follows.
- Development security only: plaintext MQTT and HTTP on loopback, the apikey routes and does not authenticate, and no PEP proxy (Aula 10).
- No retention policy for the `falldetection` tables.
