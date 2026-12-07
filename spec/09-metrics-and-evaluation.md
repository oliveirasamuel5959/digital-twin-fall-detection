# Metrics and Evaluation

Purpose: define how the twin is measured. This covers which metrics, how each is computed and from what source, which workloads produce them, the plots and tables that present them, and the targets they must meet. It is the evaluation plan for the PEL220 report. The instrumentation it needs (§6) is specified here and built in later tasks.

## Grounding in the course

The PEL220 lectures give no single "fidelity" metric for a digital twin. They evaluate a system by **the number that decides** each criterion, and the metrics here follow that approach:

| Lecture | What it asks | Where it lands here |
| --- | --- | --- |
| Aula 04 p58, "Critérios de decisão — com o número que decide" | Taxa e tamanho: *bytes/mensagem × mensagens/hora*; Latência: *RTT × idas e voltas*; Confiabilidade: *QoS, perda tolerada* | F2 payload and volume, F3 latency, F1 loss |
| Aula 04 p31 / p51, bytes per reading and per format | MQTT costs ~30 B beyond the payload; JSON vs. compact formats | F2 overhead and payload share |
| Aula 04 p62, delivery semantics | duplicates and out-of-order messages in the twin | F1 duplicate / skipped `seq` |
| Aula 06 p39 / p53, "o preço da semântica" | 32 B MQTT payload → 654 B NGSI body (≈ 20×); RAM ≈ 192 MiB | F6 NGSI amplification, F7 resources |
| Aula 07 p35 / p39 / p40 | sent vs. recorded (152 → 147); `timesSent`; 2,160 rows per hour | F6 loss and rows/hour |
| Aula 07 p49, "a pergunta escolhe a visualização" | Stat / Time series / State timeline / Bar chart | §7 plots, I5 dashboard |
| Aula 07 p55, "Leitura crítica" | **"Qual é o atraso entre o fato e a tela?"**, "O que se perde quando uma peça cai?" | F3 pipeline latency, F1/F6 loss |
| Aula 06 p53, Aula 07 p54, "Resultados medidos" | medians of repeated runs, one table per experiment | §5 statistics, §8 `summary.md` |

## Vocabulary

The four latency terms are defined in [CONTEXT.md](../CONTEXT.md): **Hop latency**, **Pipeline latency**, **Detection latency** and **Inference time**. "End-to-end latency" is not used; it is ambiguous between pipeline and detection latency, which differ by two orders of magnitude.

Timestamps along the path (all host clocks are the same machine during a bench):

```mermaid
flowchart LR
  s["sensor<br/>ts_utc = event_time"] --> p[producer publish]
  p --> m[Mosquitto]
  m --> w["worker insert<br/>telemetry_sample.received_at"]
  w --> win["window closes<br/>window_end_utc"]
  win --> inf["detector.predict<br/>inference_ms"]
  inf --> pr["prediction.created_at"]
  pr --> ob["outbox_message.delivered_at"]
  ob --> pm["probe MQTT arrival<br/>recv_ns"]
  ob --> b[bridge]
  b --> sse["probe SSE arrival<br/>recv_ns"]
  ob --> ctx[context] --> iota["IoT Agent<br/>TimeInstant"] --> o[Orion] --> cy["Cygnus<br/>recvtimets"]
```

## Metric catalogue

Notation: percentiles are reported as p50 / p95 / p99 / max with N. "Probe" means a record in the probe JSONL (I1). SQL refers to the tables of Alembic 0001 (`telemetry_sample`, `prediction`, `outbox_message`) and the Cygnus tables `falldetection.{device,person,fallalert}` (spec/08).

### F1 — Acquisition

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| Achieved sample rate | `count(*) / (max(event_time) − min(event_time))`, overall and per 10 s bin | SQL `telemetry_sample` | Hz | P1 | ≥ 24 Hz (dashboard green threshold) |
| Inter-sample interval | Δ`event_time` between consecutive `seq` of one boot; p50 / p95 / max | SQL | ms | P2 | report |
| Arrival jitter | Δ`recv_ns` between consecutive telemetry messages at the probe; p50 / p95 / max | Probe | ms | P2 | report |
| Breaks | skipped `seq` within a boot (a producer break skips one) | SQL / Probe | count, per hour | P1 markers | report |
| Duplicates | telemetry messages with a `(device_id, boot_id, seq)` already seen | Probe | count | — | report (QoS 1 allows them; the DB absorbs them) |
| Received / expected | stored samples ÷ (rate × run duration) | SQL | % | — | report |
| Failed polls | producer's 10 s rate log line | producer log | count | — | report |

