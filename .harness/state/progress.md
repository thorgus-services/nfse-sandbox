# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 17/17 tasks completed (T01–T17) — riscos do PR #9 fechados
- **Last Commit:** T17 — fechamento dos riscos conhecidos do PR #9: ator de consultas no
  `--no-mtls`, descrições residuais do contrato e `ruff format` no repositório inteiro.

## Immediate Next Step
Todos os 17 tasks estão `- [x]` e os 11 critérios globais do `spec.md` foram marcados.
A feature está completa e o PR está aberto para revisão:

1. **PR #9** — https://github.com/thorgus-services/nfse-sandbox/pull/9 (`feat/005-api` → `main`).
2. Após o merge, rodar **`retro`** para destilar lições e resetar o estado ativo.

## Style Chore (T17, antes do merge)
- `uv run ruff format` aplicado ao repositório inteiro: os 6 arquivos pré-existentes da 004
  (`signature.py`, `xsd.py`, `__init__.py`×2, `tests/integration/core/test_signature.py`,
  `tests/unit/test_package.py`) foram incluídos, e `ruff format --check src tests` agora passa
  sem pendências. Mudança puramente cosmética, sem alteração de comportamento.

## Changes in This Cycle (T17 — riscos conhecidos)
- **`api/deps.py` + `app.py`:** `AtorDaDps` ganhou o fallback `emissor: Ator | None`; no
  `--no-mtls` o composition root passa o titular de `emitente.crt`, então consultas GET/HEAD e a
  distribuição ADN deixam de responder 401/403 por falta de ator.
- **`tests/unit/api/test_deps.py` e `tests/integration/test_app.py`:** cobrem o fallback (com e
  sem payload), o GET de NFS-e, o HEAD de DPS e a distribuição por NSU no modo de desenvolvimento.
- **`docs/nfse-nacional-simulador.openapi.yaml`:** `E1235` e os schemas `DPS/pedRegEvento`
  passam a citar 1.01 **ou** 1.02 conforme `@versao`; `NFSe/evento` deixam claro que a geração é
  1.01 (sem prometer emissão 1.02).
- **`specs/005-api/spec.md` + `design.md`:** §1.8 documenta o fallback das consultas sem corpo.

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
