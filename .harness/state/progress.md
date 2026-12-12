# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 11/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06, T07, T08, T09, T10, T11)
- **Last Commit:** T11 — `api/deps.py` (ator do certificado OID `2.16.76.1.3.3`, estratégias
  `AtorDoCertificado`/`AtorDaDps`, `AtorNaoIdentificado` com código por contexto) e
  `tests/unit/api/test_deps.py` (43 casos)

## Immediate Next Step
`T12 - Router Sefin` — `src/nfse_sandbox/api/sefin.py` e `tests/integration/api/test_sefin.py`.
As 6 operações com caminhos exatos (`POST /nfse`, `GET /nfse/{chaveAcesso}`, `GET /dps/{id}`,
`HEAD /dps/{id}` sem corpo, `POST /nfse/{chaveAcesso}/eventos`,
`GET /nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`), montadas em `/SefinNacional` **e**
`/API/SefinNacional`. Forma de trabalho já decidida pelos ciclos anteriores:

- Corpo → `api/models.py` (`NFSePostRequest`/`EventosPostRequest`), **ator** → `api/deps.py`:
  `deps.CredencialDeTransmissao(contexto, deps.certificado_do_cliente(request.scope), payload)`
  e `estrategia.ator(credencial)` **dentro** do `try` do handler — não existe `Depends` nem
  handler global de exceção (a tradução precisa do mesmo `BaseResposta`/`agora` da operação).
- Tradução **única** por `errors.traduzir_erro` (`BaseResposta` com o `ContextoErro` da rota);
  `AtorNaoIdentificado` já chega com `codigo` do catálogo (E1209 Sefin). Os códigos que o core
  não carrega saem por `resposta_sem_codigo` (nota do ciclo T09): `IdDpsInvalido`→`ID_DPS_INVALIDO`,
  `ChaveDeRotaInvalida`→`CHAVE_FORA_DO_PADRAO`, `PedidoForaDaRota`→`REGRA_DE_NEGOCIO_EVENTO`,
  `AcessoDeTerceiro`→`CONSULTA_NAO_PERMITIDA` (403 na NFS-e) ou `SEM_PERMISSAO_EVENTOS` (401),
  `ChaveDivergente` (E1263 em rota de consulta) → `CHAVE_NAO_ENCONTRADA` (404).
- Corpos de sucesso pelos conversores de `models.py` (`resposta_de_emissao`, `resposta_de_evento`,
  `resposta_de_consulta_nfse`, `resposta_de_consulta_dps`); `DpsGetResponse.chaveAcesso` é
  obrigatório → DPS sem chave responde 404 (`DPS_NAO_GERADA`) **antes** do conversor.
- **Um único `agora`** por requisição: o mesmo instante entra em `Operacao.agora` e no
  `BaseResposta`, senão sucesso e erro da mesma chamada divergem no cabeçalho.
- `consultar_evento` é o único 422 do contrato (schema `CodigoEventoDeRota` em `models.py`);
  nos contextos `CONSULTA`/`EVENTO` uma exceção com código não declarado cai em 500 — traduz
  explicitamente.
- TestClient: o ator só aparece se o **escopo** trouxer `client_cert`; o uvicorn 0.56.0 não escreve
  essa chave (ver *Critical Context*), então o teste injeta um middleware ASGI puro que a preenche
  (certificados de `certs/generate.py`, SQLite temporário, XSDs reais).

## Changes in This Cycle (T11 — extração de ator)
- **`src/nfse_sandbox/api/deps.py` (novo, ~165 linhas):** `certificado_do_cliente(escopo)` lê a
  chave ASGI `client_cert` (PEM `bytes` ou `str` → `bytes`; ausente/`None`/`b""` → `None`; tipo
  inesperado → `ValueError` = erro interno, nunca `E1209` forjado);
  `CredencialDeTransmissao` (frozen: `contexto` + `certificado` + `payload`), o port
  `EstrategiaDeAtor` (`Protocol`, método único `ator`), `AtorDoCertificado`,
  `AtorDaDps(titular_do_payload)` e `AtorNaoIdentificado`.
