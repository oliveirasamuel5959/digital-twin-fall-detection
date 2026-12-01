# Grafana Observability Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a local-only, Compose-provisioned Grafana dashboard that reads persisted telemetry and prediction records using a read-only PostgreSQL identity.

**Architecture:** Add Grafana as a Compose service bound only to `127.0.0.1`, provision its PostgreSQL datasource and dashboard from checked-in files, and add an idempotent one-shot PostgreSQL role/grant service that runs after Alembic migrations. The dashboard has acceleration and gyroscope time-series panels (three axis series per chart), a prediction score/label panel, and a prediction detail table; a device variable and Grafana time picker filter the panels.

**Tech Stack:** Docker Compose, Grafana file provisioning, PostgreSQL 16, PostgreSQL SQL initialization via `psql`, JSON dashboard model, Grafana PostgreSQL data source.

---

## Assumptions and grounded contracts

- Main checkout is at Phase 4: `src/digitaltwin/models/sample.py` defines `telemetry_sample` with `device_id`, `event_time`, `accel_x/y/z`, `gyro_x/y/z`; `src/digitaltwin/models/prediction.py` defines `prediction` with `device_id`, `window_end_utc`, `label`, `score`, `model_version`, `mode`, and window bounds.
- Grafana time filtering uses sample `event_time` and prediction `window_end_utc`, not receive or creation time, because plots represent event/window time.
- The user approved local-only access, interpreted as binding Grafana's host port on `127.0.0.1`; internal Compose networking remains available.
- The user approved a separate read-only Grafana role. It can select from `telemetry_sample` and `prediction`, but not write. The runtime prototype schema (`fall_*`) is out of this Phase 5 dashboard scope.
- The target Docker Compose has an existing persistent PostgreSQL volume. The role/grant setup must therefore be repeatable against an already-initialized database, not rely only on `docker-entrypoint-initdb.d` scripts that run only on first initialization.
- Do not put database credentials in dashboard JSON. Inject the Grafana username/password through Compose environment variables and Grafana datasource provisioning environment interpolation.
- A device selector with an `All` option will filter both charts and both prediction views. Grafana's built-in time picker bounds every query.

## File map

- Modify `compose.yaml`: add `grafana-db-setup` one-shot service and local-only `grafana` service; add provisioning bind mounts and service dependencies.
- Modify `.env.example`: document the local Grafana port and placeholder reader password. Use the fixed database role `grafana_reader` rather than a configurable username so the role grants and datasource cannot drift apart.
- Create `docker/postgres/grafana-reader.sql`: idempotently create the fixed reader role and grant current `SELECT` access only to the two dashboard tables.
- Create `grafana/provisioning/datasources/postgres.yaml`: provision the PostgreSQL data source using environment-supplied host/database/credentials and set it as default.
- Create `grafana/provisioning/dashboards/provider.yaml`: register the dashboard JSON provider.
- Create `grafana/dashboards/fall-detection.json`: dashboard variables, three-axis acceleration and gyroscope charts, prediction score/binary-label chart, and prediction detail table.
- Modify `spec/README.md` only if its implementation status is maintained as part of this phase; update the status to reflect the actual verified progress without claiming firmware or integrated acceptance is complete.

## Task 1: Add the least-privilege database reader setup

**Files:**
- Create: `docker/postgres/grafana-reader.sql`
- Modify: `compose.yaml`
- Modify: `.env.example`

- [ ] **Step 1: Add development Grafana reader configuration**

Add a dedicated section to `.env.example` with defaults suitable only for local development:

```dotenv
# --- Grafana (local-only dashboard) ---------------------------------------
GRAFANA_PORT=3000
GRAFANA_DB_PASSWORD=replace-with-a-local-password
```

Do not add real credentials. Do not expose the database password in datasource JSON.

- [ ] **Step 2: Create an idempotent grant script**

Create `docker/postgres/grafana-reader.sql` as a `psql` script that:

1. Checks `pg_roles` and creates the fixed role `grafana_reader` as `LOGIN` only when absent.
2. Sets its password from the `grafana_db_password` psql variable using psql's SQL-literal interpolation; do not concatenate an unquoted shell value into SQL.
3. Grants `CONNECT` on the configured database and `USAGE` on schema `public`.
4. Grants `SELECT` on existing `telemetry_sample` and `prediction` tables.
5. Grants `SELECT` on existing `telemetry_sample` and `prediction` tables.
6. Does not grant table writes, schema creation, role administration, default privileges for future tables, or access to prototype `fall_*` tables.

