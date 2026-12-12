# Technical Design: Camada de API do Simulador (api)

> Artefato de arquitetura da feature 005. Deriva do `spec.md`, do contrato normativo
> (`docs/nfse-nacional-simulador.openapi.yaml`), das notas (`docs/notas-implementacao.md`,
> `docs/baseline.md`) e das regras `.harness/rules/`. Este documento decide **como** a borda
> HTTP, os módulos de orquestração/regra que faltavam e o composition root serão estruturados;
> o `plan` quebra isso em tarefas verificáveis.


## 1. Architectural Decisions

### 1.1 Borda fina, núcleo puro — pydantic existe só em `api/models.py`

- **Escolha:** os routers (`api/sefin.py`, `api/adn.py`, `api/parametrizacao.py`) são **shells
  imperativos** (≤25 linhas, sem regra de negócio, sem `if` de domínio): decodificam o payload
  pydantic de entrada → chamam um use case → traduzem resultado/erro para o corpo do contrato.
  Nenhum modelo pydantic cruza a fronteira: `api/models.py` valida a entrada e, imediatamente, o
  router extrai primitivas/DTOs (`str` do gzip/base64, path params) que são os argumentos dos use
  cases. O retorno dos use cases é dataclass frozen/DTO; `api/models.py` converte para o schema
  pydantic de resposta na borda.
- **Casing segue o contrato, não o resumo do spec:** Sefin = `camelCase` (`tipoAmbiente`,
  `chaveAcesso`, `erros`/`erro`); distribuição ADN = `PascalCase` (`TipoConsulta`,
  `StatusProcessamento`, `LoteDFe`, `Erros`, `TipoAmbiente`). **Nuance a espelhar literalmente:**
  os schemas de *parametrização* são majoritariamente `camelCase` no topo (`mensagem`,
  `parametrosConvenio`, `aliquotas`, `regimesEspeciais`, `retencoes`, `beneficio`) mas com
  campos internos `PascalCase` em `Aliquota` (`Incidencia`/`Aliq`/`DtIni`/`DtFim`). O contrato é
  a fonte de verdade; `api/models.py` reproduz os nomes de campo exatamente como declarados.
- **Trade-off:** duplicar os shapes de resposta (Sefin × ADN × parametrização) custa alguns
  modelos pydantic, mas preserva o alinhamento byte-a-byte com o contrato e mantém o core livre
  de framework.

### 1.2 Composition root único; handlers finos com parâmetro-objeto

- **Escolha:** `create_app(settings: Settings) -> FastAPI` é o **único** lugar que instancia
  infraestrutura (conexão SQLite, `ValidadoresXml`, signer, repositórios, handlers) e injeta
  explicitamente nos routers. `__main__.py` apenas interpreta a CLI, monta `Settings` e chama
  `create_app`.
- **Restrição vinda da toolchain:** ruff `max-args = 3` e `max-statements = 15` proíbem um
  `__init__` com sete colaboradores e um método de orquestração gigante. Por isso os use cases
  (handlers) recebem um **parâmetro-objeto congelado** (ex.: `DependenciasEmissao`) já montado
  pelo composition root, e cada etapa do pipeline é uma função pequena (≤15 statements, ≤3 args).
  Isso é injeção explícita por valor — não service locator (tudo é passado, nada é procurado).
- **Trade-off:** agrupar dependências num dataclass introduz uma indireção, mas é o único
  formato que satisfaz `PLR0913`/`PLR0915` sem esconder dependências nem criar `utils/`.

### 1.3 Uso dos ports de `core/ports.py` + funções adaptadas por protocolo

- Os use cases dependem de **ports** (Protocols) para persistência, já entregues pela 004
  (`NfseCommandPort`, `NfseQueryPort`, `DpsCommandPort`, `DpsQueryPort`, `EventoCommandPort`,
  `EventoQueryPort`, `NsuCommandPort`, `NsuQueryPort`). Para os steps de validação/assinatura/
  regras/builders — que na 004 são funções concretas (`codec.decodificar`, `xsd.validar`,
  `signature.verificar`/`assinar`, futuros `rules.aplicar`, `nfse.construir`,
  `eventos.construir`) — o handler recebe-os como **callables injetados** (ou protocolos locais de
  uso), nunca importando os adaptadores concretos diretamente. O composition root faz o
  *binding*; os testes unitários de `use_cases.py` usam fakes à mão (nunca `mock.patch` do core).
