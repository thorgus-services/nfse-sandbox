# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 10/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06, T07, T08, T09, T10)
- **Last Commit:** T10 — `api/models.py` (30 schemas pydantic + 15 aliases de enum + conversores
  DTO → corpo) , `api/__init__.py`, `tests/unit/api/test_models.py` (129 casos) e `errors.py`
  refactorado para ter **uma** autoridade de cabeçalho (`cabecalho_sefin`/`cabecalho_adn`/`formatar_instante`)

## Immediate Next Step
`T11 - Extração de ator do certificado` — `src/nfse_sandbox/api/deps.py` e
`tests/unit/api/test_deps.py`. Reusa `certs/inspect.inspecionar_titular`, que recebe **PEM** (`bytes`)
e já devolve `TitularCertificado(tipo="CNPJ"|"CPF", documento=...)` ou levanta
`CertificadoSemCnpjCpf` com `codigo = "E1209"` — **não** reimplemente o parse do OID
`2.16.76.1.3.3` (`OID_DOCUMENTO`). Na borda só falta: (a) ler o certificado do cliente do escopo
ASGI (`scope["client_cert"]`, PEM no uvicorn) e (b) decidir o que é ausência. Estratégias do
design §1.8: `AtorDoCertificado` (mTLS) e `AtorDaDps` (`--no-mtls`, ator = emitente da DPS).
Atenção aos códigos: Sefin sem CNPJ/CPF → `E1209` (403 emitir / 401 consultar/evento — já na
tabela de `errors.py`); ADN com cert ausente **ou** sem OID → `E2210` (400), nunca `E1209`
(`E1209` é exclusivo da Sefin). Ausência de certificado não é falha de handshake: o servidor sobe
com `ssl_cert_reqs=OPTIONAL` (T15), então a decisão é da borda. `Ator` já é o input dos handlers
(`use_cases.PedidoDeEmissao.ator`, `ConsultaDeDFe.ator`) — **não** invente regra de "transmissor ≠
emitente" na emissão: nenhuma linha do catálogo cobre isso (nota do ciclo T09). Valide a forma do
documento **só** onde o contrato tem código: `E2246`/`E2247` (DV do CNPJ/CPF consultado) ficaram
sem algoritmo no corpus — ver Critical Context.

## Changes in This Cycle (T10 — schemas pydantic do contrato)
- **`api/models.py` (novo, ~520 linhas):** espelho dos **43 schemas** do contrato — 30 shapes de
  objeto como classes (`NFSePostRequest`, `EventosPostRequest`, os 7 shapes Sefin de saída, os 4 do
  ADN e os 16 de parametrização) e 13 enums nomeados como aliases `Literal` (+ `AmbienteSefin` e
  `CodigoEventoDeRota`, que o contrato declara inline). Nenhum `Enum` próprio: vários `Tipo*` dizem
  "semântica não documentada", então dar nome a valor seria inventar regra.
- **Casing literal, sem camada de alias:** os campos são declarados com a grafia do contrato
  (`tipoAmbiente`, `idDps`/`idDPS`, `chaveAcesso`, `TipoConsulta`, `StatusProcessamento`, `LoteDFe`,
  `Erros`, `Aliquota.Aliq`/`Incidencia`/`DtIni`/`DtFim`, `permiteAproveitametoDeCreditos`,
  `tipoConvenioDeserializationSetter`). `model_dump()` já devolve o corpo exato — nada depende de
  `by_alias`, e o OpenAPI gerado publica os nomes oficiais.
- **Conferido contra as três fontes locais** (sem rede): `docs/nfse-nacional-simulador.openapi.yaml`
  e os swaggers oficiais `sefin-nacional.json` (Swagger 2.0, `definitions` — confirma `idDps` no
  sucesso × `idDPS` no erro, os `required` e o enum de 18 códigos), `adn-contribuinte.json`
  (confirma `nullable` campo a campo: `LoteDFe`/`Alertas`/`Erros`/`VersaoAplicativo`/`NSU`/
  `DataHoraGeracao`/`TipoEvento`/`Codigo|Descricao|Complemento` anuláveis; `StatusProcessamento`,
  `TipoAmbiente`, `DataHoraProcessamento`, `TipoConsulta`, `TipoDocumento` **não**) e
  `adn-parametros-municiapais.json` (casing misto e os erros de grafia oficiais).
- **Regra de nulidade seguida à risca:** onde o oficial declara `nullable: true`, o campo é
  `| None = None`; onde não declara, é obrigatório (`TipoAmbiente`, `StatusProcessamento`,
  `DataHoraProcessamento`, `chaveAcesso` do `DpsGetResponse`, `DtIni`, `dataInicioVigencia`,
  `habilitado`, `tipoBeneficio`, `tipoInscricao`, os 5 `Tipo*` do convênio).