Use a repeatable pattern such as `SELECT format(...) ... \gexec` for conditional `CREATE ROLE`, followed by `ALTER ROLE grafana_reader PASSWORD :'grafana_db_password'`. Ensure `psql` runs with `ON_ERROR_STOP=1`.

- [ ] **Step 3: Add the one-shot setup service**

Add `grafana-db-setup` using the same `postgres:16-alpine` image family as the database. It must wait for `postgres` health and `migrate` completion, connect using the existing database owner credentials, pass `GRAFANA_DB_PASSWORD` as a psql variable, and execute the mounted SQL file. Mark the service `restart: "no"`. Do not place the reader password in the command string.

- [ ] **Step 4: Validate Compose interpolation and SQL structure**

Run:

```bash
docker compose config --quiet
```

Expected: exit status 0. Review the rendered config without printing secrets to confirm that the setup service depends on healthy PostgreSQL and successful migrations and mounts the SQL file read-only.

## Task 2: Provision Grafana datasource and dashboard provider

**Files:**
- Create: `grafana/provisioning/datasources/postgres.yaml`
- Create: `grafana/provisioning/dashboards/provider.yaml`
- Modify: `compose.yaml`

- [ ] **Step 1: Define datasource configuration**

Create a PostgreSQL datasource configuration with a stable UID (for example `digitaltwin-postgres`), PostgreSQL host `postgres:5432`, database name from Compose environment, fixed user `grafana_reader`, password from `GRAFANA_DB_PASSWORD`, PostgreSQL version 16, `sslmode: disable` for the private Compose network, and `isDefault: true`. Use Grafana provisioning environment interpolation for username/password; do not embed credentials in the dashboard JSON.

- [ ] **Step 2: Define the dashboard file provider**

Create a provider using `file` type, `path: /var/lib/grafana/dashboards`, `foldersFromFilesStructure: false`, and `disableDeletion: true`. Configure a sensible refresh interval and allow Grafana UI edits only if they do not conflict with file provisioning; prefer provisioning as the source of truth.

- [ ] **Step 3: Mount provisioning into Compose**

Mount the datasource and dashboard provider files read-only into Grafana's provisioning directories, and mount the dashboard directory read-only at `/var/lib/grafana/dashboards`.

- [ ] **Step 4: Check the provisioning YAML parses**

Run a short Python check using the existing PyYAML dependency:

```bash
uv run python -c "from pathlib import Path; import yaml; [yaml.safe_load(p.read_text()) for p in Path('grafana/provisioning').rglob('*.yaml')]; print('provisioning YAML parses')"
```

Expected: `provisioning YAML parses` and exit status 0.

## Task 3: Define dashboard data views and build the dashboard model

**Files:**
- Create: `grafana/dashboards/fall-detection.json`

- [ ] **Step 1: Define dashboard query contracts**

Use the stable datasource UID from Task 2. All sample queries must filter by Grafana's time range using `$__timeFilter(event_time)` and by `device_id = ANY(ARRAY[${device:sqlstring}])` (or an equivalent Grafana-supported multi-value expression). Set the device variable to query distinct `device_id` values from `telemetry_sample`, include an `All` option, and use an all-value that safely means all devices. Prediction queries must use persisted `prediction` rows and time-filter `window_end_utc`, never infer or join predictions from telemetry.

- [ ] **Step 2: Build acceleration panel**

Create a time-series panel titled `Acceleration` with units `m/s²`, using three SQL queries/series (`accel_x`, `accel_y`, `accel_z`) from `telemetry_sample`, grouped/ordered by event time. Display axis labels in the legend and make the axis semantics clear in field labels.

- [ ] **Step 3: Build angular-velocity panel**

Create a time-series panel titled `Angular velocity` with units `rad/s`, using `gyro_x`, `gyro_y`, and `gyro_z` from `telemetry_sample`, grouped/ordered by event time. Display axis labels in the legend.

- [ ] **Step 4: Build prediction chart**

Create a time-series panel using `window_end_utc` for time. Plot persisted `score` and the binary `label` in a way that distinguishes their scales (for example, separate field axis for label or a state/status series alongside score). Visually differentiate `demo` from `real` mode and include `mode` and `model_version` in series/tooltip fields. The panel title/description must say these are model predictions, not confirmed falls.

- [ ] **Step 5: Build prediction table**

Create a table sourced directly from `prediction`, showing `window_end_utc`, binary label, score, mode, model version, window start/end times, and start/end sequence numbers. Apply the same device selection and dashboard time picker to `window_end_utc`; sort newest window first.

- [ ] **Step 6: Validate dashboard JSON structure**

Run:

```bash
python -m json.tool grafana/dashboards/fall-detection.json >/dev/null
```

Expected: exit status 0. Also verify the JSON contains the stable datasource UID, the four panel titles, a device variable with All, and time filters on both telemetry and prediction queries.

## Task 4: Add local-only Grafana service and Compose dependencies

**Files:**
- Modify: `compose.yaml`

- [ ] **Step 1: Add the Grafana service**

Add a pinned Grafana OSS image version (avoid `latest`), set `GF_SECURITY_ADMIN_USER` and a documented development-only admin password from environment, and bind `${GRAFANA_PORT:-3000}:3000` specifically as `127.0.0.1:${GRAFANA_PORT:-3000}:3000`. Add a persistent Grafana data volume. Set Grafana environment values required by the datasource and set PostgreSQL host/database to the Compose service/database. Add healthcheck using Grafana's local health endpoint if supported by the selected image.

- [ ] **Step 2: Enforce startup order**

Grafana must depend on `grafana-db-setup` with `condition: service_completed_successfully`, which itself waits for migration success. Keep the existing worker/runtime startup behavior unchanged.

- [ ] **Step 3: Validate Compose service resolution**

Run:

```bash
docker compose config --quiet
docker compose config --format json | python -c "import json,sys; c=json.load(sys.stdin); p=c['services']['grafana']['ports'][0]; assert p['host_ip']=='127.0.0.1'; assert c['services']['grafana']['depends_on']['grafana-db-setup']['condition']=='service_completed_successfully'; print('Grafana is local-only and waits for reader grants')"
```

Expected: `Grafana is local-only and waits for reader grants` and exit status 0.

## Task 5: Verify integrated dashboard behavior and update phase status

**Files:**
- Modify: `spec/README.md` (only status text if appropriate)

- [ ] **Step 1: Start the Compose stack and confirm migrations/setup**

Run:

```bash
docker compose up -d --build
docker compose ps
```

Expected: PostgreSQL and Mosquitto healthy; migration and `grafana-db-setup` exit successfully; Grafana and worker are running. If Docker is unavailable, state that integration verification was skipped and do not claim Phase 5 is complete.

- [ ] **Step 2: Check reader privileges**

Run a database-side check using the configured Grafana username and verify it can `SELECT` from `telemetry_sample` and `prediction`, while attempts to `INSERT` fail. Verify it cannot read the prototype `fall_*` tables. Do not print the password in command history or output.

- [ ] **Step 3: Generate simulator data and inspect dashboard**

Run the finite simulator profile for enough samples to create predictions, then open `http://127.0.0.1:3000` (or configured local port). Verify the acceleration panel displays X/Y/Z in m/s², angular velocity displays X/Y/Z in rad/s, and the prediction panel/table show persisted demo output with mode/model/window bounds. Select one device and a narrower time range; confirm all panels and table filter consistently.

- [ ] **Step 4: Distinguish database failure from an empty time range**

Temporarily use an invalid datasource connection in a local test configuration or stop PostgreSQL, confirm Grafana reports datasource/query failure rather than rendering it as a valid empty result, then restore the stack. Do not change committed production provisioning just to simulate failure.

- [ ] **Step 5: Run repository checks**

Run:

```bash
uv run pytest
uv run ruff check .
```

Expected: existing tests pass and Ruff reports no findings. Additionally run `docker compose config --quiet` and validate dashboard JSON/YAML as above.

- [ ] **Step 6: Update implementation status truthfully**

If Phase 5 integration checks all pass, update `spec/README.md` status to mark the Grafana implementation accordingly while leaving ESP32 firmware and integrated acceptance incomplete. If integration checks could not run, describe Phase 5 as implemented but not fully verified, or leave status unchanged; never state that all specifications remain unimplemented if this contradicts the repository.

## Acceptance coverage checklist

- [ ] Compose provisions PostgreSQL datasource and dashboard automatically.
- [ ] Grafana host binding is strictly local (`127.0.0.1`), not all interfaces.
- [ ] Grafana uses a distinct read-only role with only the required schema/table read grants.
- [ ] Device selector and Grafana time picker consistently filter telemetry and prediction records.
- [ ] Acceleration plot contains all three SI-unit axes; gyroscope plot contains all three SI-unit axes.
- [ ] Prediction score and binary label align to window end; demo/real mode, model version, and window bounds are inspectable.
- [ ] Prediction data is selected from persisted prediction records, never reconstructed from telemetry.
- [ ] Predictions are described as model outputs, not confirmed falls.
- [ ] Datasource failure is distinguishable from an empty time range.
- [ ] Full existing test suite and Ruff checks pass.