`event_time` sits on the producer's resampled 25 Hz grid, so its Δ is close to 40 ms by construction. Arrival jitter is the honest view of the network.

### F2 — Payload and volume per topic

For each topic: `fall/v1/devices/+/telemetry`, `…/inference`, `…/alert`, `/json/falltwin/+/attrs`.

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| Payload size | bytes of the MQTT payload; p50 / max | Probe `bytes` | B | P3 | report |
| MQTT overhead | 2 (fixed header) + 2 + topic length + 2 (packet id, QoS 1); plus PUBACK 4 B (Aula 04 p31) | computed from topic | B | P3 (stacked) | report |
| Payload share | payload ÷ (payload + overhead) | computed | % | P3 | report |
| Message rate | messages ÷ run duration | Probe | msg/s | — | report |
| Volume | Σ(payload + overhead) scaled to one hour | Probe | MB/h | P4 | report |
| Bytes per sample | telemetry payload bytes ÷ 1 sample | Probe | B | — | report, compared with Aula 04 p51 formats |

### F3 — Latency

Each row is one hop; every row reports p50 / p95 / p99 / max / mean / N.

| Hop | Formula | Source | Plot | Target |
| --- | --- | --- | --- | --- |
| Sensor → insert | `received_at − event_time` | SQL `telemetry_sample` | P5, P6 | report |
| Window close → prediction | `prediction.created_at − window_end_utc` | SQL `prediction` | P5, P6 | report |
| Outbox delay | `outbox_message.delivered_at − outbox_message.created_at` | SQL `outbox_message` | P5, P6 | report |
| Prediction → probe (MQTT) | probe `recv_ns` of the inference message − `prediction.created_at`, joined on `prediction_id` | Probe + SQL | P5, P6 | report |
| **Pipeline latency** | probe SSE arrival of the snapshot that reflects the prediction − `window_end_utc` | Probe + SQL | P5, P6 | **p95 < 500 ms** |
| Context → Cygnus (FIWARE) | `recvtimets − TimeInstant` of the same attribute update | SQL `falldetection.*` | P5 | report |

The window-close → prediction hop includes waiting for the worker to see the window's last sample and the inference time (F4); it is the gap between "fact sensed" and "fact decided".

### F4 — Inference

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| Inference time | `prediction.inference_ms`, first window of a worker process excluded; p50 / p95 / max | SQL (I3) | ms | P7 | real mode **p95 < 100 ms** |
| Throughput | predictions ÷ run duration | SQL | windows/s | — | report |
| Worker CPU and RAM | `docker stats` of `worker` during the run | I6 | %, MiB | P11 | report |

Measured in demo mode and real mode (LSTM `lstm-base-w600-e19`), so the model's share is visible.

### F5 — Detection quality (real mode)

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| Per-fall recall | falls followed by an opened fall alert ÷ falls | ground truth + bridge alerts (probe SSE) | % | P8 | report (spec/05 "done when": 5 of 5) |
| False alerts | alerts opened during normal activity ÷ hours of normal activity | ground truth + probe | alerts/h | P8 | ≤ the replay of `sensor_data_normal.csv` (spec/05) |
| Detection latency | alert opened (probe SSE arrival) − fall onset | ground truth + probe | s | P9 | **≤ window duration + one stride** (24 s + 4 s = 28 s at 25 Hz) |
| Prediction interval | Δ`created_at` between consecutive predictions; p50 | SQL | s | — | report (≈ stride ÷ rate) |
| Time to first prediction | first `created_at` − first `event_time` of the boot | SQL | s | — | report (≈ window ÷ rate) |

Report next to these, as context: the model's offline validation accuracy (0.8901, from the artifact name) and the known train/live mismatches of [ADR 0001](../docs/adr/0001-live-lstm-inference-parity.md) (200 Hz vs. 25 Hz, g vs. m/s², per-window scaling). Detection quality is the model's property; pipeline latency is the system's. They are always reported separately.