- **Conversores DTO → corpo** (`resposta_de_emissao`, `resposta_de_evento`,
  `resposta_de_consulta_nfse`, `resposta_de_consulta_dps`, `resposta_de_distribuicao_por_nsu`,
  `resposta_de_distribuicao_por_chave` + `_corpo_do_lote`/`_linha_do_lote`): recebem os DTOs frozen
  de `core/use_cases.py` e o `errors.BaseResposta` da requisição, montam o corpo como dicionário e
  passam por `model_validate` — o pydantic valida os enums do contrato em runtime sem o `ty`
  reclamar de `str → Literal` (a alternativa seria `cast` em cada campo).
- **`errors.py` (refactor de 3 linhas de comportamento zero):** `_cabecalho_sefin` → público
  `cabecalho_sefin`, novo `cabecalho_adn` extraído de `_corpo_lote`, e `formatar_instante` como única
  autoridade de render de instante (`timespec="seconds"`). É o que cumpre o "não duplique o cabeçalho"
  do ciclo anterior: sucesso e erro saem com o mesmo cabeçalho pela mesma função.
- **`tests/unit/api/test_models.py` (129 casos):** tabela `_SHAPES` com o conjunto de chaves literal
  de cada shape + `test_toda_classe_de_schema_esta_na_tabela_de_nomes` (schema novo não escapa) e o
  equivalente para os aliases de enum; 422 de entrada (vazio/número/lista/chave extra) e o oposto
  — envelope **não** validado na borda (`"isto nao e gzip"` entra, `E1225` é do core); enums
  rejeitados no **nível certo** (linha do lote × corpo do lote); conversores sobre DTOs reais
  (ordem de chave do 201, `idDps`×`idDPS` no JSON, `DataHoraGeracao` em segundos, `TipoEvento` nulo
  na NFSE, `TipoConsulta` ausente no corpo por chave); **convergência `errors.py` ↔ `models.py`** —
  todo par código×contexto dos 39 e todo `MotivoSemCodigo` validam no schema correspondente, com
  nenhum `null` em corpo Sefin e `codigo` ausente nos status sem código; boundary (pydantic só em
  `api/models.py`, `core/` não importa `api`).
- **Verificação:** `uv run pytest -q` → **830 passed** (era 701; +129); `ruff check src tests scripts`
  limpo; `ty check src tests scripts` limpo; `ruff format` aplicado **só** nos arquivos novos
  (`errors.py` tem dívida de format preexistente e não foi tocado).

## Critical Context
- **Pydantic resolve anotação no namespace da classe:** um campo chamado `TipoEvento`/`TipoAmbiente`
  ofusca o alias de módulo de mesmo nome e a string `'TipoEvento | None'` vira `None | None`
  (`TypeError` na importação). Os aliases internos `_EventoAdn`/`_AmbienteAdn` existem por isso —
  ao adicionar campo com nome de enum, use o apelido, não o nome público.
- **Nenhuma regex de rota em `api/models.py`** (correção explícita da nota do ciclo T10): o contrato
  **não** declara `pattern` para `chaveAcesso`/`id`/`NSU`, e a rejeição dessas formas é **400/404
  traduzida por `errors.py`** — validá-las com pydantic trocaria por 422 e contradiria
  `MotivoSemCodigo.CHAVE_FORA_DO_PADRAO`/`ID_DPS_INVALIDO`. A forma já é conferida no core
  (`use_cases._chave_de_rota` → `ChaveDeRotaInvalida`, `ids.IdDps`). Onde o contrato **declara**
  enum e 422 (`consultar_evento.tipoEvento`), a validação é de schema e vive aqui
  (`CodigoEventoDeRota`).
- **422 só existe onde o contrato o prevê** — hoje apenas `consultar_evento` (`_STATUS_DECLARADOS`
  de `errors.py`: EMISSAO 400/403/500, CONSULTA 400/401/403/404, EVENTO 400/401/404/422, ADN
  400/404). As rotas de parametrização declaram **200/400/404**: por isso `competencia_permitida`
  é um **predicado** (`bool`) para o router responder 400, **não** um tipo de `Path` — se entrar
  como `Annotated[str, ...]` no parâmetro, o FastAPI responde 422 e fura o contrato (T14).
- **`format: byte` no JSON é string, nunca `bytes`:** campo `bytes` faz o pydantic **decodificar** o
  base64 e o core receberia o binário já descompactado/errado. `core/codec.decodificar` é o dono de
  base64+gzip (e de `E1225`/`E1226`/`E1228`/`E1229`).
