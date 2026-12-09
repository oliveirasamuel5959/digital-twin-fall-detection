# Deep-learning fall detection with wearable/smartphone IMU (SisFall, deployment, latency) — related-work candidates

Scope: peer-reviewed 2018–2026 works on IMU fall detection with deep learning (LSTM, GRU, CNN, CNN-LSTM), preferably on SisFall and with deployment/latency numbers. All DOIs below were checked on 2026-12-09: each `https://doi.org/<DOI>` returned HTTP 302 to the publisher page, and Crossref metadata (authors, volume, issue, pages) matched what is written here.

**Ranking (3 strongest for the related-work table; pick 2):**

1. **Luna-Perejón et al., Sensors 2019**: SisFall, LSTM/GRU, evaluated **at 25 Hz (the same rate as our system)**, runs on an STM32 microcontroller, gives on-device inference and alert times, and uses a Bluetooth link. This is the best fit.
2. **Villa & Casilari, Sensors 2026 (vol. 26, published online 26 Dec 2025)**: SisFall, CNN-LSTM/LSTM/CNN at 10/20/50/100 Hz, validated on real falls (FARSEEING) and in a seven-day wearable test. It is the most recent paper and directly supports running at a low sampling rate. It gives no inference time.
3. **Yu, Qiu & Xiong, Front. Bioeng. Biotechnol. 2020**: SisFall, accelerometer + gyroscope, compares CNN, LSTM and ConvLSTM, and gives inference times on a desktop and on a Jetson Nano.

Runner-up: **Musci et al., IEEE TETC 2021** (SisFall, two-layer LSTM, SensorTile). This is the canonical SisFall-LSTM reference, but I could not read the journal full text, so its numbers are only second-hand (see below).

None of the candidates claims a digital twin. None uses MQTT or reports network end-to-end latency (sensor to alert).

---

## Which LSTM or CNN-LSTM works on SisFall report accuracy/sensitivity and also real-time or embedded deployment numbers?

### Takeaway
Two SisFall papers give both detection metrics and embedded or real-time numbers. Luna-Perejón et al. (2019) report LSTM/GRU at 25 Hz on an STM32 MCU, with sensitivity 88.2%, specificity 96.4% and inference of about 34–36 ms. Yu et al. (2020) report a ConvLSTM with per-class sensitivity of 93–96% and inference of 1.06 ms on a Jetson Nano. Villa & Casilari (2025/2026) give the strongest metrics (CNN-LSTM at 20 Hz: accuracy 98.89%, sensitivity 96.67%, specificity 99.63%) and real-world validation, but the model runs off-device and they give no inference time.

### Cited Findings

#### Candidate 1: Luna-Perejón, Domínguez-Morales & Civit-Balcells (2019)
- **Reference:** F. Luna-Perejón, M. J. Domínguez-Morales, A. Civit-Balcells, "Wearable Fall Detector Using Recurrent Neural Networks," *Sensors*, vol. 19, no. 22, art. 4885, 2019 (published 8 Nov 2019). DOI 10.3390/s19224885. The DOI resolves to mdpi.com/1424-8220/19/22/4885. — [PMC full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713); [MDPI](https://www.mdpi.com/1424-8220/19/22/4885)
- **Sensors and data:** only the triaxial accelerometer is used as model input (SisFall also has a gyroscope, which they do not use). The sensor is at the waist. Data come from SisFall (38 participants: 23 adults, 15 elderly), recorded at 200 Hz and **downsampled to 100, 50 and 25 Hz**. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Windows and split:** windows are 256 samples (1.28 s) at 200 Hz, so 32 samples at 25 Hz, with a 50% stride. There are three classes: FALL, ALERT (fall risk) and BKG. The split is subject-wise, 30 users for training and 8 for testing. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Models:** four architectures, each with batch normalization followed by recurrent layers and a softmax output: 1×LSTM, 2×LSTM, 1×GRU and 2×GRU. Training used Keras. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Platform:** on-device. Models were deployed with X-CUBE-AI to an STM32F411RE (Cortex-M4). An STM32L476RG was also tried and discarded as too slow. An ADXL345 accelerometer is read over I2C, and an HC-06 **Bluetooth** module sends data to a PC. Wi-Fi or cellular links are mentioned only as future options. There is no MQTT, no cloud and no digital twin. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Metrics (Table 4, 25 Hz, 32-sample windows):**
  - 1×LSTM: accuracy 0.963, F1 0.726, sensitivity 0.882, specificity 0.964
  - 2×LSTM: accuracy 0.961, F1 0.724, sensitivity 0.902, specificity 0.971
  - 1×GRU: accuracy 0.964, F1 0.725, sensitivity 0.882, specificity 0.963
  - 2×GRU: accuracy 0.967, F1 0.730, sensitivity 0.875, specificity 0.968
  - The abstract's headline figures (sensitivity 88.2%, specificity 96.4%) are the 1×LSTM row. Precision is 0.681–0.695. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Timing:**
  - The abstract says the simplest models run in **under 34 ms**, but Section 3.2 reports **35.8 ms** for the simplest GRU on the L476RG. Per-model times appear only in Figure 7. This is a minor inconsistency; quote "≈34–36 ms" or cite the abstract figure explicitly.
  - On the F411RE at 25 Hz, the paper reports an alert in **< 40 ms**, fall detection in **< 180 ms**, and a fall-risk alert in **< 680 ms**.
  - Current draw is about 5 mA for the RNN and about 43 mA for Bluetooth transmission. On a 150 mAh battery, the on-device LSTM lasts more than 35 h and the GRU more than 56 h. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)

