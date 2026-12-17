# 8. Metrics bench

Record a run of the twin and turn it into the tables and plots of [spec/09](../../spec/09-metrics-and-evaluation.md).

## Once, on an existing setup

The probe has its own broker account and predictions gained a column:

```bash
./scripts/gen-mosquitto-auth.sh          # adds the read-only "probe" account
uv sync --all-extras
docker compose up -d --build             # applies migration 0003
docker compose restart mosquitto         # reloads accounts and ACL
```

## 1. Prepare

Set `DIGITALTWIN_MODEL_MODE` in `.env`: `demo` for S1, `real` for S3–S5, either for S2 ([guide 3](03-real-mode-lstm.md)). Then, in **every** terminal you use:

```bash
set -a; . ./.env; set +a
export BENCH=2026-12-08-s1-r1            # <date>-<scenario>-r<repetition>
```

Start a fresh stack. This also closes any fall alert left open, which would otherwise hide the next one:

```bash
docker compose down
docker compose up -d --build             # add --profile fiware to measure FIWARE
mkdir -p data/bench/$BENCH
git rev-parse --short HEAD > data/bench/$BENCH/commit.txt
```

Keep the scenario (`s1` … `s5`) in the folder name: the report scores false alerts for an `s4` run even though it has no falls.

## 2. Start collection

Two terminals, left running for the whole workload:

```bash
uv run digitaltwin-probe --out data/bench/$BENCH/       # MQTT, bridge feed, fall markers
```

```bash
./scripts/sample-docker-stats.sh data/bench/$BENCH/     # CPU and memory every 5 s
```

The probe is ready once it prints `recording fall/v1/#, /json/falltwin/#`. For FIWARE runs it also saves Orion's notification counters when it starts and stops.

## 3. Run the workload

**S1 / S2, simulator.** `--realtime` is required: without it the samples go out all at once with a fixed past date, and every rate and latency is meaningless. 5 minutes is `--n-windows` 75 at 25 Hz, 150 at 50 Hz, 300 at 100 Hz.

```bash
DIGITALTWIN_MQTT_PASSWORD="$SIMULATOR_MQTT_PASSWORD" uv run digitaltwin-simulate \
  --realtime --sample-rate-hz 25 --n-windows 75 --labels-out data/bench/$BENCH/labels.jsonl
```

**S3 / S4, replay.**

```bash
uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_fall_6.csv
uv run digitaltwin-replay ../fall-anomaly-detection/sensor_output/sensor_data_normal.csv   # S4
```

The CSVs carry no fall labels. To score S3 detection, write the second at which each fall starts in the recording, one per line, to `data/bench/$BENCH/onsets.txt` (plot the CSV's acceleration to find it). Without that file S3 reports latency and inference only.

**S5, live iPhone** ([guide 4](04-phyphox-live.md)):

```bash
docker compose --profile phyphox up -d --build phyphox-producer
```

- Press **Enter in the probe terminal** at the start of each fall.
- Acknowledge each alert in the avatar, and leave at least 30 s between falls.
- Before stopping, save the producer's log for its failed-poll counts, which the report does not compute: `docker compose logs phyphox-producer > data/bench/$BENCH/producer.log`

## 4. Stop collection

Wait until `docker compose logs --tail 5 worker` shows no new windows, then press Ctrl-C in both collection terminals. The probe prints how many records of each kind it wrote.

## 5. Generate the report

```bash
uv run digitaltwin-metrics-report data/bench/$BENCH                      # one run
uv run digitaltwin-metrics-report data/bench/2026-12-08-s1-r{1,2,3}      # median of 3 runs
```

The report reads the database, so run it while PostgreSQL is up and before deleting its volume. The NGSI size figure also needs Orion still running.

## 6. Where the outputs are

| Folder | Contents | Commit? |
|---|---|---|
| `data/bench/<name>/` | `commit.txt`, `probe.jsonl`, `resources.csv`, `labels.jsonl` or `onsets.txt`, `orion.json` | no (git-ignored) |
| `docs/bench/<name>/` | `summary.md` ("Resultados medidos" table and plots), `metrics.csv`, `P1-…png` to `P11-…png` | yes |

Several runs together write to the name without `-r<n>`. `--out` picks another folder. A plot with no data for the run is not written.

For a live view during a demo, open the **Fall Detection Metrics** dashboard in Grafana (<http://localhost:3000>).

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Probe repeats `MQTT unavailable (… Not authorized)` | the `probe` account is missing: run `./scripts/gen-mosquitto-auth.sh`, then `docker compose restart mosquitto` |
| Probe repeats `bridge SSE unavailable` | the bridge is not running, or `BRIDGE_PORT` is not exported in this terminal |
| `probe.jsonl is missing or empty` | the probe was not running during the workload, or `--out` names another folder |
| Inference time is empty | the worker image predates migration 0003: `docker compose up -d --build` |
| Pipeline latency is empty | no fall prediction reached the screen, which also happens when an alert from an earlier run is still being followed for another device: restart the bridge |
| Sample rate or latency looks absurd | the simulator ran without `--realtime` |
