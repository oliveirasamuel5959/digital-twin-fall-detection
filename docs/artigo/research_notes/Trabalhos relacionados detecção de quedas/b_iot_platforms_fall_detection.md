# IoT platforms (MQTT / FIWARE / edge-fog-cloud) for fall detection with quantitative evaluation

Scope: peer-reviewed works from 2018 to 2026 on healthcare or AAL IoT platforms that detect falls from wearable or smartphone sensors over MQTT, FIWARE or comparable middleware, and that report platform metrics (latency, loss, throughput, resources) and/or detection quality.

**Ranked candidates for the related-work table (the article uses 2):**

| Rank | Paper | Why |
|---|---|---|
| 1 | Sarabia-Jácome et al., *Internet of Things* 11 (2020) 100185 | Closest match. Wearable belt sends over MQTT (Mosquitto) to a fog node, which runs **LSTM**/GRU inference and publishes MQTT alerts. Kafka connects fog to cloud. Reports accuracy, sensitivity and specificity, fog-vs-cloud inference time, network delay, and fog CPU, memory and power. All numbers verified in the full text. |
| 2 | Pierleoni et al., *J. Ambient Intell. Humaniz. Comput.* 15(5) (2024) 2757–2764 | A complete AAL architecture for a wearable fall detector: MQTT for alarms, CoAP through a cross-protocol proxy, NB-IoT. Its stated goal is the evaluation of throughput, RTT and delay. **The exact numbers could not be read**: the full text was blocked (HTTP 403 or login redirect), so only the abstract is verified. |
| 3 | Yasmin et al., IEEE COMPSAC 2024, pp. 1422–1431 | Smartwatch fall detection with a 2-layer **LSTM**. Compares watch+phone, watch-only and server architectures on latency (ms), **data loss** (data-point counts), battery use and online F1. Not MQTT or FIWARE (Couchbase sync). Numbers verified in the full text. |
| (alt.) | Othmen et al., *Sensors* 23(7) (2023) 3567 | Wrist wearable sends over MQTT (Mosquitto) to a server, with a Firebase alert. Reports battery life and online accuracy, but **no latency or loss**. |

No peer-reviewed FIWARE (Orion/NGSI) fall-detection paper with quantitative evaluation was found (see Gaps).

---

## Which fall-detection systems use FIWARE (Orion/NGSI) or MQTT and measure latency?

### Takeaway
None of the systems found uses FIWARE. MQTT-based systems that measure latency exist. The strongest is Sarabia-Jácome et al. (2020), which pairs an MQTT/Mosquitto fog node running LSTM/GRU with a Kafka cloud. Pierleoni et al. (2023/2024) uses MQTT+CoAP over NB-IoT and evaluates RTT, delay and throughput. Yasmin et al. (2024) measures latency and data loss in non-MQTT smartwatch architectures.

### Cited Findings

**Paper 1: Sarabia-Jácome, D.; Usach, R.; Palau, C. E.; Esteve, M. "Highly-efficient fog-based deep learning AAL fall detection system." *Internet of Things* (Elsevier), vol. 11, art. 100185, Sept. 2020.** DOI 10.1016/j.iot.2020.100185. Verified: doi.org returns 302 to linkinghub.elsevier.com/retrieve/pii/S2542660518300829, and the Crossref metadata matches. The accepted manuscript is open at RiuNet (UPV) and gives "Internet of Things. 11:1-19" — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1); [DOI](https://doi.org/10.1016/j.iot.2020.100185)
- **Sensor:** a belt wearable with a tri-axial ADXL345 ±16 g accelerometer (13-bit ADC) on a NodeMCU v1.0 (ESP8266, WiFi), powered by a 3.7 V 3800 mAh pack. Section 4.1.1 — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Protocol and middleware:** "The wearable sends monitoring data to the fog node using MQTT transport protocol through a WiFi connection". The data uses topic `sensor/accelerometer`, and a fall is published on `prediction/fall` to an MQTT-based caregiver mobile app. The fog node reaches the cloud through the Apache Kafka publish/subscribe platform. The fog node is a Raspberry Pi 2 running Docker containers: Eclipse Mosquitto, MongoDB, TensorFlow with Flask for a REST prediction service, Streamz, and Portainer. Sections 3.2, 4.1.2 and 4.2.1. **QoS level is not stated.** — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Cloud layer:** 5 Amazon EC2 instances running HDFS and Spark (YARN) for big-data pre-processing, plus TensorFlow 1.8 and Keras 2.1.6 for training. Section 4.1.3 — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Detection model and location:** a Conv1D layer of 32 filters, then two LSTM (or GRU) layers, then dense layers. The model is trained in the cloud on **SisFall** (ADXL345 data; 2999 time-steps = 15 s windows) and deployed as a Docker container on the **fog node**, where inference runs. Section 4.1.4 and Fig. 7. *Inconsistency:* the architecture text says 32 cells per LSTM/GRU layer, while Section 5.1 says "our models require 128 unit for each RNN layer". — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Detection quality (Table I):** LSTM reaches accuracy 98.75%, sensitivity 97.60%, specificity 97.44%. GRU reaches accuracy 98.40%, sensitivity 97.15%, specificity 95.63%. These are offline results on the dataset, not a live trial. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Inference/response time (Table II):** fog node: LSTM 0.886 s, GRU 0.912 s. Cloud: LSTM 2.655 s, GRU 2.389 s. The time is measured "from the moment the input data of the model is sent to the prediction service until the model returns a response". The cloud figure therefore includes fog→cloud network time, but it does **not** include sensor acquisition or the 15 s window fill. Table III compares these with a smartphone baseline [Carletti et al.]: SVM 9 s, k-NN 9 s, SOM 0.04 s. *Note:* the text says GRU is faster than LSTM, but the fog row of Table II shows LSTM < GRU. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Network delay (Section 5.2, measured with iPerf3):** "a delay of 160ms between the IoT node and the cloud layer, and a latency of 13ms between the IoT node and the fog node". The conclusion says fog placement reduces "the total inference time … almost 2 seconds". — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Resource use (Section 5.2, Fig. 12):** CPU, memory, network and power were measured on the RPi with and without Docker. CPU and power are lower with Docker, while memory is higher (Docker engine plus MongoDB). The values are given only in the figure; no numbers appear in the text. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Digital twin:** not claimed. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)

