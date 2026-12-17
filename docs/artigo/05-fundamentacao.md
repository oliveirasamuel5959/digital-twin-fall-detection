# II — Fundamentação e trabalhos relacionados

**Orçamento:** 1 página (Conceitos ~0,4 + Relacionados com tabela ~0,6) · **Rubrica:** 1.
Só os conceitos que o texto usa adiante, com o vocabulário das normas. Trabalhos organizados por abordagem,
não por autor; fechamento com a lacuna.

## A. Conceitos

Para cada conceito: definição com fonte, o que ele não resolve, e a ponte com o trabalho.

| Conceito | Fonte | Ponte |
|---|---|---|
| Gêmeo digital; modelo × sombra × gêmeo (fluxo de dados manual/automático em cada sentido) | ISO/IEC 30173:2023 `iso30173`; Kritzinger et al. 2018 `kritzinger2018` | classificação na Seção V |
| Arquitetura de referência IoT (domínios/camadas) | ISO/IEC 30141:2024 `iso30141` | organização da Fig. de arquitetura, Seção III |
| MQTT, QoS 0/1/2, mensagens retidas | OASIS MQTT 3.1.1/5.0 | QoS 1 + outbox, Seção III |
| Contexto NGSI-v2, Orion, IoT Agent, Cygnus | FIWARE / ETSI NGSI-LD | camada de contexto, Seções III e IV |
| LSTM para séries temporais de IMU | Hochreiter & Schmidhuber 1997 | detector, Seções IV e V |
| Base SisFall (200 Hz, quedas e ADLs simuladas) | Sucerquia et al. 2017 | treino do modelo e descompasso de taxa, Seção V |

Material de apoio do curso: `aulas/` (Aulas 04, 06 e 07, citadas em `spec/09`).

## B. Trabalhos relacionados — protocolo do deep-research

Rodar a skill `/deep-research` (anthropic-skills:deep-research) **na fase de escrita**, com:

> Levantar trabalhos de 2018 a 2026 sobre detecção de quedas com IMU vestível ou smartphone integrada a uma
> plataforma IoT (MQTT, FIWARE, nuvem/borda) e/ou a um gêmeo digital, que tragam avaliação quantitativa de
> latência, perda ou qualidade de detecção. Incluir também uma fonte epidemiológica primária (OMS ou revisão)
> sobre quedas em idosos. Para cada trabalho: referência completa com DOI, sensor, protocolo, plataforma, se
> usa gêmeo digital (e de que tipo), modelo de detecção, métricas e números reportados.

Grupos (síntese por abordagem):

- **(a)** detecção de quedas com smartphone/wearable e aprendizado profundo (CNN, LSTM) — fortes em acurácia,
  fracos em medida de sistema;
- **(b)** plataformas IoT/FIWARE em saúde ou AAL (*ambient assisted living*) — medem a plataforma, nem sempre a
  detecção;
- **(c)** gêmeo digital humano/de saúde — conceito forte, avaliação quantitativa rara.

**Meta:** 5 ou 6 trabalhos, 2 por grupo. **Saída:** `docs/artigo/pesquisa-relacionados.md` (relatório) e as
entradas BibTeX para `referencias.bib`.

## C. Tabela `tab:relacionados`

Colunas derivadas do problema da Seção I (ajustar o `tabular` do modelo para 6 colunas se couber):

| Trabalho | Sensor | Protocolo | Plataforma | Gêmeo digital? | Avaliação quantitativa? |
|---|---|---|---|---|---|
| [a1] | | | | | |
| [a2] | | | | | |
| [b1] | | | | | |
| [b2] | | | | | |
| [c1] | | | | | |
| [c2] | | | | | |
| **Este trabalho** | IMU do smartphone (Phyphox) | MQTT QoS 1; NGSI-v2 | Mosquitto, PostgreSQL, Grafana; FIWARE opcional | sombra digital + avatar | latência por salto, perda, carga, recursos |

## D. Fechamento

"Em resumo, [os trabalhos de (a) medem a acurácia do classificador; os de (b) e (c) medem a plataforma ou
propõem o gêmeo]. Contudo, [poucos medem o caminho do sensor ao alerta com o modelo em operação e o ligam a um
gêmeo]. Este trabalho [mede esse caminho por salto e o liga a uma sombra digital], conforme a Seção III."

## Pendências

- [ ] Executar o deep-research e preencher a tabela.
- [ ] Conferir cada DOI e a classificação "Gêmeo digital?" com o critério de Kritzinger, não com o que o
      autor declara.
