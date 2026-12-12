# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 12/16 tasks completed (T01–T12 + refino)
- **Last Commit:** T12 — `api/sefin.py` (router Sefin com as 6 operações e o instante único por
  requisição), `api/models.py` (+`CodigoEventoDeRotaPath`) e
  `tests/integration/api/test_sefin.py` (33 casos, SQLite/XSD/certificados reais)

## Immediate Next Step
`T13 - Router ADN (distribuição)` — `src/nfse_sandbox/api/adn.py` e
`tests/integration/api/test_adn.py`. Reaproveite a forma de trabalho fixada em T12:

- `DependenciasAdn` frozen com `DependenciasConsulta`, a `EstrategiaDeAtor`, `relogio` e
  `versao_aplicativo`; **reconstrua o handler por requisição** com
  `replace(deps.consulta, operacao=replace(deps.consulta.operacao, agora=agora))` — é o único
  jeito de o mesmo instante alimentar as regras e `BaseResposta` (o `Operacao` é frozen).
- `GET /contribuintes/DFe/{NSU}` → `DistribuirDFe(ConsultaDeDFe(...))` e
  `GET /contribuintes/NFSe/{ChaveAcesso}/Eventos` → `DistribuirPorChave(ConsultaPorChave(...))`;
  corpos por `models.resposta_de_distribuicao_por_nsu` / `..._por_chave`.
- Erros: `traduzir_erro` cobre todos os `E22xx`/`E999` do ADN (contexto `ContextoErro.ADN`).
  `NsuDistribuicaoInvalido` (NSU negativo/não-inteiro) **não tem código**: valide como 400 sem
  `E####`? Não há `MotivoSemCodigo` para ADN (`resposta_sem_codigo` recusa o contexto) — decida
  com o contrato antes de responder; a rota declara `integer int64` e o 400 do ADN é sempre por
  `E####`. Se a validação de forma for da borda, o 422 do FastAPI é o caminho declarado pelo
  OpenAPI, mas o corpo não é `LoteDistribuicao...` (ver *Critical Context*).
- TestClient: mesmo middleware ASGI de `tests/integration/api/test_sefin.py` (`client_cert` no
  escopo), conexão `sqlite3.connect(..., check_same_thread=False)` porque o handler síncrono roda
  no threadpool do Starlette (ver *Critical Context*).
- Cuidado com a nota herdada do T09/T11: `por_inscricao` compara a inscrição persistida (14
  posições via `zfill`) com `Ator.documento` (11 para CPF). Em T13, **não normalize na borda**:
  decida no core se a inscrição é sempre 14 ou se a comparação é por `zfill`.

## Changes in This Cycle (T12 — router Sefin)
- **`src/nfse_sandbox/api/sefin.py` (novo, ~360 linhas):** `DependenciasSefin` (frozen: os três
  `Dependencias*` do core, a `EstrategiaDeAtor`, o `relogio` e a versão do aplicativo) e
  `criar_router(deps) -> APIRouter` com as **seis** operações em caminhos relativos (`/nfse`,
  `/nfse/{chaveAcesso}`, `/dps/{id}` GET/HEAD, `/nfse/{chaveAcesso}/eventos`,
  `/nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`) — a dupla montagem
  `/SefinNacional` + `/API/SefinNacional` fica no root.
- **Instante único por requisição:** cada handler reconstrói o caso de uso com
  `replace(deps.X, operacao=replace(deps.X.operacao, agora=deps.relogio()))`; o mesmo `agora`
  entra em `Operacao` (regras `E0008`/`E0015`) e no `BaseResposta` (`dataHoraProcessamento`).
  Sem `Depends` para o ator: a credencial é montada no corpo do handler, dentro do `try`, e
  `AtorNaoIdentificado` cai no mesmo `traduzir_erro` (`E1209`).
- **Tradução única com interceptações só para status sem código:** `_erro_de_consulta_nfse`,
  `_erro_de_dps`, `_erro_de_evento` e `_erro_de_evento_escrita` mapeiam `ChaveDeRotaInvalida`,
  `ChaveDivergente`, `IdDpsInvalido`, `AcessoDeTerceiro` e `PedidoForaDaRota` para
  `errors.resposta_sem_codigo`; todo o resto (incluindo `AtorNaoIdentificado`) vai para
  `traduzir_erro`. Nenhum `E####` é forjado.
- **`api/models.py` (3 linhas + import):** `CodigoEventoDeRotaPath =
  Annotated[CodigoEventoDeRota, BeforeValidator(int)]`. O `Literal[int]` do pydantic **não
  converte** o texto do path (`"101101"` ≠ `101101`); sem o `BeforeValidator` o FastAPI respondia
  422 para um `tipoEvento` válido. O alias novo não entra na varredura `get_origin(...) is Literal`
  de `test_models.py` (origem `Annotated`).
