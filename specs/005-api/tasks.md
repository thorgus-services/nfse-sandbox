# Task Plan: Camada de API do Simulador (api)

- **Spec:** `./spec.md`
- **Design:** `./design.md`

## Tasks

- [x] **T01:** Catálogo e tradutor único de erros `E####` — `errors.py`
  - **Files:** `src/nfse_sandbox/errors.py`, `tests/unit/test_errors.py`
  - **Acceptance:**
    - Módulo-raiz (não importado pelo `core`) com a tabela `codigo → (status HTTP, shape de
      corpo, contexto)` para exatamente os **39 códigos** do contrato listados no
      `design.md` §1.7.
    - Tradução contextual **Sefin × ADN** espelhada: `E1209` → 403 (emitir) / 401 (consultas)
      no Sefin; `E0042`/`E1263` → 400 no Sefin; `E0812` → 401; `E2210`/`E2243`/`E2244`/`E2245`/
      `E2246`/`E2247`/`E999` → 400 no ADN; `E2220`/`E2230`/`E2240`/`E2241` → 404; corpos
      `camelCase` (Sefin) e `PascalCase` (ADN) com `tipoAmbiente=2`/`TipoAmbiente=HOMOLOGACAO`.
    - Exceção de domínio com `codigo` **fora** dos 39 propaga como erro interno (500 Sefin /
      `E999` ADN) — **sem remapear**/forjar código; `E0042`/`E1263` fazem parte da tabela.
    - Cada status/contexto coberto por teste unitário (incluindo fallback fora do catálogo);
      nenhum `if` de regra de negócio, nenhuma dependência de FastAPI/pydantic.

- [x] **T02:** Configuração fonte-única — `config.py`
  - **Files:** `src/nfse_sandbox/config.py`, `tests/unit/test_config.py`
  - **Acceptance:**
    - `Settings` dataclass `frozen=True` com `porta`, `db_path`, `certs_dir`, `xsd_dir_101`,
      `xsd_dir_102`, `modo_mtls`, `aceita_dps_sem_assinatura`, `versao_aplicativo` e o
      `ConfigXmlDsig` (URIs RSA-SHA256 + C14N parametrizáveis, sem constantes hardcoded).
    - `__post_init__` valida invariantes (porta positiva, diretórios/arquivos exigidos, URIs do
      `ConfigXmlDsig` aceitas, `db_path` não vazio).
    - Teste unitário: invariantes respeitadas no cenário válido; cada invariante violada
      levanta erro; `Settings` é imutável e não lê ambiente/arquivo na construção.

- [x] **T03:** Extensão mínima da persistência — `core/ports.py` + `core/store.py`
  - **Files:** `src/nfse_sandbox/core/ports.py`, `src/nfse_sandbox/core/store.py`,
    `tests/unit/core/test_ports.py`, `tests/integration/core/test_store.py`
  - **Acceptance:**
    - `RegistroNfse` ganha `inscricao: str` e `nsu: int`; `RegistroEvento` ganha `inscricao`,
      `num_seq_evento` e mantém `nsu` como NSU **por inscrição** (não mais PK global); PK
      surrogate `id` (mantendo os campos existentes e as invariantes de `RegistroInvalido`).
    - Novos métodos de consulta nos ports: `NfseQueryPort.por_inscricao(inscricao, nsu_apos,
      limite)`, `EventoQueryPort.por_inscricao(...)` e
      `EventoQueryPort.por_tipo_seq(chave, codigo_evento, num_seq_evento)`.
    - `store.py`: schema atualizado idempotente (`nfse` + `nsu`/`inscricao`; `evento` → `id` PK
      + `num_seq_evento` + `inscricao` + `nsu`); `proximo_nsu(inscricao)` permanece atômico e
      monotônico por inscrição; reconstrução de registros preserva os novos campos.
    - Testes atualizados da 004 + novos: NSU monotônico por inscrição entre reaberturas de
      conexão; `por_inscricao` devolve NFS-e/eventos a partir do NSU em ordem; `por_tipo_seq`
      devolve por chave/tipo/sequencial; fakes à mão, nunca mock do core.

- [x] **T04:** Codificador de payload simétrico — `core/codec.py`
  - **Files:** `src/nfse_sandbox/core/codec.py`, `tests/unit/core/test_codec.py`
  - **Acceptance:**
    - Nova `codificar(xml: str) -> str` stdlib pura (inversa de `decodificar`): UTF-8 → gzip →
      base64, produtor de `nfseXmlGZipB64`/`eventoXmlGZipB64`/`ArquivoXml`.
    - Roundtrip `decodificar(codificar(xml)) == xml` para XML válido (com e sem prefixo `ds:`);
      `codificar` rejeita entrada não-`str`; permanece sem I/O e sem terceiros (boundary intacto).
    - Teste unitário do roundtrip e da simetria; nenhuma regressão nos códigos `E1225`–`E1229`.

