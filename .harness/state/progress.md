# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 7/7 tasks completed — feature completa
- **Last Commit:** feat(010-verificacao-final-readme): verificação final do toolchain e sensores [T07]
- **Sensor Status:** Clean (pre-commit e pre-push)

## Immediate Next Step
- Feature concluída: `git push -u origin chore/010-verificacao-final-readme` e abrir PR contra
  `main`; rodar **`retro`** após o merge.

## Evidência da verificação final (T07, 2026-12-13)
- `uv sync` → 40 pacotes resolvidos, exit 0.
- `uv run task check` (lint + typecheck + test) → **1150 passed**, 1 deselected.
- `uv run task cov` → cobertura de `src/nfse_sandbox/core/` **97.88%** (2356 stmts / 50 miss),
  gate `--cov-fail-under=80` satisfeito.
- `uv run task examples` → **40 passed** (validador interno contra os XSDs oficiais).
- `node .harness/cli.mjs check --stage=pre-commit` → zero erros.
- `node .harness/cli.mjs check --stage=pre-push` → zero erros (`check` + `examples` + `cov`).
- ACs globais da `spec.md` marcados: e2e explícito (T01), gate de cobertura (T02), auditoria
  `E####` (T03), XSD interno + `xmllint` (T05), smoke socket (T04), README final (T06),
  toolchain + sensores (T07).

## Critical Context (Do Not Forget)
- Same milestone: **v1.0 — Simulador NFS-e Nacional** — esta é a última feature da entrega,
  depois só correções de bug.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova** — nada em `src/`.
- T06 (2026-12-13): `README.md` final, sem banner; certificado por família de rota, replay
  condicionado, `scripts/xmllint_check.sh`, eventos 1.00/1.01/1.02 com corpus 1.01.
- T06 (correção pós-auditoria PR #21): contagem de operações corrigida de 13 para 14
  (2 POST + 11 GET + 1 HEAD — o `HEAD /SefinNacional/dps/{id}` estava omitido).
- T05: `scripts/xmllint_check.sh` valida 15 arquivos; patch `TSSerieDPS` em cópia temporária,
  `docs/official/` nunca reescrito.
- T04: `scripts/smoke_socket.py` (uvicorn em subprocesso `spawn`) — mTLS 201, sem certificado
  E1209 (403 Sefin) / E2210 (400 ADN), `--no-mtls` 201.
- T03: `tests/unit/test_catalogo_erros_auditoria.py` — tabela curada, `E2246`/`E2247` só catálogo.
- T02: task `cov` acoplada ao `sensors.pre-push` em `.harness/config.json`.
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
