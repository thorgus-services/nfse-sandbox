# Feature: Project Setup (fase 1 — plano local)

## 1. Objective
Inicializar o projeto conforme `.harness/rules/toolchain.md` e a fase 1 do plano de implementação
(`PLANO.md` — documento **local, não versionado**; será convertido em specs ao final da implementação):
toolchain uv + ruff + ty + pytest + taskipy, git + hooks do harness, sensores determinísticos
e material oficial em `spec/official/`. Nenhum código de negócio é implementado nesta fase.

## 2. Scope
- **In Scope:** `pyproject.toml` com deps e configs; `.python-version` (3.15, emendado de 3.12 em 2026-12-11); `uv.lock`;
  esqueleto mínimo do pacote (`src/nfse_sandbox/__init__.py`) + teste smoke unitário;
  git init + `node .harness/cli.mjs init`; sensores em `.harness/config.json`;
  mover 5 swaggers para `spec/official/swagger/`; copiar XSDs 1.00/1.01 intactos para
  `spec/official/xsd/`; `spec/official/README.md` com procedência e exclusão da MIT.
- **Out of Scope:** qualquer módulo de negócio (core/, api/, certs/), extração de regras
  dos manuais (fase 2), geradores/examples (fase 5), testes de integração/e2e.

## 3. Architectural Impact
- **Target Modules/Files:** `pyproject.toml`, `.python-version`, `.gitignore`,
  `src/nfse_sandbox/__init__.py`, `tests/unit/test_package.py`, `.harness/config.json`,
  `spec/official/`.
- **Contracts & Dependencies:** configs seguem `.harness/rules/toolchain.md`;
  XSDs/swaggers são material oficial (bytes intactos, excluídos da MIT — ver NOTICE).

## 4. Global Acceptance Criteria
- [x] `uv sync` instala o projeto (Python 3.15) e `uv run task check` passa (lint + ty + pytest).
- [x] Hooks do harness ativos (`core.hooksPath=.githooks`) e sensores pre-commit/pre-push verdes.
- [x] XSDs em `spec/official/xsd/` byte-idênticos à origem; 5 swaggers movidos com `git mv`.
- [x] Nenhum módulo de negócio criado (apenas `__init__.py` + teste smoke).
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.