- [x] **T05:** Regras `E####` determinísticas — `core/rules.py`
  - **Files:** `src/nfse_sandbox/core/rules.py`, `tests/unit/core/test_rules.py`
  - **Acceptance:**
    - Funções puras stdlib (`xml.etree`) que recebem o XML da DPS/pedido (texto), o ator e a
      parametrização municipal frozen, e **levantam** exceções com `codigo` (nunca capturam).
    - Regras implementadas com fonte citada: `E0004` `E0006` `E0008` `E0014` `E0015` `E0084`
      `E0112` `E0120` `E0121` `E0128` `E0625` `E1289` `E9996` (emissão) e `E0812` `E0822`
      `E0823` `E1831` (evento); cenários configuráveis (`E0084`/`E0120`/`E0822`/`E0823`) leem
      a parametrização já carregada (memória), nunca disco; `dhEmi`/competência comparam a um
      `agora: datetime` injetado (sem relógio global).
    - Cada `E####` coberto por teste unitário: dispara na condição correta e **não** dispara no
      caso positivo; `E0006` com `tpAmb=1`; `E0015`/`E0008` com `agora` injetado; `E1289` com
      `vBC × alíquota`; `E9996` com `tpEmit` 2/3; cenários configuráveis variando a
      parametrização. Sem lxml/signxml/sqlite3/pydantic.

- [x] **T06:** Builder da NFS-e — `core/nfse.py`
  - **Files:** `src/nfse_sandbox/core/nfse.py`, `tests/unit/core/test_nfse.py`
  - **Acceptance:**
    - `construir_nfse(dps_xml, versao, chave, infos) -> str` stdlib pura: monta `NFSe` com
      `infNFSe` + DPS assinada embutida, reusa `ids.Chave.build` (DV válido) **sem assinar**
      (a assinatura é orquestrada no use case via adaptador injetado).
    - Preserva `@versao` literal da DPS (`1.00`→`1.00`, `1.01`→`1.01`); `@versao="1.02"` →
      `LeiauteEmissaoNaoSuportado` (sem rebaixar silenciosamente); chave gerada tem DV válido e
      leiaute coerente.
    - Teste unitário: herança de versão 1.00/1.01, chave com DV válido, rejeição explícita do
      1.02; XML resultante bem-formado (sem depender de lxml).

- [x] **T07:** Builder de eventos — `core/eventos.py`
  - **Files:** `src/nfse_sandbox/core/eventos.py`, `tests/unit/core/test_eventos.py`
  - **Acceptance:**
    - `construir_evento(...) -> str` stdlib pura a partir de `pedRegEvento`: cancelamento
      `101101` e cancelamento por substituição `105102`; DPS com `subst` também dispara `105102`.
    - Demais tipos do `choice` → erro "não suportado" documentado (nunca código forjado).
    - Teste unitário: `101101`/`105102`, `subst`→`105102`, e tipo não suportado levanta erro;
      resultado bem-formado.

- [x] **T08:** Datasets estáticos — `data/*.json`
  - **Files:** `src/nfse_sandbox/data/municipios.json`, `src/nfse_sandbox/data/servicos.json`,
    `src/nfse_sandbox/data/parametrizacao.json`
  - **Acceptance:**
    - Subconjuntos mínimos, somente leitura e versionados: `municipios.json` (código IBGE↔nome),
      `servicos.json` (código de serviço/cTribNac) e `parametrizacao.json` (convênio, alíquotas,
      regimes especiais, retenções, benefício por município/serviço/competência).
    - Suficientes para os 6 endpoints de `/parametrizacao/` e os cenários configuráveis de
      `rules.py` (`E0084`/`E0120`/`E0822`/`E0823`); nenhum dado fiscal real (documento, chave,
      CNPJ de terceiro).
    - JSON válido e carregável como estruturas frozen no composition root (verificado por teste
      de carga leve, sem escrita no `core/`).