### F6 — FIWARE context cost (profile `fiware`)

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| NGSI amplification | Orion entity body (`GET /v2/entities/<id>`, keyValues and normalized) bytes ÷ `/json/.../attrs` payload bytes | curl + Probe | × | P3 | report, compared with Aula 06's ≈ 20× |
| Rows per hour | `count(*)` per `falldetection` table for the run, scaled to one hour | SQL | rows/h | P10 | **at most a few thousand** (closes spec/08 acceptance 8; counterfactual ≈ 540,000 with raw samples) |
| Notification loss | `timesSent` delta per subscription over the run − rows stored for that entity type | Orion `GET /v2/subscriptions` + SQL | count | — | 0 |
| Context lag | Context → Cygnus hop of F3 | SQL | ms | P5 | report |

### F7 — Resources

| Metric | Definition / formula | Source | Unit | Plot | Target |
| --- | --- | --- | --- | --- | --- |
| RAM per container | mean and max of `docker stats` memory, sampled every 5 s | I6 | MiB | P11 | report, compared with Aula 06 (≈ 192 MiB) and Aula 07 (≈ 1,145 MiB) |
| CPU per container | mean and max CPU % | I6 | % | — | report |
| Cost of the context layer | Σ RAM with `fiware` − Σ RAM without | I6 | MiB | P11 | report |

## Workloads

| Id | Workload | Mode | Families | Ground truth | Duration × repetitions |
| --- | --- | --- | --- | --- | --- |
| S1 | `digitaltwin-simulate --sample-rate-hz 25` | demo | F1–F4, F7 | `--labels-out` JSONL | ≥ 5 min × 3 |
| S2 | simulator at 50 and 100 Hz (stress) | demo and real | F1–F4, F7 | `--labels-out` | ≥ 5 min × 3 per rate |
| S3 | `digitaltwin-replay` of `sensor_data_fall_{2,3,4,6}.csv` | real | F3–F5 | fall segments of each CSV | whole file × 3 |
| S4 | `digitaltwin-replay` of `sensor_data_normal.csv` | real | F5 (false alerts) | none: every alert is false | whole file × 3 |
| S5 | live iPhone through the Phyphox producer: 5 falls onto a mattress (spec/05 protocol) plus normal activity; run once without and once with `--profile fiware` | real | F1–F7 | operator markers (probe Enter key) | ≥ 10 min × 3 |

The CSVs are in the sibling repository `fall-anomaly-detection/sensor_output/`. Ground truth, whether from labels, CSV segments or markers, stays in the bench files. It is never published as telemetry (cross-phase decision in the [index](README.md)).

## Run protocol and statistics

