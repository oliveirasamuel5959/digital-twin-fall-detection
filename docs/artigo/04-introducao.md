# I — Introdução

**Orçamento:** 0,75 página · **Rubrica:** 1 (fundamentação) e 8 (comunicação).
Um parágrafo por função, na ordem abaixo. Escrever primeiro só as frases-tópico.

## Frases-tópico

1. **Contexto, com dado quantitativo e fonte.** Quedas em idosos: incidência anual, mortalidade, custo
   (fonte do deep-research: OMS ou revisão epidemiológica). O tempo até o socorro ("long lie") agrava o
   desfecho, por isso o atraso da detecção importa.
2. **Problema.** Quem o tem: idosos que vivem sós e quem cuida deles. A solução óbvia (botão de pânico,
   wearable dedicado) depende da pessoa acionar ou de hardware caro e proprietário; um smartphone tem IMU,
   mas o dado precisa sair dele, ser processado e virar alerta dentro de segundos.
3. **Estado atual e lacuna.** Os trabalhos de detecção com IMU reportam acurácia offline em bases como o
   SisFall, mas raramente medem o sistema ponta a ponta (taxa, perda, latência por salto); os trabalhos de
   gêmeo digital em saúde raramente trazem avaliação quantitativa. Usar as mesmas palavras da lacuna da
   Seção II.
4. **Pergunta.** *Uma arquitetura IoT de baixo custo, com smartphone, MQTT e um gêmeo digital, consegue
   levar cada janela de sensor a uma predição LSTM e a um alerta dentro de 500 ms, sem perda, à taxa do
   sensor — e até que taxa?*

## Contribuições (verificáveis, cada uma com a seção)

- uma arquitetura em camadas com entrega pelo menos uma vez (MQTT QoS 1 + outbox transacional + inserção
  idempotente) e camada de contexto FIWARE separada da telemetria (Seção III);
- uma sombra/gêmeo digital do usuário, com estados, sincronização a 25 Hz e avatar 3D, classificado segundo
  Kritzinger et al. (Seção V);
- uma avaliação por salto da latência, perda, carga e recursos a 25, 50 e 100 Hz, com detector de referência e
  LSTM, que mostra o limite de operação (Seção VI).

## Organização (com conteúdo)

"A Seção II define gêmeo digital segundo a ISO/IEC 30173 e compara seis trabalhos; a Seção III apresenta a
arquitetura e as decisões que a sustentam; a Seção IV descreve a implementação; a Seção V classifica o gêmeo;
a Seção VI mede o sistema a 25, 50 e 100 Hz; a Seção VII discute ameaças e falhas; e a Seção VIII conclui."

## Pendências

- [ ] Dado epidemiológico com fonte (vem do deep-research).
- [ ] Ajustar a contribuição 2 ao termo final (sombra × gêmeo).