**Paper 2: Pierleoni, P.; Belli, A.; Palma, L.; Concetti, R.; Sabbatini, L.; Raggiunto, S. "A complete architecture for Ambient Assisted Living scenarios using a cross protocol proxy." *Journal of Ambient Intelligence and Humanized Computing*, vol. 15, no. 5, pp. 2757–2764, 2024.** Published online 8 Feb 2023. DOI 10.1007/s12652-023-04552-6. Verified: doi.org returns 302 to link.springer.com/10.1007/s12652-023-04552-6, and Crossref gives volume, issue and pages. It is open access (CC BY, hybrid) — [Semantic Scholar API record / abstract](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1007/s12652-023-04552-6?fields=title,openAccessPdf,abstract); [DOI](https://doi.org/10.1007/s12652-023-04552-6)
- **Abstract:** the paper proposes "a complete architecture for monitoring and managing wearable devices, and, in particular, fall detection ones. Our system uses a cross protocol proxy and a device with CoAP and MQTT as application level protocols, while it exploits the NB-IoT at physical and data-link levels. The goal of this work is the performance evaluation of the proposed solution in terms of Throughput, Round Trip Time and Delay. The results highlight the low latency reached…" — [Semantic Scholar](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1007/s12652-023-04552-6?fields=title,openAccessPdf,abstract)
- **Search snippet of the full text (not read directly):** the fall detector uses NB-IoT on a dedicated TIM (Telecom Italia Mobile) network, MQTT for sending alarms, and CoAP between device and proxy. — [IRIS UnivPM PDF (403 to automated fetch)](https://iris.univpm.it/retrieve/05a4d5c7-8a20-46d7-9a7e-4ce949e57e51/A%20complete%20architecture%20for%20Ambient%20Assisted%20Living%20scenarios%20using%20a%20cross%20protocol%20proxy.pdf)
- **Unverified (full text not read):** the RTT, delay and throughput values, the MQTT QoS level, the detection algorithm (the group's earlier fall detectors were threshold-based wearable algorithms, but this is not confirmed for this paper), and any accuracy figures. **Do not cite numbers from this paper until the PDF has been read.**

**Paper 3: Yasmin, A.; Mahmud, T.; Debnath, M.; Ngu, A. H. H. "An Empirical Study on AI-Powered Edge Computing Architectures for Real-Time IoT Applications." 2024 IEEE 48th Annual Computers, Software, and Applications Conference (COMPSAC), Osaka, pp. 1422–1431, 2024.** DOI 10.1109/COMPSAC61105.2024.00187. Verified: doi.org returns 302 to ieeexplore.ieee.org/document/10633599, and Crossref matches. The full text is on NSF PAR — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861); [DOI](https://doi.org/10.1109/COMPSAC61105.2024.00187)
- **Setup:** SmartFall app. A TicWatch Pro 3 accelerometer samples every 32 ms and feeds a 128-sample window (about 4 s) to a 2-layer LSTM. Three architectures are compared: WPA (watch→phone over BLE, TFLite on a Pixel 6), WA (TFLite on the watch), and SA (watch→server over WiFi, native TF on a Dell server with a GTX 1080). Couchbase is the storage and sync layer. **No MQTT or FIWARE.** Sections IV.B–C — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Latency (Section V.B, Fig. 7):** measured as the time "from when a data point is collected for analysis until the prediction for this data point is received". WPA is 73 ms and SA about 101 ms on average. WA is the lowest, but its value is only in the figure. — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Data loss over 1 h of wear (Section V.C, Fig. 8):** 112,500 points are expected per hour. Points recorded: SA 108,057, WA 107,386, WPA 103,662. Lost points: WPA 8,838, WA 5,114, SA 4,443. — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Battery per hour (Section V.A):** WPA uses 12% on the watch. WA uses 17% on the watch. SA uses 14% on the watch and less than 1% on the phone. — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Online detection, 6 participants (Table I averages):** WPA accuracy 0.76 and F1 0.73. WA accuracy 0.79 and F1 0.75. SA accuracy 0.82 and F1 0.78. The training F1 was 0.79. — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Digital twin:** not claimed.

**Alternate: Othmen, F.; Baklouti, M.; Lazzaretti, A. E.; Hamdi, M. "Energy-Aware IoT-Based Method for a Hybrid On-Wrist Fall Detection System Using a Supervised Dictionary Learning Technique." *Sensors*, vol. 23, no. 7, art. 3567, 2023.** DOI 10.3390/s23073567. Verified: doi.org returns 302 to mdpi.com/1424-8220/23/7/3567. — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10099041/)
- **Setup:** wrist-worn STM32L4 Discovery IoT kit (LSM6DSL accelerometer, WiFi), with a NodeMCU and ADXL345 as benchmark. The wearable sends "gateway-less" over MQTT to a Mosquitto broker. Supervised dictionary learning (SRC) runs on a server (PythonAnywhere, later a local server), and alerts go through Firebase to an Android app. QoS is not stated. — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10099041/)
- **Numbers:** offline SRC accuracy 99.8%, sensitivity 100%, specificity 99.6% (Table 1). Online hybrid accuracy 91% (Table 2), with sensitivity 100% and specificity 89.2%; the conclusion says 92.3%, which is inconsistent. MQTT vs. HTTP saves up to 10% battery per hour. Autonomy is 105 h in energy-aware mode vs. 73.64 h in normal mode (Section 4.3). **No latency in ms and no message loss are reported.** — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10099041/)