- **Por quê:** mantém `use_cases.py` testável sem `lxml`/`signxml`/`sqlite3` reais e sem importar
  `api`/FastAPI/pydantic, respeitando "core owns the ports, root injects adapters".

### 1.4 Extensão mínima da persistência 004 — implicação dos critérios de aceite

- **Achado de projeto (não listado como "módulo novo" no spec, mas exigido pelos critérios):** o
  schema da 004 **não suporta distribuição ADN por NSU nem `consultar_evento` por
  `numSeqEvento`**. Hoje `nfse` não tem NSU/inscrição e `evento.nsu` é PK global (não por
  inscrição) e não há `num_seq_evento`. Os critérios "NSU monotônico por inscrição",
  "`consultar_evento` por chave/tipo/sequencial" e "distribuição devolve NFS-e **e** eventos"
  tornam obrigatória uma alteração cirúrgica em `core/ports.py` + `core/store.py`.
- **Modelo proposto (delta mínimo):**
  - `RegistroNfse` ganha `inscricao: str` (documento do **emitente**) e `nsu: int`.
  - `RegistroEvento` ganha `inscricao: str` e `num_seq_evento: int`; `nsu` deixa de ser a PK
    global (surrogate `id` PK) e passa a ser o NSU **por inscrição** alocado via
    `NsuCommandPort.proximo_nsu(inscricao)`.
  - Novos métodos de consulta: `NfseQueryPort.por_inscricao(inscricao, nsu_apos, limite)`,
    `EventoQueryPort.por_inscricao(inscricao, nsu_apos, limite)` (distribuição) e
    `EventoQueryPort.por_tipo_seq(chave, codigo_evento, num_seq_evento)` (`consultar_evento`).
  - Tabelas `nfse` e `evento` ganham as colunas correspondentes; `--reset` recria o schema.
- **Indexação por emitente (escopo emissor):** o NSU é alocado na **inscrição do emitente** —
  o ator principal do fluxo contribuinte-emissor que esta feature cobre. Acesso por
  tomador/intermediário/procuração é autorizado por **regra de conteúdo** (`rules.py`) lendo a
  inscrição embutida no XML da NFS-e (E2241/E2243/E2245), não por um índice paralelo. Como o
  simulador **não modela procuração** (sem dataset), toda consulta a inscrição distinta da do
  certificado termina em `E2245`, salvo o caso de mesmo CNPJ base (`CnpjBase`).
- **Trade-off:** rasgar `RegistroNfse`/`RegistroEvento` invalida fakes/testes da 004, que
  precisarão ser atualizados junto. É o custo inevitável de cumprir os critérios de *distribuição*;
  a alternativa (deixar distribuição sem NFS-e) violaria o contrato (`TipoDocumento: NFSE`).

### 1.5 `rules.py` stdlib puro: lê a DPS com `xml.etree`, parametrização injetada

- **Escolha:** `core/rules.py` não importa `lxml`/`signxml`/`sqlite3`/pydantic. Inspeciona o XML
  da DPS com `xml.etree.ElementTree` (stdlib) para extrair os campos que cada regra exige e
  levanta exceções de domínio com `codigo` (`E####`). Os cenários dependentes de município
  (`E0084`, `E0120`, `E0822`, `E0823`) recebem a parametrização de `data/` como parâmetro
  (frozen dataclasses), nunca lendo arquivo ali dentro.
- **Regras e fontes (todas citadas no `spec.md` §2 e no contrato):** `E0004` (Id DPS fora do
  formato — também já no `ids.py`), `E0006` (tpAmb≠2), `E0008` (dhEmi futuro), `E0014` (NFS-e já
  existe p/ município/emitente/série/número), `E0015` (competência > emissão), `E0084`/`E0120`
  (CNC/cadastro municipal, configuráveis), `E0112`/`E0121`/`E0128` (tpEmit=1 com dados do
  prestador), `E0625` (alíquota p/ ME/EPP Simples sem retenção), `E1289` (vISSQN ≠ vBC×alíquota),
  `E9996` (tpEmit 2/3 não suportado), e as regras de evento `E0812` (autor ≠ titular),
  `E0822`/`E0823` (prazo/valor via parametrização), `E1831` (NFS-e vinculada inexistente).
- **Trade-off:** `xml.etree` é mais pobre que `lxml`, mas a extração aqui é pontual (caminhos
  simples); manter `rules.py` stdlib preserva a pureza exigida na tabela de arquitetura e o
  boundary test de importação.

### 1.6 `nfse.py` e `eventos.py` stdlib puros; assinatura do simulador orquestrada

