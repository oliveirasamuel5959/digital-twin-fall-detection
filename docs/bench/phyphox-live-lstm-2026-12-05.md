# Bench run: Phyphox live LSTM — 2026-12-05

Spec: spec/05 *Bench protocol* and *Done when*. Status: **in progress** — trial runs only so far; the scored protocol run has not been done.

## Setup
- iPhone model / iOS version:
- Phyphox version / experiment name:
- Buffer names confirmed (accX..gyroZ): yes (`curl` check, all six present)
- At rest: gravity on **Y** (accY ≈ 9.67 m/s²), the axis the collector subtracted 9.81 from
- Wear position: waist — orientation:
- Network: home Wi-Fi (trial runs); next run: the phone's personal hotspot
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

## Boots (scored run)
| Step | boot_id | start (UTC) | end (UTC) |
|---|---|---|---|

## Fall log (operator, wall clock UTC, ±1 s)
| # | fall start | notes |
|---|---|---|

## Results
| Measure | Live | CSV baseline |
|---|---|---|
| Achieved rate (Hz) | | 26–29 mean, 47–62 median |
| Time one window covers (s) | | ~22 |
| Time to first prediction (s) | | n/a |
| Prediction interval (s) | | |
| Gravity axis at rest / \|a\| | | AccY |
| Seq gaps (outages) | | n/a |
| Falls detected (of 5) / latency | | |
| Fall predictions per minute, normal activity | | replay of sensor_data_normal.csv |

## Offline comparison
## Screen lock / restart observations
See trial findings 1–3.
## Verdict against spec/05 *Done when*