### Inferences
- Sarabia-Jácome et al. is the best single comparator for this article. It matches the shape of our system (wearable → MQTT broker → LSTM worker → alert) and has verified latency and resource numbers. Its "latency" is model-service response time plus iPerf network delay, **not** sensor-to-alert end-to-end, and it reports no message loss. That contrast is exactly where our end-to-end, QoS 1 and loss measurements add value.
- Pierleoni et al. is the best second comparator on the protocol side (MQTT+CoAP, AAL fall detector, RTT/delay/throughput). It can be cited from the abstract only until someone reads the CC BY PDF from a browser to extract the figures.
- Yasmin et al. is the only work found that quantifies **data loss** in a fall-detection pipeline. Its latency (73–101 ms, sample → prediction) is on the same scale as an MQTT LAN hop. It is a useful third option if a loss/latency comparator matters more than MQTT.

### Gaps
- The exact RTT, delay and throughput numbers of Pierleoni et al. were not read: Springer and IRIS both refused automated download (403 or login redirect). The paper is CC BY open access, so read it in a browser before citing figures.
- MQTT QoS level is not stated in Sarabia-Jácome et al. or Othmen et al.

## What latency figures do they report, and between which points (sensor → cloud, sensor → alert)?

### Takeaway
No candidate reports a true sensor → alert end-to-end latency. Reported figures cover segments of the path: the model service round-trip (0.886–2.655 s), the network delay to fog or cloud (13 ms / 160 ms, iPerf3), and sample → prediction on watch/phone/server (73–101 ms).

