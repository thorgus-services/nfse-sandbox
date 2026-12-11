# Task Plan: Project Setup (fase 1 — plano local)

- **Spec:** `./spec.md`
- **Design:** N/A

## Tasks
- [x] **T01:** git init + harness init + baseline commit
  - **Files:** `.gitignore`, `.githooks/`, `QWEN.md`, `CLAUDE.md`, `.harness/state/`
  - **Acceptance:** `git config core.hooksPath` = `.githooks`; commit inicial contém docs, harness e specs; `.venv/`, `certs/`, `var/` ignorados.

- [x] **T02:** Toolchain uv + configs + esqueleto mínimo
  - **Files:** `pyproject.toml`, `.python-version`, `uv.lock`, `src/nfse_sandbox/__init__.py`, `tests/unit/test_package.py`
  - **Acceptance:** uv instalado; `uv sync` ok; `uv run task check` verde (ruff + ty + pytest smoke); nenhum módulo de negócio.

- [x] **T03:** Registrar sensores determinísticos
  - **Files:** `.harness/config.json`
  - **Acceptance:** pre-commit = lint + typecheck + unit; pre-push = `task check`; `node .harness/cli.mjs check --stage=pre-commit` e `--stage=pre-push` passam.

- [x] **T04:** Material oficial em spec/official/
  - **Files:** `spec/official/swagger/`, `spec/official/xsd/1.00/`, `spec/official/xsd/1.01/`, `spec/official/README.md`, `.gitattributes`
  - **Acceptance:** 5 swaggers movidos (`git mv`); XSDs byte-idênticos na origem E nos blobs git (`spec/official/** -text` no .gitattributes neutraliza autocrlf=input); README com procedência, patch TSSerieDPS documentado e exclusão da MIT; sensores verdes.

- [x] **T05:** Upgrade para Python 3.15 (emenda, 2026-12-11)
  - **Files:** `pyproject.toml`, `.python-version`, `uv.lock`, `PLANO.md`, `README.md`, `.harness/rules/toolchain.md`
  - **Acceptance:** `requires-python = ">=3.15,<3.16"`; `uv sync` resolve todas as deps em 3.15.2; `uv run task check` verde; referências a 3.12 atualizadas.

- [x] **T06:** Remover aliases QWEN.md/CLAUDE.md (AGENTS.md é suportado nativamente)
  - **Files:** `QWEN.md`, `CLAUDE.md`, `.harness/cli.mjs`, `.harness/README.md`, `AGENTS.md`
  - **Acceptance:** aliases removidos do repo; `cli.mjs init` não os recria; docs sem menção a aliases; sensores verdes.

- [x] **T07:** Coerência para repo público: PLANO.md local-only
  - **Files:** `.gitignore`, `AGENTS.md`, `README.md`, `.harness/rules/{README,architecture,testing}.md`, `spec/official/README.md`, `specs/001-setup/`, histórico git
  - **Acceptance:** PLANO.md fora do histórico git e ignorado (permanece local); nenhum doc versionado depende de PLANO.md; sensores verdes; repo público coerente.