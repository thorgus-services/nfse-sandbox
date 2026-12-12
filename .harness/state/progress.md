# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 16/16 tasks completed (T01–T16) — implementação encerrada, **PR #9 aberto**
- **Last Commit:** T16 — boundary de importação revalidado e verificação final:
  `tests/unit/core/test_import_boundary.py` (estendido), `tests/unit/api/test_import_boundary.py`
  (novo) e `pyproject.toml` (`--import-mode=importlib`).

## Immediate Next Step
Todos os 16 tasks estão `- [x]` e os 11 critérios globais do `spec.md` foram marcados.
A feature está completa e o PR está aberto para revisão:

1. **PR #9** — https://github.com/thorgus-services/nfse-sandbox/pull/9 (`feat/005-api` → `main`).
2. Após o merge, rodar **`retro`** para destilar lições e resetar o estado ativo.

## Style Chore (após T16, antes do merge)
- `uv run ruff format` aplicado aos **9 arquivos da feature 005** que o `ruff format --check`
  sinalizava (`app.py`, `errors.py`, `core/rules.py`, `core/store.py`, `core/ids.py`,
  `tests/integration/test_app.py`, `tests/unit/api/test_import_boundary.py`,
  `tests/unit/core/test_import_boundary.py`, `tests/unit/test_errors.py`). Mudança puramente
  cosmética (linha final, re-wrapping); **sem alteração de comportamento** — lint, typecheck e
  967 testes seguem verdes. Os 6 arquivos pré-existentes da 004 (`signature.py`, `xsd.py`,
  `__init__.py`×2, `tests/integration/core/test_signature.py`, `tests/unit/test_package.py`)
  permanecem fora do escopo deste PR.

## Changes in This Cycle (T16 — boundary + verificação final)
- **`tests/unit/core/test_import_boundary.py`:** `_MODULOS_API` fecha a whitelist de `api/`
  (`__init__`, `adn`, `deps`, `models`, `parametrizacao`, `sefin`); `_EXCLUSIVOS` ganhou
  `pydantic` → só `api/models.py`, `fastapi` → só routers + `app.py`, `uvicorn` → só
  `tls.py`/`__main__.py`; `test_core_nao_importa_borda_nem_frameworks` passou a rejeitar também
  `nfse_sandbox.app`/`.__main__`/`.tls` (além de `api` e frameworks).
- **`tests/unit/api/test_import_boundary.py` (novo, 4 testes):** olha a borda de fora para
  dentro — `api/` importa apenas stdlib, `fastapi`/`pydantic` e as camadas `api`, `certs`,
  `config`, `core`, `errors`; nunca `app`/`__main__`/`tls`; nunca `sqlite3`/`lxml`/`signxml`/
  `cryptography`/`uvicorn` diretamente; `pydantic` só em `api/models.py`.
- **`pyproject.toml`:** `addopts` passou a incluir `--import-mode=importlib`. O pytest 9 em modo
  `prepend` aborta a coleta quando dois arquivos têm o mesmo basename
  (`tests/unit/core/test_import_boundary.py` × `tests/unit/api/test_import_boundary.py`); com
  `importlib` os módulos não colidem em `sys.modules` por nome curto.
- **Verificação:** `uv run task lint` e `uv run task typecheck` limpos; `uv run task test` →
  **967 passed** (960 anteriores + 7 casos novos); `check --stage=pre-commit` e
  `check --stage=pre-push` serão rodados com o índice staged antes do commit.

## Critical Context
- **Basename duplicado exige `--import-mode=importlib`:** qualquer novo par de arquivos de teste
  com o mesmo nome em diretórios diferentes depende dessa opção; sem ela o pytest 9 para na
  coleta com "import file mismatch".
- **`_EXCLUSIVOS` compara o conjunto exato de importadores:** adicionar um módulo que importe
  FastAPI/uvicorn/pydantic/sqlite3/lxml/signxml/cryptography fora da lista quebra o teste — é
  intencional. Atualize a tabela só junto com a decisão de arquitetura.
- **Sensor lê o índice:** `tasks.md`, `progress.md` e `spec.md` (critérios globais) precisam
  estar `git add`-ed antes de `check --stage=pre-commit`; com 16/16 tasks, ACs pendentes no
  `spec.md` bloqueiam o commit.
- **Feature encerrada:** a próxima ação do harness não é `next`, e sim push + PR; `retro` só
  depois do merge.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino)
2. ~~`config.py` (Settings)~~ ✅ T02
3. ~~`core/ports.py` + `core/store.py`~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. ~~`core/rules.py` (regras E####)~~ ✅ T05
6. ~~`core/nfse.py` (builder NFS-e)~~ ✅ T06
7. ~~`core/eventos.py` (builder eventos)~~ ✅ T07
8. ~~`data/*.json`~~ ✅ T08
9. ~~`core/use_cases.py`~~ ✅ T09
10. ~~`api/models.py`~~ ✅ T10
11. ~~`api/deps.py`~~ ✅ T11
12. ~~`api/sefin.py`~~ ✅ T12
13. ~~`api/adn.py` (router ADN)~~ ✅ T13
14. ~~`api/parametrizacao.py` (router read-only)~~ ✅ T14
15. ~~`app.py` + `__main__.py` (composition root + CLI)~~ ✅ T15
16. ~~Boundary de importação + verificação final~~ ✅ T16