### Cited Findings
- **Sarabia-Jácome 2020:** the prediction-service response time is 0.886 s (LSTM, fog) vs. 2.655 s (LSTM, cloud) (Table II). The IoT node → fog network delay is 13 ms and IoT node → cloud is 160 ms (iPerf3, Section 5.2). The 15 s input window is not part of these figures. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Yasmin 2024:** "duration starting from when a data point is collected for analysis until the prediction for this data point is received" is 73 ms for watch→phone→watch over BLE and about 101 ms for watch→server→watch over WiFi (Section V.B). — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Pierleoni 2023/2024:** the paper reports RTT and delay for the NB-IoT/CoAP/MQTT path (abstract), but the values and endpoints are unverified. — [Semantic Scholar](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1007/s12652-023-04552-6?fields=title,openAccessPdf,abstract)
- **Context, outside scope (smart agriculture, not fall detection):** a FIWARE simulation study found that most latency is spent in the IoT Agent and the Orion entity update, even at a 15 ms message interval. Useful for discussing our FIWARE layer, but this was seen only in a search snippet and not verified here. — [SciTePress 2023](https://www.scitepress.org/Papers/2023/119187/119187.pdf)

### Inferences
- An end-to-end figure for our system (iPhone timestamp → alert / DB row / avatar) has no direct equivalent in these candidates. State the measured segments explicitly in the table so the comparison is not unfair.

### Gaps
- No peer-reviewed work found reports sensor-to-caregiver-alert latency for an MQTT or FIWARE fall-detection platform with the window wait included.

## Do they measure message loss or scalability with sampling rate / number of devices?

### Takeaway
Loss is rarely measured. Only Yasmin et al. (2024) quantifies it, as lost data points per hour for each architecture. None of the verified candidates measures scalability with the number of devices or the sampling rate. Sarabia-Jácome scales only the big-data batch size.

### Cited Findings
- **Yasmin 2024:** lost points per hour are WPA 8,838, WA 5,114 and SA 4,443 out of about 112,500 expected at 32 ms sampling (Section V.C, Fig. 8). — [NSF PAR PDF](https://par.nsf.gov/servlets/purl/10532861)
- **Sarabia-Jácome 2020:** the scalability evaluation covers only Spark pre-processing throughput over batch sizes of 64–2048 MB (Section 5.3, Fig. 13). There is no multi-device or sampling-rate test and no MQTT message-loss metric. — [RiuNet PDF](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)
- **Othmen 2023:** no loss or scalability results, only energy. — [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC10099041/)

### Inferences
- Measuring MQTT QoS 1 delivery ratio (loss or duplicates) and latency as the producer rate (25 Hz) or the number of devices varies would fill a gap the closest prior works leave open. This is a defensible contribution claim, worded as "among the works reviewed".

### Gaps
- **FIWARE:** several searches ("FIWARE fall detection", "NGSI-LD fall detection", "FIWARE Orion ambient assisted living wearable latency") found **no peer-reviewed fall-detection or AAL paper built on Orion/NGSI that reports quantitative evaluation**. The nearest items are a FIWARE backend for COVID-19 wearable monitoring (a thesis, not peer-reviewed), FIWARE smart-agriculture and smart-home performance studies, and a 2025 IFAC paper on direct device-to-Orion communication (not health). An ACTIVAGE (H2020 large-scale pilot) journal paper may exist but was not located within the time budget.
- The number of devices and the sampling rate are not varied in any verified candidate.

---

### BibTeX

```bibtex
@article{SarabiaJacome2020FogFall,
  author  = {Sarabia-J{\'a}come, David and Usach, Regel and Palau, Carlos E. and Esteve, Manuel},
  title   = {Highly-efficient fog-based deep learning {AAL} fall detection system},
  journal = {Internet of Things},
  volume  = {11},
  pages   = {100185},
  year    = {2020},
  doi     = {10.1016/j.iot.2020.100185}
}

@article{Pierleoni2024CrossProxyAAL,
  author  = {Pierleoni, Paola and Belli, Alberto and Palma, Lorenzo and Concetti, Roberto and Sabbatini, Luisiana and Raggiunto, Sara},
  title   = {A complete architecture for Ambient Assisted Living scenarios using a cross protocol proxy},
  journal = {Journal of Ambient Intelligence and Humanized Computing},
  volume  = {15},
  number  = {5},
  pages   = {2757--2764},
  year    = {2024},
  doi     = {10.1007/s12652-023-04552-6},
  note    = {Published online 8 February 2023}
}

@inproceedings{Yasmin2024EdgeSmartFall,
  author    = {Yasmin, Awatif and Mahmud, Tarek and Debnath, Minakshi and Ngu, Anne H. H.},
  title     = {An Empirical Study on {AI}-Powered Edge Computing Architectures for Real-Time {IoT} Applications},
  booktitle = {2024 IEEE 48th Annual Computers, Software, and Applications Conference (COMPSAC)},
  pages     = {1422--1431},
  year      = {2024},
  publisher = {IEEE},
  doi       = {10.1109/COMPSAC61105.2024.00187}
}

@article{Othmen2023WristFall,
  author  = {Othmen, Farah and Baklouti, Mouna and Lazzaretti, Andr{\'e} Eugenio and Hamdi, Monia},
  title   = {Energy-Aware {IoT}-Based Method for a Hybrid On-Wrist Fall Detection System Using a Supervised Dictionary Learning Technique},
  journal = {Sensors},
  volume  = {23},
  number  = {7},
  pages   = {3567},
  year    = {2023},
  doi     = {10.3390/s23073567}
}
```
