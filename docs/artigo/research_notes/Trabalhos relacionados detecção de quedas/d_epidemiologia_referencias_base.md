# Epidemiologia de quedas e referências-base (SisFall, LSTM, phyphox, MQTT, FIWARE, TRL)

Verificação feita em 2026-12-09. DOIs resolvidos com `https://doi.org/<doi>` (HTTP 302 para o site da editora) e metadados conferidos na API do Crossref (`api.crossref.org/works/<doi>`).

## 1. Epidemiologia de quedas em idosos (OMS, Brasil, "long lie")

### Takeaway
A versão atual da ficha "Falls" da OMS tem data de **21 de outubro de 2026**. Ela fala em cerca de **842 000 mortes por queda em 2023**, o que faz das quedas a **segunda causa de morte por lesão não intencional, atrás das lesões de trânsito**, e diz que **71 %** dessas mortes ocorreram em pessoas com **60 anos ou mais**. A ficha não traz mais o número "65+". O dado "28–35 % das pessoas com 65 anos ou mais caem por ano" vem do *WHO Global Report on Falls Prevention in Older Age* (publicado em 17/03/2008). Para o Brasil, o ELSI-Brasil (Pimentel et al., 2018) mostra que **25,1 %** dos idosos urbanos relataram ao menos uma queda em 12 meses. Para o "long lie", a referência é Fleming & Brayne, BMJ 2008.

