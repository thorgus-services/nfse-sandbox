# Current State: specs/001-setup — COMPLETE
- **Active Feature:** specs/001-setup
- **SDD Phase:** complete (awaiting `retro`)
- **Progress:** 4/4 tasks completed
- **Last Commit:** chore(spec): official swaggers and XSDs with provenance and MIT exclusion [T04]
- **Sensor Status:** pre-commit (lint+ty+unit) e pre-push (task check) verdes

## Immediate Next Step
- Fase 1 do PLANO concluída (setup only, sem código de negócio — conforme pedido do usuário).
- Próxima fase quando o usuário pedir: fase 2 (extração de regras dos manuais → `docs/notas-implementacao.md`), via `spec` + `plan`.
- Rodar `retro` para destilar lições e resetar o estado ativo.

## Critical Context (Do Not Forget)
- uv 0.13.14 (brew); Python 3.12.9 gerenciado pelo uv; signxml resolvido para 5.4.0, ty 1.4.0, pytest 9.2.0, ruff 0.17.7.
- XSDs copiados byte-idênticos (diff -r ok); patch TSSerieDPS confirmado em tiposSimples_v1.01.xsd:161 (correção só em memória, fase 3).
- Sensores de integração/XSD dos exemplos serão adicionados nas fases 3–6, quando esses testes existirem (hoje `task check` cobre unit).
- Esqueleto: apenas `src/nfse_sandbox/__init__.py` + `tests/unit/test_package.py`; `scripts/` e `tests/integration/` vazios (.gitkeep).
- PITFALL: `core.autocrlf=input` global normalizava CRLF->LF nos blobs dos XSDs oficiais; corrigido com `spec/official/** -text` em `.gitattributes` + `git add --renormalize`. Verificar blobs com `git show :path | cmp - origem`, não só o working tree.