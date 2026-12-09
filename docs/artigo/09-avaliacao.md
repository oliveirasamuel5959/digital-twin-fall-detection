# VI — Avaliação experimental

**Orçamento:** 1,5 página · **Rubrica:** 6 (e 5, para a IA).
**Fontes:** `spec/09-metrics-and-evaluation.md`, `docs/guides/08-metrics-bench.md`,
`data/bench/reports/<cenário>/summary.md` e `metrics.csv`, figuras P1–P9 e P11 de cada pasta,
`data/bench/run-s1-s4.log`.

## 1. Perguntas / hipóteses

- **H1 (requisito):** a 25 Hz o pipeline não perde amostras e entrega a predição com p95 < 500 ms.
- **H2 (escala):** até que taxa (50, 100 Hz) os requisitos continuam valendo?
- **H3 (custo da IA):** quanto a LSTM custa em tempo e recursos em relação ao detector de referência `demo-v1`
  (a linha de base)?

## 2. Configuração

- Uma máquina Linux, Docker Compose, pilha recriada a cada execução; commit `4e16bec` (+ alterações locais,
  registrar o commit final).
- Fonte: simulador em tempo real (`digitaltwin-simulate --realtime`) com quedas sintéticas rotuladas.
- Cenários: S1 (25 Hz, demo), S2 (50 e 100 Hz, demo e LSTM).
- 3 repetições de 300 s; relata-se a mediana das três; primeira janela descartada.
- Métricas do `spec/09`: F1 aquisição, F2 carga, F3 latência por salto (p50/p95/p99), F4 inferência,
  F5 detecção (só demo), F7 recursos. Explicar em uma frase como cada carimbo é tomado (cadeia de tempos do
  `spec/09` §F3).

## 3. Resultados medidos (mediana de 3 × 300 s; latências p50 / p95 em ms)

| Cenário | sensor→insert | Pipeline (alvo p95 < 500) | Inferência | Detecção | CPU / RAM do worker |
|---|---|---|---|---|---|
| S1 demo 25 Hz | 86,1 / 87,6 | 127 / 128 ✓ (N=72) | 0,39 / 0,89 | recall 1; 0 falsos/h; 4,09 s | 17,9 % / 56,9 MiB |
| S2 demo 50 Hz | 197 / 498 | 218 / 460 (*) | 0,42 / 1,1 | recall 1; 0 falsos/h; 2,21 / 2,53 s | 34,7 % / 58,3 MiB |
| S2 LSTM 50 Hz | 180 / 914 | 657 / 954 ✗ (N=6) | 32,6 / 61,2 ✓ | — | 64 % / 262 MiB |
| S2 demo 100 Hz | 378 / 1 132 | 394 / 924 ✗ | 0,37 / 0,89 | recall 1; 1,38 / 1,9 s | 54,5 % / 59 MiB |
| S2 LSTM 100 Hz (n=1) | 56 925 / 114 807 | 14 247 / 21 362 ✗ (N=2) | 31,4 / 70,8 | — | 79,1 % / 261 MiB |

(*) A mediana de p95 é 460 ms, mas o relatório combinado marca "fail" porque o resultado combinado reprova se
**qualquer** réplica reprovar (`src/digitaltwin/metrics/report.py:272`); p99 = 636 ms. No texto: "no limite".

Outros números:
- Perda zero e nenhuma duplicata em todos os cenários (recebidas/esperadas = 1).
- Jitter de chegada a 25 Hz: p50 40 ms, p95 41,3 ms.
- Carga: telemetria de 313 B + 49 B de cabeçalho MQTT (86,4 % útil), o que dá 32,5 MB/h a 25 Hz; inferência
  376 B; alerta 275 B.
- Atraso da outbox a 25 Hz: p50 28,9 ms.
- LSTM a 100 Hz: 0,62 janela/s atendida contra 1,0 esperada, então a fila cresce sem limite.

## 4. Tabela e figura no artigo

- **`tab:resultados`:** versão enxuta da tabela acima (Configuração · n · Mediana · p95 da latência de
  pipeline, e inferência). A linha de base é o `demo-v1`; "este trabalho" é a LSTM.
- **Figura:** `P5-latency-ecdf.png` ou `P6-latency-box.png` comparando 25/50/100 Hz. Ideal: gerar uma figura
  única combinando os cenários (pendência). Opcional: `P11-ram.png` para H3.

## 5. Leitura dos resultados

- **H1 confirmada:** a 25 Hz todos os alvos são cumpridos com folga de ~4× na latência.
- **H2:** o detector de referência segura 50 Hz no limite e falha a 100 Hz na cauda; com a LSTM, 50 Hz já
  passa do alvo e 100 Hz satura. **A taxa de operação segura é 25 Hz**, exatamente a do produtor.
- **H3:** a LSTM custa ~80× mais tempo por janela (32,6 × 0,39 ms) e ~4,5× mais RAM, mas ainda < 100 ms p95.
  O gargalo a 100 Hz não é uma inferência isolada, e sim inserção + inferência no mesmo processo serial.
- **O que os números não dizem:** nada sobre a qualidade da detecção com a LSTM (sem rótulos nas execuções
  reais) e nada sobre a rede real do telefone.

## 6. Ameaças à validade

- Uma única máquina; a rede é a interface local do Docker, não Wi-Fi.
- Dados simulados; as quedas sintéticas não são quedas humanas.
- 3 repetições (n=1 em S2-100 Hz-LSTM: a r2 ficou incompleta e a r3 não rodou).
- N pequeno de predições de queda nas execuções LSTM (6 e 2) para a latência de pipeline.
- Execuções feitas com alterações não commitadas (`4e16bec+uncommitted`).

## 7. Pendências (não entram como resultado)

- [ ] S3 (replay de `sensor_data_fall_{2,3,4,6}.csv`, F5 real), S4 (alarmes falsos em `sensor_data_normal.csv`),
      S5 (iPhone ao vivo com e sem FIWARE, F6 e P10). Citar como trabalho futuro se não rodarem.
- [ ] Repetir S2-100 Hz-LSTM até 3 réplicas, ou declarar n=1 na tabela.
- [ ] Gerar a figura combinada de latência.
