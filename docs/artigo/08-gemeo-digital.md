# V — Gêmeo digital

**Orçamento:** 0,75 página · **Rubrica:** 5.
**Fontes:** `spec/07-digital-twin-avatar.md`, `state_machines.md`, `docs/adr/0001` e `0002`,
`docs/bench/phyphox-live-lstm-2026-12-05.md`, `spec/09` F5, `docs/media/avatar-fall-demo.gif`.

## 1. Modelo, estados e parâmetros

- **Entidade espelhada:** a pessoa que usa o telefone (Person) e o dispositivo (Device).
- **Estados:** atividade (parado < 0,6 ≤ andando < 4,5 ≤ correndo, desvio-padrão de |a| em ~2 s, m/s²,
  ADR 0002), última predição (rótulo, score, versão do modelo) e alerta de queda (aberto/encerrado).
  Tirar a máquina de estados de `state_machines.md`; se couber, uma equação para o score e outra para a
  heurística.
- **Parâmetros:** janela de 600 amostras, passo de 100, padronização por janela, rotação de −π em z (ADR 0001).

## 2. Sincronização e sua taxa

- Telemetria a 25 Hz; nova predição a cada 100 amostras (4 s a 25 Hz); avatar atualizado por SSE.
- Justificar pela decisão que o gêmeo apoia: avisar um cuidador em segundos, não em milissegundos. A taxa do
  sensor é a do modelo de atividade; a de predição é limitada pela janela.

## 3. Classificação (Kritzinger et al.) e maturidade

- Do físico para o digital o fluxo é **automático**; do digital para o físico **não há fluxo** (o alerta vai a
  uma pessoa, não ao dispositivo). Pela definição de Kritzinger, isso é uma **sombra digital**. O texto diz
  isso e usa "gêmeo" só no sentido amplo da ISO/IEC 30173, deixando a escolha explícita.
- Nível de maturidade/TRL: **TRL 4** (componentes integrados e validados em laboratório). Evidência: S1/S2
  e ensaio ao vivo. TRL 5 exigiria S5 em ambiente relevante.

## 4. Verificação e validação

- **Verificação** (o sistema faz o que a especificação pede): S1, detector de referência com quedas
  sintéticas rotuladas, recall 1, 0 alarmes falsos/h, latência de detecção 4,09 s (≤ 8 s).
- **Validação do modelo** (dados não usados no treino):
  - acurácia offline de validação 0,8901 no SisFall (nome do artefato; citar como valor reportado);
  - ensaio ao vivo com iPhone (2026-12-05): taxa obtida de 11,9 Hz em Wi-Fi doméstico, janela de ~43 s,
    **0 de 3** quedas prováveis detectadas e **4** predições falsas de queda em repouso. Isso foi antes do
    produtor de 25 Hz (PR #3); relatar como limitação, não esconder.
- **Descompasso treino × operação** (ADR 0001): SisFall a 200 Hz e em g; operação a 25–50 Hz em m/s²;
  padronizador de treino não salvo. Causa provável do resultado ao vivo.

## Figura opcional

Um quadro de `docs/media/avatar-fall-demo.gif` (avatar caído + painel), se sobrar espaço; senão, só citar.

## Pendências

- [ ] Se S3 (replay das quedas gravadas) rodar, ele substitui o ensaio ao vivo como validação principal.
- [ ] Confirmar com o professor se "sombra digital" no título é bem-vindo.
