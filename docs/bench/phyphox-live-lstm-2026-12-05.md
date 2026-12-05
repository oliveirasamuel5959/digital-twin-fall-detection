# Bench run: Phyphox live LSTM — 2026-12-05

Spec: spec/05 *Bench protocol* and *Done when*. Status: **not verified** — trial runs plus one informal run; the *Done when* criteria are not met (see Verdict).

## Setup
- iPhone model / iOS version:
- Phyphox version / experiment name:
- Buffer names confirmed (accX..gyroZ): yes (`curl` check, all six present)
- At rest: gravity on **Y** (accY ≈ 9.67 m/s²), the axis the collector subtracted 9.81 from
- Wear position: waist — orientation: upside down, screen facing out (gravity on −Y at rest)
- Network: home Wi-Fi for all runs so far; next run: the phone's personal hotspot
- Worker: real mode, `lstm-base-w600-e19` (window 600, stride 100)
- Producer: host (`uv run digitaltwin-phyphox`), 20 ms target

## Trial runs (not scored)

| boot_id | where | UTC | samples | rate | notes |
|---|---|---|---|---|---|
| `7644c740-1fa8-41c2-a99a-78e5ebad1a46` | Compose container, 3-day-old image | ~19:33–19:39 | 5782 | 15.0 Hz | image predates the outage rule: a 21.2 s gap did not break the window; 600-sample window ≈ 39 s |
| `976a70ec-258e-4c3c-9c6a-4631981d6886` | host | 19:46:15–19:49:23 | 4011 | 21.3 Hz (33 Hz in the first minute, then 16–19 Hz) | 35 predictions, 8 labelled fall; activity not logged, so not scorable |
| `cb6a0068-35df-40fd-8eeb-4e3ecc7a0db3` | host (restart) | 19:49:28–19:54 | ~3785 | ~14 Hz | restart + screen-lock check; frozen-data defect (below) |

### Findings
1. **Restart** gives a new boot; no window spans it. ✅
2. **Screen lock** stops `/get` entirely (`ConnectionResetError`, then `URLError`) for its duration (~25 s). The outage rule fired: `no sample published for 25.39s; skipping seq 84`. ✅
3. **Paused measurement publishes frozen data (defect).** After unlocking, Phyphox had paused the measurement (`status.measuring: false`) but `/get` kept returning the last recorded values. From 19:50:00 to ~19:51:05 UTC the producer published ~1,200 identical samples (1 distinct reading per 15 s). Windows of only frozen data scored p = 0.45; windows mixing frozen and real data were labelled **fall** (p = 0.84–0.98, 19:50:46–19:51:40) — false alarms. spec/05's claim that `/get` returns data only while running was wrong. Fix: reject polls unless `status.measuring` is true.
4. **Rate degrades on home Wi-Fi.** `/get` responses are 527 B (one value per buffer), usually ~16 ms but with 0.7 s spikes and timeouts; the rate fell from 33 Hz to ~14 Hz. At 14 Hz a window fills in ~43 s, and 3.5–4 s outages (three in 4 min) each restart that fill, leaving stretches of ~40–60 s with no prediction (19:51:40–19:52:21, 19:52:38–19:53:35). Next run uses the phone's hotspot; the 3 s threshold stays unless the rate is still below ~25 Hz.
5. Phyphox briefly returns non-numeric `accX` when a measurement starts or is cleared; those polls are rejected as designed.

## Bench run (informal, with the paused-measurement fix)

Boot `0d48d8fe-5669-43b8-8c6d-25a00c3aa9fd`, host producer, **home Wi-Fi** (the planned hotspot was not used), 16:58:18–17:04:17 local (19:58:18–20:04:17 UTC). The operator did a mix of rest, movement and falls but did not log times, so the segments below are **inferred from the motion data**, not from an operator log.

| Local time | Motion data | Inferred activity |
|---|---|---|
| 16:58:30–16:59:30 | still, gravity on +Y | at rest |
| 16:59:30–17:01:00 | phone flipped (gravity on −Y), peak \|a\| ≤ 15 m/s² | phone placed at the waist, light movement |
| ~17:01:15 | peak \|a\| 39 m/s², gyro 22 rad/s | likely fall |
| 17:01:48 | `Phyphox is not measuring`, then 8 s outage | measurement paused |
| ~17:02:15 | peak 27 m/s², still from 17:02:30 | likely fall, lying still |
| 17:02:52 | `not measuring`, then 24.6 s outage | measurement paused |
| ~17:03:30 | peak 21 m/s², then still | likely fall |

## Results
| Measure | Live (boot `0d48d8fe…`) | CSV baseline |
|---|---|---|
| Achieved rate (Hz) | 11.9 (23 Hz in the first 10 s, then falling) | 26–29 mean, 47–62 median |
| Time one window covers (s) | 43 mean (28–71) | ~22 |
| Time to first prediction (s) | 27.7 | n/a |
| Prediction interval (s) | 7.3 median | |
| Gravity axis at rest / \|a\| | Y / 9.8 | AccY |
| Seq gaps (outages) | 5, including two measurement pauses (8.0 s, 24.6 s) | n/a |
| Likely falls detected | **0 of 3**: the 39 m/s² impact at ~17:01:15 scored p ≤ 0.03 in all 6 windows covering it; the later two were never scored because pauses and the low rate restarted the window fill | |
| Fall predictions at rest | **4** (windows ending 16:58:55, 16:59:38, 16:59:45, 16:59:57; p = 0.59–1.00) | |
| Fall predictions per minute, normal activity | not measured (no logged normal-activity segment) | replay of sensor_data_normal.csv: not run |

## Offline comparison
Not done for this run.

## Screen lock / restart observations
See trial findings 1–3. Additionally, the measurement paused twice during the falls (`Phyphox is not measuring`, then the server stopped answering), most likely from a screen touch or lock on impact. The producer rejected those polls and broke the window as designed. Next run: Auto-Lock off, phone carried so the screen cannot be pressed.

## Verdict against spec/05 *Done when*
**Not met.** spec/05 and `docs/phyphox.md` stay "pending verification".

What *is* verified on a real iPhone: telemetry reaches the worker and is scored live by the LSTM; restart gives a new boot; the outage rule breaks windows on screen lock and Wi-Fi stalls; paused measurements are rejected instead of being published as frozen data; gravity is on Y at rest.

What blocks detection quality, in order:
1. **Sample rate.** Polling over home Wi-Fi gives 12–23 Hz instead of the ~27 Hz of the validated recordings, so a window covers ~43 s and a 1–2 s impact is a tiny part of it; outages then restart a ~50 s fill.
2. **Measurement pauses during falls** cost a window each time.

## Next steps
1. Repeat the protocol on the phone's personal hotspot, with Auto-Lock off and the operator logging step and fall times; also run the `sensor_data_normal.csv` replay baseline and the offline comparison.
2. If the rate still stays below ~25 Hz, revisit the transport decision: Phyphox `/get` can return all samples newer than a given time per request, which decouples the sample rate from Wi-Fi latency (a design change to discuss first).