- **Reuso, não reimplementação:** o parse do `otherName` OID `2.16.76.1.3.3` continua sendo de
  `certs/inspect.inspecionar_titular` (que devolve `TitularCertificado(tipo, documento)` ou levanta
  `CertificadoSemCnpjCpf`). `deps` só captura `ValueError` **para re-assinar o código por família**
  (`from erro` preserva a causa) e para construir `rules.Ator` com `titular.documento`.
- **`AtorNaoIdentificado.codigo` é por contexto** (`_CODIGO_DE_ATOR`): Sefin → `E1209`
  (403 emitir / 401 consultar / 401 evento) e ADN → `E2210` (400) — inclusive para certificado
  ausente, que a família oficial do ADN (`E2210`–`E2214`) trata como certificado inválido
  (design §1.8; `E1209` é exclusivo da Sefin). É a única decisão de catálogo que a borda toma
  sozinha; status/corpo continuam sendo só de `errors.py`, então o router tem **um** caminho.
- **`AtorDaDps` (`--no-mtls`)** não conhece o core: recebe `titular_do_payload: (str) -> str`
  ligado no root (`codec.decodificar` → `rules.fatos_da_dps().documento_emitente` na emissão;
  `rules.fatos_do_pedido().documento_autor` no evento) e **não captura** exceção — payload ruim
  continua `E1225`/`E1226`/…, não `E1209`. Em rota sem corpo (GET/HEAD) não há de quem inferir:
  a mesma falha do contexto sobe.
- **Boundary:** `deps.py` importa apenas stdlib + `certs.inspect` + `core.rules` + `errors`
  (nada de FastAPI/starlette/pydantic/`ssl`/`cryptography`) — o teste fixa o conjunto exato de
  imports por AST, o que também prova que cadeia/validade não são conferidas aqui.
- **`tests/unit/api/test_deps.py` (43 casos):** OID nos dois encodings ASN.1 (`IA5String`/
  `UTF8String`) × CNPJ/CPF; certificado **vencido** ainda tem ator; ausente × sem-OID × PEM
  inválido nos 4 contextos → `E1209`/`E2210`; tradução via `errors.traduzir_erro` conferida contra
  o `CATALOGO` (descrição oficial) e validada nos schemas de `models.py` (403/401/401/400);
  `AtorDaDps` feliz/ignorando o certificado/sem corpo/sem remapear `E1225`/exigindo callable;
  conformação das duas estratégias ao port via função anotada (sem `isinstance`); invariantes de
  `CredencialDeTransmissao`; os 5 casos de `certificado_do_cliente`; boundary (imports + core não
  importa a borda).
- **Verificação:** `uv run pytest -q` → **873 passed** (era 830; +43, 0,65s no arquivo novo com os
  certificados gerados uma vez por módulo); `ruff check src tests` limpo;
  `ty check src tests scripts` limpo; `ruff format` aplicado só nos dois arquivos novos.

## Critical Context
- **O uvicorn 0.56.0 NÃO expõe o certificado do cliente** (verificado em
  `.venv/.../uvicorn` e `starlette` 1.10.0: nenhuma ocorrência de `client_cert`/`getpeercert`; o
  escopo HTTP é montado literal em `protocols/http/h11_impl.py:217`). Consequência: em servidor
  real `certificado_do_cliente` sempre devolve `None` e toda chamada mTLS responderia "certificado
  ausente". **T15 tem de resolver** — `Config.http_protocol_class` aceita um dotted path
  (`import_from_string(HTTP_PROTOCOLS.get(self.http, self.http))`), então uma subclasse do
  protocolo que acrescente o PEM ao escopo é o caminho com menos risco; alternativa: sidecar que
  termine TLS. Em teste, um middleware ASGI puro escreve a chave.