- `core/nfse.py` monta o XML da NFS-e (envelope + `infNFSe` + DPS assinada embutida) usando
  `xml.etree` puro e a chave com DV válido (reusa `ids.Chave.build`). **Não assina** — a
  assinatura XMLDSig enveloped (`signature.assinar`) e a validação do XML gerado (`xsd.validar`)
  ficam no `use_cases`, que chama os adaptadores injetados. Um módulo continua dono de cada
  dependência externa (`lxml`→`xsd`, `signxml`→`signature`).
- `core/eventos.py` constrói `evento` a partir de `pedRegEvento` para **cancelamento `101101`** e
  **cancelamento por substituição `105102`** (gerado também quando a DPS traz `subst`); os demais
  tipos do `choice` de 16 → erro "não suportado" documentado.
- **`core/codec.py` ganha `codificar(xml: str) -> str`** (inverso de `decodificar`, ainda
  stdlib): é o produor de `nfseXmlGZipB64`/`eventoXmlGZipB64`/`ArquivoXml` nas respostas, simétrico
  ao parser da entrada. A 004 só tinha o lado de leitura.

### 1.7 `errors.py`: tradutor único, 39 códigos do contrato, contexto Sefin × ADN

- **Escolha:** `errors.py` é o **único** ponto que converte exceção de domínio em resposta. As
  exceções do core carregam `codigo`; `errors.py` mantém a tabela `codigo → (status HTTP, shape
  de corpo, contexto)`. Sefin e ADN têm corpos distintos e **o mesmo código pode mapear status
  diferentes por contexto** (ex.: `E1209` = 403 (emitir) / 401 (consultas) no Sefin; `E0812` = 401). A
  tradução é chamada nos routers; nenhum router conhece o catálogo.
- **Catálogo = exatamente os 39 códigos presentes no contrato** (união dos `x-simulador-erros`
  das 4 operações que os declaram — `emitir_nfse`, `registrar_evento`, `distribuir_dfe_por_nsu` e
  `distribuir_eventos_por_chave`): `E0004` `E0006` `E0008` `E0014` `E0015` `E0042` `E0084`
  `E0112` `E0120` `E0121` `E0128` `E0625` `E0714` `E0717` `E0718` `E0812` `E0822` `E0823`
  `E1209` `E1225` `E1226` `E1228` `E1229` `E1235` `E1263` `E1289` `E1831` `E2210` `E2220`
  `E2230` `E2240` `E2241` `E2243` `E2244` `E2245` `E2246` `E2247` `E999` `E9996`.
- **`E0042`/`E1263` constam do catálogo** (exigência do Anexo I — validação de DV da chave/Id DPS,
  `RN DPS_NFS-e`!D7/H7 e !D170/H170). São os códigos que `core/ids.py` já levanta
  (`ChaveDivergente`/`ChaveSubstituidaInvalida`); com eles no contrato, rejeições legítimas de DV
  deixam de virar 500/`E999`. Exceção de domínio com `codigo` *fora* dos 39 continua propagando
  como erro interno (500 Sefin / `E999` ADN), **sem remapeamento silencioso** — nunca um código
  forjado.

### 1.8 mTLS `OPTIONAL` + ator do OID; `--no-mtls` infere ator da DPS

- **Escolha:** o servidor sobe com `ssl_cert_reqs=OPTIONAL`: sem certificado de cliente **não há
  falha de handshake**, e sim resposta JSON (401/403 no Sefin, 400 no ADN). A única verificação de
  certificado é a presença de CNPJ/CPF no `otherName` OID `2.16.76.1.3.3`
  (`certs/inspect.inspecionar_titular`); validade/cadeia são ignoradas. `api/deps.py` lê o peer
  cert do escopo ASGI e injeta o ator (`titular.documento`) nos handlers.
- **`--no-mtls`:** usa HTTP e infere o ator da própria DPS (emitente). Consultas sem corpo não
  transportam documento, então usam o titular de `emitente.crt` (o emissor configurado no
  simulador). O composition root escolhe a estratégia de ator: `AtorDoCertificado` (mTLS) ou
  `AtorDaDps` (`--no-mtls`).
- **Trade-off:** `OPTIONAL` trai o propósito de mTLS "obrigatório", mas é o que o contrato pede
  (sem handshake; erro de domínio), e destrava o teste e2e sem CA real. A distinção "sem cert" ×
  "cert sem OID" no ADN é tratado como certificado inválido → `E2210` (a família oficial é
  `E2210`–`E2214`); `E1209` é resposta exclusiva da Sefin.

