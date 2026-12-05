# Digital-Twin Avatar

Purpose: specify the browser view in which an avatar mirrors the person wearing the device. It stands still, walks or runs with them, and falls and stays down when a fall alert opens. This is the project's final feature; it adds a read-only bridge service and a frontend and changes nothing upstream.

## Data path

```mermaid
flowchart LR
  telemetry[fall/v1/devices/+/telemetry] --> bridge[Bridge: activity estimate, presence, fall alerts]
  inference[fall/v1/devices/+/inference] --> bridge
  bridge -->|SSE: twin snapshots| browser[Frontend: avatar]
  browser -->|POST ack| bridge
```

The bridge (`digitaltwin-bridge`, `src/digitaltwin/bridge/`) subscribes to both topics with its own read-only broker identity `bridge`. It keeps its state in memory and serves the built frontend (`frontend/dist`) from the same port (default 8090). The data source does not matter to it: the Phyphox producer, the simulator and `digitaltwin-replay` all feed it the same way.

## Twin state

The bridge follows **one** device: `DIGITALTWIN_BRIDGE_DEVICE_ID` if set, otherwise the first device to send telemetry. It switches to another device only when the current one is offline and has no open fall alert.

| Field | Meaning |
| --- | --- |
| `online` | Telemetry received within the last `bridge_offline_after_s` (3 s, the producer's outage rule), by bridge receive time. |
| `activity` | Activity estimate (ADR 0002): `unknown` until a full 2 s of one boot is buffered, then `still` / `walking` / `running` from the std of acceleration magnitude, with thresholds `still < 0.6 ≤ walking < 4.5 ≤ running` m/s². It resets to `unknown` when the device goes offline. |
| `alert` | The open fall alert, or `null`. |

### Fall alerts

- A single prediction with `label = true` opens a fall alert. There is no other threshold: the bridge mirrors the detector (ADR 0001).
- Further fall predictions attach to the open alert (count, peak score). Normal predictions never close it.
- Only a person closes it: `POST /api/alerts/{id}/ack` (idempotent; 404 for an unknown id). Every viewer sees the same alert and the same acknowledgement.
- One fall shows up in up to six overlapping windows (600 samples, stride 100). After an acknowledgement, fall predictions from the same boot whose window starts at or before the closed alert's last window end belong to that fall and do not reopen it. A second real fall inside that span is therefore not alerted separately (known limitation).
- Alerts are not persisted; restarting the bridge forgets them.

## HTTP contract

- `GET /api/events` is a `text/event-stream`. Each `twin` event carries a whole snapshot, and the first one is sent on connect. A `: keepalive` comment goes out every 15 s. Slow viewers receive only the latest snapshot.
- `GET /api/twin` returns the current snapshot.
- `POST /api/alerts/{id}/ack` returns the snapshot after the acknowledgement.

```json
{"device_id": "phyphox-iphone-01", "online": true, "activity": "walking",
 "alert": {"id": "…", "opened_at": "2026-12-05T17:44:49+00:00", "peak_score": 0.93,
           "mode": "real", "prediction_count": 1}}
```

There is no authentication. The UI binds to `127.0.0.1` by default; set `BRIDGE_BIND=0.0.0.0` only on a trusted LAN, because anyone who reaches it can acknowledge alerts.

## Avatar poses

The frontend (`frontend/`, Vite + React + react-three-fiber) derives the pose with a pure reducer (`frontend/src/avatar/machine.ts`):

| Pose | When | Clip |
| --- | --- | --- |
| `offline` | No bridge connection, no device, or the device is offline, and no alert is open | Idle, slowed |
| `still` / `walking` / `running` | Activity estimate; `unknown` shows as `still` | Idle / Walking / Running, over a floor that moves at walking or running speed |
| `falling` | An alert opens | Death, played once |
| `fallen` | The fall clip has finished. It stays fallen, ignoring activity, device loss and bridge loss, until the alert is acknowledged | Death, held on its last frame |

While an alert is open the room's light turns red and a banner shows its time, its window count and peak score, the disclaimer that it is a model prediction and not a confirmed fall, and an **Acknowledge** button. Alerts from the demo detector are labeled as test-only.

**Latency:** the avatar falls when the prediction arrives, after a window containing the fall has completed. With the 25 Hz Phyphox producer a window is 24 s and a new one ends every 4 s, so the avatar falls a few seconds after the fall at best, and later if the model only recognises it once more of the lying phase is in the window. Network stalls add their duration, because the producer catches up rather than dropping data.

## Running

```bash
./scripts/gen-mosquitto-auth.sh          # adds the bridge account; restart mosquitto afterwards
docker compose up -d --build bridge      # http://127.0.0.1:8090
```

Development: `uv sync --extra bridge && uv run digitaltwin-bridge`, and in `frontend/` run `npm install && npm run dev`. Vite proxies `/api` to `:8090`.

## Acceptance

1. `uv run pytest tests/test_bridge_*.py` and `cd frontend && npm test` pass.
2. With no telemetry the page shows "No live data". Telemetry at rest shows Still; at gait-like intensity it shows Walking, and at jogging intensity Running.
3. A fall prediction makes the avatar fall and stay down with the alert banner. More fall predictions do not replay the fall, and stopping telemetry keeps the alert on screen.
4. Acknowledge returns the avatar to the live activity in every open viewer, and the same fall's later windows do not reopen it.

## Credits

- Avatar: *RobotExpressive* by Tomás Laulhé (Quaternius), CC0 1.0, with modifications by Don McCurdy, from the three.js examples (`frontend/public/models/RobotExpressive.glb`).
- Typeface: Atkinson Hyperlegible, Braille Institute of America, SIL Open Font License 1.1 (bundled with `@fontsource/atkinson-hyperlegible`).
