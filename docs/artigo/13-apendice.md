# Apêndice: reprodutibilidade

**Orçamento:** 0,25 página · **Rubrica:** 6.
**Fontes:** `docs/guides/08-metrics-bench.md`, `spec/09` §Running a bench e §Results layout,
`scripts/export-architecture.sh`.

## Conteúdo

- **Repositório:** URL do GitHub (`oliveirasamuel5959/digital-twin-fall-detection`, conferir se é público).
- **Versão avaliada:** tag `entrega-final`, ou o commit dos ensaios. As execuções atuais são de
  `4e16bec+uncommitted`; registrar o commit que contém a instrumentação (`13706b1` ou posterior) e, se
  possível, repetir os ensaios a partir dele.
- **Comando para cada artefato da Seção VI:**

| Artefato | Comando (conferir no guia 08) |
|---|---|
| Ensaios S1 e S2 | sequência do guia `docs/guides/08-metrics-bench.md` (a mesma de `run-s1-s4.log`) |
| `summary.md`, `metrics.csv` e figuras P1–P11 por cenário | comando de relatório combinado do guia 08 |
| Figura de arquitetura | `scripts/export-architecture.sh` |
| Tabela `tab:resultados` | transcrição de `data/bench/reports/<cenário>/summary.md` |

- Observação: `data/bench/` não é versionado; dizer como obter os dados (regerar com os comandos acima).

## Pendências

- [ ] Copiar os comandos exatos do guia 08.
- [ ] Criar a tag `entrega-final` na entrega.