### 1.9 1.02 validado, mas não emitido; NFS-e herda `@versao` da DPS

- A DPS `1.02` **é validada** contra o pacote 1.02 (`core/xsd.py` já faz). A **geração** de NFS-e
  cobre apenas o caminho 1.01 (mais `1.00`, também validado pelo pacote 1.01). `core/nfse.py`
  preserva o `@versao` literal da DPS (`1.00`→`1.00`, validável pelo pacote 1.01) e levanta
  `LeiauteEmissaoNaoSuportado` para `@versao="1.02"` — **sem rebaixar** 1.02 a 1.01.
- **Lacuna sinalizada:** o contrato não tem `E####` para "emissão 1.02 não suportada" (o `E9996`
  é sobre `tpEmit`). O simulation devolve 422/400 com mensagem descritiva própria; a emissão 1.02
  completa (RTC/IBS-CBS) é roadmap (`docs/baseline.md` §3.5).

### 1.10 `data/` estático e somente leitura

- `municipios.json`, `servicos.json`, `parametrizacao.json` são subconjuntos versionados, carregados
  **uma vez** no composition root em estruturas frozen, injetados nos endpoints read-only de
  `/parametrizacao/` e nos cenários configuráveis de `rules.py`. Nenhum POST/write; nenhuma leitura
  de arquivo dentro de `core/`.


## 2. Component & Sequence Flow

### 2.1 Dependências entre componentes (fluxo único `api → core`)

```mermaid
flowchart TD
    subgraph api["src/nfse_sandbox/api (borda, FastAPI/pydantic)"]
      models["models.py (pydantic camel/Pascal)"]
      deps["deps.py (ator do certificado)"]
      sefin["sefin.py (routers Sefin)"]
      adn["adn.py (routers ADN)"]
      param["parametrizacao.py (read-only)"]
    end
    subgraph core["core (domínio + adaptadores)"]
      use["use_cases.py (orquestração CQS)"]
      rules["rules.py (stdlib puro)"]
      nfse["nfse.py (stdlib puro)"]
      eventos["eventos.py (stdlib puro)"]
      ports["ports.py (Protocols + registros)"]
      codec["codec.py"]; ids["ids.py"]; xsd["xsd.py"]; signature["signature.py"]; store["store.py"]
    end
    certs["certs/ (generate, inspect)"]
    data["data/*.json"]
    errors["errors.py (tradutor)"]
    app["app.py + __main__.py (composition root)"]:::root
    cfg["config.py (Settings)"]

    sefin --> use; adn --> use; param --> data
    sefin --> errors; adn --> errors
    deps --> certs
    app --> cfg
    app -->|injeta store/xsd/signature/codec/rules/nfse/eventos| use
    app -->|injeta repos| sefin; app -->|injeta repos| adn
    use --> ports; use --> rules; use --> nfse; use --> eventos
    rules --> ids; nfse --> ids; eventos --> ids
    use -.->|invoca adaptadores injetados| codec; use -.-> xsd; use -.-> signature; use -.-> store

    classDef root fill:#fdf,stroke:#a3a
```

> Setas cheias = dependência de código (import/unidirecional `api → core`); tracejadas = chamada
> via injeção no composition root. `errors.py`/`config.py`/`app.py`/`__main__.py` são módulos-raiz,
> não importados pelo `core`.

### 2.2 Emissão síncrona (`emitir_nfse`)

```mermaid
sequenceDiagram
    participant C as Cliente
    participant R as api/sefin.py
    participant U as core/use_cases.py
    participant AD as Adaptadores (codec/xsd/sig/rules/nfse/store)

    C->>R: POST /SefinNacional/nfse {dpsXmlGZipB64}
    R->>R: extrai ator (cert OID) | E1209
    R->>U: EmitirNfse(dpsXmlGZipB64, ator)
    U->>AD: codec.decodificar | E1225/E1226/E1228/E1229
    U->>AD: xsd.validar (por @versao) | E1235
    U->>AD: signature.verificar | E0714/E0717/E0718
    U->>AD: rules.aplicar | E0004/E0006/E0008/E0014/E0015/E0084/E0112/E0120/E0121/E0128/E0625/E1289/E9996
    U->>AD: nfse.construir (herda @versao; chave DV válido)
    U->>AD: signature.assinar (simulador)
    U->>AD: xsd.validar (NFS-e gerada)
    U->>AD: store.persistir(nfse+dps+vincular) + proximo_nsu
    U-->>R: DtoNfseEmitida(chave, nfseXmlGZipB64)
    R->>R: errors→resposta | 201 com tipoAmbiente=2
    R-->>C: 201 {tipoAmbiente, chaveAcesso, nfseXmlGZipB64}
```

