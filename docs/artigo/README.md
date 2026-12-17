# Plano do artigo — PEL 220 (Internet das Coisas e Gêmeos Digitais)

Planejamento, por seção, do artigo final do projeto *digital-twin-fall-detection*. O texto final vai em
[`artigo-modelo-pel220/main.tex`](artigo-modelo-pel220/main.tex) (classe `tcc.cls`, que não se edita). Cada
arquivo abaixo planeja uma seção do modelo: objetivo, orçamento de páginas, critério da rubrica, fontes no
repositório, frases-tópico, figuras/tabelas e pendências.

- **Autor:** Samuel Patrício de Oliveira (spatricio@fei.edu.br), PPGEE – Centro Universitário FEI
- **Professor:** Prof. Dr. Rafael Gomes Alves (ralves@fei.edu.br)
- **Idioma:** português · **Tamanho:** 6 a 8 páginas, sem contar as referências

## Índice e orçamento

| Arquivo | Seção do `main.tex` | Páginas | Rubrica |
|---|---|---|---|
| [01-titulo.md](01-titulo.md) | `\inovatitle` | — | 8 |
| [02-cabecalho.md](02-cabecalho.md) | autores, filiação, e-mail, palavras-chave | — | 8 |
| [03-resumo.md](03-resumo.md) | `\resumo` | 0,5 (com a capa) | 8 |
| [04-introducao.md](04-introducao.md) | I Introdução | 0,75 | 1, 8 |
| [05-fundamentacao.md](05-fundamentacao.md) | II Fundamentação e trabalhos relacionados | 1,0 | 1 |
| [06-arquitetura.md](06-arquitetura.md) | III Arquitetura | 1,25 | 2 |
| [07-implementacao.md](07-implementacao.md) | IV Implementação | 1,0 | 3, 4 |
| [08-gemeo-digital.md](08-gemeo-digital.md) | V Gêmeo digital | 0,75 | 5 |
| [09-avaliacao.md](09-avaliacao.md) | VI Avaliação experimental | 1,5 | 6 (e 5) |
| [10-seguranca.md](10-seguranca.md) | VII Segurança e confiabilidade | 0,5 | 7 |
| [11-conclusao.md](11-conclusao.md) | VIII Conclusão | 0,5 | 8 |
| [12-referencias.md](12-referencias.md) | Referências (`referencias.bib`) | fora da conta | 1 |
| [13-apendice.md](13-apendice.md) | Apêndice: reprodutibilidade | 0,25 | 6 |
| **Total** | | **≈ 7,25** | |

Se o PDF passar de 8 páginas, corta-se primeiro a Seção IV (o detalhe fica no repositório), depois a II.

## Ordem de escrita

1. Arquitetura → 2. Implementação → 3. Gêmeo digital → 4. Avaliação → 5. Fundamentação (depois do
deep-research) → 6. Introdução → 7. Segurança → 8. Conclusão → 9. Resumo → 10. Título.

As seções técnicas vêm primeiro porque os números e as decisões que a Introdução e o Resumo citam saem delas.

## Pendências que atravessam o artigo

- [ ] Rodar o `/deep-research` dos trabalhos relacionados (protocolo em [05-fundamentacao.md](05-fundamentacao.md)).
- [ ] Exportar `docs/architecture/architecture.drawio.svg` como PDF estático para `artigo-modelo-pel220/`.
- [ ] Decidir se S3 (replay de quedas) roda antes da entrega: é o único caminho para ter detecção real (F5).
- [ ] S2-100 Hz-real tem uma única réplica válida (`r2-incomplete`, r3 não rodou).

## Checklist antes de entregar (copiado do `main.tex`)

- [ ] Nenhum texto vermelho (`\preencher`) no PDF.
- [ ] Cada figura e tabela citada no texto, com legenda que se entende sozinha.
- [ ] Todo número com unidade do SI, vírgula decimal e os algarismos que a medida sustenta.
- [ ] Toda afirmação com fonte ou medida.
- [ ] Siglas definidas no primeiro uso; modelo, sombra e gêmeo usados como nas normas.
- [ ] A Seção VI responde às perguntas da Seção I; a conclusão não promete mais que os resultados.
- [ ] O repositório na tag indicada reproduz as figuras.
