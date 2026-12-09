# IV — Implementação

**Orçamento:** 1 página · **Rubrica:** 3 e 4.
**Fontes:** `docker-compose.yaml`, `src/digitaltwin/` (`worker.py`, `ingest.py`, `windowing.py`,
`detectors.py`, `lstm_detector.py`), `spec/01`, `spec/02`, `spec/05`, `spec/07`, `spec/08`,
`docs/digital-twin-data-model.drawio`, `docs/phyphox.md`, `docs/media/phone-axes-waist.svg`.
Nada de captura de tela de terminal ou de código.

## Frases-tópico, em ordem

1. **Dispositivo (real).** iPhone preso à cintura (`phone-axes-waist.svg`), app Phyphox em modo de acesso
   remoto; o produtor `digitaltwin-phyphox` faz `GET /get` a cada 100 ms e reamostra numa grade fixa de
   25 Hz (acelerômetro e giroscópio, 6 eixos).
2. **Fontes simuladas.** `digitaltwin-simulate` (quedas sintéticas rotuladas, `--realtime` a 25/50/100 Hz) e
   `digitaltwin-replay` (CSV gravados). Dizem qual cenário usa qual fonte.
3. **Comunicação.** Mosquitto 2 com senha e ACL por cliente; payload JSON de 313 B (contrato em `spec/01`).
4. **Processamento.** Worker valida, insere uma vez por `(device_id, boot_id, seq)`, monta janelas que não
   cruzam lacuna nem troca de boot; detector `demo-v1` (regra sobre o pico do giroscópio, janela 100) como
   linha de base e LSTM `lstm-base-w600-e19` (600 × 6, passo 100, softmax [Queda, Normal]).
5. **Histórico e painel.** PostgreSQL 16 com migrações Alembic 0001–0003 (tabelas `telemetry_sample`,
   `prediction`, `outbox_message`); Grafana 11.6 com papel somente-leitura e painéis `fall-detection`,
   `metrics`, `fiware-context-history`.
6. **Gêmeo / avatar.** Bridge publica alerta retido e envia instantâneos por SSE ao avatar React + three.js.
7. **Contexto FIWARE.** IoT Agent JSON 3.7 → Orion 4.1 (MongoDB 6) → 3 assinaturas → Cygnus 3.11 → esquema
   `falldetection`.

## Tabela `tab:versoes` (conferida em `docker-compose.yaml`)

| Componente | Versão |
|---|---|
| Eclipse Mosquitto | 2 |
| PostgreSQL | 16 (alpine) |
| Grafana OSS | 11.6.0 |
| Orion Context Broker | 4.1.0 |
| IoT Agent JSON | 3.7.0 |
| Cygnus NGSI | 3.11.0 |
| MongoDB | 6.0 |
| Modelo LSTM | `lstm-base-w600-e19` (Keras) |

Completar com Python, TensorFlow/Keras e Docker Engine da máquina de ensaio (`pyproject.toml`/`uv.lock`).

## Modelo de dados

A partir de `docs/digital-twin-data-model.drawio`: entidades (amostra, predição, mensagem de outbox;
Device/Person/FallAlert no NGSI), atributos com unidades (m/s², rad/s, score adimensional) e **dois carimbos
de tempo**: `event_time` (do processo, no sensor) e `received_at` (chegada). A latência da Seção VI depende
dessa distinção. Pode virar uma tabela pequena ou uma frase por entidade.

## Real × simulado

Frase explícita: os ensaios da Seção VI usam o simulador (S1, S2); o iPhone foi usado no ensaio ao vivo
(Seção V) e no S5, ainda pendente.

## Pendências

- [ ] Versões de Python/TensorFlow/Docker.
- [ ] Se faltar espaço, reduzir 5–7 a uma frase cada e remeter ao repositório.