- [x] **T09:** Orquestração CQS — `core/use_cases.py`
  - **Files:** `src/nfse_sandbox/core/use_cases.py`, `tests/unit/core/test_use_cases.py`
  - **Acceptance:**
    - Comandos `EmitirNfse`/`RegistrarEvento` (parse → codec → xsd → assinatura → regras →
      persistir → devolver IDs/status) e consultas `GetNfse`/`ConsultarDps`/`ListarEventos`/
      `DistribuirDFe` (side-effect free, devolvem DTOs); nunca retornam entidade à borda e nunca
      implementam regra de negócio.
    - Handlers recebem parâmetro-objeto frozen (ex.: `DependenciasEmissao`) montado pelo root,
      com ports + callables injetados (`codec`, `xsd`, `signature`, `rules`, `nfse`, `eventos`,
      `store`) — respeitando `PLR0913` (max-args 3) e `PLR0915` (max-statements 15).
    - CQS estrito: comando devolve ID/status, query sem efeito; distribuição **funde** NFS-e +
      eventos por NSU em ordem; resolução de inscrição com `CnpjBase`/procuração (E2241/E2243/
      E2245).
    - Teste unitário com fakes à mão (nunca `mock.patch` do core): emissão feliz; cada erro do
      pipeline propaga o `codigo` correto; `tpAmb=1` rejeitado **antes** de persistir; consultas
      sem efeito; distribuição ordenada por NSU.

- [x] **T10:** Schemas pydantic do contrato — `api/models.py`
  - **Files:** `src/nfse_sandbox/api/__init__.py`, `src/nfse_sandbox/api/models.py`,
    `tests/unit/api/test_models.py`
  - **Acceptance:**
    - Pydantic **apenas aqui**: entradas mínimas (`dpsXmlGZipB64`, `pedidoRegistroEventoXmlGZipB64`)
      e saídas Sefin `camelCase`, ADN `PascalCase` e parametrização com o casing literal do
      contrato (mix camelCase/PascalCase em `Aliquota`), conforme `design.md` §1.1/§3.1.
    - Casing reproduzido byte-a-byte (`tipoAmbiente`, `chaveAcesso`, `erros`/`erro`, `TipoConsulta`,
      `StatusProcessamento`, `LoteDFe`, `Erros`); converte-resposta para DTO na borda e nunca
      exporta modelo pydantic para o core.
    - Teste unitário: (de)serialização dos campos exatos de cada shape; entrada inválida leva a
      422; nenhum `core/` importa `api/models.py` (boundary).

- [x] **T11:** Extração de ator — `api/deps.py`
  - **Files:** `src/nfse_sandbox/api/deps.py`, `tests/unit/api/test_deps.py`
  - **Acceptance:**
    - Extrai o ator (CNPJ/CPF) do certificado de cliente via extensão `otherName` OID
      `2.16.76.1.3.3`, reusando `certs/inspect.inspecionar_titular`; salta a validação de
      cadeia/validade.
    - Certificado sem CNPJ/CPF na Sefin → `E1209`; no ADN, ausência ou sem OID → `E2210`; injeção
      do `titular.documento` como parâmetro do handler (estratégias `AtorDoCertificado` mTLS /
      `AtorDaDps` `--no-mtls`).
    - Teste unitário com certificados gerados por `certs/generate.py` (CNPJ/CPF nos dois
      encodings) e ausência; boundary mantido (não importado pelo core).

- [x] **T12:** Router Sefin — `api/sefin.py`
  - **Files:** `src/nfse_sandbox/api/sefin.py`, `tests/integration/api/test_sefin.py`
  - **Acceptance:**
    - 6 operações com caminhos/verbos exatos: `POST /SefinNacional/nfse`,
      `GET /SefinNacional/nfse/{chaveAcesso}`, `GET /SefinNacional/dps/{id}`,
      `HEAD /SefinNacional/dps/{id}` (sem corpo), `POST /SefinNacional/nfse/{chaveAcesso}/eventos`,
      `GET /SefinNacional/nfse/{chaveAcesso}/eventos/{tipoEvento}/{numSeqEvento}`.
    - Router montado em `/SefinNacional` **e** `/API/SefinNacional`; fino (≤25 linhas, sem `if`
      de domínio), decodifica → chama use case → traduz via `errors.py`.
    - Teste de integração (TestClient + SQLite temporário + certificados reais): 201 feliz com
      `nfseXmlGZipB64` que valida no XSD; cada `E####` de emissão/consulta/evento devolve o
      status/corpo corretos; `HEAD` sem corpo; dupla montagem responde em ambas as bases.

