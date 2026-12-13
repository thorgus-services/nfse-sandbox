# Current State: 009-eventos-102
- **Active Feature:** specs/009-eventos-102
- **Milestone:** v1.0 — Simulador NFS-e Nacional
- **SDD Phase:** implementation
- **Progress:** 4/6 tasks completed
- **Last Commit:** feat(009-eventos-102): chave de rota alfanumerica 1.02 [T04]

## Immediate Next Step
- T05 - Integração ponta a ponta de evento 1.02 (`tests/integration/api/test_sefin.py`): helper
  `_pedido` com `versao`/`105102` + substituta, `_CHAVE_ALFANUMERICA_102`, quatro testes
  (101101 válido só no pacote 1.02, 105102 com `chSubstituta` alfanumérica, `E1831` para chave
  com letras inexistente, persistência/reabertura do banco) e regressão 1.00/1.01 verde.

## Task Order (4/6)
1. [x] T01 `ids.Chave.cabe_no_leiaute` (forma apenas, reusa `_FORMATOS_CHAVE`)
2. [x] T02 `construir_evento` segundo caminho 1.02 (AD-1 + AD-2; `_LEIAUTE_POR_VERSAO`)
3. [x] T03 DPS com `subst` 1.02 + `InfosSubstituicao`/coerência de leiaute (AD-2/AD-5)
4. [x] T04 `_chave_de_rota` alfanumérica (AD-4)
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
- T03 entregue: `construir_pedido_substituicao` calcula `leiaute = _LEIAUTE_POR_VERSAO[versao]`
  logo após ler o `@versao` da DPS e confere `infos.chave_substituta.leiaute is leiaute` **antes** de
  buscar `infDPS/subst` → `DpsInaptaParaSubstituicao` sem `codigo` (AD-5). `InfosSubstituicao` não
  rejeita mais `V1_02` (só valida tipos e `cnpj_autor` 14 numéricos); `_chave_substituida(subst,
  leiaute)` confere forma via `Chave.cabe_no_leiaute` e DV via `Chave.parse_substituida(..., leiaute)`
  (`E0042` para numérica com DV inválido; alfanumérica fica `dv_verificado=False`). Órfãos removidos:
  `_LEIAUTE_DE_EVENTO`, `_cabe_em_TSChaveNFSe`, `_SO_DIGITOS` e `_LARGURA_CHAVE`.
- **T04 entregue:** `_chave_de_rota` roteia em ordem — 50 posições numéricas →
  `Chave(NFS…, V1_01)` com DV conferido (`E1263` se divergente); senão `Chave.cabe_no_leiaute(valor,
  V1_02)` → `Chave(NFS…, V1_02)` com `dv_verificado=False`; resto `ChaveDeRotaInvalida`. Docstring e
  mensagem da exceção citam as duas formas. A ordem importa: a regex 1.02 também casa 50 dígitos,
  então o braço numérico vem primeiro e preserva a semântica 1.01 original.
- Consequência AD-4 documentada: rota bem-formada só com letras e inexistente responde 404 nas
  consultas GET (não 400); no POST de evento vira `E1831` (`NfseInexistenteParaEvento`) sem escrita.
  `ObterNfse`/`ListarEventos` seguem devolvendo `None`/`()` — nenhum código forjado.
- Testes T04: `use_cases_modulo._chave_de_rota` direto (numérica V1_01/DV verificado, alfanumérica
  V1_02/`dv_verificado=False`, DV trocado → `ChaveDivergente` `E1263`, 49 posições/minúsculas/`"123"`
  → `ChaveDeRotaInvalida`) e fluxo `_registrar(cenario, _CHAVE_ALFANUMERICA_102)` → `E1831` com
  `banco.escritas == []`.
- Fora de escopo: wiring do autor automático do `105102` (`autor_evento_fiscal`/`Settings`/`app.py`);
  os outros 14 tipos do `choice`; reconciliação do catálogo `E####`; exemplos 1.02 no corpus; edição
  do contrato OpenAPI (o `chaveAcesso` já é `str` sem `pattern`).
- Antes do commit: `git add` os artefatos (`tasks.md`, `progress.md`, `spec.md` ACs quando marcados) e
  rodar `node .harness/cli.mjs check --stage=pre-commit`; `ruff format` nos arquivos tocados.
