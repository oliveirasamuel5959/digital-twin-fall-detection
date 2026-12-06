# 0003 — FIWARE is a context layer beside the pipeline; Cygnus writes history to PostgreSQL

- Status: accepted
- Date: 2026-12-05

## Context

The PEL220 course (Internet of Things and Digital Twins) requires the project to use FIWARE: an
NGSI-v2 data model held in Orion, devices reaching it through an IoT Agent, and a Grafana dashboard
fed by history that Cygnus records from a subscription the group created. The course reference stack
is Orion 4.1.0 + MongoDB, IoT Agent JSON, Cygnus 3.11.0 + MySQL and Grafana.

By then the project already worked end to end: Phyphox → MQTT → worker (PostgreSQL, LSTM, outbox) →
bridge and avatar, plus Grafana on PostgreSQL. Its telemetry is 25 Hz six-axis motion. Orion keeps
only the present state of each entity and has no notification queue, and Cygnus stores one text row
per attribute per update. Raw samples through Orion would cost about 150 rows/s in the history store,
against the 2,160 rows/h of the course example, and the lecture measured lost notifications whenever
the consumer was down.

## Decision

1. **FIWARE runs beside the pipeline, not in it.** Mosquitto, the worker, PostgreSQL, the bridge and
   the existing dashboard keep working unchanged. FIWARE is a second consumer behind the Compose
   profile `fiware`.
2. **Orion holds the twin's context, never raw samples.** A new service, `digitaltwin-context`, reads
   telemetry, predictions and fall alerts from MQTT. Only when a value changes does it publish the
   device's presence, the wearer's activity estimate, the latest prediction and the fall alert. It
   publishes them through IoT Agent JSON over the existing broker. Raw telemetry stays in
   `telemetry_sample` only.
3. **The bridge stays the only owner of fall alerts.** It announces each alert change on MQTT, and
   Orion mirrors what the person saw and acknowledged.
4. **Cygnus uses its PostgreSQL sink, not MySQL.** History goes to the existing database, in schema
   `falldetection`, written by a dedicated `cygnus` role. There is one table per entity type
   (`dm-by-entity-type`, lowercase names), and `grafana_reader` gets read access to that schema.
5. NGSI-v2 on Orion 4.1.0, with `urn:ngsi-ld:` ids and Smart Data Models naming, as in the course.

## Considered options

- **Orion in the main path** (the bridge or the worker reading Orion subscriptions). Rejected: no
  delivery queue, an extra network hop before the avatar falls, and a working system put at risk.
- **Raw telemetry into Orion.** Rejected for the row volume above, and because a context broker
  holds the present, not a 25 Hz stream.
- **MySQL as in the course.** Rejected to keep one database engine and one Grafana datasource, and
  to save about 450 MiB of RAM. The lecture's queries need small changes for PostgreSQL.
- **Writing NGSI directly to Orion and skipping the IoT Agent.** This would have meant fewer parts.
  Rejected because the topic → device → entity chain is a learning objective of the course.

## Consequences

- With the profile off, the system is the same as before this decision.
- The Cygnus tables are not the system of record. Losing a notification loses a context-history
  row, but no telemetry or prediction.
- The table layout differs from the course's (one per type, not one per entity), so the queries
  filter on `entityid`.
- The context only covers what the bridge sees for fall alerts. The bridge follows one device, so
  only that device's alerts reach Orion.
- The IoT Agent's quirks are part of the cost of going through it: each IoT device must be
  provisioned with the apikey, and each attribute needs a non-null `skipValue` so a `null` measure
  can clear it (spec/08, *IoT Agent provisioning*).