- [x] **T13:** Router ADN (distribuição) — `api/adn.py`
  - **Files:** `src/nfse_sandbox/api/adn.py`, `tests/integration/api/test_adn.py`
  - **Acceptance:**
    - `GET /contribuintes/DFe/{NSU}` (`distribuir_dfe_por_nsu`) e
      `GET /contribuintes/NFSe/{ChaveAcesso}/Eventos` (`distribuir_eventos_por_chave`), corpos
      `PascalCase` com `TipoAmbiente=HOMOLOGACAO`.
    - Autorização por ator do certificado respeita `E2210`/`E2243`/`E2244`/`E2245`/`E2246`/
      `E2247` (400), `E2220`/`E2230`/`E2240`/`E2241` (404) e `E999` (400) via `errors.py`.
    - Teste de integração: NSU monotônico por inscrição entre emissões/reinícios, lote contendo
      NFS-e **e** eventos ordenados por NSU, e cada código de autorização devolvido com
      status/corpo corretos.

- [x] **T14:** Router de parametrização (read-only) — `api/parametrizacao.py`
  - **Files:** `src/nfse_sandbox/api/parametrizacao.py`, `tests/integration/api/test_parametrizacao.py`
  - **Acceptance:**
    - 6 endpoints read-only a partir de `data/`: `convenio`, `aliquota`,
      `historicoaliquotas`, `regimes_especiais`, `retencoes`, `beneficio`, com os path params do
      contrato (`codigoMunicipio`, `codigoServico`, `competencia`, `numeroBeneficio`) e o casing
      literal (§1.1).
    - Nenhum POST/escrita; dados carregados uma vez no root e injetados (sem leitura de disco no
      router nem no core).
    - Teste de integração: 200 com corpo do contrato; 400/404 para parâmetros inválidos/ausentes.

- [x] **T15:** Composition root e CLI — `app.py` + `__main__.py`
  - **Files:** `src/nfse_sandbox/app.py`, `src/nfse_sandbox/__main__.py`,
    `tests/integration/test_app.py`
  - **Acceptance:**
    - `create_app(settings) -> FastAPI` é o **único** ponto que instancia infraestrutura: abre
      SQLite/cria schema, carrega validadores XSD, monta signer/rules/builders/data, constrói
      handlers e injeta pelos routers (Sefin em `/SefinNacional` e `/API/SefinNacional`).
    - `__main__.py` interpreta `--port --db --reset --no-mtls --certs-dir` e sobe uvicorn com
      `ssl_cert_reqs=OPTIONAL` (mTLS) ou HTTP (`--no-mtls`); `--reset` apaga/recria o DB.
    - Teste de integração: `create_app` com configurações distintas (`--no-mtls`, `--reset`,
      mTLS `OPTIONAL`) monta rotas e injeta dependências sem service locator; estado sobrevive a
      reabrir o DB.

- [x] **T16:** Boundary de importação revalidado + verificação final
  - **Files:** `tests/unit/core/test_import_boundary.py`, `tests/unit/api/test_import_boundary.py`
  - **Acceptance:**
    - Boundary estendido: `api → core` unidirecional; `core/` não importa `api`/FastAPI/pydantic;
      `rules`/`nfse`/`eventos`/`codec` = stdlib puro; `sqlite3` só em `core/store.py`; `lxml` só em
      `core/xsd.py`; `signxml` só em `core/signature.py`; `cryptography` só em `certs/`; pydantic
      só em `api/models.py`.
    - `uv run task lint` (ruff `PLR0913`/`PLR0915`), `uv run task typecheck` (`ty`),
      `uv run task test` limpos; `node .harness/cli.mjs check --stage=pre-commit` zero erros.
    - Nenhuma regra de negócio em rota/serviço, dados reais de documento fiscal ausentes.

- [x] **T17:** Fechamento dos riscos conhecidos do PR #9
  - **Files:** `src/nfse_sandbox/api/deps.py`, `src/nfse_sandbox/app.py`,
    `tests/unit/api/test_deps.py`, `tests/integration/test_app.py`,
    `docs/nfse-nacional-simulador.openapi.yaml`
  - **Acceptance:**
    - `--no-mtls` resolve consultas sem corpo pelo titular de `emitente.crt` (emissor
      configurado), sem tocar nas regras de autorização do core; GET NFS-e, HEAD DPS e
      distribuição ADN cobertos por teste de integração.
    - Descrições residuais do contrato (`E1235`, schemas `*_v1.01`) alinhadas a `@versao` e ao
      leiaute efetivamente emitido (1.01), sem prometer emissão 1.02.
    - `uv run ruff format --check src tests` limpo no repositório inteiro (dívida da 004
      incluída); lint, typecheck e suíte completa verdes.