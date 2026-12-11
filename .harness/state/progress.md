# Current State: Implementation — in progress
- **Active Feature:** `specs/004-core`
- **SDD Phase:** Implementation (`tasks.md` created)
- **Progress:** 2/8 tasks completed
- **Last Commit:** T02 — ports CQS + registros frozen (`core/ports.py`)
- **Sensor Status:** `uv run task lint/typecheck/test` e pre-commit passando

## Immediate Next Step
- `next` — execute `T03 - Codec de payload gzip + base64 — core/codec.py`

## Critical Context (Do Not Forget)
- T01 entregou `core/ids.py` (stdlib puro): `Leiaute` (`V1_01`/`V1_02`), `Chave`
  (NFS+50) e `IdDps` (DPS+42) frozen, com `parse`/`build` e leiaute sempre explícito.
  `calcular_dv(corpo)` usa pesos 2..9 da direita para a esquerda; vetor sintético
  (resto=2 → DV=9) fixado nos testes. Lacunas oficiais levantam exceções próprias:
  `LacunaDvNaoDocumentada` (resto 0/1/10) e `LacunaMapeamentoAlfanumerico` (letras 1.02).
  Chave 1.02 alfanumérica é aceita por formato com `dv_verificado == False`.
  `E0004`/`E1263`/`E0042` são atributos `codigo` das exceções (`parse_substituida` cobre E0042).
- T02 entregou `core/ports.py` (stdlib puro): 8 `typing.Protocol` por agregado —
  `NfseCommandPort.persistir` / `NfseQueryPort.por_chave|existe`,
  `DpsCommandPort.persistir|vincular_chave` / `DpsQueryPort.por_id`,
  `EventoCommandPort.persistir` / `EventoQueryPort.por_nfse|por_nsu`,
  `NsuCommandPort.proximo_nsu` / `NsuQueryPort.nsu_atual`. Registros frozen
  `RegistroNfse(chave, id_dps, versao, xml, dh_emissao)`, `RegistroDps(id_dps, versao, xml,
  chave=None)`, `RegistroEvento(nsu, chave_ref, codigo_evento, xml)` e `RegistroNsu(inscricao,
  valor)`, com `RegistroInvalido` para campo vazio/negativo. `versao` fica `str` (não
  `Leiaute`) para não perder `1.00`; `dh_emissao` é `datetime`.
- T02 tests (unit) usam fakes à mão (`InMemoryNfse/Dps/Evento/NsuRepository`) e provam
  conformidade estrutural atribuindo o fake a variáveis tipadas pelos Protocols; CQS coberto
  (query sem escrita, comando sem retorno de domínio — `proximo_nsu` devolve só o ID alocado).
- Primeira feature de código: core deve respeitar `.harness/rules/architecture.md` purity table
  (sqlite3 only in store.py; lxml only in xsd.py; signxml only in signature.py; cryptography only
  in certs/), immutable frozen dataclasses (`.harness/rules/domain-model.md`), CQS, and
  `typing.Protocol` ports owned by core.
- Baseline is dual (1.01 and 1.02): `core/ids.py` parses/builds two chave layouts with layout as
  explicit input (never inferred from shape); `core/xsd.py` selects package by `@versao` and patches
  `TSSerieDPS` for 1.01 only.
- Undocumented official gaps must stay declared (DV clamp 0/1/10, alphanumeric→numeric mapping,
  XMLDSig algorithm) — never invented. Sources: `docs/notas-implementacao.md`, `docs/baseline.md`.
- Design decisions settled in `design.md`: dual XSD validators by `@versao`; `TSSerieDPS` patch
  only in 1.01; CQS ports + frozen records in `ports.py` as bridge to next-feature entities;
  module-local domain exceptions carrying `E####` (no `errors.py` yet); configurable XMLDSig
  algorithms; purity executed via an import-boundary test.
- Test vectors: derive anonymized synthetic chave for DV (resto=2→dv=9), NEVER the real DANFSe
  vector or the contract placeholder. No real fiscal data in the repo.
- Branch: `feat/004-core` (created from up-to-date `main`). Do not touch the unmerged
  `chore/harness-branch-pr-guidance` work.