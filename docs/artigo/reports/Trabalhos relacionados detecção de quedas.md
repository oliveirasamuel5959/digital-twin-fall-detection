# Nenhum trabalho mede a queda de ponta a ponta

Dos seis trabalhos selecionados (2019–2025, todos com DOI resolvido em 09/12/2026), **nenhum reúne IMU vestível ou de smartphone, transporte IoT (MQTT/FIWARE), detecção de quedas por aprendizado profundo, gêmeo digital e latência medida do sensor até o alerta**. Cada um cobre uma parte do problema. Luna-Perejón et al. (2019) e Villa & Casilari (2025) provam que um LSTM ou CNN-LSTM treinado no SisFall funciona a 20–25 Hz com sensibilidade de 88–97 %, mas medem só o tempo de inferência no dispositivo ou nenhum tempo. Sarabia-Jácome et al. (2020) têm a arquitetura mais parecida com a deste projeto (vestível → MQTT/Mosquitto → LSTM na névoa → alerta MQTT) e medem tempo de resposta do serviço de predição (0,886 s na névoa contra 2,655 s na nuvem), mas não medem perda de mensagens. Yasmin et al. (2024) é o único que quantifica perda de dados (4 443 a 8 838 pontos perdidos por hora, de 112 500 esperados). Os dois trabalhos de gêmeo digital, Parween et al. (2025) e Ahn et al. (2025), são no máximo **sombras digitais** na taxonomia de Kritzinger et al. (2018), e nenhum mede latência ou sincronização entre pessoa e réplica. Duas revisões de escopo sustentam essa lacuna: só **12,08 %** dos gêmeos digitais humanos em saúde atendem à definição estrita da NASEM e só **11 %** dos gêmeos de pacientes têm fluxo de dados bidirecional. O artigo pode, portanto, reivindicar como contribuição a medição de latência ponta a ponta, perda sob QoS 1 e sincronização com o avatar 3D, desde que escreva "entre os trabalhos revisados" e se classifique, com honestidade, também como sombra digital.

## Quedas matam 842 mil pessoas por ano, e quem cai sozinho fica no chão

