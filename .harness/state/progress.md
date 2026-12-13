# Current State: 009-eventos-102
- **Active Feature:** specs/009-eventos-102
- **SDD Phase:** specify (spec.md created, awaiting human review)
- **Progress:** 0/0 tasks completed (tasks.md not yet generated)
- **Last Commit:** 947994c chore(harness): complete retro for 008-geradores and update lessons
- **Sensor Status:** Clean

## Immediate Next Step
- Human review of `specs/009-eventos-102/spec.md`; then `design` (architectural modeling) or `plan`
  (break the spec directly into `tasks.md`).

## Critical Context (Do Not Forget)
- The gap is the **generation path** in `core/eventos.py` (`_VERSOES_DE_EVENTO={1.00,1.01}`,
  numeric-only `_cabe_em_TSChaveNFSe`, `InfosSubstituicao` rejects non-1.01). XSD reception
  (`core/xsd.py`) and business rules (`core/rules.py`) already route `1.02`; `core/ids.py` already
  accepts alphanumeric 1.02 chaves with the documented DV gap (`dv_verificado=False`).
- 1.02 event Id patterns are alphanumeric-capable: `TSIdPedRegEvt`
  `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}`, `TSIdEvento`
  `EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}` (composition unchanged: PRE=chave50+código6,
  EVT=chave50+código6+nSeq3).
- Auto-`105102` author wiring (`autor_evento_fiscal`/`Settings`/`app.py`) is OUT of scope (own cycle,
  retro-008 lesson); exercise `105102` via explicit signed `pedRegEvento`.
- AD-3 (baseline §3.5, implemented): emission **rejects** letter-bearing 1.02 chaves
  (`LacunaMapeamentoAlfanumerico` → 400 sem código), so every generated 1.02 NFS-e is **numeric**.
  Event-flow alphanumeric handling is format-level acceptance + a documented DV decision; a letter
  `chNFSe` → `E1831` (not found), never a forged acceptance. Baseline §3.1 "hipótese documentada"
  wording is stale vs AD-3 — follow AD-3. Never downgrade 1.02 to 1.01.