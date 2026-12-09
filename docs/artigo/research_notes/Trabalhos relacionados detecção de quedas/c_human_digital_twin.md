# Human / healthcare digital twins for fall detection and monitoring of older adults (2018–2026)

Method note: searched WebSearch (several phrasings), Crossref, Semantic Scholar and OpenAlex. Full texts read: Parween et al. 2025 (MDPI), Ahn et al. 2025 (PMC), Tudor et al. 2025 (PMC), Drummond & Gonsard 2024 (PMC). For Liu et al. 2019 (CloudDTH) only the abstract and Crossref metadata could be read: IEEE Xplore blocked automated PDF download (HTTP 418/HTML pages). Every DOI below was checked with `curl https://doi.org/<doi>`, which returned HTTP 302 to the publisher page shown.

Main finding: **no peer-reviewed 2018–2026 paper was found that combines (a) a human digital twin, (b) wearable or smartphone inertial sensing, (c) fall detection and (d) a synchronized 3D avatar.** Each candidate covers only part of that, which leaves a citable gap for the article.

## Which works build a digital twin of a person for fall detection or elderly monitoring, and what do they really implement?

### Takeaway
The three strongest candidates are listed below. **For the table, use Liu et al. 2019 (CloudDTH) plus either Parween et al. 2025 or Ahn et al. 2025.** CloudDTH is the canonical elderly-care digital-twin reference. Parween et al. 2025 has the pipeline closest to this system (smartphone accelerometer → cloud → LSTM). Ahn et al. 2025 is the only one with a 3D avatar synchronized with sensor data and fall alerts. Judged on what they actually implement, none is a full digital twin in Kritzinger's sense. Each is at most a **digital shadow**.

### Cited Findings