### 2.3 Registro de evento (`registrar_evento`) e consulta

```mermaid
sequenceDiagram
    participant C as Cliente
    participant U as use_cases.RegistrarEvento
    participant AD as Adaptadores

    C->>U: RegistrarEvento(pedRegEventoXmlGZipB64, ator)
    U->>AD: codec.decodificar + xsd.validar(pedRegEvento)
    U->>AD: rules (autor=ator? E0812; nfse existe? E1831; prazo/valor E0822/E0823)
    U->>AD: signature.verificar (pedido assinado, se exigido) | E0714
    U->>AD: eventos.construir (101101|105102|subst→105102; demais→não suportado)
    U->>AD: signature.assinar (evento gerado) + xsd.validar(evento)
    U->>AD: store.persistir(evento)+proximo_nsu
    U-->>C: eventoXmlGZipB64 (201)
```

### 2.4 Distribuição ADN por NSU e por chave

```mermaid
sequenceDiagram
    participant C as Cliente (mTLS)
    participant D as core/use_cases.DistribuirDFe
    participant Q as QueryPorts (por_inscricao / por_tipo_seq)
    participant RL as rules (autorização)

    C->>D: DistribuirDFe(NSU, cnpjConsulta?, cpfConsulta?, lote, ator)
    D->>D: resolve inscrição consultada
    alt cert sem CNPJ/CPF|sem cert
      D-->>C: E2210 (400)
    else cnpj+cpf juntos
      D-->>C: E2244 (400)
    else CNPJ base ≠ ator
      D-->>C: E2243 (400)
    else inscrição distinta (sem procuração)
      D-->>C: E2245 (400)
    else DV consulta inválido
      D-->>C: E2246/E2247 (400)
    end
    D->>Q: por_inscricao(inscricao, NSU, lote)
    Q-->>D: NFS-e + eventos ordenados por NSU
    D->>RL: valida referência ao solicitante (E2240/E2241)
    D-->>C: LoteDistribuicao (PascalCase, HOMOLOGACAO) | 200/404
```

### 2.5 Parametrização (6 endpoints read-only)

```mermaid
flowchart LR
    C["Cliente"] -->|GET /parametrizacao/...| P["api/parametrizacao.py"]
    P --> D["data/*.json (carregado no root)"]
    D --> R["200 corpo do contrato | 400 | 404"]
```


## 3. Data Contracts & Error Handling

### 3.1 `api/models.py` — schemas pydantic do contrato

- **Entradas** (um só campo obrigatório cada):
  - `NFSePostRequest.dpsXmlGZipB64: str` (byte) — Sefin.
  - `EventosPostRequest.pedidoRegistroEventoXmlGZipB64: str` (byte) — Sefin.
- **Saídas** (camelCase Sefin): `NFSePostResponseSucesso`, `NFSePostResponseErro`,
  `NFSeGetResponseSucesso`, `DpsGetResponse`, `ResponseErro`, `EventosPostResponseSucesso`.
- **Saídas ADN (PascalCase):** `LoteDistribuicaoNSUResponseConsulta` (`TipoConsulta`,
  `StatusProcessamento`, `LoteDFe`, `Alertas`, `Erros`, `TipoAmbiente`, `VersaoAplicativo`,
  `DataHoraProcessamento`); `DistribuicaoNSU` (`NSU`, `ChaveAcesso`, `TipoDocumento`,
  `TipoEvento`, `ArquivoXml`, `DataHoraGeracao`); `MensagemProcessamentoAdn`
  (`Codigo`/`Descricao`/`Complemento`).
- **Saídas parametrização** espelham o contrato (`convenio`, `aliquota`, `historicoaliquotas`,
  `regimes_especiais`, `retencoes`, `beneficio`) com o casing exato de §1.1.
- Toda resposta Sefin carrega `tipoAmbiente=2`; todo ADN carrega `TipoAmbiente=HOMOLOGACAO`
  (ambiente travado).

### 3.2 `core/ports.py` + `core/store.py` (delta §1.4)

