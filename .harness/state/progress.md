# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 13/16 tasks completed (T01–T13 + refino)
- **Last Commit:** T13 — `api/adn.py` (router ADN com as 2 operações sob `/contribuintes`),
  `api/models.py` (+`ConsultaDistribuicaoNSU`) e `tests/integration/api/test_adn.py` (12 casos,
  SQLite/XSD/certificados reais)

## Immediate Next Step
`T14 - Router de parametrização (read-only)` — `src/nfse_sandbox/api/parametrizacao.py` e
`tests/integration/api/test_parametrizacao.py`. Forma de trabalho fixada nos T12/T13:

- Os 6 endpoints sob `/parametrizacao/` (`convenio`, `aliquota`, `historicoaliquotas`,
  `regimes_especiais`, `retencoes`, `beneficio`) **não têm `E####`**: o contrato declara só
  200/400/404 e cada schema é um `ResultadoConsulta*` com `mensagem` para os status negativos
  (`_Contrato` já modelado em `models.py`, com o casing misto de `Aliquota`). Nada de
  `resposta_sem_codigo` (é Sefin-only) nem de `traduzir_erro` (é catálogo `E####`): a borda
  monta o `mensagem` a partir da validação dos parâmetros.
- Dados chegam **já carregados** pelo root (design §1.10); o router recebe um parâmetro-objeto
  frozen com as estruturas de `data/*.json` e não lê disco. Se o tipo das estruturas de `data/`
  ainda não existir, é o T14 que as define/carrega (verifique `docs/notas-implementacao.md` e
  os campos de `models.ResultadoConsulta*` antes de inventar shape).
- Cuidado com `PLR0913` (max-args 3): os handlers com `codigoMunicipio`+`codigoServico`+
  `competencia`+`numeroBeneficio` precisam do mesmo agrupamento de query/path do T13 — em T13
  um **modelo pydantic de query** (`models.ConsultaDistribuicaoNSU`) resolveu; se os path params
  forem 2, `Depends` agrupando funciona (ver `_rota_de_evento` no `sefin.py`).
- `beneficio` tem 4 params (município, serviço, competência, `numeroBeneficio`): confirme no
  contrato quais são path e quais são query antes de montar.
- TestClient: mesmo middleware `client_cert` e `check_same_thread=False` dos T12/T13 (o handler
  síncrono roda no threadpool do Starlette — *Critical Context*).

## Changes in This Cycle (T13 — router ADN)
- **`src/nfse_sandbox/api/adn.py` (novo, ~190 linhas):** `DependenciasAdn` frozen
  (`DependenciasConsulta`, `EstrategiaDeAtor`, `relogio`, `versao_aplicativo`) e `criar_router`
  devolvendo `APIRouter(prefix="/contribuintes")` — ao contrário do Sefin, não há dupla
  montagem, então o prefixo mora no router e o root inclui sem prefixo extra.
- **Instante único por requisição:** cada handler reconstrói o caso de uso com
  `replace(deps.consulta, operacao=replace(deps.consulta.operacao, agora=deps.relogio()))`;
  o mesmo `agora` entra em `BaseResposta` (`DataHoraProcessamento`). Sem `Depends` para o ator:
  a credencial é montada no corpo do handler, dentro do `try`.
- **Tradução única:** as duas operações chamam `errors.traduzir_erro` sem interceptação. O ADN
  não tem status sem código, então exceção sem `codigo`/fora do contexto ADN cai no fallback
  `E999` (400) — decisão do design §1.7, documentada no teste.
- **`api/models.py` (+17 linhas):** `ConsultaDistribuicaoNSU` (`cnpjConsulta`, `cpfConsulta`,
  `lote`) como modelo de **query params** (FastAPI 0.167 aceita `Annotated[Model, Query()]`;
  dataclass pura é recusada). Ele existe para o handler caber em `PLR0913` (request + NSU +
  modelo = 3 args) e publica os três params no OpenAPI.