**Candidate 1: Liu et al. 2019, CloudDTH (IEEE Access)**
- Reference: Y. Liu, L. Zhang, Y. Yang, L. Zhou, L. Ren, F. Wang, R. Liu, Z. Pang, M. J. Deen, "A Novel Cloud-Based Framework for the Elderly Healthcare Services Using Digital Twin," *IEEE Access*, vol. 7, pp. 49088–49101, 2019. DOI 10.1109/ACCESS.2019.2909828. The DOI resolves (302 to ieeexplore.ieee.org/document/8686260). Open access (GOLD). Cited about 606 times per Semantic Scholar. — [Crossref/Semantic Scholar record](https://doi.org/10.1109/ACCESS.2019.2909828)
- The abstract describes a "novel, generalized, and extensible framework in the cloud environment for monitoring, diagnosing and predicting aspects of the health of individuals using, for example, wearable medical devices … especially for the elderly." It says "a DTH model is implemented" and that "the feasibility of some application scenarios and a case study for real-time supervision are demonstrated." — [Abstract via Semantic Scholar / IEEE](https://doi.org/10.1109/ACCESS.2019.2909828)
- A 2024 survey describes CloudDTH as using wireless communication between wearables and the cloud for real-time monitoring. — [arXiv 2412.00209 (secondary)](https://arxiv.org/pdf/2412.00209)
- Sensor: "wearable medical devices" (generic). Protocol: not stated in the abstract. Platform: cloud (a CloudDTH reference framework). Twin content: a "digital twin healthcare (DTH) model" of the elderly person for monitoring, diagnosis and prediction. 3D avatar: none is mentioned in the abstract. Fall detection: not mentioned in the abstract.
- Quantitative results: the abstract mentions only a feasibility demonstration and a case study. **No accuracy, latency or synchronization numbers could be confirmed**, because the full text was not readable.
- Proposed Kritzinger class: **digital shadow, or digital model (uncertain)**. The abstract claims the system "converge[s] the medical physical world and the virtual world". It shows no automatic digital→physical actuation. Its "real-time supervision" case study implies at most an automatic physical→digital data flow, with humans (doctors) closing the loop. Check against Section VI (case study) of the PDF before final citation.

**Candidate 2: Parween et al. 2025 (Sensors)**
- Reference: G. Parween, A. Al-Anbuky, G. Mawston, A. Lowe, "Digital Twin Prospects in IoT-Based Human Movement Monitoring Model," *Sensors*, vol. 25, no. 21, art. 6674, 2025. DOI 10.3390/s25216674. The DOI resolves (302 to mdpi.com/1424-8220/25/21/6674). — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Sensor: a triaxial smartphone accelerometer at 20 Hz, read through MATLAB Mobile and the Simulink Mobile Sensor app. Gyroscope, magnetometer, GPS and heart rate are listed only as possible sources. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Protocol: not specified ("via Wi-Fi or mobile networks" to a gateway or ThingSpeak). MQTT is not mentioned. Platform: ThingSpeak cloud plus MATLAB R2024b/Simulink, with Raspberry Pi or microcontroller edge devices proposed. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Twin content: a "dynamic virtual model" or "virtual representation" of the patient. There is no 3D avatar or skeleton. The target population is pre-operative abdominal patients, not fall detection. Older adults appear only in the conclusion. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- The authors call the framework "primarily conceptual and literature-driven". Section 6 is titled "Conceptual Progress Towards Digital Twin Implementation", and testing was a preliminary "small-scale test sample". Digital→physical feedback ("adaptive instructions back to the wearable device or gateway, such as modifying exercise intensity or issuing alerts") is design or future work and is not demonstrated. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Quantitative results: LSTM activity recognition reaches "a final validation accuracy of 96.4% after 30 epochs using a constant learning rate of 0.001", with training taking "1 min and 27 s" on a CPU. Accelerometer-only recognition is "approximately 92%", "around 95%" with gyroscope fusion, and an FFT baseline is "approximately 78%". A window of 4 s was chosen from 3, 4, 5 and 10 s. **No end-to-end latency or synchronization measurement is reported.** The 96.4% figure also appears for an edge CNN cited from another reference, so it is ambiguous whether it is the authors' own result. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Proposed Kritzinger class: **digital shadow (partial prototype)**. Physical→digital flow is automatic (phone → ThingSpeak → model). Digital→physical flow is not implemented.

**Candidate 3: Ahn et al. 2025 (Sensors), 3D-avatar fall monitoring (radar, not wearable)**
- Reference: S. Ahn, M. Choi, J. Lee, J. Kim, S. Chung, "Non-Contact Fall Detection System Using 4D Imaging Radar for Elderly Safety Based on a CNN Model," *Sensors*, vol. 25, no. 11, art. 3452, 2025. DOI 10.3390/s25113452. The DOI resolves (302 to mdpi.com/1424-8220/25/11/3452). — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Sensor: Retina-4sn 4D imaging radar (77–81 GHz, 50 ms update rate, Wi-Fi). Protocol: the CNN output (state plus x/y) goes to Unity over UDP sockets, and fall events go to the web page and Unity through Server-Sent Events. Platform: a Unity 3D monitoring program and a React admin web page. — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Twin content: a 3D avatar that moves in a virtual room mapped to real coordinates and plays animations for the detected posture (standing, sitting, lying, fall), with several virtual cameras. — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- The authors do **not** call it a digital twin. They say it "could be expanded into a metaverse or digital twin–based virtual monitoring platform in the future." — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Quantitative results: posture classification averages 98.66% (5-fold CV, every fold above 98%). Fall detection is 95% overall (19/20 trials): lying down 10/10 and falls 9/10. **No latency or avatar-synchronization measurement is reported.** The only timing figures are the 50 ms radar update rate and 30 fps during data collection, which the paper does not reconcile. — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Proposed Kritzinger class: **digital shadow**. Physical→virtual flow (radar → CNN → avatar) is automatic. The return path is only an alert to people (web page or emergency contacts), with no automatic action on the physical system.

**Backup candidate (not elderly / not falls): Barricelli et al. 2020**
- B. R. Barricelli, E. Casiraghi, J. Gliozzo, A. Petrini, S. Valtolina, "Human Digital Twin for Fitness Management," *IEEE Access*, vol. 8, pp. 26637–26664, 2020. DOI 10.1109/ACCESS.2020.2971576 (resolves to ieeexplore document 8981975). The content (wearables, athletes) was **not read**, so do not use it in the table without checking the full text. — [doi.org](https://doi.org/10.1109/ACCESS.2020.2971576)

**Other hits rejected**
- Elbadrawy et al., "Severity of Fall Detection using Digital Twin for Radar Systems," IEEE MAPCON 2023 (DOI 10.1109/mapcon58678.2023.10506223). This is a conference paper in which the "digital twin" is a simulator that generates radar training data. It is not a person's twin and has no wearable. The 2024 version is a Research Square preprint (10.21203/rs.3.rs-4259409/v1), which is not peer-reviewed. — [Crossref search](https://api.crossref.org/works?query.bibliographic=digital%20twin%20fall%20detection); [ResearchGate](https://www.researchgate.net/publication/380319052_Revolutionizing_Geriatric_Care_Radar_and_Digital_Twin_Technology_for_Fall_Severity_Detection)
- A 2025 Sensors paper builds a digital twin of a furnished apartment that measures joint motion during daily activities and suggests fall-prevention use. It was not read in full. — [MDPI Sensors 25/24/7409](https://mdpi.com/1424-8220/25/24/7409)

### Inferences
- Under Kritzinger et al. (2018), all fall or elderly "digital twins" found are digital shadows at best. In each, alerts reach caregivers rather than automatically changing the physical system. This system (iPhone → MQTT → LSTM → avatar plus alerts) is also, strictly speaking, a digital shadow unless something closes the loop automatically (e.g., an automatic notification or actuation). The article should state that honestly.
- Parween et al. is architecturally the closest work (smartphone accelerometer, cloud, LSTM), but it is conceptual and does not address falls. That makes it a good contrast.

### Gaps
- CloudDTH full text (sensors, protocol, case-study numbers) could not be retrieved automatically. Download it manually from the open-access PDF at ieeexplore.ieee.org/document/8686260 and check Section VI before citing any numbers or the final classification.
- No peer-reviewed wearable-IMU plus 3D-avatar plus fall-detection human digital twin was found. Possible coverage limits: Semantic Scholar rate-limited most queries, and Google Scholar and IEEE Xplore search were not accessible.

## Do any include a 3D avatar or visualization synchronized with sensor data?

### Takeaway
Only Ahn et al. 2025 (radar → Unity avatar, with fall alerts) was confirmed, and it reports no sync or latency numbers. CloudDTH and Parween et al. have no avatar.

### Cited Findings
- Ahn et al.: a Unity 3D avatar mapped to real-world coordinates is animated by the detected posture, receives data over UDP, and gets SSE fall alerts. No latency or sync measurements are given. — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Parween et al.: there is no 3D avatar or skeleton, and ThingSpeak charts are the only visualization. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Tudor et al. (2025) describe a digital shadow by Ou et al. in which "the live avatar could constitute a virtual stand-in for telemedical applications" (a real-time body representation). This is not fall-related, and the primary paper was not checked. — [PMC12484800](https://pmc.ncbi.nlm.nih.gov/articles/PMC12484800/)
- Non-peer-reviewed or non-fall examples: a UNT course project of an IMU-driven Unity avatar for workout monitoring, and an EMBC paper with 15 custom IMUs driving a digital human model. Neither targets falls. — [UNT](https://caiaa.unt.edu/ssharma/teaching/spring26/doc/3-digitaltwin.pdf); [EMBC](https://microsites.arinex.com.au/EMBC/pdf/full-paper_1306.pdf)

### Inferences
- A wearable or smartphone-driven 3D avatar with a measured sensor-to-avatar latency would be a distinct contribution. Reporting the ~4 s live fall latency and the 25 Hz rate directly addresses the gap.

### Gaps
- No paper found reports an avatar synchronization rate or end-to-end latency for human fall or elderly twins.

## How many report quantitative evaluation (latency, sync rate, detection accuracy)?

### Takeaway
Of the three candidates, two report classification accuracy (Parween: 96.4% LSTM validation; Ahn: 98.66% posture, 95% fall). None reports end-to-end latency or synchronization. For CloudDTH, quantitative results are unconfirmed (only "feasibility" and a "case study" are confirmed).

### Cited Findings
- Parween et al.: 96.4% validation accuracy (LSTM), about 92% for accelerometer only, no latency or sync. — [MDPI](https://www.mdpi.com/1424-8220/25/21/6674)
- Ahn et al.: 98.66% posture and 95% fall (19/20 trials), no latency or sync. — [PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)
- Liu et al. (CloudDTH): the abstract claims only "feasibility … and a case study for real-time supervision." — [doi.org](https://doi.org/10.1109/ACCESS.2019.2909828)

### Inferences
- A safe claim for the article: "the related works report detection accuracy at most; none measures the end-to-end latency or synchronization rate between the person and the twin."

### Gaps
- CloudDTH's case-study metrics are unverified.

## Is there a review/survey of human digital twins in healthcare that supports the gap "DT in health rarely has quantitative evaluation"?

### Takeaway
Yes, two strong ones. Tudor et al. 2025 (npj Digital Medicine) found that only 18 of 149 studies (12.08%) fully meet the NASEM digital-twin criteria, only one had automatic updates to the physical twin, and "many studies lacked external validation". Drummond & Gonsard 2024 (JMIR) found that only 11% of patient digital twins have 2-way data flow and 98% are at preclinical phase 0/1. Together they support both the Kritzinger argument (mostly one-way flow) and the evaluation gap.

### Cited Findings
- Tudor BH, Shargo R, Gray GM, Fierstein JL, Kuo FH, Burton R, Johnson JT, Scully BB, Asante-Korang A, Rehman MA, Ahumada LM, "A scoping review of human digital twins in healthcare applications and usage patterns," *npj Digit. Med.* 8:587, 2025. DOI 10.1038/s41746-025-01910-w (resolves to nature.com). — [PMC12484800](https://pmc.ncbi.nlm.nih.gov/articles/PMC12484800/)
  - "This scoping review included 149 studies published between 2017 and 2024." — same source
  - "Only 18 of the 149 included studies (12.08%) fully met the NASEM digital twin criteria." Of these, 17 were human-in-the-loop twins and only 1 (0.67% of 149) had automatic updates to the physical twin. — same source
  - "Roughly two thirds of included studies had some treatment of uncertainty and/or model validation"; "many studies lacked external validation"; only two studies named VVUQ. Fall detection is not discussed. — same source
- Drummond D, Gonsard A, "Definitions and Characteristics of Patient Digital Twins Being Developed for Clinical Use: Scoping Review," *J Med Internet Res* 26:e58504, 2024. DOI 10.2196/58504 (resolves to jmir.org). — [PMC11602770](https://pmc.ncbi.nlm.nih.gov/articles/PMC11602770/)
  - "73% (58/80) used 1-way flow from patient to digital twin, and 11% (9/80) enabled 2-way data flow"; 16% (13/80) had no patient→twin flow. — same source
  - "98% (78/80) were categorized as phase 0 or 1 (preclinical phases) and only 2% (2/80) involved clinical assessments"; "No CDT corresponded to phase 3 or 4." Wearable data was used in 12/80 (15%). — same source
  - This review cites CloudDTH (Liu et al. 2019) as one of its included works. — same source
- Kritzinger W, Karner M, Traar G, Henjes J, Sihn W, "Digital Twin in manufacturing: A categorical literature review and classification," *IFAC-PapersOnLine* 51(11):1016–1022, 2018. DOI 10.1016/j.ifacol.2018.08.474 (resolves to Elsevier linkinghub). — [doi.org](https://doi.org/10.1016/j.ifacol.2018.08.474)

### Inferences
- A suggested sentence: "Scoping reviews show that most health digital twins are one-way (73% in [Drummond & Gonsard]), only 12% meet a strict definition [Tudor et al.], and almost all remain preclinical without external validation."
- Neither review explicitly counts "studies with quantitative latency/sync evaluation". The gap is best phrased as "lack of validation and clinical evaluation", not "no quantitative evaluation".

### Gaps
- No review was found that specifically covers human digital twins for falls.

### BibTeX

```bibtex
@article{liu2019clouddth,
  author  = {Liu, Ying and Zhang, Lin and Yang, Yuan and Zhou, Longfei and Ren, Lei and Wang, Fei and Liu, Rong and Pang, Zhibo and Deen, M. Jamal},
  title   = {A Novel Cloud-Based Framework for the Elderly Healthcare Services Using Digital Twin},
  journal = {IEEE Access},
  volume  = {7},
  pages   = {49088--49101},
  year    = {2019},
  doi     = {10.1109/ACCESS.2019.2909828}
}

@article{parween2025dtmovement,
  author  = {Parween, Gulfeshan and Al-Anbuky, Adnan and Mawston, Grant and Lowe, Andrew},
  title   = {Digital Twin Prospects in {IoT}-Based Human Movement Monitoring Model},
  journal = {Sensors},
  volume  = {25},
  number  = {21},
  pages   = {6674},
  year    = {2025},
  doi     = {10.3390/s25216674}
}

@article{ahn2025radarfall,
  author  = {Ahn, Sejong and Choi, Museong and Lee, Jongjin and Kim, Jinseok and Chung, Sungtaek},
  title   = {Non-Contact Fall Detection System Using {4D} Imaging Radar for Elderly Safety Based on a {CNN} Model},
  journal = {Sensors},
  volume  = {25},
  number  = {11},
  pages   = {3452},
  year    = {2025},
  doi     = {10.3390/s25113452}
}

@article{tudor2025hdtreview,
  author  = {Tudor, B. H. and Shargo, R. and Gray, G. M. and Fierstein, J. L. and Kuo, F. H. and Burton, R. and Johnson, J. T. and Scully, B. B. and Asante-Korang, A. and Rehman, M. A. and Ahumada, L. M.},
  title   = {A scoping review of human digital twins in healthcare applications and usage patterns},
  journal = {npj Digital Medicine},
  volume  = {8},
  pages   = {587},
  year    = {2025},
  doi     = {10.1038/s41746-025-01910-w}
}

@article{drummond2024patientdt,
  author  = {Drummond, David and Gonsard, Apolline},
  title   = {Definitions and Characteristics of Patient Digital Twins Being Developed for Clinical Use: Scoping Review},
  journal = {Journal of Medical Internet Research},
  volume  = {26},
  pages   = {e58504},
  year    = {2024},
  doi     = {10.2196/58504}
}

@article{kritzinger2018dt,
  author  = {Kritzinger, Werner and Karner, Matthias and Traar, Georg and Henjes, Jan and Sihn, Wilfried},
  title   = {Digital Twin in manufacturing: A categorical literature review and classification},
  journal = {IFAC-PapersOnLine},
  volume  = {51},
  number  = {11},
  pages   = {1016--1022},
  year    = {2018},
  doi     = {10.1016/j.ifacol.2018.08.474}
}
```

Note: tudor2025hdtreview uses initials as given by PMC; expand from nature.com if the template needs full names.
