# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 15/16 tasks completed (T01–T15)
- **Last Commit:** T15 — `app.py` (composition root único), `__main__.py` (CLI + uvicorn),
  `tls.py` (protocolo que publica `client_cert` no escopo ASGI),
  `tests/integration/test_app.py` (10 casos) e o fechamento das duas lacunas de borda
  (422 do FastAPI e `LeiauteEmissaoNaoSuportado`).

## Immediate Next Step
`T16 - Boundary de importação revalidado + verificação final` —
`tests/unit/core/test_import_boundary.py` (estender) + `tests/unit/api/test_import_boundary.py`.
O teste de boundary existente já foi ajustado no T15 só para aceitar os novos módulos-raiz
(`app`, `__main__`, `tls`) na whitelist; falta a parte de T16:

- Estender as regras: `api → core` unidirecional, `core/` sem `api`/FastAPI/pydantic,
  `apps` puros, `sqlite3` só em `core/store.py`, `lxml` só em `core/xsd.py`, `signxml` só em
  `core/signature.py`, `cryptography` só em `certs/`, pydantic só em `api/models.py`. Acrescentar
  `uvicorn` como dependência exclusiva de `tls.py` + `__main__.py` (`app.py` importa FastAPI, não
  uvicorn) e garantir que `app.py`/`__main__.py` não sejam importados pelo `core`.
- Criar `tests/unit/api/test_import_boundary.py` (o T16 lista o arquivo como novo).
- Verificação final: `uv run task lint`, `uv run task typecheck`, `uv run task test` e
  `node .harness/cli.mjs check --stage=pre-push`; depois marcar os critérios globais do
  `spec.md` e abrir o PR (a feature fica 16/16).

## Changes in This Cycle (T15 — composition root + CLI + mTLS real)
- **`src/nfse_sandbox/app.py` (novo, ~520 linhas):** `create_app(settings)` é o único ponto que
  instancia infraestrutura. Abre o SQLite com `store.conectar(..., mesma_thread=False)`, cria o
  esquema, carrega `carregar_validadores`, `carregar_parametrizacao()` + `municipios.json`/
  `servicos.json`, lê o material de assinatura do `certs_dir`, monta `Resposta`/`Regras`/
  `Operacao`, os repositórios e injeta `DependenciasSefin`/`DependenciasAdn`/
  `DependenciasParametrizacao`. Monta o router Sefin em `/SefinNacional` **e**
  `/API/SefinNacional`, o ADN em `/contribuintes` e a parametrização em `/parametrizacao`.
  O lifespan fecha a conexão. O `Cód.Num.` vem de um contador (`count()`), pois o core agora
  repete a chamada até o DV ser computável.
- **`src/nfse_sandbox/__main__.py` (novo):** CLI `--port --db --reset --no-mtls --certs-dir`;
  cria o diretório do banco, `apagar_banco` remove `.db`/`-wal`/`-shm`, `settings_da_cli` monta
  `Settings` (XSDs em `docs/official/xsd/1.01|1.02` a partir da raiz do repo) e
  `opcoes_do_servidor` devolve HTTP puro ou HTTPS com `ssl_cert_reqs=ssl.CERT_OPTIONAL`,
  `servidor.crt`/`servidor.key`, `ca.crt` quando existe e `http="nfse_sandbox.tls:..."`.
- **`src/nfse_sandbox/tls.py` (novo):** `H11ProtocolComCertificado` captura o certificado em
  `connection_made` (`getpeercert(binary_form=True)` → PEM) e injeta `scope["client_cert"]`
  envolvendo o app em `handle_events`. Sem isso o uvicorn 0.56.0 autentica o cliente mas apaga
  o par da conexão, e `api/deps` responderia `E1209`/`E2210` em toda chamada mTLS.
