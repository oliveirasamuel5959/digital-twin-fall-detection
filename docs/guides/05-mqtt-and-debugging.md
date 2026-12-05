# 5. MQTT and debugging

## Topics and broker permissions

| Topic | Payload | Published by | Read by |
|---|---|---|---|
| `fall/v1/devices/{device_id}/telemetry` | `TelemetrySample` (`src/digitaltwin/schemas/telemetry.py`) | simulator, replay, Phyphox producer | worker, bridge |
| `fall/v1/devices/{device_id}/inference` | `InferenceResult` (`src/digitaltwin/schemas/inference.py`) | worker (from the outbox) | bridge; `demo-esp32-01` for its own topic (the Phyphox account is write-only) |

Anonymous access is disabled on port 1883. Per-account permissions in [docker/mosquitto/acl.conf](../../docker/mosquitto/acl.conf):

- `worker` reads all telemetry and writes all inference.
- `demo-esp32-01` writes its own telemetry and reads its own inference.
- `phyphox-iphone-01` may only write its own telemetry.
- `bridge` reads all telemetry and all inference.

Port 1884 is a loopback-only listener inside the container, used by the health check. To add a device, add an ACL block, add its account to `scripts/gen-mosquitto-auth.sh`, and regenerate the password file.

## Watch MQTT traffic

The broker rejects anonymous clients, so a subscriber needs an account the ACL allows. These commands run `mosquitto_sub` inside the broker container. They pass credentials from `.env` by variable name, so the password never appears on the host's command line.

Inference results for the demo device (`demo-esp32-01` may read only its own inference topic). Start this first, then run the simulator in another terminal:

```bash
set -a; . ./.env; set +a
export MQTT_USER="$SIMULATOR_MQTT_USERNAME" MQTT_PASS="$SIMULATOR_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/$MQTT_USER/inference" -v -C 3'
```

`-C 3` exits after three messages, one per window of a default run. Results are not retained, so only predictions made while the subscriber runs appear.

All telemetry (add `-C 5` to stop after five messages):

```bash
set -a; . ./.env; set +a
export MQTT_USER="$WORKER_MQTT_USERNAME" MQTT_PASS="$WORKER_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/+/telemetry" -v'
```

Every device's inference results, with the read-only `bridge` account:

```bash
set -a; . ./.env; set +a
export MQTT_USER="$BRIDGE_MQTT_USERNAME" MQTT_PASS="$BRIDGE_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/+/inference" -v'
```

Press **Ctrl-C** to stop.

## Test a topic subscription

Use this to check that readings reach the broker, for example from the iPhone. It opens `mosquitto_sub` in the running broker container with `docker exec -it`, logged in as `worker`, an account that may read telemetry:

```bash
set -a; . ./.env; set +a
export MQTT_USER="$WORKER_MQTT_USERNAME" MQTT_PASS="$WORKER_MQTT_PASSWORD"
docker exec -it -e MQTT_USER -e MQTT_PASS digitaltwin-mosquitto-1 sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/phyphox-iphone-01/telemetry" -v'
```

Each line shows the topic followed by a JSON sample with `device_id`, `boot_id`, `seq`, `ts_utc`, `accel` and `gyro`. Press **Ctrl-C** to stop.

| To | Change |
|---|---|
| Read the simulator instead | use the topic `fall/v1/devices/demo-esp32-01/telemetry` |
| Read every device | use the topic `fall/v1/devices/+/telemetry` |
| Stop after five messages | add `-C 5` after `-v` |
| Give up after 10 seconds | add `-W 10` after `-v` |

If nothing appears, check that a producer is publishing: for the iPhone, the experiment must be running and `docker compose logs -f phyphox-producer` should show successful polls. A topic the account may not read also stays silent, without an error. `worker` cannot read inference topics.

## Service logs

```bash
docker compose logs -f worker             # ingest, windows, predictions, outbox
docker compose logs -f bridge             # MQTT connection of the avatar API
docker compose logs -f phyphox-producer   # poll results, rate, outages
```