A ficha "Falls" da OMS, na versão datada de 21 de outubro de 2026, estima **cerca de 842 000 mortes por queda no mundo em 2023**. Isso faz das quedas a **segunda causa de morte por lesão não intencional, atrás das lesões de trânsito**, e **71 % dessas mortes ocorreram em pessoas com 60 anos ou mais** ([WHO Falls fact sheet](https://www.who.int/news-room/fact-sheets/detail/falls)). A mesma ficha põe as quedas em oitavo lugar entre as causas de DALYs e divide as mortes em cerca de 481 000 homens e 361 000 mulheres ([WHO](https://www.who.int/news-room/fact-sheets/detail/falls)). Há uma armadilha aqui: resultados de busca em cache ainda mostram a versão de 2021, com "684 000" mortes e "37,3 milhões" de quedas que exigem atendimento. Essa versão foi **substituída**, e os dois conjuntos de números não devem aparecer juntos ([WHO, versão anterior](https://www.who.int/en/news-room/fact-sheets/detail/falls)). A versão atual também não traz mais a faixa de 65 anos. Para a frequência anual de quedas, a fonte citável é o *WHO Global Report on Falls Prevention in Older Age* (17/03/2008): "Approximately 28-35% of people aged of 65 and over fall each year increasing to 32-42% for those over 70 years of age" ([WHO, 2008](https://www.who.int/publications/i/item/9789241563536)). A frase foi verificada na página da publicação, mas não no PDF, então não há número de página.

No Brasil, o ELSI-Brasil (4 174 participantes com 60 anos ou mais, 2015–2016) encontrou **prevalência de 25,1 %** de ao menos uma queda em 12 meses. Dessas quedas, 1,8 % causaram fratura de quadril ou fêmur ([Pimentel et al., 2018](https://doi.org/10.11606/S1518-8787.2018052000635)). O argumento a favor da detecção automática vem de Fleming & Brayne (2008), num coorte de 110 pessoas com mais de 90 anos: **80 % dos que caíram não conseguiram se levantar** após ao menos uma queda, **30 % ficaram uma hora ou mais no chão**, 82 % das quedas aconteceram com a pessoa sozinha e os alarmes manuais, embora disponíveis, não foram usados na maioria desses casos ([PubMed 19015185](https://pubmed.ncbi.nlm.nih.gov/19015185/)). Um detector que não depende de botão responde diretamente a esse achado.

## Grupo (a): LSTM no SisFall acerta a 25 Hz, mas ninguém mede a rede

O SisFall é a base comum: aparelho preso à cintura, com dois acelerômetros (ADXL345 e MMA8451Q) e um giroscópio (ITG3200), gravado a **200 Hz**. São 19 tipos de AVD e 15 de queda, com 38 voluntários (23 adultos jovens e 15 idosos), num total de 2 706 gravações de AVD e 1 798 de queda ([Sucerquia et al., 2017](https://www.mdpi.com/1424-8220/17/1/198)). Um detalhe importa para a seção de limitações: os idosos **não** simularam quedas, exceto um participante de 60 anos ([MDPI](https://www.mdpi.com/1424-8220/17/1/198)). Como o produtor ao vivo deste projeto roda a 25 Hz, o treino exige subamostrar por um fator de 8.

**Luna-Perejón et al. (2019)** é o trabalho que melhor sustenta essa taxa. Os autores subamostram o SisFall para 100, 50 e **25 Hz**, usam janelas de 32 amostras (1,28 s) com passo de 50 %, separam os sujeitos (30 para treino, 8 para teste) e comparam 1×LSTM, 2×LSTM, 1×GRU e 2×GRU. Usam só o acelerômetro triaxial na cintura ([PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)). A 25 Hz, o 1×LSTM chega a **acurácia 0,963, sensibilidade 0,882, especificidade 0,964 e F1 0,726**. O F1 baixo vem de uma precisão de 0,68–0,70, porque o problema tem três classes (FALL, ALERT, BKG) ([PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)). O modelo roda embarcado num STM32F411RE (Cortex-M4, X-CUBE-AI). Nele, o sistema emite o **alerta em menos de 40 ms**, detecta a queda em menos de 180 ms e o risco de queda em menos de 680 ms. A inferência dos modelos mais simples leva cerca de 34–36 ms: o resumo diz "< 34 ms" e a seção 3.2 diz 35,8 ms. O LSTM consome cerca de 5 mA e o Bluetooth (HC-06) cerca de 43 mA ([PMC6891713](https://pmc.ncbi.nlm.nih.gov/articles/PMC6891713)). Não há MQTT, nuvem nem gêmeo digital, e a latência do enlace Bluetooth até o PC não é medida.

**Villa & Casilari (2025)** (Sensors vol. 26, publicado on-line em 26/12/2025) reforça e atualiza esse resultado. Com a magnitude da aceleração reamostrada para 10, 20, 50 e 100 Hz e janelas de 4 s centradas no pico, o **CNN-LSTM a 20 Hz atinge acurácia 98,89 %, sensibilidade 96,67 %, especificidade 99,63 % e F1 97,8 %** no SisFall. A média de cinco execuções é 98,11 ± 0,54 %. Já o LSTM com BN desaba a 100 Hz, com sensibilidade de 37,78 % ([PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)). É o único do grupo com validação em quedas reais: no FARSEEING, detecta **18 de 22 quedas (sensibilidade 81,8 %)**. Num teste de sete dias com um Arduino Nano 33 BLE a 20 Hz na cintura, registra 58 falsos positivos em 1 147 janelas disparadas (FPR 5,06 %), sem queda real no período ([PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)). Baixar de 100 para 20 Hz reduziu a corrente do sensor em cerca de 44 % e o payload transmitido de 15 KB para 3 KB. Mas a classificação roda fora do dispositivo, **sem tempo de inferência relatado** e sem protocolo de comunicação definido ([PMC12788221](https://pmc.ncbi.nlm.nih.gov/articles/PMC12788221/)).

Os dois trabalhos juntos justificam a escolha de 25 Hz, que tem precedente direto e não perde desempenho em relação a taxas maiores. Também mostram o que falta no grupo: nenhum leva a decisão por uma rede IoT nem mede o caminho até o alerta.

## Grupo (b): plataformas MQTT medem trechos, nunca o trajeto inteiro

**Sarabia-Jácome et al. (2020)** é o comparador mais próximo da arquitetura do projeto. Um cinto com ADXL345 num NodeMCU (ESP8266) publica por **MQTT sobre Wi-Fi** no tópico `sensor/accelerometer` para um nó de névoa (Raspberry Pi 2 com Docker, Eclipse Mosquitto, MongoDB, TensorFlow/Flask). A queda sai no tópico `prediction/fall` para um app do cuidador, e a névoa fala com a nuvem (5 instâncias EC2 com HDFS/Spark) por Apache Kafka ([RiuNet, manuscrito aceito](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)). O modelo tem uma Conv1D seguida de duas camadas LSTM (ou GRU), é treinado no **SisFall** com janelas de 15 s e chega, offline, a **acurácia 98,75 %, sensibilidade 97,60 % e especificidade 97,44 %** (LSTM) ([RiuNet](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)). O tempo de resposta do serviço de predição é de **0,886 s na névoa e 2,655 s na nuvem** (LSTM). O atraso de rede medido com iPerf3 é de **13 ms até a névoa e 160 ms até a nuvem** ([RiuNet](https://riunet.upv.es/bitstream/handle/10251/169535/Sarabia-JacomeUsachPalau%20-%20Highly-efficient%20fog-based%20deep%20learning%20AAL%20fall%20detection%20system.pdf?sequence=1)). Esses números não incluem a aquisição nem o preenchimento da janela de 15 s. Também não há QoS declarado nem métrica de perda, e a escalabilidade avaliada é só a do pré-processamento Spark. O texto também tem duas inconsistências internas: 32 contra 128 unidades por camada recorrente, e a afirmação de que a GRU é mais rápida, que contradiz a linha da névoa na Tabela II.

**Yasmin et al. (2024)** não usa MQTT nem FIWARE (a sincronização é feita pelo Couchbase), mas é o único trabalho encontrado que mede **perda de dados** num pipeline de detecção de quedas. O app SmartFall lê o acelerômetro de um TicWatch Pro 3 a cada 32 ms e alimenta um LSTM de 2 camadas com janelas de 128 amostras (cerca de 4 s). Três arquiteturas são comparadas: relógio→telefone por BLE (WPA), só relógio (WA) e relógio→servidor por Wi-Fi (SA) ([NSF PAR](https://par.nsf.gov/servlets/purl/10532861)). A latência, medida da coleta de um ponto até o retorno da predição, é de **73 ms (WPA) e cerca de 101 ms (SA)**. Em 1 h de uso, de 112 500 pontos esperados, perderam-se **8 838 (WPA), 5 114 (WA) e 4 443 (SA)**, ou seja, cerca de 4–8 %. O F1 on-line com 6 participantes ficou entre **0,73 e 0,78** ([NSF PAR](https://par.nsf.gov/servlets/purl/10532861)). A queda do F1 de treino (0,79) para o uso real é um dado útil para discutir a distância entre o SisFall e o uso ao vivo.

A comparação mostra um padrão: o grupo (b) mede pedaços do caminho (serviço de predição, salto de rede, amostra→predição), mas nenhum trabalho mede do timestamp do sensor até o alerta, com a espera da janela incluída. **Nenhum artigo revisado por pares com FIWARE (Orion/NGSI) e avaliação quantitativa de detecção de quedas foi encontrado**. Os mais próximos são estudos de desempenho do FIWARE em agricultura e casas inteligentes, e uma tese sobre monitoramento de COVID-19. Por isso, a camada FIWARE do projeto também não tem comparador direto.

## Grupo (c): os "gêmeos" de idosos são sombras sem relógio

Kritzinger et al. (2018) separam três níveis pela automação dos fluxos de dados: o **modelo digital** tem os dois fluxos manuais; a **sombra digital** tem fluxo físico→digital automático e retorno manual; o **gêmeo digital** automatiza os dois sentidos ([Kritzinger et al., 2018](https://doi.org/10.1016/j.ifacol.2018.08.474)). Por esse critério, os dois trabalhos selecionados são sombras.

**Parween et al. (2025)** tem o pipeline mais parecido com o deste projeto: acelerômetro de smartphone a 20 Hz (MATLAB Mobile), envio para o ThingSpeak por Wi-Fi ou rede móvel sem protocolo especificado (MQTT não é citado), LSTM para reconhecer atividades com janela de 4 s e um "modelo virtual dinâmico" do paciente, sem avatar 3D ([MDPI](https://www.mdpi.com/1424-8220/25/21/6674)). Os próprios autores chamam o trabalho de "primarily conceptual and literature-driven", testado numa "small-scale test sample". A população-alvo são pacientes pré-operatórios abdominais, não idosos em risco de queda. A acurácia de validação do LSTM é de **96,4 %**, ou cerca de 92 % só com o acelerômetro. Esse número é ambíguo, porque o mesmo valor aparece atribuído a uma CNN de outro trabalho. **Não há medição de latência ponta a ponta nem de sincronização** ([MDPI](https://www.mdpi.com/1424-8220/25/21/6674)). O retorno digital→físico (instruções adaptativas, alertas) fica como trabalho futuro, o que a classifica como sombra digital parcial.

**Ahn et al. (2025)** é o único com **avatar 3D sincronizado** e alerta de queda, mas usa **radar de imagem 4D** (Retina-4sn, 77–81 GHz, atualização a cada 50 ms), não IMU. Por isso entra só pelo critério do gêmeo digital, e o artigo deve dizer isso. Uma CNN classifica a postura, o resultado vai para o Unity por UDP e os alertas por Server-Sent Events para uma página React. Os números são **98,66 % na classificação de postura** (validação cruzada com 5 folds) e **95 % na detecção de queda (19 de 20 ensaios)**, sem latência ou sincronização medidas ([PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)). Os autores **não** chamam o sistema de gêmeo digital: dizem que ele "could be expanded into a metaverse or digital twin–based virtual monitoring platform in the future" ([PMC12158082](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158082/)).

As duas revisões transformam esses casos isolados num padrão. Tudor et al. (2025) analisaram 149 estudos (2017–2024): **só 18 (12,08 %) atendem plenamente aos critérios da NASEM**, só 1 tinha atualização automática do gêmeo físico e "many studies lacked external validation" ([PMC12484800](https://pmc.ncbi.nlm.nih.gov/articles/PMC12484800/)). Drummond & Gonsard (2024) analisaram 80 gêmeos de pacientes: **73 % têm fluxo só do paciente para o gêmeo, 11 % têm fluxo bidirecional e 98 % estão em fase pré-clínica 0 ou 1**. Só 15 % usam dados de vestíveis ([PMC11602770](https://pmc.ncbi.nlm.nih.gov/articles/PMC11602770/)). Nenhuma das revisões conta quantos estudos medem latência ou sincronização. Por isso, a lacuna deve ser escrita como "falta de validação e de avaliação quantitativa do sistema", e não como "nenhum mede latência". A mesma taxonomia vale para este projeto: iPhone → MQTT → LSTM → avatar com alerta para pessoas também é uma **sombra digital**, a menos que alguma ação volte automaticamente ao mundo físico.

## Tabela comparativa dos seis trabalhos

| Trabalho | Grupo | Sensor (taxa) | Protocolo / plataforma | Gêmeo digital (Kritzinger) | Modelo | Métricas de detecção | Latência / perda |
|---|---|---|---|---|---|---|---|
| Luna-Perejón et al., 2019 ([DOI](https://doi.org/10.3390/s19224885)) | (a) | Acelerômetro 3 eixos na cintura; SisFall subamostrado para 25 Hz | Bluetooth (HC-06) → PC; inferência embarcada no STM32F411RE | Não usa | 1×/2× LSTM e GRU | 1×LSTM: Acc 96,3 %, Sens 88,2 %, Esp 96,4 %, F1 0,726 | Inferência ≈34–36 ms; alerta < 40 ms, queda < 180 ms (no dispositivo); sem perda medida |
| Villa & Casilari, 2025 ([DOI](https://doi.org/10.3390/s26010162)) | (a) | Magnitude da aceleração; SisFall a 10–100 Hz; protótipo Arduino a 20 Hz | Não especificado; inferência fora do dispositivo | Não usa | CNN-LSTM, CNN, LSTM+BN, k-NN, SVM | CNN-LSTM 20 Hz: Acc 98,89 %, Sens 96,67 %, Esp 99,63 %, F1 97,8 %; FARSEEING Sens 81,8 % | Não relata latência; FPR 5,06 % em 7 dias |
| Sarabia-Jácome et al., 2020 ([DOI](https://doi.org/10.1016/j.iot.2020.100185)) | (b) | ADXL345 em cinto (NodeMCU); treino no SisFall | MQTT/Mosquitto → névoa (RPi 2, Docker) → Kafka → nuvem EC2 | Não usa | Conv1D + 2×LSTM (ou GRU) | LSTM: Acc 98,75 %, Sens 97,60 %, Esp 97,44 % (offline) | Predição: 0,886 s na névoa / 2,655 s na nuvem; rede 13 ms / 160 ms (iPerf3); perda não medida |
| Yasmin et al., 2024 ([DOI](https://doi.org/10.1109/COMPSAC61105.2024.00187)) | (b) | Acelerômetro de smartwatch, 32 ms (~31 Hz) | BLE ou Wi-Fi; Couchbase; relógio, telefone ou servidor | Não usa | LSTM 2 camadas | F1 on-line 0,73–0,78; Acc 0,76–0,82 (6 participantes) | 73 ms (WPA) e ~101 ms (SA), amostra→predição; perda de 4 443–8 838 de 112 500 pontos/h |
| Parween et al., 2025 ([DOI](https://doi.org/10.3390/s25216674)) | (c) | Acelerômetro de smartphone, 20 Hz | Wi-Fi/rede móvel → ThingSpeak + MATLAB/Simulink | Sombra digital parcial (conceitual) | LSTM (atividades, não quedas) | Acc validação 96,4 % (ambígua); ~92 % só acelerômetro | Não relata |
| Ahn et al., 2025 ([DOI](https://doi.org/10.3390/s25113452)) | (c) | **Radar 4D (não IMU)**, 50 ms | UDP → Unity 3D; SSE → web React | Sombra digital (os autores não usam o termo) | CNN | Postura 98,66 %; queda 95 % (19/20) | Não relata latência nem sincronização |

Nenhuma linha preenche ao mesmo tempo as colunas de IoT, gêmeo digital e latência ponta a ponta, e é essa a lacuna que o artigo pode ocupar. Dois trabalhos ficam fora do critério ideal, e o texto deve declarar isso: Ahn et al. não usa IMU, e Parween et al. não detecta quedas.

## Itens não verificados e alternativas descartadas

Três itens não estão verificados e não devem entrar no artigo como estão. **ISO 16290:2013 (TRL)**: o iso.org devolveu 403. Título, data e status vêm só da memória ("Space systems — Definition of the Technology Readiness Levels (TRLs) and their criteria of assessment", ISO/TC 20/SC 14), e a referência NASA (Mankins, 1995) também não foi conferida ([ISO, 403](https://www.iso.org/standard/56064.html)). **Pierleoni et al. (2024)**: os metadados e o resumo estão verificados (MQTT + CoAP por proxy multiprotocolo sobre NB-IoT, avaliação de throughput, RTT e atraso), mas **os números de RTT, atraso e throughput, o algoritmo de detecção e o QoS não foram lidos**, porque Springer e IRIS bloquearam o download. O artigo é CC BY e deve ser lido no navegador antes de qualquer número ser citado ([Semantic Scholar](https://api.semanticscholar.org/graph/v1/paper/DOI:10.1007/s12652-023-04552-6?fields=title,openAccessPdf,abstract)). **Liu et al. (2019), CloudDTH**: é a referência canônica de gêmeo digital para idosos (cerca de 606 citações), mas só o resumo foi lido. Sensores, protocolo, números do estudo de caso e a classificação de Kritzinger (sombra ou modelo) ficam pendentes da seção VI do PDF de acesso aberto ([DOI](https://doi.org/10.1109/ACCESS.2019.2909828)). Por esse motivo, Parween e Ahn ocuparam o grupo (c) no lugar dele.

Há ainda verificações menores pendentes. As métricas de Musci et al. (2021) só foram vistas em fonte secundária. A data "2025-07" da ETSI GS CIM 009 V1.9.1 veio do título da página e não da capa do PDF. A frase "28–35 %" da OMS de 2008 não tem número de página. Os nomes completos de alguns autores no BibTeX (Sucerquia, Staacks, Fleming, Brayne) foram completados de memória, porque o Crossref só dá iniciais. As alternativas verificadas que ficaram de fora foram Yu et al. (2020), com ConvLSTM no SisFall e inferência de 1,06 ms num Jetson Nano ([Frontiers](https://www.frontiersin.org/journals/bioengineering-and-biotechnology/articles/10.3389/fbioe.2020.00063/full)); Othmen et al. (2023), com MQTT/Mosquitto mas sem latência nem perda ([PMC10099041](https://pmc.ncbi.nlm.nih.gov/articles/PMC10099041/)); e Malche et al. (2026), com BLE → MQTT → nuvem mas sem SisFall e sem latência ponta a ponta ([MDPI](https://www.mdpi.com/1999-5903/18/4/211)).

## Conclusão

A literatura de 2018 a 2026 se divide em três comunidades que raramente se citam. Quem otimiza o modelo no SisFall para na inferência. Quem constrói a plataforma IoT mede saltos de rede isolados. Quem fala em gêmeo digital de saúde quase nunca o valida. Por isso, a contribuição mais defensável do artigo não é a acurácia do LSTM, que já fica entre 88 e 98 % em trabalhos anteriores, mas a **instrumentação**: latência do timestamp do iPhone até o alerta e até o avatar, taxa de entrega sob QoS 1 com tratamento de duplicatas e comportamento a 25 Hz. Nenhum dos seis comparadores mede esse conjunto. Sarabia-Jácome é a referência que o artigo deve superar explicitamente, mostrando que inclui a espera da janela e a perda, que ele omite.

Duas cautelas tornam o argumento mais forte. Primeiro, o artigo deve se declarar **sombra digital** na taxonomia de Kritzinger, como mostram as próprias revisões citadas, em vez de reivindicar um gêmeo completo. Segundo, deve tratar a distância entre a avaliação offline e o uso ao vivo como um risco conhecido. Yasmin et al. viram o F1 cair para 0,73–0,78 no uso real, Villa & Casilari viram a sensibilidade cair para 81,8 % em quedas reais, e o SisFall não tem quedas de idosos. Relatar números ao vivo do próprio sistema, mesmo que modestos, coloca o artigo na faixa que as revisões apontam como a menos explorada.

## Entradas BibTeX

```bibtex
% ---------- Grupo (a) ----------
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

% Volume de 2026; publicado on-line em 26/12/2025. Use 2025 se o estilo seguir a data on-line.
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

% ---------- Grupo (b) ----------
@article{SarabiaJacome2020FogFall,
  author  = {Sarabia-J{\'a}come, David and Usach, Regel and Palau, Carlos E. and Esteve, Manuel},
  title   = {Highly-efficient fog-based deep learning {AAL} fall detection system},
  journal = {Internet of Things},
  volume  = {11},
  pages   = {100185},
  year    = {2020},
  doi     = {10.1016/j.iot.2020.100185}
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

% ---------- Grupo (c) ----------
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

% ---------- Revisões e taxonomia (lacuna) ----------
% Iniciais conforme o PMC; expandir pelo nature.com se o modelo exigir nomes completos.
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

% ---------- Epidemiologia ----------
@online{who_falls_2026,
  author       = {{World Health Organization}},
  title        = {Falls},
  subtitle     = {Fact sheet},
  date         = {2026-10-21},
  url          = {https://www.who.int/news-room/fact-sheets/detail/falls},
  urldate      = {2026-12-09},
  organization = {World Health Organization}
}

@report{who_falls_report_2008,
  author      = {{World Health Organization}},
  title       = {{WHO} Global Report on Falls Prevention in Older Age},
  institution = {World Health Organization},
  location    = {Geneva},
  date        = {2008-03-17},
  isbn        = {978-92-4-156353-6},
  url         = {https://www.who.int/publications/i/item/9789241563536},
  urldate     = {2026-12-09}
}

@article{pimentel2018falls,
  author  = {Pimentel, Wendel Rodrigo Teixeira and Pagotto, Val{\'e}ria and Stopa, Sheila Rizzato and Hoffmann, Maria Cristina Corr{\^e}a Lopes and Andrade, Fab{\'i}ola Bof de and Souza Junior, Paulo Roberto de and Lima-Costa, Maria Fernanda and Menezes, Ruth Losada de},
  title   = {Falls among {Brazilian} older adults living in urban areas: {ELSI-Brazil}},
  journal = {Revista de Sa{\'u}de P{\'u}blica},
  volume  = {52},
  number  = {Suppl 2},
  pages   = {12s},
  year    = {2018},
  doi     = {10.11606/S1518-8787.2018052000635}
}

@article{fleming2008inability,
  author     = {Fleming, Jane and Brayne, Carol},
  title      = {Inability to get up after falling, subsequent time on floor, and summoning help: prospective cohort study in people over 90},
  journal    = {BMJ},
  volume     = {337},
  pages      = {a2227},
  year       = {2008},
  doi        = {10.1136/bmj.a2227},
  eprint     = {19015185},
  eprinttype = {pubmed}
}

% ---------- Referências-base ----------
@article{sucerquia2017sisfall,
  author  = {Sucerquia, Angela and L{\'o}pez, Jos{\'e} David and Vargas-Bonilla, Jes{\'u}s Francisco},
  title   = {{SisFall}: A Fall and Movement Dataset},
  journal = {Sensors},
  volume  = {17},
  number  = {1},
  pages   = {198},
  year    = {2017},
  doi     = {10.3390/s17010198}
}

@article{hochreiter1997lstm,
  author  = {Hochreiter, Sepp and Schmidhuber, J{\"u}rgen},
  title   = {Long Short-Term Memory},
  journal = {Neural Computation},
  volume  = {9},
  number  = {8},
  pages   = {1735--1780},
  year    = {1997},
  doi     = {10.1162/neco.1997.9.8.1735}
}

@article{staacks2018phyphox,
  author  = {Staacks, Sebastian and H{\"u}tz, Simon and Heinke, Heidrun and Stampfer, Christoph},
  title   = {Advanced tools for smartphone-based experiments: phyphox},
  journal = {Physics Education},
  volume  = {53},
  number  = {4},
  pages   = {045009},
  year    = {2018},
  doi     = {10.1088/1361-6552/aac05e}
}

@manual{oasis_mqtt311,
  title        = {{MQTT} Version 3.1.1},
  editor       = {Banks, Andrew and Gupta, Rahul},
  organization = {OASIS},
  note         = {OASIS Standard},
  date         = {2014-10-29},
  url          = {http://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html}
}

@manual{oasis_mqtt50,
  title        = {{MQTT} Version 5.0},
  editor       = {Banks, Andrew and Briggs, Ed and Borgendale, Ken and Gupta, Rahul},
  organization = {OASIS},
  note         = {OASIS Standard},
  date         = {2019-03-07},
  url          = {https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.html}
}

@manual{fiware_ngsiv2,
  title        = {{FIWARE-NGSI} v2 Specification},
  editor       = {Cantera Fonseca, Jos{\'e} Manuel and Gal{\'a}n M{\'a}rquez, Ferm{\'i}n and Jacobs, Tobias},
  organization = {FIWARE Foundation},
  version      = {2.0},
  year         = {2018},
  url          = {https://fiware.github.io/specifications/ngsiv2/stable/},
  urldate      = {2026-12-09},
  note         = {Copyright 2011--2018 Telecom Italia, Telef{\'o}nica I+D and NEC}
}

@manual{etsi_cim009_v191,
  title        = {Context Information Management ({CIM}); {NGSI-LD} {API}},
  organization = {ETSI},
  number       = {ETSI GS CIM 009 V1.9.1},
  date         = {2025-07},
  url          = {https://www.etsi.org/deliver/etsi_gs/CIM/001_099/009/01.09.01_60/},
  note         = {Group Specification. Mes tirado do titulo da pagina ETSI; confirmar na capa do PDF}
}

@article{cirillo2019fiware,
  author  = {Cirillo, Flavio and Solmaz, G{\"u}rkan and Berz, Everton Luis and Bauer, Martin and Cheng, Bin and Kovacs, Erno},
  title   = {A Standard-Based Open Source {IoT} Platform: {FIWARE}},
  journal = {IEEE Internet of Things Magazine},
  volume  = {2},
  number  = {3},
  pages   = {12--18},
  year    = {2019},
  doi     = {10.1109/IOTM.0001.1800022}
}

% ---------- NAO VERIFICADOS: nao usar sem conferir ----------
% Metadados verificados; numeros de RTT/atraso/throughput NAO lidos.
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

% Metadados verificados; texto completo (secao VI) NAO lido.
@article{liu2019clouddth,
  author  = {Liu, Ying and Zhang, Lin and Yang, Yuan and Zhou, Longfei and Ren, Lei and Wang, Fei and Liu, Rong and Pang, Zhibo and Deen, M. Jamal},
  title   = {A Novel Cloud-Based Framework for the Elderly Healthcare Services Using Digital Twin},
  journal = {IEEE Access},
  volume  = {7},
  pages   = {49088--49101},
  year    = {2019},
  doi     = {10.1109/ACCESS.2019.2909828}
}

% NAO VERIFICADO: iso.org devolveu 403; titulo e data vindos de memoria.
@manual{iso16290_2013,
  title        = {Space systems -- Definition of the Technology Readiness Levels ({TRLs}) and their criteria of assessment},
  organization = {International Organization for Standardization},
  number       = {ISO 16290:2013},
  location     = {Geneva},
  year         = {2013}
}
```
