# VIII — Conclusão

**Orçamento:** 0,5 página · **Rubrica:** 8. Não prometer mais que os resultados.

## Frases-tópico

1. **Resposta à pergunta da Introdução, com o número:** sim, a 25 Hz o pipeline leva cada janela à predição
   e ao alerta com p95 de 128 ms (alvo 500 ms), sem perda em 3 × 300 s; a LSTM custa 61 ms p95 por janela. O
   limite de operação está entre 25 e 50 Hz com a LSTM num único worker.
2. **Limitações (escritas pelo autor):**
   - qualidade de detecção da LSTM em quedas reais não validada; o ensaio ao vivo foi negativo (0 de 3);
   - descompasso treino × operação (200 Hz/g contra 25 Hz/m/s², padronizador por janela);
   - uma máquina, dados simulados, poucas repetições;
   - sem TLS; camada FIWARE não medida (F6).
3. **Trabalhos futuros concretos:**
   - rodar S3–S5 (replay rotulado, alarmes falsos, iPhone ao vivo com e sem FIWARE);
   - retreinar ou adaptar o modelo para 25 Hz em m/s², ou reamostrar a entrada para 200 Hz;
   - paralelizar a inferência (mais de um worker por partição de dispositivo);
   - TLS no broker e retenção de dados;
   - fechar o laço digital → físico (por exemplo, um aviso no próprio telefone), passando de sombra a gêmeo.
4. **TRL demonstrado e evidência:** TRL 4; a evidência são os ensaios S1/S2 e a integração com o iPhone.

## Pendências

- [ ] Ajustar os números ao texto final da Seção VI.
