# Guides

Step-by-step instructions for running the fall-detection digital twin. Start with setup, then pick a data source.

| Guide | Use it to |
|---|---|
| [1. Setup and containers](01-setup-and-containers.md) | create `.env`, generate broker accounts, start and stop the Compose stack |
| [2. Demo mode: the simulator](02-demo-mode.md) | drive the stack with deterministic simulated telemetry and the demo detector |
| [3. Real mode: the LSTM detector](03-real-mode-lstm.md) | run the trained LSTM and replay a recorded CSV |
| [4. Live data from an iPhone](04-phyphox-live.md) | wear the phone at the waist and stream Phyphox data live |
| [5. MQTT and debugging](05-mqtt-and-debugging.md) | topics and ACL, watch traffic, check a subscription, service logs |
| [6. Development and tests](06-development-and-tests.md) | run components on the host, configuration, tests, regenerate the architecture diagram |
| [7. FIWARE context layer](07-fiware-context.md) | mirror the twin's context into Orion, inspect it hop by hop, read its history in Grafana |
| [8. Metrics bench](08-metrics-bench.md) | record a run and generate the metrics tables and plots |

The full Phyphox reference is [docs/phyphox.md](../phyphox.md).
