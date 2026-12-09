# VII — Segurança e confiabilidade

**Orçamento:** 0,5 página · **Rubrica:** 7.
**Fontes:** `docker-compose.yaml` (portas publicadas), `spec/02` (segurança do broker), `spec/03` (outbox),
`README.md` §limitações, configuração do Mosquitto (senha e ACL).

## 1. Ameaças mais graves (STRIDE, só as que importam)

| Ameaça | Onde | Defesa implementada | Lacuna |
|---|---|---|---|
| **S**poofing de dispositivo | MQTT 1883 | senha por cliente | sem TLS: a credencial trafega em claro |
| **T**ampering da telemetria | MQTT | ACL por tópico (cada dispositivo publica só no seu) | sem assinatura nem TLS |
| **I**nformation disclosure (dado de saúde) | MQTT 1883 e Postgres 5432 em `0.0.0.0` | Grafana com papel somente-leitura; Orion/IoT Agent/Grafana em `127.0.0.1` | broker e banco expostos na rede local |
| **D**enial of service | worker | — | a 100 Hz com LSTM o worker satura (Seção VI): uma fonte rápida degrada todos |
| **E**levation of privilege | Grafana → banco | papel `grafana_reader` só com SELECT | — |

## 2. Testes que verificam as defesas

- Citar os testes de ACL/credencial se existirem em `tests/` (conferir); senão, dizer que a verificação foi
  manual.

## 3. Confiabilidade

- Entrega pelo menos uma vez: QoS 1 + outbox com retentativa até a entrega; inserção idempotente por
  `(device_id, boot_id, seq)` (0 duplicatas medidas na Seção VI).
- Alerta publicado como mensagem retida: um cliente que reconecta vê o estado atual.
- Recuperação no reinício: o worker reprocessa as janelas a partir do banco; a padronização por janela torna o
  resultado determinístico (ADR 0001).
- **Pontos únicos de falha:** broker Mosquitto e PostgreSQL (uma instância de cada).
- **Sem rede:** o telefone não guarda amostras; uma queda durante a queda de rede se perde. **Sem o gêmeo
  (bridge/avatar):** a detecção e o alerta MQTT continuam; só a visualização para.

## Pendências

- [ ] Conferir `tests/` para testes de ACL e da outbox.
- [ ] Conferir as portas publicadas no `docker-compose.yaml` antes de escrever.
