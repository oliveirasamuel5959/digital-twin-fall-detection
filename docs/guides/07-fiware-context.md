# 7. FIWARE context layer

## What it adds

With the Compose profile `fiware`, the `context` service mirrors each configured device's presence, its wearer's activity, the latest prediction and the fall alert into Orion through IoT Agent JSON, and Cygnus records their history in PostgreSQL for the *Context History (FIWARE)* dashboard. Raw telemetry never enters Orion, and with the profile off nothing changes. The data path diagram and the data model are in [spec/08](../../spec/08-fiware-context.md#data-path).

| Service | Role | Host port |
|---|---|---|
| `mongo-db` | Orion's and the IoT Agent's store | none |
| `orion` | Orion 4.1.0, NGSI-v2 | `127.0.0.1:1026` |
| `iot-agent` | IoT Agent JSON 3.7.0: MQTT `/json/…` → Orion | `127.0.0.1:4041` |
| `cygnus` | Cygnus 3.11.0: Orion notifications → PostgreSQL (`5055/notify`, admin `5080`) | none |
| `fiware-provision` | One-shot: service group, IoT devices, initial entities, subscriptions | none |
| `context` | `digitaltwin-context`: twin context → IoT Agent measures, only on change | none |

Every request uses the tenant headers `fiware-service: falldetection` and `fiware-servicepath: /`. A wrong tenant returns an empty list and no error.

## Start it

The profile needs two more broker accounts and a database password. If `.env` predates the profile, add them, regenerate the password file and restart the broker:

```bash
grep -q CYGNUS_DB_PASSWORD .env || cat >> .env <<'EOF'
CONTEXT_MQTT_PASSWORD=context-dev-password
IOTA_MQTT_PASSWORD=iotagent-dev-password
CYGNUS_DB_PASSWORD=cygnus-dev-password
EOF
./scripts/gen-mosquitto-auth.sh && docker compose restart mosquitto
```

Start the stack with the profile:

```bash
docker compose --profile fiware up -d --build
docker compose --profile fiware ps
docker compose logs fiware-provision
```

`fiware-provision` waits up to 180 s for Orion and the IoT Agent, then exits 0 after logging `FIWARE provisioned for 2 device(s)`. `orion`, `iot-agent`, `cygnus` and `context` stay running. `fiware-provision` and `context` are built from this repository: after a code change, run `docker compose --profile fiware build` before `up`.

The devices come from [configs/context.yaml](../../configs/context.yaml): `phyphox-iphone-01` (wearer `wearer-01`) and `demo-esp32-01` (wearer `sim-wearer`). Telemetry from any other device is ignored and logged once.

Drive it with the simulator. The default run has 300 samples, shorter than the LSTM's 600-sample window, so with the worker in real mode it produces no predictions. Put the worker in demo mode first:

```bash
DIGITALTWIN_MODEL_MODE=demo docker compose up -d worker
docker compose --profile simulator run --rm simulator \
  digitaltwin-simulate --start-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```

Then check the entities (the tenant headers are in `$H`):

```bash
H='-H fiware-service:falldetection -H fiware-servicepath:/'
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Device:demo-esp32-01?options=keyValues' | python3 -m json.tool
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Person:sim-wearer?options=keyValues' | python3 -m json.tool
sleep 4
curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Device:demo-esp32-01?attrs=deviceState&options=keyValues'
```

After the run, `Device:demo-esp32-01` has `fallDetected`, a `fallScore`, a `modelVersion` starting with `demo`, `detectorMode=demo` and a recent `TimeInstant`. `Person:sim-wearer` has an activity other than `unknown`. About 3 s after the run ends, `deviceState` is `offline`.

A fall prediction opens an alert in the avatar (<http://127.0.0.1:8090>) and sets `FallAlert:demo-esp32-01` to `status=open` with the same `alertId`. **Acknowledge** in the avatar makes it `acknowledged` with `dateAcknowledged` set. Alerts reach Orion only for the device the bridge follows.

When you are done with the simulator, put the worker back in the mode `.env` sets, so later runs use the real model:

```bash
docker compose up -d worker
```

## With the iPhone

The real device is `phyphox-iphone-01`, worn by `wearer-01`. Keep the worker in real mode (the step above) and the `fiware` profile up, then start the Phyphox producer as in [guide 4, *Run it*](04-phyphox-live.md#run-it):

```bash
docker compose --profile phyphox up -d --build phyphox-producer
```

`Device:phyphox-iphone-01` turns `online` with the first reading and `Person:wearer-01` follows your movement (`still`, `walking`, `running`). The first prediction comes after 600 samples (24 s at 25 Hz): then `fallScore`, `modelVersion` and `detectorMode=real` appear on the Device. About 3 s after you stop the producer, `deviceState` turns `offline`.

`FallAlert:phyphox-iphone-01` changes only if the bridge follows the iPhone. The bridge follows `DIGITALTWIN_BRIDGE_DEVICE_ID` if it is set, otherwise the first device to send telemetry, and it switches only when that device is offline with no open alert. Check which device it follows with `curl -s http://127.0.0.1:8090/api/twin`. If it is still `demo-esp32-01` with an open alert, acknowledge that alert in the avatar first, or set `DIGITALTWIN_BRIDGE_DEVICE_ID=phyphox-iphone-01` in `.env` and run `docker compose up -d bridge`.

## Test with Postman

[docs/fiware/](../fiware/) holds a Postman collection and two environments:

| File | What it is |
|---|---|
| `fall-detection-fiware.postman_collection.json` | 23 requests, each with tests |
| `demo.postman_environment.json` | `device=demo-esp32-01`, `wearer=sim-wearer` (the simulator) |
| `real.postman_environment.json` | `device=phyphox-iphone-01`, `wearer=wearer-01` (the iPhone) |

1. In Postman, **Import** the three files.
2. Pick **Fall twin · Demo (simulator)** or **Fall twin · Real (iPhone Phyphox)** in the environment selector.
3. For the history folder, set `grafanaPassword` in that environment to `GRAFANA_ADMIN_PASSWORD` from `.env`. It is a secret variable: keep it in the environment, not in the exported file.
4. Drive the device (the simulator above, or the iPhone), then run the folders in order, one by one or with **Run collection**:

| Folder | Passes when |
|---|---|
| 0 · Health | Orion, the IoT Agent and the avatar bridge answer |
| 1 · IoT Agent (provisioning) | The service group has apikey `falltwin` and this device has its three IoT devices |
| 2 · Orion context (the present) | Device, Person and FallAlert exist with valid values; an open alert has no `dateAcknowledged` |
| 3 · Subscriptions → Cygnus | Three subscriptions, each with last delivery 200 and no failures |
| 4 · History (Cygnus → PostgreSQL, via Grafana) | Each query runs and returns rows from the last 24 h |
| 5 · Avatar alerts (bridge) | The twin snapshot saves an open alert's id; the acknowledgement returns 200 and closes it |

The acknowledgement request is real: it closes the alert in the avatar as the button does. Afterwards, run **2 · Fall alert** again to see `status=acknowledged` with `dateAcknowledged` set. The Postman console shows the values each request logs, such as `deviceState`, `fallScore` and `timesSent`.

## Inspect it step by step

When a value does not show up, follow the path one hop at a time. Each row assumes the previous one passed. The same requests are in [docs/fiware/requests.http](../fiware/requests.http) for the VS Code REST Client or a JetBrains IDE, and as a Postman collection ([docs/fiware/fall-detection-fiware.postman_collection.json](../fiware/fall-detection-fiware.postman_collection.json)) with a `demo` and a `real` environment beside it.

| Hop | Check | Expected |
|---|---|---|
| Containers | `docker compose --profile fiware ps` | `orion`, `iot-agent`, `cygnus`, `context` running; `fiware-provision` exited 0 |
| Broker | measures on `/json/falltwin/#` (command below) | one JSON object per change, e.g. `{"p": 0.12}` on `/json/falltwin/demo-esp32-01/attrs` |
| IoT Agent knows the devices | `curl -s $H http://127.0.0.1:4041/iot/devices` | `count: 6`: three per configured device |
| Entity updated | `curl -s $H 'http://127.0.0.1:1026/v2/entities/urn:ngsi-ld:Device:demo-esp32-01?options=keyValues'` | current values and a recent `TimeInstant` |
| Subscriptions healthy | `curl -s $H http://127.0.0.1:1026/v2/subscriptions` | three subscriptions, each `lastSuccessCode: 200` and a growing `timesSent` |
| Rows written | `psql` query below | rows in `falldetection.device`, `.person`, `.fallalert` |

Watch the measures the context service publishes. `context` may only write them, so read them as `iotagent`:

```bash
set -a; . ./.env; set +a
export MQTT_USER="${IOTA_MQTT_USERNAME:-iotagent}" MQTT_PASS="$IOTA_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "/json/falltwin/#" -v'
```

The bridge's alert announcements are retained on `fall/v1/devices/+/alert`. Read them as `context`; the anonymous loopback listener on 1884 cannot:

```bash
set -a; . ./.env; set +a
export MQTT_USER="${CONTEXT_MQTT_USERNAME:-context}" MQTT_PASS="$CONTEXT_MQTT_PASSWORD"
docker compose exec -T -e MQTT_USER -e MQTT_PASS mosquitto sh -c \
  'exec mosquitto_sub -h 127.0.0.1 -p 1883 -u "$MQTT_USER" -P "$MQTT_PASS" -t "fall/v1/devices/+/alert" -v -C 1 -W 5'
```

Rows written by Cygnus. Every column is `text`, so time needs `recvtimets::bigint` and a `null` value reads as the text `null`:

```bash
docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "
SELECT to_timestamp(recvtimets::bigint / 1000.0) AS time, entityid, attrname, attrvalue
FROM falldetection.device ORDER BY recvtimets::bigint DESC LIMIT 10"'
```

`falldetection.digitaltwin_error_log` is Cygnus's own error log. A few `relation … does not exist` rows from the first insert into each table are normal.

If a step fails:

- **Stray `Thing` entities in Orion, the real entities never change.** The IoT devices were provisioned without the apikey. Delete them (below) and run `docker compose --profile fiware run --rm fiware-provision`.
- **A provisioned attribute change has no effect.** Provisioning never updates IoT devices that already exist (it accepts the 409). Delete the IoT devices, or the `mongo_data` volume, and provision again.
- **`dateAcknowledged` keeps the previous alert's time.** The IoT devices predate `skipValue: "__never-skip__"`, so the IoT Agent drops `null` measures. Re-provision as above.
- **A changed subscription definition has no effect.** Subscriptions are skipped when one with the same description exists. Delete them (`curl -X DELETE -H fiware-service:falldetection -H fiware-servicepath:/ http://127.0.0.1:1026/v2/subscriptions/<id>`, ids from `GET /v2/subscriptions`) or the `mongo_data` volume, then re-run `fiware-provision`.
- **`failsCounter` grows on a subscription.** Cygnus is down or the URL is wrong: it must be `http://cygnus:5055/notify`. Orion has no queue, so the rows from that time are lost.
- **Orion entities stop updating after the base stack was recreated.** If mosquitto was down for longer than the IoT Agent's MQTT retries, the agent logs `reconnecting #N...` and then nothing more. `context` keeps publishing, but nothing reads those messages. `IOTA_MQTT_RETRIES` in the compose file makes this unlikely. If it happens anyway, run `docker compose --profile fiware restart iot-agent`.
- **The `falldetection` tables are gone and no rows arrive.** The `postgres_data` volume was recreated while Cygnus kept running with its old connection. Run `docker compose --profile fiware restart cygnus`; it recreates the tables on the next notification.
- **The IoT Agent logs AMQP errors.** `IOTA_AMQP_DISABLED=true` is missing from its environment.

## Dashboard

Until the first FIWARE run creates Cygnus's tables, the dashboard's panels show `relation "falldetection.device" does not exist`; it clears once data flows.

Grafana (<http://127.0.0.1:3000>) provisions **Fall Detection — Context History (FIWARE)** from `grafana/dashboards/fiware-context-history.json`. Two variables pick what it shows: `device` (from `falldetection.device`) and `wearer` (from `falldetection.person`). Panels: device presence and wearer activity (state timelines), fall score (time series, 0–1), whether an alert is open now (stat), and every alert with issued and acknowledged times, prediction count and peak score (table). Panels filter on `recvtimets::bigint BETWEEN $__unixEpochFrom()::bigint * 1000 AND $__unixEpochTo()::bigint * 1000`; `$__timeFilter()` breaks on the cast's nested parentheses.

## Remove a device

Provisioning creates the IoT devices and entities and never deletes them. To remove a device, take it out of `configs/context.yaml`, then delete its three IoT devices and three entities (here `demo-esp32-01`, wearer `sim-wearer`):

```bash
H='-H fiware-service:falldetection -H fiware-servicepath:/'
for id in demo-esp32-01 wearer-demo-esp32-01 alert-demo-esp32-01; do
  curl -s -X DELETE $H "http://127.0.0.1:4041/iot/devices/$id"
done
for urn in urn:ngsi-ld:Device:demo-esp32-01 urn:ngsi-ld:Person:sim-wearer urn:ngsi-ld:FallAlert:demo-esp32-01; do
  curl -s -X DELETE $H "http://127.0.0.1:1026/v2/entities/$urn"
done
docker compose --profile fiware restart context
```

Its history rows stay in PostgreSQL.

## Stop

```bash
docker compose --profile fiware stop
```

`docker compose --profile fiware down -v` also deletes the volumes: the Mongo store (IoT devices, entities, subscriptions) and the PostgreSQL database with the context history and all telemetry.
