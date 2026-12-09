# III — Arquitetura

**Orçamento:** 1,25 página (a figura `figure*` ocupa ~0,4) · **Rubrica:** 2.
**Fontes:** `docs/architecture/architecture.drawio(.svg)`, `data_flow.md`, `state_machines.md`, `spec/00`,
`spec/02`, `spec/03`, `spec/08`, `docs/adr/0001..0003`, `README.md` §Architecture.

## 1. Requisitos (com números)

| Requisito | Valor | Origem |
|---|---|---|
| Taxa de amostragem sustentada | ≥ 24 Hz (sensor a 25 Hz) | `spec/09` F1 |
| Perda de amostras | 0 (recebidas/esperadas = 1) | `spec/09` F1 |
| Latência de pipeline (fim da janela → alerta no cliente) | p95 < 500 ms | `spec/09` F3 |
| Tempo de inferência LSTM | p95 < 100 ms | `spec/09` F4 |
| Latência de detecção | ≤ duração da janela + passo | `spec/09` F5 |
| Entrega | pelo menos uma vez, sem duplicar amostra | `spec/03` |
| Não funcional | custo baixo (smartphone, uma máquina, contêineres abertos) | `spec/00` |

## 2. Figura `fig:arquitetura`

- Exportar `architecture.drawio.svg` **sem animação** para PDF (`scripts/export-architecture.sh` ou drawio
  CLI) e salvar em `artigo-modelo-pel220/arquitetura.pdf`; trocar o `exemplofig.png` do modelo.
- Legenda que se entende sozinha: o que é real (iPhone/Phyphox), o que é simulado (simulador e replay de
  CSV), por onde passa o dado (telemetria → worker → predição/outbox → alerta) e que não há comando de
  volta ao dispositivo.
- Pode ser preciso simplificar a figura para a largura de duas colunas (tirar portas e volumes).

## 3. Texto: camadas segundo a ISO/IEC 30141

1. **Detecção/dispositivo:** iPhone com Phyphox; produtor HTTP→MQTT reamostra para 25 Hz; simulador e replay
   publicam o mesmo contrato.
2. **Comunicação:** Mosquitto, tópicos `fall/v1/devices/{id}/telemetry|inference|alert`, QoS 1.
3. **Processamento e armazenamento:** worker (validação → inserção idempotente → janela sem lacuna →
   detector → predição + outbox numa transação → publicação).
4. **Aplicação e usuário:** Grafana (leitura somente), bridge + avatar 3D por SSE.
5. **Contexto (opcional, `--profile fiware`):** IoT Agent JSON → Orion (entidades Device, Person, FallAlert)
   → Cygnus → PostgreSQL.

## 4. Decisões, com alternativas descartadas e custo

| Decisão | Alternativas descartadas | Por quê / custo |
|---|---|---|
| MQTT QoS 1 + **outbox transacional** + chave `(device_id, boot_id, seq)` | QoS 0; QoS 2; publicar direto do worker | QoS 0 perde; QoS 2 custa 4 mensagens; publicação direta perde a predição se cair entre o commit e o publish. Custo medido: outbox p50 ≈ 29 ms a 25 Hz. |
| **FIWARE ao lado** do pipeline, sem telemetria bruta no Orion (ADR 0003) | telemetria inteira via IoT Agent/Orion | amplificação NGSI (~20× na aula) e milhares de linhas/h no Cygnus; o contexto muda pouco. |
| **Inferência no worker**, janelas de 600 com passo 100, padronização por janela (ADR 0001) | inferência na borda/telefone; serviço de modelo separado | mantém a paridade com o script offline e resultado determinístico ao reprocessar; custo: 32,6 ms p50 de CPU por janela. |
| **Heurística de atividade** no bridge (ADR 0002) | segundo modelo | suficiente para o avatar; limiares calibrados no SisFall. |
| **PostgreSQL** como histórico | banco de séries temporais dedicado | uma só tecnologia para amostras, predições e outbox; Grafana lê direto. |

## Pendências

- [ ] Exportar a figura e conferir legibilidade em 0,7–1,0 `\textwidth`.
- [ ] Conferir no `spec/03` o texto exato da garantia de entrega.
