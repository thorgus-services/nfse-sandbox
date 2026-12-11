# Current State: specs/001-setup — COMPLETE
- **Active Feature:** specs/001-setup
- **SDD Phase:** complete (awaiting `retro`)
- **Progress:** 8/8 tasks completed
- **Last Commit:** refactor(setup): move official material to docs/official [T08]
- **Sensor Status:** pre-commit (lint+ty+unit) e pre-push (task check) verdes

## Immediate Next Step
- PR #1 mergeado (rebase) em main; T08 (spec/official → docs/official) no PR #2 via branch `refactor/docs-official`.
- Depois do merge do PR #2: rodar `retro`; fase 2 (extração de regras) só quando o usuário pedir.

## Critical Context (Do Not Forget)
- uv 0.13.14 (brew); Python 3.15.2 gerenciado pelo uv (upgrade de 3.12 pedido pelo usuário em 2026-12-11); signxml 5.4.0, ty 1.4.0, pytest 9.2.0, ruff 0.17.7, cryptography 51.0.1.
- XSDs copiados byte-idênticos (diff -r ok); patch TSSerieDPS confirmado em tiposSimples_v1.01.xsd:161 (correção só em memória, fase 3).
- Sensores de integração/XSD dos exemplos serão adicionados nas fases 3–6, quando esses testes existirem (hoje `task check` cobre unit).
- Esqueleto: apenas `src/nfse_sandbox/__init__.py` + `tests/unit/test_package.py`; `scripts/` e `tests/integration/` vazios (.gitkeep).
- PITFALL: `core.autocrlf=input` global normalizava CRLF->LF nos blobs dos XSDs oficiais; corrigido com `docs/official/** -text` em `.gitattributes` + `git add --renormalize`. Verificar blobs com `git show :path | cmp - origem`, não só o working tree.
- PLANO.md é LOCAL-ONLY (gitignored; removido de todo o histórico git via filter-branch em 2026-12-11, antes do primeiro push). Será convertido em specs ao final da implementação. Docs públicos referenciam specs/, não PLANO.md.