| Agregado | Comando | Consulta (novo em **negrito**) |
|---|---|---|
| NFS-e | `persistir(RegistroNfse{+inscricao,+nsu})` | `por_chave`, `existe`, **`por_inscricao(inscricao, nsu_apos, limite)`** |
| DPS | `persistir`, `vincular_chave` | `por_id` (inalterado) |
| Evento | `persistir(RegistroEvento{+inscricao,+num_seq_evento; nsu por inscrição})` | `por_nfse`, `por_nsu`, **`por_inscricao(...)`**, **`por_tipo_seq(chave, codigo_evento, num_seq)`** |
| NSU | `proximo_nsu(inscricao)` | `nsu_atual(inscricao)` (inalterado) |

- `store.py`: schema atualizado (`nfse` + `nsu`/`inscricao`; `evento` → `id` PK surrogate +
  `num_seq_evento` + `inscricao` + `nsu`); `criar_esquema` idempotente e `--reset` recria.
- `use_cases.py` funde NFS-e + eventos por NSU em ordem para o lote de distribuição (não é port,
  é composição de duas consultas).

### 3.3 `core/rules.py` — regras determinísticas `E####`

- **Contrato:** funções puras de validação que recebem o XML da DPS/pedido (texto), o ator e a
  parametrização municipal (frozen), e **levantam** exceções com `codigo` (nunca capturam). Sem
  I/O, sem relógio global: dhEmi/competência entram como `datetime` comparados a um
  `agora` injetado pela borda.
- **Cenários configuráveis** (`E0084`, `E0120`, `E0822`, `E0823`) leem valores de
  `data/parametrizacao.json` através de dataclasses já carregadas — memória, não disco.

### 3.4 `core/nfse.py` e `core/eventos.py`

- **`construir_nfse(dps_xml, versao, chave, infos) -> str`** (stdlib): monta `NFSe` com
  `infNFSe` + `ds:Signature` posição para a DPS embutida; reusa `ids.Chave.build` (DV válido) e
  `codec.codificar` só na borda. Levanta `LeiauteEmissaoNaoSuportado` p/ `1.02`.
- **`construir_evento(...) -> str`**: `101101`/`105102`; `subst` na DPS dispara `105102`; demais
  `TipoEvento` → "não suportado" (erro documentado). `evento` resultante é assinado pelo
  simulador (obrigatório por XSD).

### 3.5 `errors.py` — catálogo e tradução

- **Tabela de tradução** (status derivados do contrato), contexto Sefin × ADN:

| Códigos | Contexto | Status | Corpo |
|---|---|---|---|
| `E1209` | Sefin | 403 (emitir) / 401 (consultas) | `erros[]`/`erro`, `tipoAmbiente=2` |
| `E1225` `E1226` `E1228` `E1229` `E1235` `E1263` `E0714` `E0717` `E0718` `E0004` `E0014` `E0006` `E0008` `E0015` `E0042` `E0084` `E0112` `E0120` `E0121` `E0128` `E0625` `E1289` `E9996` | Sefin | 400 | `erros[]`/`erro` |
| `E1831` `E0822` `E0823` `E0714` | Sefin (evento) | 400 | `ResponseErro` |
| `E0812` | Sefin (evento) | 401 | `ResponseErro` |
| `E2210` `E2243` `E2244` `E2245` `E2246` `E2247` | ADN | 400 | `LoteDistribuicaoNSUResponseConsulta` |
| `E2220` `E2230` `E2240` `E2241` | ADN | 404 | idem com `NENHUM_DOCUMENTO_LOCALIZADO` |
| `E999` | ADN | 400 | `LoteDistribuicao...` |

- **Descrição oficial por código (entregue em T01):** `errors.py` possui o texto oficial de cada
  código e cita a fonte em `fonte` (o core só carrega o `codigo`):
  - Sefin — mensagem oficial do **Anexo I/II v1.02** (coluna à direita do código):
    `RN_RECEP_DPS!G*`, `RN DPS_NFS-e 1.02!I*`, `RN_RECEP_PED.REG.EVENTO!G*`,
    `RN EVENTO_PED.REG.EVENTO!I*`. `E9996` vem do **Anexo I 1.01** (`RN DPS_NFS-e!I157`): foi
    retirado dos anexos 1.02 e permanece como código do simulador.
  - ADN — tabela oficial de erros de `docs/official/swagger/adn-contribuinte.json`
    (`info.description`), que também fixa os HTTP (`E999` = **400**, não 500).
  - As citações v1.01 `!D7`/`!D170` não resolvem na pasta de trabalho 1.02 (abas renomeadas); as
    coordenadas acima foram revalidadas célula a célula (código na célula à esquerda, mensagem
    na citada) para os 39 códigos.
