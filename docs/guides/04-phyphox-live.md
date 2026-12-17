# 4. Live data from an iPhone (Phyphox)

The `phyphox-producer` service reads every new accelerometer and gyroscope reading from Phyphox Remote Access on the phone (`/get` with per-sensor time thresholds, every 100 ms), aligns them on a fixed 25 Hz grid and publishes each grid point as a `TelemetrySample` for device `phyphox-iphone-01`.

This page is the short path. **[docs/phyphox.md](../phyphox.md)** is the full guide: phone setup, settings, data semantics, checks and troubleshooting. Phyphox Remote Access is unauthenticated HTTP; use a trusted private network only.

## Wear the phone at the waist

![Phone axes and wear position: upside down at the front of the waist, screen facing out](../media/phone-axes-waist.svg)

- Clip the phone **upside down at the front of the waist, screen facing out**, firmly to a belt or waistband. The LSTM was validated on waist-worn recordings.
- At rest Phyphox then reads gravity on **−Y** (accY ≈ −9.8 m/s²). The detector rotates each window −π about z (`src/digitaltwin/lstm_detector.py`); stored telemetry stays as received.
- Turn **Auto-Lock off**, keep Phyphox in the foreground, and make sure an impact cannot press the screen: a locked or paused phone stops the stream and breaks the window. Pause and play continue the stream. If you clear the data or start over, Phyphox's clock restarts at 0 in the same session: the producer notices after 3 s without new readings, logs `experiment time reset?` and starts again from the newest reading.

## Run it

1. Start the stack ([setup](01-setup-and-containers.md)) and, for fall detection, switch the worker to [real mode](03-real-mode-lstm.md#2-switch-the-worker-to-real-mode). Wait for `subscribed to ...` in the worker logs.
2. On the phone, start the experiment with Remote Access enabled ([phyphox.md, step 1](../phyphox.md#1-start-phyphox-remote-access)).
3. Set `PHYPHOX_BASE_URL` and `PHYPHOX_MQTT_PASSWORD` in `.env` ([phyphox.md, step 2](../phyphox.md#2-configure-local-settings)), then regenerate the broker password file and restart the broker:

   ```bash
   scripts/gen-mosquitto-auth.sh
   docker compose restart mosquitto
   ```

4. Start the producer:

   ```bash
   docker compose --profile phyphox up -d phyphox-producer
   docker compose logs -f phyphox-producer
   ```

5. Watch <http://127.0.0.1:8090> (the avatar) and Grafana with device `phyphox-iphone-01`. The first LSTM prediction arrives after 600 samples, 24 s at 25 Hz.

Timestamps are the phone's sensor time anchored to the host clock, and network stalls lose no data: the next poll catches up. To check that readings reach the broker, see [Test a topic subscription](05-mqtt-and-debugging.md#test-a-topic-subscription). Stop the producer with `docker compose --profile phyphox stop phyphox-producer`.
