# Grafana Observability Dashboard Design

**Status:** Implemented and validated in the local Compose deployment on 2026-12-01.

## Goal

Provide a provisioned, local-only Grafana dashboard for inspecting persisted telemetry and prediction outputs from the digital-twin MVP.

## User-approved dashboard

The first version contains:

1. An **Acceleration** time-series chart with acceleration X/Y/Z series, labeled in m/s².
2. An **Angular velocity** time-series chart with gyroscope X/Y/Z series, labeled in rad/s.
3. A **Predictions** chart showing persisted prediction score and binary label at inference-window end time.
4. A **Prediction records** table with window end, label, score, detector mode, model version, window bounds, and sequence bounds.

A device selector and Grafana time picker filter every chart and table consistently. Predictions must be described as model outputs, not confirmed real-world falls. Demo/test and real outputs must be distinguishable.

## Deployment and access

Grafana runs as a Compose service and loads a PostgreSQL datasource and dashboard from checked-in provisioning files without manual UI setup. The host port binds only to `127.0.0.1`. Grafana accesses the database with a dedicated read-only role that can select only the dashboard's `telemetry_sample` and `prediction` data. Credentials are supplied through environment configuration, not stored in dashboard JSON.

The read-only role setup must work with existing persistent PostgreSQL volumes as well as clean deployments. It therefore runs as an idempotent one-shot service after migrations rather than relying solely on first-initialization scripts.

## Data and time semantics

Telemetry plots query `telemetry_sample` and use `event_time`. Prediction chart and table query the persisted `prediction` rows and use `window_end_utc`, which aligns each output to its inference window. Dashboard queries must not reconstruct predictions from telemetry. The device selector is populated from persisted sample device IDs and supports all-device selection.

## Failure visibility

Datasource/query failures must remain visibly distinct from a successful query that returns no rows. The dashboard must not turn a database connection error into an empty-time-range presentation.

## Acceptance criteria

- Compose startup provisions Grafana's PostgreSQL datasource and dashboard automatically after migrations and reader grants succeed.
- Grafana is reachable through a host binding on loopback only.
- The Grafana database role has read-only access limited to required dashboard tables.
- Device and time filters consistently constrain all panels.
- The two sensor plots show three correctly labeled SI-unit series each.
- The prediction chart and table show persisted outputs, aligned to window end, with demo/real mode, model version, and window bounds inspectable.
- Dashboard language never equates predictions with confirmed falls.
- Datasource connection failure is distinguishable from an empty time range.
