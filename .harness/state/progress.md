# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 2/16 tasks completed (T01 + refino, T02)
- **Last Commit:** T02 — `config.py` com `Settings` frozen e o padrão XMLDSig parametrizável

## Immediate Next Step
`T03 - Extensão mínima da persistência` — `core/ports.py` + `core/store.py`
(`RegistroNfse` ganha `inscricao`/`nsu`; `RegistroEvento` ganha `id` PK +
`num_seq_evento` + `nsu` por inscrição; novos `por_inscricao`/`por_tipo_seq`). Atualiza os
fakes/testes da 004 que o novo shape rasga.

## Changes in This Cycle (T02 — `config.py`)
- **`Settings` (frozen, fonte única):** campos e ordem do plano — `porta`, `db_path`,
  `certs_dir`, `xsd_dir_101`, `xsd_dir_102`, `modo_mtls`, `aceita_dps_sem_assinatura`,
  `versao_aplicativo` (default `simulador-1.0`, texto do exemplo do Contrato:71/85) e
  `dsig: ConfigXmlDsig` (default `CONFIG_DSIG_DPS`). Nenhum default lido de ambiente ou
  arquivo: `__main__.py`/`create_app` passam tudo explicitamente.
- **Invariantes em `__post_init__` (só valores):** `porta` inteira (rejeita `bool`) entre
  `PORTA_MINIMA`=1 e `PORTA_MAXIMA`=65535; flags estritamente `bool`; `db_path` precisa
  nomear arquivo e ser absoluto; os três diretórios precisam ser `Path` absolutos;
  `xsd_dir_101 != xsd_dir_102` (pacote duplo validaria leiaute errado em silêncio);
  `versao_aplicativo` não vazia; `dsig` tem de ser `ConfigXmlDsig`.
- **`ConfiguracaoInvalida(ValueError)` carrega `campo` + `motivo`.** Deliberadamente **sem**
  atributo `codigo`: falha de configuração não pertence ao catálogo `E####` (que responde a
  requisição) e `errors.py` não pode ver código forjado.
- **Sem constantes de algoritmo hardcoded no core:** `CONFIG_DSIG_DPS` fixa RSA-SHA256 +
  SHA256 + C14N 1.1 + transform enveloped, `atributo_id="Id"`,
  `caminho_emitente=("infDPS","prest","CNPJ")`. A validação dos URIs continua sendo do
  `ConfigXmlDsig` (dono do tipo) — nenhum `Settings` consegue carregar URI recusada.
- **`exigir_recursos()` separa existência de valor:** `__post_init__` não toca disco (a
  critério "não lê ambiente/arquivo na construção"), então `create_app` **precisa** chamá-la
  antes de abrir SQLite/uvicorn: cobra `certs_dir`, `xsd_dir_101`, `xsd_dir_102` como
  diretórios existentes, que `db_path` não seja diretório e que seu pai exista.
- **Arquivos:** `src/nfse_sandbox/config.py` (novo), `tests/unit/test_config.py` (48 testes,
  0.10s), `specs/005-api/tasks.md` (T02 marcado).
- **Verificação:** `uv run pytest tests/unit/test_config.py -q` → **48 passed**;
  `uv run pytest -q` → **247 passed**; `ruff check src tests` + `ruff format` limpos;
  `ty check src tests` limpo; boundary de importação da 004 continua verde.

## Critical Context
- **`config.py → core/signature.py` é aresta nova e intencional:** o `Settings` reusa o tipo
  `ConfigXmlDsig` em vez de duplicar a lista de URIs. O sentido proibido (`core → config`)
  não existe, e `signxml` continua importado só em `core/signature.py` — o teste de boundary
  (`_EXCLUSIVOS`) continua verde porque `config.py` importa o módulo, não a biblioteca.
- **O default do `dsig` é o da DPS recebida.** `verificar` usa `caminho_emitente` (varia por
  documento: `infDPS`/`infEvento`); `assinar` usa `assinatura_uri`/`digest_uri`/
  `canonicalizacao_uri`/`atributo_id`. T09/T15 derivam as variantes com
  `dataclasses.replace` — não adicionar mais um `ConfigXmlDsig` ao `Settings`.
- **`VersaoAplicativo` tem dois exemplos no contrato:** Sefin `simulador-1.0` (Contrato:71/85)
  e ADN `1.0.0.0` (`adn-contribuinte.json`, schema `type: string, nullable` sem pattern). Um
  único valor configurável atende os dois; nenhuma regex oficial restringe o formato.
- **Caminhos absolutos são exigidos** justamente porque o CLI roda de qualquer cwd
  (`docs/official/xsd/...` relativo só funcionaria a partir da raiz do repositório).
  `__main__.py` (T15) deve resolver com `Path(...).resolve()` antes de construir.
- **T15 vai esbarrar no whitelist do boundary test:** `_MODULOS_RAIZ` só conhece
  `__init__`/`config`/`errors`; `app.py`, `__main__.py` e `api/` entram na extensão prevista
  em T16 — se a suíte quebrar ao criar esses arquivos, a causa é essa, não o layout.
- **39 códigos e a tabela código × contexto de T01 continuam em `errors.py`** (detalhe em
  `design.md` §3.5): `resposta_sem_codigo` cobre os status sem `E####` de `consultar_nfse`/
  `consultar_dps`/`verificar_dps`/`consultar_evento`; `distribuir_eventos_por_chave` só declara
  200/404 no contrato, então separar o contexto ADN/NSU do ADN/chave é o caminho se T13
  precisar distinguir.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. `core/ports.py` + `core/store.py` (persistência: NSU por inscrição + num_seq_evento)
   ← **próximo (T03)**
4. `core/codec.py` (`codificar`)
5. `core/rules.py` (regras E####)
6. `core/nfse.py` (builder NFS-e)
7. `core/eventos.py` (builder eventos)
8. `data/*.json` (datasets estáticos)
9. `core/use_cases.py` (orquestração CQS)
10. `api/models.py` (pydantic)
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
