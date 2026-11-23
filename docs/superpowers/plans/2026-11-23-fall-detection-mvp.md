# Fall-Detection Digital Twin MVP — Implementation Roadmap

> The authoritative plan is the spec suite in `spec/00`–`spec/06` (per-phase acceptance
> criteria and delivery order). This file is a working index of the delivery order and
> what each phase leaves green, so future sessions can pick up mid-stream.

## Delivery order (from spec/06)

1. **Domain & contracts** — package skeleton, settings, telemetry/inference Pydantic schemas, topic parsing, contract tests.
2. **Runnable infrastructure & simulator** — Compose Mosquitto/PostgreSQL/migrations; broker credentials/ACLs; deterministic finite simulator.
3. **Durable ingest** — async SQLAlchemy models/repositories, Alembic migration, idempotent sample persistence.
4. **Windowing & inference** — contiguous non-overlapping windows, restart recovery, demo detector, real-mode adapter/manifest, prediction + transactional outbox, retry publisher.
5. **Grafana** — provisioned PostgreSQL datasource/dashboard.
6. **ESP32 firmware** — PlatformIO publisher parity, secret provisioning, hardware checks.
7. **Integrated acceptance** — clean-start workflow + failure/recovery cases.

## Phase status

- [x] **Phase 1 — Domain & contracts** (in progress)
  - `pyproject.toml` / `.python-version` (Python 3.13, `uv`, src layout, `digitaltwin` package)
  - `src/digitaltwin/config.py` — pydantic-settings `Settings`
  - `src/digitaltwin/topics.py` — `fall/v1/devices/{device_id}/telemetry|inference` build/parse
  - `src/digitaltwin/schemas/` — `TelemetrySample`, `InferenceResult`, shared validators
  - `tests/` — contract tests
- [ ] Phase 2 — Runnable infrastructure & simulator
- [ ] Phase 3 — Durable ingest
- [ ] Phase 4 — Windowing & inference
- [ ] Phase 5 — Grafana
- [ ] Phase 6 — ESP32 firmware (blocked locally: `pio` not installed)
- [ ] Phase 7 — Integrated acceptance

## Cross-phase contracts locked in Phase 1

- Telemetry: `schema_version=1`, `device_id`, `boot_id` (UUID), `seq` (≥0), `ts_utc` (UTC-aware), `accel{x,y,z}` (m/s²), `gyro{x,y,z}` (rad/s).
- Six-feature order: `[ax, ay, az, gx, gy, gz]` (`TelemetrySample.to_feature_vector()`).
- Inference: `prediction_id` (UUID), device/boot, `window_start_seq`/`window_end_seq`, `window_start_utc`/`window_end_utc`, `label` (bool), `score` (finite float), `model_version`, `mode ∈ {demo, real}`.
- `device_id` charset `[A-Za-z0-9_-]`; naive or non-UTC timestamps rejected; non-finite floats rejected.
