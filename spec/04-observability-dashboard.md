# Observability Dashboard

Purpose: define the Grafana view operators use to inspect telemetry and model output from PostgreSQL.

## Provisioning

Provision Grafana's PostgreSQL datasource and dashboard through files included in the Compose deployment. Use a read-only database identity for Grafana when practical. Do not put database credentials directly in dashboard JSON; inject them through Compose/Grafana configuration.

## Dashboard requirements

- Device selector and time-range controls.
- Six time-series channels for acceleration x/y/z in m/s² and angular velocity x/y/z in rad/s. Keep units and axis semantics visible.
- Prediction score and binary label aligned to the prediction window's end time; visually distinguish demo/test output from real-model output.
- Make model version/mode and the window's time bounds inspectable, either in panel fields/tooltips or a companion table.
- Queries must be bounded by the selected time range and device filter, and must use the persisted sample/prediction records rather than reconstructing predictions from telemetry.

## Acceptance criteria

- Compose startup provisions the datasource and dashboard without manual UI setup.
- Selecting a device and time interval filters both raw readings and prediction records consistently.
- A finite simulator run appears as six correctly-unit-labeled series and produces visibly labeled demo predictions.
- No dashboard language equates a model prediction with a confirmed fall.
- Datasource connection failure is distinguishable from an empty time range.