- **`tests/integration/api/test_sefin.py` (33 casos, novo):** monta a borda como o T15 fará —
  SQLite temporário (`check_same_thread=False`, ver *Critical Context*), `ValidadoresXml` dos
  pacotes oficiais, certificados sintéticos (CA + e-CNPJ do emitente e de terceiro),
  codec/assinatura/regras/use cases reais e middleware ASGI que escreve `client_cert` no escopo.
  Cobre: 201 com `nfseXmlGZipB64` validando no XSD e DV da chave; persistência/NSU sobrevivendo a
  reabrir o banco; as duas bases; `E0006` (e nada persistido), `E1225`, `E1226`, `E1235`,
  `E0717`, `E0714`, `E0014` (sem novo NSU), `E1209` (403 emitir / 401 consultar e evento);
  `consultar_nfse` 200/400/404/403; `consultar_dps` 200/400/404; `HEAD` 200/404 **sem corpo**;
  `registrar_evento` 201 + `consultar_evento` 200; `E1831`, `E0812`, `E0714` de evento, `E0822`
  (relógio adiantado) e `E0823` (limite parametrizado); `PedidoForaDaRota` 422; chave divergente
  400 no POST e 404 na consulta; acesso de terceiro (403/401/404) e tipo de evento inválido 422.
- **Verificação:** `uv run pytest -q` → **906 passed** (era 873; +33 em 2,8 s); `ruff check` e
  `ty check` limpos; `ruff format` só nos dois arquivos novos (`models.py` já estava formatado).

## Critical Context
- **`sqlite3.connect` do `store.conectar` é `check_same_thread=True`.** O handler `def` do
  FastAPI roda no threadpool do Starlette, então o teste abre a conexão com
  `check_same_thread=False` (schema real via `store.criar_esquema`). **T15 tem de resolver isso na
  composição** — ou o `conectar` ganha a flag, ou cada requisição abre/fecha a conexão; do jeito
  atual, o servidor real estouraria `ProgrammingError` no primeiro request.
- **`Literal[int]` não vale como path param.** Path chega como `str` e o pydantic compara valor
  sem converter; o `BeforeValidator(int)` em `CodigoEventoDeRotaPath` é o que faz `"101101"` virar
  `101101` antes do enum. Qualquer novo enum numérico de rota precisa do mesmo tratamento.
- **422 do `consultar_evento` sai no formato do FastAPI (`{"detail": [...]}`), não no
  `ResponseErro` do contrato.** T15 deve instalar um handler de `RequestValidationError` que monte
  `ResponseErro`/`errors.py`; o mesmo vale para 422 de corpo ausente nas rotas POST (status que o
  contrato de emissão nem declara).
- **`LeiauteEmissaoNaoSuportado` (DPS 1.02) cai em 500 sem código** — `traduzir_erro` não tem
  entrada e o design §1.9 pede 422/400 descritivo. Corrigir exige um `MotivoSemCodigo` novo
  (T01/errors.py) e teste; ficou fora do escopo de arquivos de T12 — registrar no retrô/T15.
- **Status sem código por operação, não só por contexto:** `errors._STATUS_DECLARADOS` é por
  contexto (CONSULTA = 400/401/403/404; EVENTO = 400/401/404/422). O router escolheu o status
  **declarado pela operação**: terceiro no `DPS_Get` → 404 (`DPS_NAO_GERADA`, a operação não
  declara 403); chave malformada no `Eventos_Get` → 422 (`REGRA_DE_NEGOCIO_EVENTO`, não há 400 ali);
  `PedidoForaDaRota` no POST → 422 (nota T09, ainda que `Eventos_Post` declare só 400/401).
  `CHAVE_FORA_DO_PADRAO` fica no POST (400 declarado).
- **`ConsultarDps` não está no `__all__` de `use_cases.py`** (o `from ... import *` o esconde): o
  router importa pelo nome explícito. Corrigir o `__all__` é um `chore` de uma linha, não deste
  ciclo.
- **O ator não é consumido pela emissão** (nota T09): o teste de terceiro emite normalmente e só
  falha na consulta/evento — não invente regra "transmissor ≠ emitente" em T13.
- **A chave gerada usa o `Cód.Num.` do `_gerador_de_codigo(sequencia)` do teste**, alinhado ao NSU
  recém-alocado (`SequenciaNsuSqlite.nsu_atual`). T15 precisa do mesmo alinhamento (a lacuna de DV
  é por número), e não pode chamar o gerador em `__post_init__`.
- **O `HEAD` exige certificado** (mTLS do contrato), embora `Dps_Head` não declare 401: sem
  certificado a rota responde `E1209` 401 — decisão de §1.8, documentada no teste.
- **`_conferir_rejeicao` exige `complemento` não vazio:** toda rejeição catalogada em `errors.py`
  carrega o texto levantado pelo core; um `codigo` sem complemento é sinal de tradução errada.
- **ruff/ty:** `PLR0913`/`PLR0915` valem para `api/` (não há per-file ignore). O caminho do evento
  usa `Depends` **só** para agrupar 3 path params em um objeto (o ator e a tradução continuam no
  corpo); os handlers foram separados em funções `_registrar_*` para `criar_router` caber em
  C901/PLR0915.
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
13. `api/adn.py` (router ADN) ← **próximo (T13)**
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