- **Tabela código × contexto explícita (sem status padrão):** cada entrada declara todos os pares
  válidos. Os códigos de recepção (`E1225`/`E1226`/`E1228`/`E1229`/`E1235`) e `E0717` valem também
  para evento — o Anexo II repete a tabela em `RN_RECEP_PED.REG.EVENTO`; `E0718` só emissão (sem
  linha no Anexo II); `E1209` = 403 (emitir) / 401 (consultas e evento). Fallback: código fora dos
  39 **ou** num contexto não declarado → 500 (Sefin, preservando o código original) / `E999`
  (ADN), sem remapear nem forjar código. A montagem da tabela recusa status que o contrato não
  declara para o contexto (`EMISSAO` 400/403/500, `CONSULTA` 400/401/403/404, `EVENTO`
  400/401/404/422, `ADN` 400/404).
- **Status sem código `E####` (`resposta_sem_codigo`):** `consultar_nfse` 400/401/403/404,
  `consultar_dps`/`verificar_dps` 400/404 e `consultar_evento` 401/404/422 não têm código no
  contrato nem no swagger oficial. `errors.py` guarda o texto oficial de cada um (`SEM_CODIGO`,
  citado por `operationId` do swagger Sefin) e monta o corpo do contexto **omitindo** `codigo`
  (o schema não o exige); o detalhe levantado pelo core vai em `complemento`. O ADN não tem status
  sem código — ali tudo passa por `traduzir_erro`.

### 3.6 `config.py`, `app.py`, `__main__.py`

- **`Settings` (frozen dataclass):** `porta`, `db_path`, `certs_dir`, `xsd_dir_101`,
  `xsd_dir_102`, `modo_mtls: bool`, `aceita_dps_sem_assinatura: bool`, `versao_aplicativo`,
  e os URIs/transforms do `ConfigXmlDsig` (RSA-SHA256 + C14N como padrão parametrizável, servido
  do composition root — nunca hardcoded em `core/signature.py`).
- **`create_app(settings)`:** abre/conecta o SQLite, cria schema, carrega validadores XSD, monta
  os adaptadores de assinatura/regras/builders, constrói os handlers (`EmitirNfse`,
  `RegistrarEvento`, `GetNfse`, `ConsultarDps`, `ListarEventos`, `DistribuirDFe`) e injeta nos
  routers; monta o mesmo router Sefin em `/SefinNacional` **e** `/API/SefinNacional`.
- **`__main__.py`:** `--port --db --reset --no-mtls --certs-dir`; `--reset` apaga/recria o DB;
  sobe `uvicorn` com `ssl_cert_reqs=OPTIONAL` (mTLS) ou HTTP (`--no-mtls`).

### 3.7 `data/*.json`

- `municipios.json` (código IBGE↔nome), `servicos.json` (código de serviço/cTribNac) e
  `parametrizacao.json` (alíquotas, regimes, retenções, benefício, convênio por município/serviço/
  competência). Subconjuntos mínimos para os 6 endpoints e os cenários configuráveis de `rules.py`.

### 3.8 Edge cases e idempotência

- **Idempotência de emissão:** `E0014` (já existe NFS-e p/ município/emitente/série/número) —
  re-emitir a mesma DPS não duplica; `DPS` persistida com `chave` vinculada.
- **`tpAmb=1` → `E0006`** antes de qualquer persistência (nenhuma NFS-e gravada).
- **`verificar_dps` (HEAD)** responde 200/404 **sem corpo**; `consultar_dps` devolve a chave.
- **Sobrevivência:** estado persiste entre reinícios (`SQLite`); `--reset` recria; NSU monotônico
  por inscrição via `proximo_nsu` atômico.
- **`consultar_evento`** sem correspondência (chave/tipo/sequencial) → 404; violação de rota →
  422 conforme contrato.


## 4. Testing Strategy

Segue `.harness/rules/testing.md` (TDD; pirâmide unit ≥70% / integração ≤25%).

### 4.1 Unit (≥70%, zero setup, fakes à mão, nunca `mock.patch` do core)

