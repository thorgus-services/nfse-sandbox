# Current State: 009-eventos-102
- **Active Feature:** specs/009-eventos-102
- **Milestone:** v1.0 — Simulador NFS-e Nacional
- **SDD Phase:** implementation
- **Progress:** 6/6 tasks completed
- **Last Commit:** refactor(core): centraliza LEIAUTE_POR_VERSAO em ids

## Immediate Next Step
- Implementação completa: nenhuma task pendente em `tasks.md`. Push de `feat/009-eventos-102` e PR
  contra `main` (título `feat(009-eventos-102): eventos de NFS-e no leiaute 1.02`), com Objective de
  `spec.md`, Completed Tasks de `tasks.md`, evidência de verificação e riscos conhecidos.
- Após o merge (rebase), rodar **`retro`** para destilar lições em `.harness/lessons.md` e resetar o
  estado ativo.

## Task Order (6/6)
1. [x] T01 `ids.Chave.cabe_no_leiaute` (forma apenas, reusa `_FORMATOS_CHAVE`)
2. [x] T02 `construir_evento` segundo caminho 1.02 (AD-1 + AD-2; `_LEIAUTE_POR_VERSAO`)
3. [x] T03 DPS com `subst` 1.02 + `InfosSubstituicao`/coerência de leiaute (AD-2/AD-5)
4. [x] T04 `_chave_de_rota` alfanumérica (AD-4)
5. [x] T05 Integração ponta a ponta evento 1.02 (TestClient + XSD 1.02)
6. [x] T06 Documentação do DV alfanumérico no fluxo de evento (AD-3)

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
- T04 entregue: `_chave_de_rota` roteia em ordem — 50 posições numéricas → `Chave(NFS…, V1_01)` com DV
  conferido (`E1263` se divergente); senão `Chave.cabe_no_leiaute(valor, V1_02)` → `Chave(NFS…, V1_02)`
  com `dv_verificado=False`; resto `ChaveDeRotaInvalida`. A ordem importa: a regex 1.02 também casa 50
  dígitos, então o braço numérico vem primeiro e preserva a semântica 1.01 original.
- T05 entregue: em `tests/integration/api/test_sefin.py`, `_pedido` ganhou `versao: str = "1.01"` e
  `substituta: str | None` (grupo `e105102` com `xDesc`/`cMotivo>01`/`xMotivo`/`chSubstituta`; sem
  substituta levanta `ValueError`), mais `_TIPO_EVENTO_SUBSTITUICAO` e `_CHAVE_ALFANUMERICA_102`. Quatro
  testes novos: (1) 101101 1.02 → 201, `'versao="1.02"' in xml[:200]`, valida no pacote 1.02 e
  `SchemaInvalido` ao forçar `versao="1.01"` (o pacote 1.01 rejeita o `versao` aninhado), GET devolve o
  mesmo XML; (2) 105102 com `chSubstituta` alfanumérica → 201 e evento válido em 1.02; (3) rota 1.02 só
  com letras inexistente → `E1831` em 400 e zero linhas em `evento`; (4) reabrir o banco (`montar()`
  duas vezes) devolve o evento 1.02 idêntico. Suíte completa do arquivo: 43 passed.
- **T06 entregue (docs):** `docs/baseline.md` §3.5 ganhou o bullet "AD-3 no fluxo de evento (009)"
  (chave 1.02 com letras → forma aceita via `ids.Chave.cabe_no_leiaute`, `dv_verificado=False`,
  inexistente → `E1831`; `chSubstda` com letras → DV não forjado; numérica com DV inválido →
  `E0042`; mapeamento alfanumérico nunca apresentado como regra oficial; fontes `LEIAUTE DPS_NFS-e
  1.02`!I5 e `tiposSimples_v1.02.xsd`:37–40). `docs/notas-implementacao.md` §5.3 ganhou o parágrafo
  do segundo caminho 1.02 (`@versao` explícito, `101101`/`105102`, composição `PRE`/`EVT` inalterada,
  `E1831` para referência inexistente) e §5.6 o braço `chSubstda`/coerência de leiaute
  (`DpsInaptaParaSubstituicao` sem `E####`). Nenhum `E####` novo; nenhuma citação a `PLANO.md`.
- Consequência AD-4 documentada: rota bem-formada só com letras e inexistente responde 404 nas
  consultas GET (não 400); no POST de evento vira `E1831` (`NfseInexistenteParaEvento`) sem escrita.
  `ObterNfse`/`ListarEventos` seguem devolvendo `None`/`()` — nenhum código forjado.
- Fora de escopo: wiring do autor automático do `105102` (`autor_evento_fiscal`/`Settings`/`app.py`);
  os outros 14 tipos do `choice`; reconciliação do catálogo `E####`; exemplos 1.02 no corpus; edição
  do contrato OpenAPI (o `chaveAcesso` já é `str` sem `pattern`).
- Follow-up da revisão do PR #19: `_LEIAUTE_POR_VERSAO` estava repetido em `rules`, `use_cases`,
  `eventos` e `store`; centralizado em `ids.LEIAUTE_POR_VERSAO` (`MappingProxyType`, fonte única). Os
  quatro módulos importam de `ids`. Sem mudança de comportamento — 1145 testes + 40 exemplos verdes.
- Antes do commit: `git add` os artefatos (`tasks.md`, `progress.md`, docs) e rodar
  `node .harness/cli.mjs check --stage=pre-commit`.