```bibtex
@article{LunaPerejon2019Wearable,
  author  = {Luna-Perej{\'o}n, Francisco and Dom{\'i}nguez-Morales, Manuel Jes{\'u}s and Civit-Balcells, Ant{\'o}n},
  title   = {Wearable Fall Detector Using Recurrent Neural Networks},
  journal = {Sensors},
  volume  = {19},
  number  = {22},
  pages   = {4885},
  year    = {2019},
  doi     = {10.3390/s19224885}
}
```

#### Candidate 2: Villa & Casilari (2025/2026)
- **Reference:** M. Villa, E. Casilari, "The Impact of the Accelerometer Sampling Rate on the Performance of Machine and Deep Learning Models in Wearable Fall-Detection Systems," *Sensors*, vol. 26, no. 1, art. 162, 2026. It was published online on 26 Dec 2025, and Crossref gives the issued date as 2025-12-26 for volume 26. DOI 10.3390/s26010162. — [PMC full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/); [MDPI](https://www.mdpi.com/1424-8220/26/1/162)
- **Sensors and data:** a triaxial accelerometer (SisFall ADXL345) at the waist; only the acceleration magnitude is used. The data are resampled from 200 Hz to **10, 20, 50 and 100 Hz** with FIR anti-aliasing and polyphase resampling. Windows are **4 s**, centred on the acceleration peak. External validation uses FARSEEING and Free From Falls (FFF). The prototype is an Arduino Nano 33 BLE Sense Rev2 at the waist, sampling at **20 Hz**. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **Models:** CNN-LSTM, CNN, LSTM with batch normalization, k-NN and SVM. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **SisFall metrics (Table 3, best run per configuration):**
  - CNN-LSTM at 20 Hz: accuracy **98.89%**, sensitivity **96.67%**, specificity **99.63%**
  - CNN-LSTM at 50 Hz: accuracy 98.61%, sensitivity 97.78%, specificity 98.89%
  - LSTM+BN at 20 Hz: accuracy 98.06%, sensitivity 95.56%, specificity 98.89%
  - LSTM+BN at 100 Hz: accuracy 80.83%, sensitivity 37.78%
  - The mean over five runs for CNN-LSTM at 20 Hz is 98.11 ± 0.54%. F1 is given only for the best model: **97.8%** (CNN-LSTM at 20 Hz, precision ≈ 98.9%). — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **Real-world validation:**
  - FARSEEING (real falls): 18 of 22 falls detected (sensitivity 81.8%), accuracy 93.3%, specificity 96.3%.
  - FFF: accuracy 98.3%, sensitivity 97.9%, specificity 98.9%.
  - Seven-day wearable test: 58 false positives out of 1147 triggered windows (FPR 5.06%). No real falls occurred during the test. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **Platform:** the wearable stores a 4 s window whenever acceleration exceeds 2 g, and the CNN-LSTM runs **externally**, not on the device. No inference time is reported, and no communication protocol is specified (LoRaWAN and Sigfox are mentioned only as background). Going from 100 Hz to 20 Hz cut sensor current from 2.616 mA to 1.459 mA (about 44%), cut model size from 2705 KB to 1030 KB, and cut the transmitted payload from 15 KB to 3 KB. There is no digital twin. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **Caveat:** the fetch tool noted that some in-text citation numbers in this article do not match its reference list. This does not affect the numbers above.

```bibtex
@article{Villa2026SamplingRate,
  author  = {Villa, Manny and Casilari, Eduardo},
  title   = {The Impact of the Accelerometer Sampling Rate on the Performance of Machine and Deep Learning Models in Wearable Fall-Detection Systems},
  journal = {Sensors},
  volume  = {26},
  number  = {1},
  pages   = {162},
  year    = {2026},
  doi     = {10.3390/s26010162}
}
```
(The year field is 2026 because that is the volume year. Use 2025 if your style follows the online publication date.)

#### Candidate 3: Yu, Qiu & Xiong (2020)
- **Reference:** X. Yu, H. Qiu, S. Xiong, "A Novel Hybrid Deep Neural Network to Predict Pre-impact Fall for Older People Based on Wearable Inertial Sensors," *Frontiers in Bioengineering and Biotechnology*, vol. 8, art. 63, 2020 (published 12 Feb 2020). DOI 10.3389/fbioe.2020.00063. — [Frontiers full text](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full); [PMC7028683](https://pmc.ncbi.nlm.nih.gov/articles/PMC7028683)
- **Sensors and data:** a 3-axis accelerometer and a 3-axis gyroscope (6 input channels) from SisFall at 200 Hz. No resampling is mentioned. The text does not state the window length or the placement (SisFall's own device is waist-worn). There are three classes: non-fall, pre-impact fall and fall. Evaluation uses fivefold cross-validation. — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)
- **Models:** CNN, LSTM (following Musci et al.'s design) and a hybrid **ConvLSTM** (4 conv blocks followed by 2 LSTM layers, width 64, dropout 0.5). Training used PyTorch. — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)
- **Metrics (Table 3, ConvLSTM):**
  - Sensitivity: non-fall 93.15%, pre-impact 93.78%, fall 96.00%
  - Specificity: 96.59%, 94.49%, 98.69%
  - Accuracy: 93.22%, 94.48%, 98.66%
  - The LSTM's fall-class sensitivity is 96.22%. **F1 is not reported.** — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)
- **Latency (Results, "Model Latency"; also in the abstract):**
  - Desktop: CNN 0.61 ms, ConvLSTM 0.70 ms, LSTM 0.97 ms
  - **NVIDIA Jetson Nano:** ConvLSTM **1.06 ms**, CNN 0.77 ms, LSTM 3.15 ms
  - The paper calls the Jetson Nano a "microcontroller", but it is an ARM single-board computer. There is no communication protocol, no cloud and no digital twin. — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)

```bibtex
@article{Yu2020HybridPreImpact,
  author  = {Yu, Xiaoqun and Qiu, Hai and Xiong, Shuping},
  title   = {A Novel Hybrid Deep Neural Network to Predict Pre-impact Fall for Older People Based on Wearable Inertial Sensors},
  journal = {Frontiers in Bioengineering and Biotechnology},
  volume  = {8},
  pages   = {63},
  year    = {2020},
  doi     = {10.3389/fbioe.2020.00063}
}
```

#### Runner-up: Musci et al. (2021). Metadata verified, numbers unverified.
- **Reference:** M. Musci, D. De Martini, N. Blago, T. Facchinetti, M. Piastra, "Online Fall Detection Using Recurrent Neural Networks on Smart Wearable Devices," *IEEE Transactions on Emerging Topics in Computing*, vol. 9, no. 3, pp. 1276–1289, Jul.–Sep. 2021. DOI 10.1109/TETC.2020.3027454. The DOI resolves to ieeexplore.ieee.org/document/9209145 (Crossref metadata checked). — [Crossref record](https://api.crossref.org/works/10.1109/TETC.2020.3027454)
- **What I could confirm:**
  - The method annotates SisFall with fine-grained temporal labels (BKG/ALERT/FALL) and uses an LSTM-based RNN. — [aggregator abstract](https://www.bohrium.com/paper-details/online-fall-detection-using-recurrent-neural-networks-on-smart-wearable-devices/812560377094078465-2518)
  - The 2018 arXiv preprint has 2 stacked LSTM layers of 32 units, 3-axis accelerometer input, and 256-sample (1.28 s) windows with a 50% stride at 200 Hz. The preprint reports no numeric metrics (figures only) and no hardware timing. — [arXiv 1804.04976](https://ar5iv.labs.arxiv.org/html/1804.04976)
  - The journal version reportedly validates the model on the STMicroelectronics SensorTile board. — [search snippet of core.ac.uk copy](https://core.ac.uk/download/523355895.pdf) (403 when fetched)
- **Metrics (secondary only):** a 2023 paper says the Musci model reached sensitivity 0.93 / 0.84 / 0.93 and specificity 0.95 / 0.95 / 0.98 for Non-Fall / Pre-Fall / Fall. — [PMC10223485](https://pmc.ncbi.nlm.nih.gov/articles/PMC10223485). **UNVERIFIED against the original. Do not quote without checking IEEE Xplore.**

```bibtex
@article{Musci2021Online,
  author  = {Musci, Mirto and De Martini, Daniele and Blago, Nicola and Facchinetti, Tullio and Piastra, Marco},
  title   = {Online Fall Detection Using Recurrent Neural Networks on Smart Wearable Devices},
  journal = {IEEE Transactions on Emerging Topics in Computing},
  volume  = {9},
  number  = {3},
  pages   = {1276--1289},
  year    = {2021},
  doi     = {10.1109/TETC.2020.3027454}
}
```

#### Other works seen (weaker fit; verified DOIs)
- **Malche et al., 2026:** "A Wearable System for Real-Time Fall Detection on Resource-Constrained Devices," *Future Internet* 18(4):211. DOI 10.3390/fi18040211 (resolves).
  - **Pipeline:** BLE → gateway → **MQTT** → IoT cloud → web alert. This is closest to our architecture.
  - **Model and data:** an MLP (not an LSTM) using accelerometer only, chest-worn at 62.5 Hz, trained on a **self-collected dataset (not SisFall)** with a subject-dependent split.
  - **Results:** INT8 accuracy 98.40% (Float32 98.93%), inference 7 ms on an Arduino Nicla Sense ME, about 5 KB RAM. **No end-to-end latency is reported.** — [MDPI](https://www.mdpi.com/1999-5903/18/4/211)
- **Ajerla, Mahfuz & Zulkernine, 2019:** "A Real-Time Patient Monitoring Framework for Fall Detection," *Wireless Communications and Mobile Computing*, vol. 2019, pp. 1–13. DOI 10.1155/2019/9507938 (resolves). Edge streaming analytics with **95.8% accuracy**. I did not confirm the model type or the dataset. — [Crossref](https://api.crossref.org/works/10.1155%2F2019%2F9507938); [emarefa abstract](https://search.emarefa.net/en/detail/BIM-1212328-a-real-time-patient-monitoring-framework-for-fall-detection)

### Inferences
- For a table built around "SisFall-trained LSTM + deployed system", **Luna-Perejón 2019** is the clear first choice, because it is the only candidate evaluated at exactly 25 Hz with a 32-sample window.
- For the second slot:
  - Choose **Villa & Casilari** to stress sampling-rate robustness and real-fall validation. It is the most recent and gives strong numbers at 20 Hz.
  - Choose **Yu et al.** to stress the CNN-LSTM hybrid, use of the gyroscope, and inference time on edge hardware.
- Our system's differentiators against all candidates: smartphone (iPhone/Phyphox) instead of a dedicated wearable, MQTT transport, server-side LSTM, persistence and dashboards (PostgreSQL/Grafana), a **3D avatar digital twin**, an optional FIWARE layer, and **end-to-end latency measured from sensor to alert**. No candidate reports that last measurement.

### Gaps
- Musci et al. (TETC 2021): I could not read the full text (IEEE paywall; the core.ac.uk copy returned 403). Its metrics, SensorTile inference time and sampling rate are unverified.
- Luna-Perejón: exact per-model inference times appear only in Figure 7. The abstract (< 34 ms) and Section 3.2 (35.8 ms) differ slightly.
- Yu et al.: the paper does not state the window length or the sensor placement.

## Do any report end-to-end latency (sensor to alert), not just classification accuracy?

### Takeaway
No. None of the SisFall deep-learning papers found reports network end-to-end latency from sensor to alert. The closest is Luna-Perejón et al. (2019), which reports **on-device** time to raise an alert or detect a fall (< 40 ms alert, < 180 ms fall, < 680 ms fall-risk at 25 Hz on an STM32F411RE). The other papers report only model inference time.

### Cited Findings
- Luna-Perejón et al. report on the STM32F411RE at 25 Hz: alert in < 40 ms, fall detection in < 180 ms, fall-risk alert in < 680 ms. Data reach a PC over Bluetooth, but no transmission latency is reported. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- Yu et al. report model inference only: ConvLSTM 1.06 ms, LSTM 3.15 ms and CNN 0.77 ms on a Jetson Nano. — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)
- Villa & Casilari report no inference time or latency; classification runs off-device. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- Malche et al. (not SisFall) have a BLE → MQTT → cloud pipeline but report only on-device inference (7 ms INT8). They give no end-to-end alert latency. — [MDPI Future Internet](https://www.mdpi.com/1999-5903/18/4/211)

### Inferences
- Measuring end-to-end latency over MQTT, from phone sample to worker decision to database or Grafana to avatar, would be a genuine contribution beyond these works. The article can state this gap, citing the candidates as reporting only inference or on-device timing.

### Gaps
- An extended search ("LSTM SisFall IoT MQTT cloud latency") found no peer-reviewed SisFall deep-learning paper with a measured sensor-to-alert network latency. Some may exist in conference papers that the search did not surface.

## What sampling rates and window lengths do they use (SisFall is 200 Hz; our system runs at 25 Hz)?

### Takeaway
SisFall's native rate is 200 Hz. Several works downsample it and find that **20–25 Hz loses little or no performance**. Luna-Perejón uses 25 Hz with 32-sample (1.28 s) windows. Villa & Casilari find the best CNN-LSTM at 20 Hz with 4 s windows. Musci (preprint) and Yu work at 200 Hz.

### Cited Findings
- **Luna-Perejón 2019:** 200 Hz downsampled to 100/50/25 Hz. The window is 1.28 s (256 → 32 samples at 25 Hz) with a 50% stride. The authors conclude that single-layer models at 25 Hz are the practical real-time choice. — [PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)
- **Villa & Casilari 2025/26:** rates of 10/20/50/100 Hz and 4 s windows. CNN-LSTM is best at 20 Hz (accuracy 98.89%). LSTM+BN collapses at 100 Hz (sensitivity 37.78%) but does well at 10–20 Hz. The prototype samples at 20 Hz. — [PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)
- **Musci et al. (arXiv 2018 preprint):** 200 Hz with 256-sample (1.28 s) windows and a 50% stride. Widths of 32–1024 were tested. — [arXiv 1804.04976](https://ar5iv.labs.arxiv.org/html/1804.04976)
- **Yu et al. 2020:** 200 Hz with no resampling mentioned. The window length is not stated. — [Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)
- **Malche et al. 2026 (not SisFall):** 62.5 Hz with 2 s windows. — [MDPI Future Internet](https://www.mdpi.com/1999-5903/18/4/211)

### Inferences
- Running at 25 Hz (downsampled SisFall for training, Phyphox producer at 25 Hz) has direct precedent in Luna-Perejón 2019 and is supported by Villa & Casilari's finding that 20 Hz performs as well as or better than 100 Hz. The article can cite both to justify the rate.

### Gaps
- Yu et al.: the window length is not stated in the text retrieved.
- Musci et al. (journal): whether the journal version changed the sampling rate or window relative to the preprint is unverified.
