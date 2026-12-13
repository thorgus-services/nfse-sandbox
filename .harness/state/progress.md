# Current State: 010-verificacao-final-readme

- **Active Feature:** specs/010-verificacao-final-readme
- **SDD Phase:** implementation
- **Progress:** 3/7 tasks completed
- **Last Commit:** feat(010-verificacao-final-readme): auditoria rastreavel do catalogo E#### [T03]
- **Sensor Status:** Clean

## Immediate Next Step
- T04 - Smoke mTLS / `--no-mtls` sobre socket real (uvicorn + TLS)
  (`scripts/smoke_socket.py` + `tests/integration/scripts/test_smoke_socket.py` novos)

## Critical Context (Do Not Forget)
- Same milestone as the previous cycle: **v1.0 — Simulador NFS-e Nacional**.
- Fase 7 do plano: verificação + documentação, **sem funcionalidade nova**.
- T03 (2026-12-13): `tests/unit/test_catalogo_erros_auditoria.py` novo, com tabela curada
  `CODIGO -> raisers`. Guarda: (a) `set(tabela) == CODIGOS_CONTRATO - {E2246,E2247}`;
  (b) cada raiser vive em `nfse_sandbox.*` e `.codigo` coincide; (c) cada código é
  exercitado por algum teste fora do arquivo de auditoria. Nenhum órfão encontrado —
  nenhum teste extra necessário, nenhuma mudança em `src/`. 878 unit tests verdes.
- T02 (2026-12-13): `cov` em `[tool.taskipy.tasks]`
  (`pytest --cov=src/nfse_sandbox/core --cov-report=term-missing --cov-fail-under=80 -m 'not slow'`)
  e `"uv run task cov"` entre `check` e `examples` em `.harness/config.json` (`sensors.pre-push`).
  Medido: 2356 stmts / 50 miss → **97.88%**; 1146 passed. Nenhuma mudança em `src/`.
- Pitfall T05: o pacote XSD 1.01 tem o defeito `TSSerieDPS` (`^0{0,4}\d{1,5}$`) — o
  `xmllint` cru rejeita `serie`; validar 1.01 contra cópia temporária com o patch de
  `core/xsd.py` (`0{0,4}[0-9]{1,5}`), nunca reescrever `docs/official/`.
- Pitfall T04/T06: `examples/requests/*.json` são snapshots assinados com chave efêmera e
  **não** replayáveis via `curl` contra uma instância com certificados de `gen_certs.py`.
- Branch: `chore/010-verificacao-final-readme` (criada de `origin/main` atualizado).