- **`tests/integration/api/test_adn.py` (12 casos, novo):** mesma bancada do T12 (SQLite
  temporário com schema real, XSD 1.01/1.02, certificados sintéticos, use cases reais,
  middleware `client_cert`). Cobre: lote de `DFe/0` com NFS-e (NSU 1) + evento (NSU 2) em ordem,
  `ArquivoXml` decodificando e validando no XSD, `DataHoraGeracao` da nota = `dhEmi` e nula no
  evento; `NSU` exclusivo (`/DFe/1` devolve só o evento) e `lote=false` (um documento); NSU
  monotônico 1→2→3 entre reinícios do banco (DPS 200 como segundo NSU); `CnpjBase` com
  certificado de filial (mesma base) lendo a inscrição da matriz e a inscrição da filial vazia
  devolvendo `E2220`; `distribuir_eventos_por_chave` com nota+evento e sem `TipoConsulta`;
  `E2210` nas duas rotas, `E2244`/`E2243`/`E2245` de autorização, `E2230`, `E2220`, `E2240`,
  `E2241` e o fallback `E999` para NSU negativo e chave fora do padrão.
- **`tests/unit/api/test_models.py` (+1 linha):** o modelo de query entra em `_SHAPES` (o teste
  `test_toda_classe_de_schema_esta_na_tabela_de_nomes` exige que todo `BaseModel` público esteja
  na tabela de conferência de casing).
- **Verificação:** `uv run pytest -q` → **919 passed** (era 906; +12 ADN +1 caso de casing);
  `ruff check`/`ty check` limpos; `ruff format` só nos arquivos novos (`models.py` já estava).

## Critical Context
- **ADN não tem status sem código.** Exceção sem `codigo` (`NsuDistribuicaoInvalido`) ou com
  código só da Sefin (`ChaveDeRotaInvalida`, `ChaveDivergente`/`E1263`) vira `E999` 400 via
  `_resposta_interna` — é o fallback declarado do design §1.7, não um código forjado. NSU **não
  inteiro** (ex.: `/DFe/abc`) continua saindo no 422 do FastAPI (`{"detail": [...]}`), a mesma
  lacuna de corpo de erro que o T15 tem de fechar com um handler de `RequestValidationError`.
- **`consulta por CPF não enxerga os próprios documentos` (lacuna herdada).** A inscrição
  persistida é `documento.zfill(14)`; `rules.autorizar_distribuicao` devolve `ator.documento`
  cru (11 posições quando CPF). `nsu_atual`/`por_inscricao` comparam strings, então um ator CPF
  recebe `E2220` para documentos que emitiu. T13 **não** normalizou na borda (a decisão é do
  core: ou `Ator` expõe a inscrição de 14 posições, ou os ports comparam por `zfill`). Registrar
  no retrô/T16.
- **`E2246`/`E2247` só existem no catálogo.** `rules.py` documenta que nenhuma fonte define o
  algoritmo de DV de CNPJ/CPF da consulta; o core compara a forma e levanta `E2243`/`E2245`.
  O router traduz os dois códigos se algum dia forem levantados, mas os testes de integração só
  alcançam `E2243`/`E2244`/`E2245`.
- **A assinatura da DPS confere o documento inteiro** (`signature._validar_emitente`): um
  certificado da matriz não assina DPS de filial da mesma base (`AssinanteDivergente`). Por isso
  o teste de `CnpjBase` usa o certificado da filial para **consultar** a inscrição da matriz, e
  não para emitir.
- **Corpo de erro do ADN é sempre o shape de consulta.** `traduzir_erro` monta
  `LoteDistribuicaoNSUResponseConsulta` (com `TipoConsulta`) inclusive no 404 de
  `distribuir_eventos_por_chave`, cujo schema de erro é `LoteDistribuicaoNSUResponse` (sem o
  campo). O design §3.5 manda o shape de consulta para todo erro do ADN; o contrato não proíbe
  chave extra e seus exemplos apenas omitem `TipoConsulta`.
- **`Literal[int]` não vale como path param** (nota do T12): não há enum numérico nas rotas do
  ADN, mas qualquer enum novo de rota precisa de `BeforeValidator(int)`.
- **`check_same_thread=False` continua necessário** no teste: o handler síncrono roda no
  threadpool do Starlette; o T15 tem de resolver a conexão na composição.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.
- **ruff/ty:** modelo pydantic de query foi a solução para `PLR0913`; o prefixo do router mora em
  `criar_router`, então o root não repete a string.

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
14. `api/parametrizacao.py` (router read-only) ← **próximo (T14)**
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