### Cited Findings
**Ficha "Falls" da OMS, versão atual (data na página: "21 October 2026"):** [WHO Falls fact sheet](https://www.who.int/news-room/fact-sheets/detail/falls)
- Frase exata: "WHO's Global Health Estimates (GHE) estimated about 842 000 deaths from falls worldwide in 2023." — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- Frase exata: "Falls were the second-leading cause of unintentional injury death, after road injuries." — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- Fato-chave exato: "About 71% of the estimated fall deaths in 2023 occurred among adults aged 60 years and older." No corpo do texto: "Some 71% of deaths occurred in people aged 60 years or older." — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- "In the 2023 Global Health Estimates, falls ranked eighth among causes of disability-adjusted life years (DALYs) globally." — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- "approximately 481 000 deaths from falls occurred among males and 361 000 among females worldwide." Região do Sudeste Asiático: "approximately 284 200 fall deaths … about 62% of all fall deaths worldwide". — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- A versão atual **não** traz nenhuma frase sobre a faixa de 65+, **não** cita o número de quedas que exigem atendimento médico (diz apenas "many falls require medical attention and contribute substantially to disability") e **não** menciona o "long lie". — [WHO](https://www.who.int/news-room/fact-sheets/detail/falls)
- ATENÇÃO: textos de busca em cache ainda mostram a versão anterior da ficha, com "684 000 individuals die from falls globally each year" e "37.3 million falls that are severe enough to require medical attention". Esses números são de uma versão **substituída** (2021). Não misture as duas versões. Se usar 684 000, cite a versão de 2021 com a data dela, que não foi verificada aqui. — [resultado de busca WHO](https://www.who.int/en/news-room/fact-sheets/detail/falls)

**WHO Global Report on Falls Prevention in Older Age:** [página da publicação na OMS](https://www.who.int/publications/i/item/9789241563536)
- Data de publicação: 17 de março de 2008. ISBN 9789241563536. Elaborado a partir da "WHO Technical Meeting on Falls Prevention in Older Age … which took place in Victoria, Canada in February 2007." — [WHO](https://www.who.int/publications/i/item/9789241563536)
- Frase exata (com o erro gramatical do original): "Approximately 28-35% of people aged of 65 and over fall each year increasing to 32-42% for those over 70 years of age." — [WHO](https://www.who.int/publications/i/item/9789241563536)
- "Fall-related injuries are more common among older persons and are a major cause of pain, disability, loss of independence and premature death." — [WHO](https://www.who.int/publications/i/item/9789241563536)

**Brasil, ELSI-Brasil:** Pimentel WRT, Pagotto V, Stopa SR, Hoffmann MCCL, Andrade FB, Souza Junior PR, Lima-Costa MF, Menezes RL. "Falls among Brazilian older adults living in urban areas: ELSI-Brazil". *Rev Saúde Pública* 52(Supl 2):12s, 2018. DOI 10.11606/S1518-8787.2018052000635 (resolve para revistas.usp.br/rsp/article/view/153945). — [SciELO](https://www.scielo.br/j/rsp/a/v4sCsRkfdZV3N5Vsb7NXGHC/?lang=en)
- Resumo, trechos exatos: "Data from 4,174 participants (60 years or older) from the baseline of ELSI-Brazil, conducted between 2015 and 2016"; "The prevalence of falls was 25.1%. Of these, 1.8% resulted in a hip or femur fracture and, among them, 31.8% required surgery for prosthesis placement." Desfecho: "one or more falls in the last 12 months". — [Crossref/RSP](https://doi.org/10.11606/S1518-8787.2018052000635)
- Fatores associados (razão de prevalência, RP): sexo feminino 1,26; 75 anos ou mais 1,21; medo de cair por calçadas defeituosas 1,47; depressão 1,53. — [RSP](https://doi.org/10.11606/S1518-8787.2018052000635)
- Uma meta-análise brasileira na *Cadernos de Saúde Pública* chega a cerca de 27 % de prevalência em 12 meses (37 estudos, n = 58 597). Esse dado vem **só do resumo do buscador** e não foi verificado. — [CSP](https://www.scielo.br/j/csp/a/76NtZ6L3vbyTfgFSs5pHjYC/?lang=en)

**"Long lie":** Fleming J, Brayne C. "Inability to get up after falling, subsequent time on floor, and summoning help: prospective cohort study in people over 90". *BMJ* 2008;337:a2227. DOI 10.1136/bmj.a2227. PMID 19015185, PMCID PMC2590903. — [PubMed](https://pubmed.ncbi.nlm.nih.gov/19015185/)
- Trecho exato: "Of the 60% who fell, 80% (53/66) were unable to get up after at least one fall and 30% (20/66) had lain on the floor for an hour or more." — [PubMed](https://pubmed.ncbi.nlm.nih.gov/19015185/)
- Trecho exato: "Lying on the floor for a long time was strongly associated with serious injuries, admission to hospital, and subsequent moves into long term care." — [PubMed](https://pubmed.ncbi.nlm.nih.gov/19015185/)
- "82% (217/265) of falls occurred when the person was alone"; "Call alarms were widely available but were not used in most cases of falls that led to lying on the floor for a long time." Amostra: n = 110 pessoas com mais de 90 anos (Cambridge City over-75s Cohort). — [PubMed](https://pubmed.ncbi.nlm.nih.gov/19015185/)

### Inferences
- Para o texto em português: "Segundo a OMS, as quedas causaram cerca de 842 mil mortes em 2023 e são a segunda causa de morte por lesão não intencional, atrás das lesões de trânsito; 71 % dessas mortes ocorreram em pessoas com 60 anos ou mais (WHO, 2026)." Para a frequência anual, cite o relatório de 2008: "28–35 % das pessoas com 65 anos ou mais caem a cada ano (WHO, 2008)". No Brasil: "25,1 % (Pimentel et al., 2018)".
- O resultado de Fleming & Brayne (pessoas caem sozinhas, não conseguem se levantar e não acionam o alarme manual) justifica diretamente a detecção automática de quedas, sem depender de um botão.
- Fichas da OMS mudam sem aviso. Registre a data de acesso no BibTeX.

### Gaps
- Não consegui abrir o PDF completo do relatório de 2008 (iris.who.int deu 403 e o espelho baixou corrompido), então não há número de página para a frase dos 28–35 %. A frase foi verificada na página da publicação na OMS. O PDF fica em `https://iris.who.int/handle/10665/43811`.
- Não encontrei nem verifiquei números do Ministério da Saúde (DATASUS/SIM) sobre mortalidade por queda.
- O texto completo do BMJ deu 403. O resumo foi verificado no PubMed.

## 2. SisFall (Sucerquia, López, Vargas-Bonilla, Sensors 2017)

### Takeaway
Verificado: *Sensors* **17**(1), artigo **198**, publicado em 20/01/2017, DOI **10.3390/s17010198** (resolve para mdpi.com/1424-8220/17/1/198). Os dados foram coletados a **200 Hz** com um aparelho próprio, preso à **cintura**, com dois acelerômetros (ADXL345 e MMA8451Q) e um giroscópio (ITG3200). São **19 tipos de AVD e 15 tipos de queda**, com **38 voluntários** (23 adultos jovens e 15 idosos), num total de **2706 gravações de AVD e 1798 de queda**.

### Cited Findings
- Linha de citação: "Sensors 2017, 17(1), 198; https://doi.org/10.3390/s17010198". Publicado em "20 January 2017". Autores no Crossref: Angela Sucerquia, José David López, Jesús Francisco Vargas-Bonilla (o Crossref traz "José López" e "Jesús Vargas-Bonilla"). — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- "All tests were performed with the original frequency sample of 200 Hz." — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- Aparelho "composed of two types of accelerometer and one gyroscope": ADXL345 (±16 g, 13 bits), MMA8451Q (±8 g, 14 bits), ITG3200 (±2000 °/s, 16 bits). "The device was fixed to the waist of the participants." — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- "The dataset contains 19 types of ADLs and 15 types of falls." — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- "38 volunteers divided into two groups … Elderly people group was formed by 15 participants (8 male and 7 female), and the young adults group was formed by 23 participants (11 male and 12 female)"; "23 adults between 19 and 30 years old, and 15 elderly people between 60 and 75 years old." — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- Detalhe do resumo: "19 ADLs and 15 fall types performed by 23 young adults, 15 ADL types performed by 14 healthy and independent participants over 62 years old, and data from one participant of 60 years old that performed all ADLs and falls." Ou seja, os idosos **não** simularam quedas, com exceção de um participante de 60 anos. — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)
- "It consists of 2706 ADL and 1798 falls". O artigo relata até 96 % de acurácia com um classificador por limiar. — [MDPI](https://www.mdpi.com/1424-8220/17/1/198)

### Inferences
- Se o artigo comparar a amostragem de 200 Hz do SisFall com os 25 Hz do produtor ao vivo, é preciso declarar uma subamostragem de 200 Hz para 25 Hz, ou seja, um fator 8.
- O SisFall tem 34 atividades no total (19 AVD + 15 quedas). O texto do artigo diz "up to 34 activities".

### Gaps
- Nada relevante.

## 3. LSTM (Hochreiter & Schmidhuber, 1997)

### Takeaway
Verificado: *Neural Computation* **9**(8), **1735–1780**, 1997 (Crossref: 1º/11/1997). DOI **10.1162/neco.1997.9.8.1735**, que resolve para direct.mit.edu/neco/article/9/8/1735-1780/6109.

### Cited Findings
- Título "Long Short-Term Memory", autores Sepp Hochreiter e Jürgen Schmidhuber, vol. 9, n. 8, p. 1735-1780. — [Crossref via doi.org](https://doi.org/10.1162/neco.1997.9.8.1735)

### Inferences
- Nenhuma.

### Gaps
- Nenhuma.

## 4. phyphox (Staacks, Hütz, Heinke, Stampfer, 2018)

### Takeaway
Verificado: *Physics Education* **53**(4), artigo **045009**, 2018 (online em 16/05/2018). DOI **10.1088/1361-6552/aac05e**, que resolve para iopscience.

### Cited Findings
- Título "Advanced tools for smartphone-based experiments: phyphox", autores S. Staacks, S. Hütz, H. Heinke, C. Stampfer, vol. 53, n. 4, 045009. — [Crossref via doi.org](https://doi.org/10.1088/1361-6552/aac05e)

### Inferences
- Nenhuma.

### Gaps
- Nenhuma.

## 5. MQTT (OASIS 3.1.1 e 5.0) e níveis de QoS

### Takeaway
MQTT 3.1.1: OASIS Standard de **29 de outubro de 2014**, editado por **Andrew Banks e Rahul Gupta**. MQTT 5.0: OASIS Standard de **7 de março de 2019**, editado por **Andrew Banks, Ed Briggs, Ken Borgendale e Rahul Gupta**. As duas versões definem QoS 0 = "At most once", **QoS 1 = "At least once"** e QoS 2 = "Exactly once".

### Cited Findings
- Formato de citação da v3.1.1: "MQTT Version 3.1.1. Edited by Andrew Banks and Rahul Gupta. 29 October 2014. OASIS Standard." URL: http://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html — [OASIS](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)
- Seções da v3.1.1: "4.3.1 QoS 0: At most once delivery", "4.3.2 QoS 1: At least once delivery", "4.3.3 QoS 2: Exactly once delivery". Resumo: "'At least once', where messages are assured to arrive but duplicates can occur." — [OASIS](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html)
- Citação da v5.0: "Edited by Andrew Banks, Ed Briggs, Ken Borgendale, and Rahul Gupta. 07 March 2019. OASIS Standard." Seções de QoS com os mesmos títulos. — [OASIS](https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.html)

### Inferences
- QoS 1 permite mensagens duplicadas. Um sistema que publica eventos de queda com QoS 1 precisa tratar duplicatas no consumidor, por exemplo com um ID por evento.

### Gaps
- Não li o corpo da seção 4.3 (a página foi truncada na busca). As definições acima vêm do sumário e do resumo.

## 6. FIWARE NGSI-v2, ETSI NGSI-LD e uma citação acadêmica do FIWARE

### Takeaway
A especificação NGSI-v2 (versão 2.0, "stable") é editada por Cantera Fonseca, Galán Márquez e Jacobs, com Copyright 2011–2018 de Telecom Italia, Telefónica I+D e NEC. A versão mais recente publicada da NGSI-LD é a **ETSI GS CIM 009 V1.9.1 (2025-07)**. Para citação acadêmica do FIWARE: Cirillo et al., "A Standard-Based Open Source IoT Platform: FIWARE", *IEEE Internet of Things Magazine* 2(3):12–18, 2019, DOI **10.1109/IOTM.0001.1800022**.

### Cited Findings
- NGSI-v2: "This specification defines the FIWARE-NGSI version 2 API." Editores: "José Manuel Cantera Fonseca (FIWARE Foundation e.V., formerly with Telefónica I+D), Fermín Galán Márquez (Telefónica España, formerly with Telefónica I+D), Tobias Jacobs (NEC)." Metadados: "VERSION: 2.0", "PREVIOUS_VERSION: RC-2018_07". "Copyright (c) 2011-2018 Telecom Italia, Telefónica I+D and NEC." — [FIWARE NGSI v2 stable](https://fiware.github.io/specifications/ngsiv2/stable/)
- O diretório de entregas da ETSI lista versões publicadas até **01.09.01** (V1.9.1). — [ETSI deliver](https://www.etsi.org/deliver/etsi_gs/CIM/001_099/009/)
- A data "(2025-07)" para a V1.9.1 vem do título da página oficial NGSI-LD da ETSI, visto num resultado de busca ("ETSI GS CIM 009V1.9.1(2025-07)"), e da data de conclusão 02-Jul-2025 informada pelo iTeh. Não consegui abrir a página da ETSI (404 na consulta direta). — [cim.etsi.org (busca)](https://cim.etsi.org/NGSI-LD/official/front-page.html); [iTeh](https://standards.iteh.ai/catalog/standards/etsi/2c9414bd-4a0d-447f-a4a2-6ef7e213e032/etsi-gs-cim-009-v1-9-1-2025-07)
- Versão anterior: V1.8.1 (2024-03), PDF em etsi.org/deliver/…/01.08.01_60/gs_CIM009v010801p.pdf. — [ETSI](https://www.etsi.org/deliver/etsi_gs/CIM/001_099/009/01.08.01_60/gs_CIM009v010801p.pdf)
- Cirillo F, Solmaz G, Berz EL, Bauer M, Cheng B, Kovacs E. "A Standard-Based Open Source IoT Platform: FIWARE". *IEEE Internet of Things Magazine* 2(3):12–18, set. 2019. DOI 10.1109/IOTM.0001.1800022, que resolve para ieeexplore 8950963. — [Crossref via doi.org](https://doi.org/10.1109/IOTM.0001.1800022)

### Inferences
- O projeto usa o Orion com NGSI-v2. Cite a especificação NGSI-v2 para o que foi implementado, ETSI GS CIM 009 V1.9.1 apenas como o padrão sucessor, e Cirillo et al. (2019) como referência acadêmica.

### Gaps
- Não verifiquei o título exato da página de capa da ETSI V1.9.1 ("Context Information Management (CIM); NGSI-LD API" segundo os resultados de busca).

## 7. Níveis de maturidade tecnológica (TRL)

### Takeaway
A referência é a **ISO 16290:2013**. Não consegui verificá-la diretamente: iso.org devolveu 403 tanto para WebFetch quanto para curl.

### Cited Findings
- Nenhum dado verificado nesta sessão. O registro no catálogo ISO fica em https://www.iso.org/standard/56064.html (403). — [ISO](https://www.iso.org/standard/56064.html)

### Inferences
- Pela memória, **ainda não verificado**: ISO 16290:2013, "Space systems — Definition of the Technology Readiness Levels (TRLs) and their criteria of assessment", 1ª edição, novembro de 2013, ISO/TC 20/SC 14. Confira antes de usar.

### Gaps
- Faltam o título exato, a data e o status da ISO 16290:2013. Também não foi verificada nenhuma referência da NASA (Mankins, 1995, "Technology Readiness Levels: A White Paper"). Nenhum desses itens deve ir para o artigo sem verificação.

---

### BibTeX (compatível com biblatex)

```bibtex
@online{who_falls_2026,
  author       = {{World Health Organization}},
  title        = {Falls},
  subtitle     = {Fact sheet},
  date         = {2026-10-21},
  url          = {https://www.who.int/news-room/fact-sheets/detail/falls},
  urldate      = {2026-12-09},
  organization = {World Health Organization},
}

@report{who_falls_report_2008,
  author      = {{World Health Organization}},
  title       = {{WHO} Global Report on Falls Prevention in Older Age},
  institution = {World Health Organization},
  location    = {Geneva},
  date        = {2008-03-17},
  isbn        = {978-92-4-156353-6},
  url         = {https://www.who.int/publications/i/item/9789241563536},
  urldate     = {2026-12-09},
}

@article{pimentel2018falls,
  author  = {Pimentel, Wendel Rodrigo Teixeira and Pagotto, Val{\'e}ria and Stopa, Sheila Rizzato and Hoffmann, Maria Cristina Corr{\^e}a Lopes and Andrade, Fab{\'i}ola Bof de and Souza Junior, Paulo Roberto de and Lima-Costa, Maria Fernanda and Menezes, Ruth Losada de},
  title   = {Falls among {Brazilian} older adults living in urban areas: {ELSI-Brazil}},
  journal = {Revista de Sa{\'u}de P{\'u}blica},
  volume  = {52},
  number  = {Suppl 2},
  pages   = {12s},
  year    = {2018},
  doi     = {10.11606/S1518-8787.2018052000635},
}

@article{fleming2008inability,
  author  = {Fleming, Jane and Brayne, Carol},
  title   = {Inability to get up after falling, subsequent time on floor, and summoning help: prospective cohort study in people over 90},
  journal = {BMJ},
  volume  = {337},
  pages   = {a2227},
  year    = {2008},
  doi     = {10.1136/bmj.a2227},
  eprint  = {19015185},
  eprinttype = {pubmed},
}

@article{sucerquia2017sisfall,
  author  = {Sucerquia, Angela and L{\'o}pez, Jos{\'e} David and Vargas-Bonilla, Jes{\'u}s Francisco},
  title   = {{SisFall}: A Fall and Movement Dataset},
  journal = {Sensors},
  volume  = {17},
  number  = {1},
  pages   = {198},
  year    = {2017},
  doi     = {10.3390/s17010198},
}

@article{hochreiter1997lstm,
  author  = {Hochreiter, Sepp and Schmidhuber, J{\"u}rgen},
  title   = {Long Short-Term Memory},
  journal = {Neural Computation},
  volume  = {9},
  number  = {8},
  pages   = {1735--1780},
  year    = {1997},
  doi     = {10.1162/neco.1997.9.8.1735},
}

@article{staacks2018phyphox,
  author  = {Staacks, Sebastian and H{\"u}tz, Simon and Heinke, Heidrun and Stampfer, Christoph},
  title   = {Advanced tools for smartphone-based experiments: phyphox},
  journal = {Physics Education},
  volume  = {53},
  number  = {4},
  pages   = {045009},
  year    = {2018},
  doi     = {10.1088/1361-6552/aac05e},
}

@manual{oasis_mqtt311,
  title        = {{MQTT} Version 3.1.1},
  editor       = {Banks, Andrew and Gupta, Rahul},
  organization = {OASIS},
  note         = {OASIS Standard},
  date         = {2014-10-29},
  url          = {http://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html},
}

@manual{oasis_mqtt50,
  title        = {{MQTT} Version 5.0},
  editor       = {Banks, Andrew and Briggs, Ed and Borgendale, Ken and Gupta, Rahul},
  organization = {OASIS},
  note         = {OASIS Standard},
  date         = {2019-03-07},
  url          = {https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.html},
}

@manual{fiware_ngsiv2,
  title        = {{FIWARE-NGSI} v2 Specification},
  editor       = {Cantera Fonseca, Jos{\'e} Manuel and Gal{\'a}n M{\'a}rquez, Ferm{\'i}n and Jacobs, Tobias},
  organization = {FIWARE Foundation},
  version      = {2.0},
  year         = {2018},
  url          = {https://fiware.github.io/specifications/ngsiv2/stable/},
  urldate      = {2026-12-09},
  note         = {Copyright 2011--2018 Telecom Italia, Telef{\'o}nica I+D and NEC},
}

@manual{etsi_cim009_v191,
  title        = {Context Information Management ({CIM}); {NGSI-LD} {API}},
  organization = {ETSI},
  number       = {ETSI GS CIM 009 V1.9.1},
  date         = {2025-07},
  url          = {https://www.etsi.org/deliver/etsi_gs/CIM/001_099/009/01.09.01_60/},
  note         = {Group Specification. Month taken from the ETSI page title; confirm on the PDF cover},
}

@article{cirillo2019fiware,
  author  = {Cirillo, Flavio and Solmaz, G{\"u}rkan and Berz, Everton Luis and Bauer, Martin and Cheng, Bin and Kovacs, Erno},
  title   = {A Standard-Based Open Source {IoT} Platform: {FIWARE}},
  journal = {IEEE Internet of Things Magazine},
  volume  = {2},
  number  = {3},
  pages   = {12--18},
  year    = {2019},
  doi     = {10.1109/IOTM.0001.1800022},
}

% NOT VERIFIED: confirm on iso.org before use
@manual{iso16290_2013,
  title        = {Space systems -- Definition of the Technology Readiness Levels ({TRLs}) and their criteria of assessment},
  organization = {International Organization for Standardization},
  number       = {ISO 16290:2013},
  location     = {Geneva},
  year         = {2013},
}
```

Observações sobre o BibTeX: os nomes completos de Sucerquia, Staacks, Fleming e Brayne foram completados a partir de conhecimento próprio. O Crossref dá apenas as iniciais ou nomes abreviados ("S Staacks", "J. Fleming", "José López"). O URL da ETSI aponta para o diretório da versão. O nome exato do PDF deve seguir o padrão `gs_CIM009v010901p.pdf`, mas isso não foi verificado.
