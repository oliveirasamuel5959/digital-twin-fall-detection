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

- [x] **Phase 1 — Domain & contracts** (verified: 58 tests, lint clean)
  - `pyproject.toml` / `.python-version` (Python 3.13 via `uv`, src layout, `digitaltwin` package)
  - `src/digitaltwin/config.py` — pydantic-settings `Settings` (`DIGITALTWIN_*` prefix)
  - `src/digitaltwin/topics.py` — `fall/v1/devices/{device_id}/telemetry|inference` build/parse
  - `src/digitaltwin/schemas/` — `TelemetrySample`, `InferenceResult`, shared validators
  - `tests/` — contract tests
- [x] **Phase 2 — Runnable infrastructure & simulator** (verified against live broker)
  - `compose.yaml` — Mosquitto + PostgreSQL + opt-in `simulator` profile
  - `docker/mosquitto/` — authenticated broker + per-identity ACL, denial logging on
  - `scripts/gen-mosquitto-auth.sh` — generates gitignored `passwd` readable by mosquitto
  - `src/digitaltwin/simulator/` — deterministic seeded generator + finite-run CLI
  - `.env.example` — all `DIGITALTWIN_*`, `SIM_*`, and Compose vars documented
  - Smoke test: 10 samples published QoS 1, captured by a `worker` subscriber; worker telemetry write denied (logged), device write allowed.
- [x] **Phase 3 — Durable ingest** (verified: migration + live broker→DB)
  - `src/digitaltwin/models/` — `TelemetrySampleRecord`, `PredictionRecord`, `OutboxRecord` (spec/02)
  - `alembic/` — revision `0001`, async env; `alembic upgrade head` repeatable
  - `src/digitaltwin/repositories/sample_repository.py` — idempotent `INSERT … ON CONFLICT DO NOTHING`
  - `src/digitaltwin/ingest.py` — topic/payload validation incl. device-id mismatch
  - `src/digitaltwin/worker.py` — subscribe → validate → persist (reconnect loop)
  - Compose: `migrate` one-shot → `worker`; verified 100 samples persisted, 100 duplicates ignored, still 100 rows
- [x] **Phase 4 — Windowing & inference** (verified: unit/integration tests + health-gated Compose smoke)
  - `src/digitaltwin/windowing.py` — fixed-size contiguous windows; gaps, devices, and boots remain isolated
  - `src/digitaltwin/detectors.py` — deterministic `demo-v1` test detector; real mode fails fast until a model artifact and manifest are supplied
  - `src/digitaltwin/repositories/inference_repository.py` — sample recovery, existing-window lookup, atomic prediction/outbox writes, retry/delivery bookkeeping
  - `src/digitaltwin/publisher.py` and `src/digitaltwin/worker.py` — QoS 1 outbox publishing, startup recovery, and inference after idempotent sample persistence
  - Compose now passes the health-gated startup path: Mosquitto healthy, migration exits 0, and worker starts/subscribes
  - Verification: `uv run pytest -q` (97 passed), `uv run ruff check .`, compile, Alembic upgrade, Compose config, and `git diff --check` all passed
  - Live smoke: 8 simulated samples yielded 2 demo predictions and 2 delivered outbox records; worker restart preserved prediction counts and pending outbox delivery retried successfully
  - No trained model inference or model accuracy is claimed; real mode intentionally fails fast without the missing artifact and manifest
- [ ] Phase 5 — Grafana
- [ ] Phase 6 — ESP32 firmware (blocked locally: `pio` not installed)
- [ ] Phase 7 — Integrated acceptance

## Cross-phase contracts locked in Phase 1

- Telemetry: `schema_version=1`, `device_id`, `boot_id` (UUID), `seq` (≥0), `ts_utc` (UTC-aware), `accel{x,y,z}` (m/s²), `gyro{x,y,z}` (rad/s).
- Six-feature order: `[ax, ay, az, gx, gy, gz]` (`TelemetrySample.to_feature_vector()`).
- Inference: `prediction_id` (UUID), device/boot, `window_start_seq`/`window_end_seq`, `window_start_utc`/`window_end_utc`, `label` (bool), `score` (finite float), `model_version`, `mode ∈ {demo, real}`.
- `device_id` charset `[A-Za-z0-9_-]`; naive or non-UTC timestamps rejected; non-finite floats rejected.
