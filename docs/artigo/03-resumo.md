# Resumo

**Onde:** `\resumo{...}` · **Orçamento:** um parágrafo de até 10 linhas (~150 palavras), sem citações ·
**Rubrica:** 8 · **Escrever por último.**

## Os cinco movimentos

1. **Contexto e problema** (1 frase): quedas são a principal causa de morte por lesão em idosos (número da
   fonte epidemiológica do deep-research); detectar e avisar exige um sistema que funcione em tempo real com
   sensores de baixo custo.
2. **Objetivo** (1 frase): construir e avaliar uma arquitetura IoT com gêmeo digital que detecta quedas a
   partir do acelerômetro e giroscópio de um smartphone.
3. **Abordagem** (1–2 frases): iPhone com Phyphox → MQTT (Mosquitto, QoS 1) → worker com janelas de 600
   amostras e LSTM → PostgreSQL, Grafana e avatar 3D; camada de contexto FIWARE (Orion, IoT Agent, Cygnus)
   opcional.
4. **Resultado principal com número** (1–2 frases): a 25 Hz, sem perda de amostras em 3 × 300 s, latência
   de pipeline p95 de 128 ms (alvo < 500 ms) e inferência LSTM p95 de 61 ms; a 100 Hz com a LSTM o worker
   satura (p95 > 20 s), o que delimita a taxa de operação.
5. **Conclusão** (1 frase): o pipeline atende os requisitos de tempo à taxa do sensor; a qualidade de
   detecção em quedas reais ainda não foi validada; TRL 4 (validação em laboratório).

## Pendências

- [ ] Confirmar o número principal contra a tabela final da Seção VI.
- [ ] Se S3 rodar antes da entrega, incluir recall/alarmes falsos no movimento 4.
- [ ] Contar palavras (≤ 150).