- **`MotivoSemCodigo.CERTIFICADO_AUSENTE` (401, texto oficial do swagger) ficou sem uso em `deps`.**
  Motivo: `EMISSAO` não declara 401 (`_STATUS_DECLARADOS` = 400/403/500) e `resposta_sem_codigo`
  recusa status não declarado, então a ausência precisaria de um ramo só para as consultas. Se
  T12 preferir o 401 sem código nas consultas, é um `except` a mais no router — a distinção já
  está preservada em `AtorNaoIdentificado.motivo` → `complemento`.
- **Largura da inscrição para CPF (herdado de T09, explode em T12/T13):** o core persiste
  `inscricao = fatos.documento_emitente.zfill(14)` (`use_cases._inscricao_do_emitente`), mas
  `Ator.documento` do certificado CPF tem 11 posições e `rules._mesmo_contribuinte` exige
  comprimentos iguais → `conferir_titularidade` (403) e `autorizar_distribuicao`
  (`InscricaoAutorizada.inscricao` de 11) nunca casam com a nota de um emitente CPF (`por_inscricao`
  vazio → E2220). **Não normalize na borda** (o `Ator` é 11/14 por construção): decida no core em
  T13 — ou a inscrição é sempre 14 e o `Ator` ganha largura de inscrição, ou a comparação é por
  `zfill`. Teste de CPF em T12 deve usar rota de consulta/evento consciente disso.
- **`AtorDaDps` precisa de duas amarrações no root** (emitente da DPS × autor do pedido). São duas
  instâncias da mesma estratégia, uma por rota — não um `if` na borda nem um callable único.
- **`PedidoDeEmissao.ator` é validado mas não consumido pela emissão** (só
  `conferir_titularidade`/`conferir_evento`/distribuição usam `.ator`): não invente regra
  "transmissor ≠ emitente" — nenhuma linha do catálogo cobre isso (nota T09).
- **`E2246`/`E2247` (DV do CNPJ/CPF da consulta) seguem sem algoritmo** no corpus; a autorização
  compara forma/base. Não complete de memória em T13 — se fechar, cite a fonte.
- **A lacuna do DV alcança o runtime (T09, ainda válida):** `ids.calcular_dv` levanta
  `LacunaDvNaoDocumentada` para resto 0/1/10 → T15 precisa de `Cód.Num.` de 9 dígitos novo a cada
  emissão; em teste, o gerador conhece o NSU (`_gerador_de_codigo(banco)`) ou varre até
  `Chave.build` aceitar. E não chame `codigo_numerico_da_chave()` em `__post_init__`.
- **`api/models.py` (T10, para T12–T14):** pydantic resolve anotação no namespace da classe — use
  os apelidos `_EventoAdn`/`_AmbienteAdn` ao criar campo com nome de enum; **nenhuma regex de rota
  em models** (chave/id/NSU são 400/404 traduzidos por `errors.py`, não 422); 422 só existe em
  `consultar_evento`; `competencia_permitida` é predicado `bool` (as rotas de parametrização só
  declaram 200/400/404 — um `Path` tipado daria 422 e furaria o contrato em T14); `format: byte`
  no JSON é **string** (nunca `bytes`); decida **uma vez** em T13 se o corpo do ADN omite ou
  preenche `null`.
- **`resposta_de_evento` serve duas rotas** (201 de `registrar_evento` e 200 de `consultar_evento`)
  e `evento_substituicao` do DTO **não** tem campo no 201.
- **ruff/ty:** `ruff check --fix` converte `setattr(o, "campo", v)` em atribuição (B010) e quebra o
  `ty` em modelo frozen — mantenha o nome do campo em variável. `ruff format` não é gate do harness
  e o HEAD não é format-clean: formate só os arquivos do ciclo.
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
11. ~~`api/deps.py` (ator do certificado)~~ ✅ T11 (+ `AtorDaDps`, código por contexto, boundary)
12. `api/sefin.py` (router Sefin) ← **próximo (T12)**
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