- **O corpo do ADN preenche `null` onde o DTO não tem valor** (`Erros: null` no sucesso,
  `TipoEvento: null` na linha NFSE, `DataHoraGeracao: null` no evento — a tabela `evento` não
  persiste instante). É legal pelo oficial (`nullable: true`). Se T13 preferir omitir a chave, é
  decisão de rota (`response_model_exclude_none=True`), **não** de schema — e aí `Codigo`/
  `Descricao`/`Complemento` do shape de erro deixariam de existir, o que o swagger oficial admite
  mas os exemplos do contrato mostram presente. Decida uma vez em T13.
- **`DpsGetResponse.chaveAcesso` é obrigatório:** DPS conhecida **sem** chave (`DtoDpsConsultada.
  chave is None`) não tem corpo possível → a rota responde 404 (`MotivoSemCodigo.DPS_NAO_GERADA`)
  **antes** de chamar `resposta_de_consulta_dps`; deixar passar levanta `ValidationError` (500).
- **Um único `agora` por requisição:** o cabeçalho vem de `BaseResposta.agora`; o `processado_em`
  dos DTOs é o carimbo do documento (`dhProc`). T15 tem de injetar **o mesmo instante** em
  `Operacao.agora` e no `BaseResposta` do request, senão sucesso e erro da mesma chamada divergem.
- **`resposta_de_evento` serve duas rotas:** o contrato reusa `EventosPostResponseSucesso` para o
  201 de `registrar_evento` **e** o 200 de `consultar_evento` — o corpo não tem NSU/chave/seq, só o
  envelope (os identificadores já estão na rota e no XML).
- **`evento_substituicao` do `DtoNfseEmitida` não tem campo no 201:** o contrato anuncia só a NFS-e
  gerada; o `105102` da DPS com `subst` aparece depois na distribuição do ADN. Não acrescente chave
  ao corpo "porque o DTO tem".
- **Classe `MensagemProcessamentoAdn`:** o swagger oficial chama esse schema `MensagemProcessamento`
  (colidindo com o da Sefin); o contrato local o renomeou e `models.py` acompanha o contrato local,
  citando o nome oficial no docstring.
- **A lacuna do DV alcança a ordem do teste e do runtime (T09, ainda válida):** `ids.calcular_dv`
  levanta `LacunaDvNaoDocumentada` para resto 0/1/10 → T15 precisa de um `Cód.Num.` de 9 dígitos
  **novo a cada emissão**; em teste, o gerador conhece o NSU (`_gerador_de_codigo(banco)`) ou varre
  até `Chave.build` aceitar.
- **Não chame `codigo_numerico_da_chave()` em `__post_init__` (T09):** consumir um código na
  validação desloca o DV do NSU seguinte.
- **Contexto decide o código (T09, para T12):** nos contextos `CONSULTA`/`EVENTO`, exceções com
  código não declarado caem em **500** — T12 traduz explicitamente por `resposta_sem_codigo`:
  `IdDpsInvalido`→`ID_DPS_INVALIDO`, `ChaveDeRotaInvalida`→`CHAVE_FORA_DO_PADRAO`,
  `PedidoForaDaRota`→`REGRA_DE_NEGOCIO_EVENTO`, `AcessoDeTerceiro`→`CONSULTA_NAO_PERMITIDA` (403)
  ou `SEM_PERMISSAO_EVENTOS` (401), `ChaveDivergente` (E1263 em rota de consulta) →
  `CHAVE_NAO_ENCONTRADA` (404).
- **`E2246`/`E2247` (DV do CNPJ/CPF da consulta) seguem sem algoritmo:** o corpus não define esses
  DVs; a autorização compara forma/base (`rules._mesmo_contribuinte`) e a ausência está no
  docstring de `rules.py`. **Não complete de memória em T11/T13** — se fechar, cite
  a fonte.
- **`ruff check --fix` converte `setattr(o, "campo", v)` em atribuição** (B010), o que quebra o `ty`
  em modelo frozen/pydantic. Padrão do repo: nome do campo em **variável**.
- **`ruff format` não é gate do harness e o HEAD não é format-clean:** formate só os arquivos que o
  ciclo tocou; varredura geral merece um `chore:` próprio.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. ~~`core/rules.py` (regras E####)~~ ✅ T05
6. ~~`core/nfse.py` (builder NFS-e)~~ ✅ T06
7. ~~`core/eventos.py` (builder eventos)~~ ✅ T07
8. ~~`data/*.json` (datasets estáticos)~~ ✅ T08 (+ `tests/unit/data/test_carga.py`)
9. ~~`core/use_cases.py` (orquestração CQS)~~ ✅ T09 (+ autorização ADN, `Chave.municipio`,
   `exigir_leiaute_de_emissao`)
10. ~~`api/models.py` (pydantic)~~ ✅ T10 (+ `api/__init__.py`, cabeçalho único em `errors.py`)
11. `api/deps.py` (ator do certificado) ← **próximo (T11)**
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
