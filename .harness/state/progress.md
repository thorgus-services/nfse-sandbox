# Current State: specs/001-setup — COMPLETE
- **Active Feature:** specs/001-setup
- **SDD Phase:** complete (awaiting `retro`)
- **Progress:** 6/6 tasks completed
- **Last Commit:** chore(harness): drop QWEN/CLAUDE aliases, AGENTS.md is native [T06]
- **Sensor Status:** pre-commit (lint+ty+unit) e pre-push (task check) verdes

## Immediate Next Step
- Fase 1 concluída (6/6, incl. emendas T05/T06); rodar `retro` para destilar lições e resetar o estado.
- Fase 2 (extração de regras dos manuais → `docs/notas-implementacao.md`) só quando o usuário pedir, via `spec` + `plan`.

## Critical Context (Do Not Forget)
- uv 0.13.14 (brew); Python 3.15.2 gerenciado pelo uv (upgrade de 3.12 pedido pelo usuário em 2026-12-11); signxml 5.4.0, ty 1.4.0, pytest 9.2.0, ruff 0.17.7, cryptography 51.0.1.
- XSDs copiados byte-idênticos (diff -r ok); patch TSSerieDPS confirmado em tiposSimples_v1.01.xsd:161 (correção só em memória, fase 3).
- Sensores de integração/XSD dos exemplos serão adicionados nas fases 3–6, quando esses testes existirem (hoje `task check` cobre unit).
- Esqueleto: apenas `src/nfse_sandbox/__init__.py` + `tests/unit/test_package.py`; `scripts/` e `tests/integration/` vazios (.gitkeep).
- PITFALL: `core.autocrlf=input` global normalizava CRLF->LF nos blobs dos XSDs oficiais; corrigido com `spec/official/** -text` em `.gitattributes` + `git add --renormalize`. Verificar blobs com `git show :path | cmp - origem`, não só o working tree.