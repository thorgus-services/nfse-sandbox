# Current State: specs/001-setup (Project Setup — PLANO fase 1)
- **Active Feature:** specs/001-setup
- **SDD Phase:** executing
- **Progress:** 3/4 tasks completed
- **Last Commit:** chore(harness): register pre-commit/pre-push sensors [T03]
- **Sensor Status:** pre-commit (lint+ty+unit) e pre-push (task check) registrados e verdes

## Immediate Next Step
- T04: mover swaggers + copiar XSDs 1.00/1.01 para spec/official/ com README de procedência.

## Critical Context (Do Not Forget)
- Setup only: nenhum código de negócio nesta fase (pedido explícito do usuário).
- uv 0.13.14 instalado via brew; Python 3.12.9 gerenciado pelo uv (.python-version). signxml resolvido para 5.x, ty 1.4.0.
- XSDs origem: `~/Documents/Thorgus/NFSe/docs/EsquemasXSD/Schemas/{1.00,1.01}` (10 arquivos cada).
- Sensores de integração/XSD dos exemplos só serão registrados nas fases 3–6 (ainda não existem).