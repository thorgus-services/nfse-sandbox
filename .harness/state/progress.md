# Current State — Feature 006: Emissão de NFS-e no leiaute 1.02
- **Active Feature:** `specs/006-emissao-102`
- **SDD Phase:** implementation
- **Progress:** 1/5 tasks completed (T01 done)
- **Last Commit:** `feat(006-emissao-102): compor chave 1.02 (série + código aleatório) [T01]`
- **Sensor Status:** pre-commit green (lint, typecheck, 831 unit tests)

## Immediate Next Step
- `T02 - Builder da NFS-e 1.02 — gate, sequência de infNFSe e valores`

## Critical Context (Do Not Forget)
- `Operacao` agora exige `codigo_aleatorio_da_chave` (4 posições `[0-9A-Z]`), validado no uso
  por `_exigir_codigo_aleatorio`. Toda construção de `Operacao` precisa fornecê-lo: `app.py`
  (`_gerador_de_codigos_aleatorios`, numérico 04d), unit `_operacao` e os dois helpers de
  integração (`_gerador_de_codigo_aleatorio`).
- `_corpo_da_chave` escolhe o tail por `operacao.leiaute_de(fatos.versao)`:
  1.01/1.00 → `_corpo_do_leiaute_101` (Cód.Num. 9); 1.02 → `_corpo_do_leiaute_102`
  (prefixo termina em `serie.zfill(5)`, tail `Cód.Aleat.` 4). Ambos repetem o gerador até o DV
  fechar (`_TENTATIVAS_CODIGO_NUMERICO` = 32) e capturam **só** `LacunaDvNaoDocumentada`.
- `LacunaMapeamentoAlfanumerico` (corpo com letras) propaga — não forjar DV (AD-3).
- Gate 1.02 **ainda fechado**: `exigir_leiaute_de_emissao` continua rejeitando `"1.02"`; o ramo
  1.02 só é exercitado por chamada direta a `_corpo_da_chave` (T02 abre o gate).
- Baseline (2026-12-11) fixed dual-layout validation; `core/nfse.py` still restricts emission to
  `1.00`/`1.01` (`LeiauteEmissaoNaoSuportado`) — T02 opens the gate to `1.02`.
- Design decisions (AD-1..AD-6) in `specs/006-emissao-102/design.md`; tasks are self-contained in
  `specs/006-emissao-102/tasks.md` — each task's `Files:`/`Acceptance:` carry all needed detail.
- AD-3 (non-negotiable): never forge the alphanumeric→numeric DV mapping — 1.02 bodies with letters
  are rejected as `LacunaMapeamentoAlfanumerico` → 400 `EMISSAO_INVALIDA` (no `E####`).
- AD-4: NFS-e-level `IBSCBS`/`verCalcIBSCBS` (calculator output) are NOT generated; DPS-level
  RTC/IBS-CBS is preserved via the embedded DPS. `emitRepres`/`verCalcIBSCBS` only when
  `InfosEmissao` loads them.
- 1.02 key/Id: `Série da DPS(5) + Cód.Aleat.(4) alfanumérico`; CNPJ tipo C `[0-9A-Z]{14}`.
