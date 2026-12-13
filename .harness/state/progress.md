# Current State: 009-eventos-102
- **Active Feature:** specs/009-eventos-102
- **Milestone:** v1.0 — Simulador NFS-e Nacional
- **SDD Phase:** implementation
- **Progress:** 1/6 tasks completed
- **Last Commit:** feat(009-eventos-102): predicado de forma da chave no leiaute [T01]

## Immediate Next Step
- T02 - Segundo caminho de geração em `construir_evento` (`core/eventos.py`: `_VERSOES_DE_EVENTO`
  com "1.02", `_LEIAUTE_POR_VERSAO`, `_conferir_evento` via `Chave.cabe_no_leiaute`), depois `next`.

## Task Order (1/6)
1. [x] T01 `ids.Chave.cabe_no_leiaute` (forma apenas, reusa `_FORMATOS_CHAVE`)
2. [ ] T02 `construir_evento` segundo caminho 1.02 (AD-1 + AD-2; `_LEIAUTE_POR_VERSAO`)
3. [ ] T03 DPS com `subst` 1.02 + `InfosSubstituicao`/coerência de leiaute (AD-2/AD-5)
4. [ ] T04 `_chave_de_rota` alfanumérica (AD-4)
5. [ ] T05 Integração ponta a ponta evento 1.02 (TestClient + XSD 1.02)
6. [ ] T06 Documentar DV alfanumérico no fluxo de evento (AD-3, baseline/notas)

## Critical Context (Do Not Forget)
- O leiaute é sempre **entrada explícita** (`@versao`); nunca inferido da forma. Nada rebaixa 1.02 a
  1.01, nada forja `E####`/DV. `ids.Chave` já aceita forma 1.02 com `dv_verificado=False`; a emissão
  já rejeita letras (AD-3), então toda NFS-e 1.02 gerada é numérica.
- T01 entregue: `Chave.cabe_no_leiaute(posicoes, leiaute)` recebe as 50 posições **sem** o literal
  `NFS`, confere só forma (`fullmatch` em `_FORMATOS_CHAVE`), devolve `False` para não-`str`, não
  confere DV e não levanta exceção de dado; leiaute de tipo errado segue `TypeError` (via
  `_exigir_leiaute`). Vetores fixados em `tests/unit/core/test_ids.py`: `POSICOES_50_DIGITOS`
  (válida nos dois leiautes) e `POSICOES_50_ALFANUMERICAS` (só 1.02).
- T02/T03 substituem `_cabe_em_TSChaveNFSe` (numérico) por `Chave.cabe_no_leiaute` no builder; os
  órfãos (`_cabe_em_TSChaveNFSe`, `_SO_DIGITOS`, `_LEIAUTE_DE_EVENTO`) saem na T03. Invariantes:
  `test_construir_evento_nao_confere_o_dv_da_chave_do_pedido` permanece (AD-2 é só forma);
  `test_infos_substituicao_recusam_chave_de_outro_leiaute` vira teste no builder (AD-5).
- AD-4 (T04): rota numérica→1.01, letras na forma 1.02→1.02, senão `ChaveDeRotaInvalida`.
  Consequência documentada: GET compartilhado com chave bem-formada com letras inexistente responde
  404, não 400.
- Fora de escopo: wiring do autor automático do `105102` (`autor_evento_fiscal`/`Settings`/`app.py`);
  os outros 14 tipos do `choice`; reconciliação do catálogo `E####`; exemplos 1.02 no corpus; edição
  do contrato OpenAPI (o `chaveAcesso` já é `str` sem `pattern`).
- Antes do commit: `git add` os artefatos (`tasks.md`, `progress.md`, `spec.md` ACs quando marcados) e
  rodar `node .harness/cli.mjs check --stage=pre-commit`; `ruff format` nos arquivos tocados.