| Alvo | Casos |
|---|---|
| `rules.py` | cada `E####` dispara na condição correta; cenários configuráveis (`E0084`/`E0120`/`E0822`/`E0823`) variando a parametrização injetada; `E0006` com `tpAmb=1` **e** nada persistido; `E0015`/`E0008` com `agora` injetado; `E1289` com `vBC×alíquota`; `E9996` tpEmit 2/3 |
| `nfse.py` | NFS-e montada herda `@versao` (1.00/1.01), chave com DV válido, `1.02`→`LeiauteEmissaoNaoSuportado` |
| `eventos.py` | `101101`/`105102`; `subst`→`105102`; tipo não suportado→erro |
| `codec.py` | `codificar`↔`decodificar` roundtrip (gzip+base64 UTF-8) |
| `use_cases.py` | handlers com fakes de ports + callables: emissão feliz; cada erro de pipeline propaga; CQS (command devolve ID/status, query sem efeito); distribuição funde NFS-e+eventos por NSU; resolução de inscrição (`CnpjBase`/`Procuracao`) |
| `errors.py` | tabela `codigo→status/contexto`; `E1209` 403/401 no Sefin; `E0042`/`E1263` 400 no Sefin; `E2210` no ADN; fallback fora do catálogo → 500/`E999` |
| `config.py` | `Settings` valida invariantes (porta, dirs, URIs) |
| boundary de importação | `api → core` unidirecional (teste da 004 revalidado p/ os novos módulos); `rules`/`nfse`/`eventos` = stdlib; `codec` = stdlib; pydantic só em `api/models.py` |

### 4.2 Integration (≤25%, adaptadores reais; FastAPI via `httpx`/`TestClient`, sem servidor vivo)

| Alvo | Recurso real |
|---|---|
| `emitir_nfse` | TestClient + SQLite temporário + certificados `certs/generate.py` + XSDs reais: 201 com `nfseXmlGZipB64` que **valida contra o XSD NFSe**; cada `E####` de emissão retornado com status/corpo corretos |
| `consultar_nfse`/`consultar_dps`/`verificar_dps` | 200/400/404; HEAD **sem corpo**; estado sobrevive a reabrir o DB |
| `registrar_evento`/`consultar_evento` | cancelamento `101101`/`105102`; `E1831`/`E0812`/`E0822`/`E0823`/`E0714`; consulta por chave/tipo/sequencial |
| distribuição ADN | NSU monotônico por inscrição entre reinícios; `E2210`/`E2220`/`E2230`/`E2240`/`E2241`/`E2243`/`E2244`/`E2245`/`E2246`/`E2247`/`E999` |
| parametrização | 6 endpoints read-only a partir de `data/`; 200/400/404 |
| mTLS | ator extraído do OID `2.16.76.1.3.3`; Sefin sem OID → E1209; ADN sem cert/OID → E2210; `--no-mtls` infere ator da DPS |
| composition root | `create_app` com configurações distintas (`--no-mtls`, `--reset`) |

### 4.3 O que NÃO é testado aqui

- Revisão residual das descrições do contrato (`E1235` e `description` de schemas ainda com
  `*_v1.01`) para a redação "conforme `@versao`".
- Emissão plena **1.02** (RTC/IBS-CBS). E2e global/cobertura ≥80%/README — fase final.

### 4.4 Verificação de ferramentas

`uv run task lint` / `typecheck` / `test` limpos (ruff `PLR0913`/`PLR0915`; ty). Pre-commit e
pre-push via `node .harness/cli.mjs check`.


## Decisões e trade-offs — resumo

1. **Borda fina, pydantic só em `api/models.py`**, casing reproduzido byte-a-byte do contrato
   (inclusive a mistura camelCase/PascalCase da parametrização).
2. **Composition root único**; handlers com parâmetro-objeto para respeitar `PLR0913`/`PLR0915`
   sem service locator.
3. **Extensão mínima obrigatória da persistência 004** (NSU por inscrição + `num_seq_evento`)
   para cumprir os critérios de distribuição/`consultar_evento` — o spec não lista `ports.py`/
   `store.py` como alvo, mas os critérios os tornam inevitáveis.
4. **`rules.py`/`nfse.py`/`eventos.py` stdlib puros**; assinatura/validação orquestradas pelos use
   cases via adaptadores injetados (cada dependência externa continua no módulo dono).
5. **`errors.py` = tradutor único dos 39 códigos do contrato**, com tradução contextual Sefin×ADN;
   `E0042`/`E1263` incluídos (Anexo I, validação de DV); código fora do catálogo propaga como erro
   interno, sem código forjado.
6. **mTLS `OPTIONAL`** (sem handshake; erro de domínio) + `--no-mtls` inferindo ator da DPS;
   ambiente travado (`tipoAmbiente=2`/`HOMOLOGACAO`).
7. **1.02 validado, não emitido**: NFS-e herda `@versao` da DPS; `@versao="1.02"` → erro explícito
   (emissão 1.02 é roadmap), sem rebaixar silenciosamente.