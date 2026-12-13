# Current State: 009-eventos-102
- **Active Feature:** specs/009-eventos-102
- **Milestone:** v1.0 — Simulador NFS-e Nacional
- **SDD Phase:** implementation
- **Progress:** 3/6 tasks completed
- **Last Commit:** feat(009-eventos-102): caminho da DPS com subst no leiaute 1.02 [T03]

## Immediate Next Step
- T04 - Chave de rota alfanumérica (AD-4): `use_cases._chave_de_rota` roteia numérica (50 dígitos →
  `V1_01`, DV conferido) / letras na forma 1.02 (`V1_02`, DV pulado) / resto
  `ChaveDeRotaInvalida`; docstring + testes (`_chave_de_rota`, fluxo `E1831` sem escrever no banco).

## Task Order (3/6)
1. [x] T01 `ids.Chave.cabe_no_leiaute` (forma apenas, reusa `_FORMATOS_CHAVE`)
2. [x] T02 `construir_evento` segundo caminho 1.02 (AD-1 + AD-2; `_LEIAUTE_POR_VERSAO`)
3. [x] T03 DPS com `subst` 1.02 + `InfosSubstituicao`/coerência de leiaute (AD-2/AD-5)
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
  `_exigir_leiaute`).
- T02 entregue: `_VERSOES_DE_EVENTO = {"1.00","1.01","1.02"}` e
  `_LEIAUTE_POR_VERSAO: Mapping[str, Leiaute]` (`MappingProxyType`, convenção de `rules`/`use_cases`);
  `construir_evento` traduz o literal e `_conferir_evento(inf, codigo, leiaute)` usa
  `Chave.cabe_no_leiaute` para `chNFSe` e `chSubstituta` (forma inválida → `PedidoIncompativel` sem
  `codigo`). O `@versao` herdado já era texto, então `PRE`/`EVT` 1.02 saem sem mudança de
  concatenação (AD-6). Vetores novos: `_CHAVE_102_POSICOES`; testes de pattern `TSIdEvento`/
  `TSIdPedRegEvt` 1.02 e de DV trocado invisível ao builder em 1.02.
- **T03 entregue:** `construir_pedido_substituicao` calcula `leiaute = _LEIAUTE_POR_VERSAO[versao]`
  logo após ler o `@versao` da DPS e confere `infos.chave_substituta.leiaute is leiaute` **antes** de
  buscar `infDPS/subst` → `DpsInaptaParaSubstituicao` sem `codigo` (AD-5). `InfosSubstituicao` não
  rejeita mais `V1_02` (só valida tipos e `cnpj_autor` 14 numéricos); `_chave_substituida(subst,
  leiaute)` confere forma via `Chave.cabe_no_leiaute` e DV via `Chave.parse_substituida(..., leiaute)`
  (`E0042` para numérica com DV inválido; alfanumérica fica `dv_verificado=False`). Órfãos removidos:
  `_LEIAUTE_DE_EVENTO`, `_cabe_em_TSChaveNFSe`, `_SO_DIGITOS` e `_LARGURA_CHAVE`.
- Ordem dos testes preservada: `test_construir_pedido_exige_dps_com_subst` continua verde porque a
  coerência de leiaute (1.01×1.01) não dispara antes das faltas estruturais; a antiga
  `test_infos_substituicao_recusam_chave_de_outro_leiaute` virou
  `test_infos_substituicao_aceitam_chave_102_na_construcao` + testes de coerência no builder
  (1.01×1.02 e 1.02×1.01 → `DpsInaptaParaSubstituicao`).
- T04 substitui o roteamento numérico de `_chave_de_rota`; invariante
  `test_construir_evento_nao_confere_o_dv_da_chave_do_pedido` permanece (AD-2 é só forma).
- AD-4 (T04): rota numérica→1.01, letras na forma 1.02→1.02, senão `ChaveDeRotaInvalida`.
  Consequência documentada: GET compartilhado com chave bem-formada com letras inexistente responde
  404, não 400.
- Fora de escopo: wiring do autor automático do `105102` (`autor_evento_fiscal`/`Settings`/`app.py`);
  os outros 14 tipos do `choice`; reconciliação do catálogo `E####`; exemplos 1.02 no corpus; edição
  do contrato OpenAPI (o `chaveAcesso` já é `str` sem `pattern`).
- Antes do commit: `git add` os artefatos (`tasks.md`, `progress.md`, `spec.md` ACs quando marcados) e
  rodar `node .harness/cli.mjs check --stage=pre-commit`; `ruff format` nos arquivos tocados.