1. Start from a fresh stack (`docker compose down`, then `up -d --build`, plus the scenario's profile). Record the git commit, model mode and `model_version`.
2. Start the probe (I1) and the resource sampler (I6) before the workload; stop them after the last prediction is delivered.
3. Discard the first window of each worker process: the first Keras call compiles (~2 s vs. ~0.03 s steady state, `lstm_detector.py`).
4. For each latency and inference metric, report p50, p95, p99, max, mean and N. For each scenario, report the median across its 3 repetitions, as the lectures did ("medianas de 12").
5. One host runs the producer, broker, worker, bridge and probe, so every host timestamp shares one clock.

Known biases, stated in every `summary.md`:

- `ts_utc` is phone sensor time anchored to the host clock at the producer's first poll. Its absolute offset carries the anchor's network delay (tens of ms) and shifts every hop that starts at `event_time` or `window_end_utc`.
- `received_at` is the database insert time, not MQTT arrival time. The probe's `recv_ns` is the arrival time.
- The producer resamples onto a fixed 25 Hz grid, so the Δ`event_time` distribution is narrow by construction (see F1).
- Live fall onsets come from a key press, which is accurate to about 0.5 s.

## Running a bench

These are the **planned** commands. The probe, sampler and report (I1, I4, I6) do not exist yet, so their flags are the intended interface and the I7 guide records the final form. Every bench uses one folder name, `<YYYY-MM-DD>-<scenario>[-r<n>]`, for example `2026-12-08-s1-r1`; it is shared by the raw folder and the report folder.

**1. Prepare** (once per bench):

```bash
docker compose down
docker compose up -d --build                      # add --profile fiware for S5 with FIWARE
export BENCH=2026-12-08-s1-r1
mkdir -p data/bench/$BENCH
git rev-parse --short HEAD > data/bench/$BENCH/commit.txt
```

Set `DIGITALTWIN_MODEL_MODE` in `.env` to `demo` (S1) or `real` (S2 real, S3–S5) before `up`, as in [guide 3](../docs/guides/03-real-mode-lstm.md).

**2. Start collection** while the project runs, each in its own terminal:

```bash
uv run digitaltwin-probe --out data/bench/$BENCH/            # I1: writes probe.jsonl
./scripts/sample-docker-stats.sh data/bench/$BENCH/          # I6: writes resources.csv
```

**3. Run the workload:**

| Id | Command |
| --- | --- |
| S1 | `uv run digitaltwin-simulate --sample-rate-hz 25 --labels-out data/bench/$BENCH/labels.jsonl` (on the host, so the labels land in the bench folder; see [guide 6](../docs/guides/06-development-and-tests.md)) |
| S2 | the S1 command with `--sample-rate-hz 50`, then `100`, each in its own bench folder |
| S3 | `uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_fall_<n>.csv` for n = 2, 3, 4, 6 |
| S4 | `uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_normal.csv` |
| S5 | `docker compose --profile phyphox up -d --build phyphox-producer` ([guide 4](../docs/guides/04-phyphox-live.md)); in the probe terminal, press **Enter** at the start of each fall |

**4. Stop collection** after the last prediction is delivered (`docker compose logs worker` shows no new windows): Ctrl-C in both collection terminals.

**5. Generate the report:**

```bash
uv run digitaltwin-metrics-report data/bench/$BENCH/      # I4: writes docs/bench/$BENCH/
```

**6. Commit** `docs/bench/$BENCH/` only. `data/bench/` stays local; it is already in `.gitignore`.

## Instrumentation to build

Each item is a separate later task with its own tests.

- **I1 — `digitaltwin-probe` CLI** (module `src/digitaltwin/probe/`, entry point in `pyproject.toml`).
  - Subscribes at QoS 1 to `fall/v1/#` and `/json/falltwin/#`.
  - Reads the bridge's `GET /api/events` SSE stream.
  - Writes one JSONL record per event: `{kind: "mqtt" | "sse" | "marker", recv_ns, topic, bytes, device_id, seq, window_end_utc, prediction_id, payload}`. Fields that don't apply are null.
  - Pressing Enter writes `{kind: "marker", label: "fall_onset", recv_ns}`.
  - Parses with `topics.py` and the models in `schemas/`; an invalid payload is recorded, not dropped.
  - Output goes to `data/bench/<YYYY-MM-DD>-<scenario>/probe.jsonl`.
- **I2 — Broker identity `probe`**: read-only on `fall/v1/#` and `/json/falltwin/#`, added to `docker/mosquitto/acl.conf` and `scripts/gen-mosquitto-auth.sh`.
- **I3 — Inference timing**: Alembic 0003 adds nullable `prediction.inference_ms` (float). `worker.py` times `detector.predict` with `time.perf_counter()` around the `asyncio.to_thread` call, and `repositories/inference_repository.py` stores it. Existing rows stay null. The MQTT payload does not change.
- **I4 — `digitaltwin-metrics-report`**: takes a bench directory and a time range. Reads `probe.jsonl`, `resources.csv` and PostgreSQL (and Orion for F6). Writes plots P1–P11 and `summary.md` to `docs/bench/<YYYY-MM-DD>-<scenario>/`.
- **I5 — Grafana dashboard** `grafana/dashboards/metrics.json`, for live demos. Panels are chosen per Aula 07 p49:
  - Stat: current sample rate, inference p95.
  - Time series: `inference_ms` and window close → prediction latency.
  - Bar chart: predictions per minute.
  - Table: outbox delay (p50 / p95).
- **I6 — Resource sampler**: `scripts/sample-docker-stats.sh` runs `docker stats --no-stream` every 5 s into `data/bench/<…>/resources.csv`.
- **I7 — Guide** `docs/guides/08-metrics-bench.md`, in the style of guides 01–07, listed in `docs/guides/README.md`. Written together with I1–I6, it walks an operator through one bench from start to finish:
  1. preparing the stack and the bench folder;
  2. starting the probe and the resource sampler while the project runs;
  3. running each workload S1–S5, including how to mark falls with the Enter key during S5;
  4. stopping collection;
  5. generating the report;
  6. where every output lands and which files to commit;
  7. troubleshooting: an empty `probe.jsonl`, the probe being denied by the broker ACL, the SSE stream not connecting, and a missing `inference_ms`.

## Plots

| Id | Question | Chart |
| --- | --- | --- |
| P1 | Does the twin receive samples at the rate it should? | Line: rate per 10 s bin, 24 Hz reference line, break markers |
| P2 | How regular are samples on the grid and on the wire? | Histograms: Δ`event_time` and arrival jitter |
| P3 | What does one message cost, per topic? | Stacked bar: payload + MQTT overhead per topic; NGSI body beside the attrs payload |
| P4 | How much traffic per hour? | Bar: MB/h per topic |
| P5 | How long does each hop take? | Overlaid ECDF per hop, p95 marked, log x-axis |
| P6 | How do hops compare across workloads? | Boxplot per hop × scenario |
| P7 | How long does the model take? | Histogram: `inference_ms`, demo vs. real |
| P8 | Did the twin catch the falls, and when did it cry wolf? | Timeline: P(Fall) score, label shading, fall-onset markers, alert-open markers |
| P9 | How long after a fall does the alert open? | Dot plot: detection latency per fall, 28 s target line |
| P10 | How much history does the context layer write? | Bar: Cygnus rows/h per table, counterfactual noted |
| P11 | What does each piece cost in memory? | Stacked bar: RAM per container, default vs. `fiware` |

Plots are PNG (matplotlib), have units on every axis, and state the scenario, N and commit in the caption.

## Results layout

Each bench writes into two folders with the same name:

```
data/bench/<YYYY-MM-DD>-<scenario>[-r<n>]/      raw, git-ignored, kept locally
├── commit.txt        git commit of the run
├── probe.jsonl       I1: every MQTT, SSE and marker record
├── resources.csv     I6: docker stats every 5 s
└── labels.jsonl      simulator ground truth (S1, S2 only)

docs/bench/<YYYY-MM-DD>-<scenario>[-r<n>]/      report, committed
├── summary.md        "Resultados medidos" table, targets pass/fail, commit, mode, known biases
├── metrics.csv       one row per metric: name, unit, p50, p95, p99, max, mean, N
├── P1-rate.png … P11-ram.png                   plots of §Plots that apply to the scenario
```

`summary.md` holds a "Resultados medidos" table (metric, p50, p95, p99, max, N, target, pass/fail), the run's commit and mode, and the known biases. `metrics.csv` holds the same numbers, so the report can be rebuilt into the PEL220 article's tables. A scenario's median across its repetitions goes in `docs/bench/<YYYY-MM-DD>-<scenario>/summary.md`, the folder without `-r<n>`.

## Out of scope

- Avatar render time in the browser. Pipeline latency ends when the SSE event reaches the probe.
- Retraining or recalibrating the model.
- Changing the MQTT payload schemas, for example adding send timestamps.
- Prometheus or any always-on metrics backend.

## Acceptance

1. **Instrumented:** I1–I3 and I6 exist with tests, and the I7 guide is published. A probe run records `mqtt`, `sse` and `marker` records, and new predictions carry `inference_ms`.
2. **Reproducible report:** for any one scenario run, `digitaltwin-metrics-report` computes every metric of F1–F7 that applies to it with no manual steps, and writes the plots and `summary.md`.
3. **Plots:** across S1–S5, all of P1–P11 are produced.
4. **Latency table:** `summary.md` lists N, p50, p95, p99 and max for every hop in F3.
5. **Targets:** `summary.md` marks pass or fail for the five targets: rate ≥ 24 Hz; inference p95 < 100 ms; pipeline latency p95 < 500 ms; detection latency ≤ 28 s; Cygnus rows/h at most a few thousand.
6. **Closes earlier open items:** the S5 results replace the outdated figures in `docs/bench/phyphox-live-lstm-2026-12-05.md`, give the verdict for spec/05's "done when", and close spec/08 acceptance 8.
7. **Dashboard:** I5 shows rate, inference time and window close → prediction latency during a live run without query errors.
8. **Documented:** following `docs/guides/08-metrics-bench.md` on a fresh clone, with the stack running, produces `docs/bench/<…>/summary.md`, `metrics.csv` and the scenario's plots, without steps that are not in the guide.
