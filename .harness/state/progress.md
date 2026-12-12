# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 14/16 tasks completed (T01–T14 + refino)
- **Last Commit:** T14 — `api/parametrizacao.py` (dataset frozen + loader + 6 rotas read-only),
  `api/models.py` (`Beneficio.tipoReducaoBC` opcional) e
  `tests/integration/api/test_parametrizacao.py` (27 casos)

## Immediate Next Step
`T15 - Composition root e CLI` — `src/nfse_sandbox/app.py` + `src/nfse_sandbox/__main__.py` +
`tests/integration/test_app.py`. Pontos de partida deixados prontos:

- `parametrizacao.carregar_parametrizacao()` devolve `Parametrizacoes` (mapping congelado por
  município) com `ParametrizacaoDoMunicipio.cenario` (`prazo_cancelamento_dias`,
  `limite_valor_cancelamento` em `Decimal`) e `situacao_emissao_padrao...`; o root deve chamá-lo
  **uma vez** e injetar `parametrizacao.DependenciasParametrizacao` no router, além de montar
  `rules.ParametrizacaoMunicipal` a partir do mesmo objeto (conveniência `tipos_beneficio` =
  `{numero_beneficio: str(tipo_beneficio)}`).
- Router novo já sai com o prefixo `/parametrizacao` (root inclui **sem** prefixo extra). O Sefin
  continua sendo montado em `/SefinNacional` **e** `/API/SefinNacional`; o ADN já tem
  `/contribuintes` no próprio router.
- **Lacuna de 422 continua aberta:** `RequestValidationError` (body faltando, path não-inteiro
  como `/DFe/abc` ou `codigoMunicipio=abc`) ainda responde `{"detail": [...]}`; o T15 precisa do
  handler que monta o corpo do contrato via `errors.py` — inclui as rotas de parametrização.
- **`LeiauteEmissaoNaoSuportado` sem código** continua caindo em 500; o T15 deve criar
  `MotivoSemCodigo` (400/422 descritivo) em `errors.py`.
- `core/store.conectar` usa `check_same_thread=True`; a composição do T15 precisa abrir a conexão
  com `check_same_thread=False` ou por requisição (os testes de T12/T13/T14 abrem à mão).

## Changes in This Cycle (T14 — parametrização read-only)
- **`src/nfse_sandbox/api/parametrizacao.py` (novo, 796 linhas):** o dono do shape de
  `data/parametrizacao.json`. Dataclasses frozen (`Vigencia [inicio, fim)`, `Convenio`,
  `CenarioDeRegra`, `AliquotaParametrizada`, `RegimeEspecialParametrizado`,
  `RetencaoServicoParametrizado`, `RetencaoMunicipalParametrizada`,
  `ArtigoSextoParametrizado`, `RetencoesParametrizadas`, `BeneficioParametrizado`,
  `ParametrizacaoDoMunicipio`, `Parametrizacoes` com `MappingProxyType`). O loader
  `carregar_parametrizacao()` lê o recurso **uma vez** (root/T15); nenhum handler toca disco.
  As 6 rotas (`convenio`, `aliquota`, `historicoaliquotas`, `regimes_especiais`, `retencoes`,
  `beneficio`) validam `codigoMunicipio` (7 dígitos → 400, ausente do dataset → 404),
  `competencia` (`models.competencia_permitida` + `fromisoformat` → 400; sem fuso assume
  `-03:00`) e `numeroBeneficio` (14 dígitos → 400). Vigência é `[inicio, fim)`; consultas
  filtram histórico/serviços pela competência.
- **`api/models.py` (1 campo + docstring):** `Beneficio.tipoReducaoBC` passa a
  `TipoReducaoBaseDeCalculo | None = None`. Justificativa: o dataset só tem benefícios de
  isenção (1) e alíquota diferenciada (4), que não são redução de BC (`null`); nem o contrato do
  simulador nem o swagger oficial declaram `required` para o campo. A borda serializa com
  `model_dump(exclude_none=True)` — a chave fica **ausente** (nunca `null` num `$ref`).
- **`tests/integration/api/test_parametrizacao.py` (27 casos, novo):** dataset real carregado
  uma vez e injetado; cada corpo validado pelo schema pydantic (`extra="forbid"`). Cobre casing
  exato de `ParametrosConfiguracaoConvenio` (incluindo o erro `permiteAproveitametoDeCreditos`),
  o campo nulo omitido do município não aderente, alíquota vigente 2026 × encerrada 2024, data
  simples e date-time com/sem fuso, histórico em ordem, regime encerrado só em competência
  histórica, retenções do artigo 6º e municipais filtradas, benefício isenção/alíquota
  diferenciada/encerrado, e os 400/404 de forma e ausência; POST → 405.
- **Verificação:** `uv run pytest -q` → **946 passed** (era 919; +27); `ruff check`/`ty check`
  limpos; `ruff format` aplicado só em `parametrizacao.py` (o restante do repo não é
  format-clean — memória `ruff-format-nao-aplicado-ao-repo`).

## Critical Context
- **`exclude_none` é local a este router.** Os routers Sefin/ADN continuam emitindo `null` onde o
  contrato declara `nullable: true` (`DataHoraGeracao`, `mensagem`). A parametrização omite
  qualquer campo sem valor porque o contrato não declara `required` e `tipoReducaoBC` é `$ref`
  (não aceita `null`). Não copie `exclude_none` para os outros routers sem revisar o exemplo.
- **Competência: regex não basta.** `models.competencia_permitida` aceita mês/dia impossíveis
  (`2026-13-01`, `2026-02-30`); `_competencia` embrulha `fromisoformat` e traduz `ValueError`
  em 400 — sem isso a rota daria 500. Data sem fuso é interpretada em `-03:00` (fuso do leiaute
  e de todo o dataset).
- **`codigoServico` é busca exata.** O dataset só tem `c_trib_nac` de 6 dígitos; o «código
  completo do serviço» que o contrato cita como alternativa não tem formato documentado, então
  qualquer outro valor resulta em 404 — não invente validação de forma.
- **`codigoMunicipio` não-inteiro continua 422.** `/parametrizacao/abc/convenio` morre no pydantic
  do FastAPI (`{"detail": [...]}`); só o handler de `RequestValidationError` do T15 fecha isso.
  Um inteiro com 6/8 dígitos já é 400 do próprio router.
- **Município `3304557` é o 404 proposital:** está em `municipios.json` e fora de
  `parametrizacao.json` (T08). O loader devolve `None` para ele; não o adicione ao dataset.
- **`tipoReducaoBC` agora é opcional no modelo.** Não volte a torná-lo obrigatório sem dar valor
  ao dataset — a semântica dos valores 1|2 não está documentada em nenhuma fonte local.
- **Dataset é só leitura:** nenhum POST/write e nenhuma escrita de volta em `data/`; o loader não
  valida enums (isso é coberto por `tests/unit/data/test_carga.py`, T08).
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
15. `app.py` + `__main__.py` (composition root + CLI) ← **próximo (T15)**
16. Boundary de importação + verificação final