- **`core/use_cases.py` (`_corpo_da_chave`):** tenta até 32 `Cód.Num.` da borda e só devolve o
  corpo quando `ids.calcular_dv` não cai na lacuna oficial (resto 0/1/10). A entropia continua
  na borda; o core não sorteia. Sem isso o contador do root falharia ~3/11 das emissões com
  `LacunaDvNaoDocumentada`.
- **`core/store.py`:** `conectar(caminho, *, mesma_thread=True)`; o root usa `False` porque os
  handlers síncronos rodam no threadpool do Starlette.
- **`errors.py` + `api/sefin.py` + `api/models.py` (testes):** novos `MotivoSemCodigo`
  `EMISSAO_INVALIDA`, `EVENTO_POST_INVALIDO` e `LEIAUTE_NAO_SUPORTADO` (textos oficiais do
  swagger Sefin). `_erro_de_emissao` traduz `LeiauteEmissaoNaoSuportado` em 400 sem código
  (antes caía em 500). O handler global de `RequestValidationError` do `app.py` monta o corpo
  do contrato: ADN → `E999`, parâmetros de parametrização → `{"mensagem": ...}`, Sefin →
  `erros[]`/`erro` pelo contexto da rota (POST emissão 400, evento POST 400, evento GET 422).
- **`tests/integration/test_app.py` (10 casos):** rotas das três bases, emissão mTLS 201 com
  estado sobrevivendo a reabrir o banco, ausência de certificado (403 `E1209`), `--no-mtls`
  emitindo com ator da DPS e registrando evento com ator do pedido, validação global nos três
  shapes, leiaute 1.02 → 400 sem código, `--reset`, opções `OPTIONAL`, PEM do transporte e
  material de assinatura ausente. `tests/unit/core/test_use_cases.py` ganhou o caso do retry.
- **Verificação:** `uv run pytest -q` → **960 passed**; `ruff check`/`ty check` limpos. Smoke
  real com uvicorn: sem certificado → 200/403 `E1209`/400 `E2210` em JSON (sem falha de
  handshake); com certificado → 201 na emissão e 200 na distribuição ADN.

## Critical Context
- **Convenção do `certs_dir` (T15):** `emitente.crt`/`emitente.key` assinam os documentos
  gerados; `servidor.crt`/`servidor.key` fazem o handshake; `ca.crt` é o bundle de verificação
  do cliente quando existe. O `create_app` falha com `ConfiguracaoInvalida` se o par do
  emitente não existir — mesmo em `--no-mtls` (o simulador sempre assina).
- **O 422 cru do FastAPI não existe mais na API montada:** o handler global devolve 400 (não
  422) para corpo/path inválidos, porque o contrato declara 400 nas operações afetadas; o único
  422 preservado é o GET de evento (`REGRA_DE_NEGOCIO_EVENTO`). Parametrização devolve
  `{"mensagem": "Requisição inválida."}` — os seis schemas permitem `mensagem`.
- **`_titular_do_payload` (no-mtls) escolhe pelo elemento raiz:** `pedRegEvento` → autor do
  pedido; qualquer outra raiz → emitente da DPS. Consultas sem corpo continuam exigindo
  certificado (401 `E1209`) nesse modo — limitação esperada do `--no-mtls`.
- **Ficha do emitente é sintética:** nome `Emitente {documento}`, endereço fixo
  (`Rua do Simulador, 100, Centro`, CEP `01001000`) e UF derivada dos dois primeiros dígitos do
  código IBGE. `data/` fornece só município, descrição do serviço e tipo de benefício.
- **`TAMANHO_MAXIMO_DO_LOTE = 50`** é escolha do simulador (nem contrato nem swagger fixam).
- **`_MODULOS_RAIZ` do boundary já aceita `app`/`__main__`/`tls`;** o T16 ainda precisa criar as
  regras de dependência exclusiva (`uvicorn`, FastAPI só na borda) e o teste de `api/`.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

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
16. Boundary de importação + verificação final ← **próximo (T16)**
