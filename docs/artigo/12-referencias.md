# Referências

**Onde:** `artigo-modelo-pel220/referencias.bib` (Biber). Pelo menos oito fontes; normas pelo número e ano;
DOI sempre que existir. Só aparece o que for citado com `\cite`.

## Já no `referencias.bib`

| Chave | Obra | Uso |
|---|---|---|
| `kritzinger2018` | Kritzinger et al., *Digital Twin in manufacturing…*, IFAC-PapersOnLine 51(11), 2018 | modelo/sombra/gêmeo (II, V) |
| `iso30173` | ISO/IEC 30173:2023, Digital twin — Concepts and terminology | definição de gêmeo (II) |
| `iso30141` | ISO/IEC 30141:2024, IoT — Reference architecture | camadas (II, III) |
| `iso42010` | ISO/IEC/IEEE 42010:2022, Architecture description | opcional (III); remover se não for citada |

## A adicionar (conferir DOI antes de inserir)

| Chave proposta | Obra | Uso |
|---|---|---|
| `sucerquia2017sisfall` | Sucerquia, López, Vargas-Bonilla, *SisFall: A Fall and Movement Dataset*, Sensors 17(1), 2017 | base de treino (II, V) |
| `hochreiter1997lstm` | Hochreiter, Schmidhuber, *Long Short-Term Memory*, Neural Computation 9(8), 1997 | LSTM (II) |
| `mqtt5` | OASIS, *MQTT Version 5.0*, 2019 (ou 3.1.1, 2014: conferir qual a pilha usa) | QoS 1 (II, III) |
| `fiware-ngsi` | FIWARE NGSI-v2 / ETSI GS CIM 009 (NGSI-LD) | contexto (II, III) |
| `who-falls` | OMS: *Falls* (fact sheet) ou *Global report on falls prevention in older age* | dado da Introdução |
| `phyphox` | Staacks et al., *Advanced tools for smartphone-based experiments: phyphox*, Physics Education 53, 2018 | dispositivo (IV) |
| `rel-a1` … `rel-c2` | 5 ou 6 trabalhos do deep-research | tabela de relacionados (II) |

Total previsto: ~15 fontes, acima do mínimo de oito.

## Pendências

- [ ] Gerar as entradas BibTeX a partir do relatório do deep-research.
- [ ] Remover `iso42010` se não for citada.
