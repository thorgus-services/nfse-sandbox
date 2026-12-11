# Technical Design: Núcleo de Domínio (core)

> Artefato de arquitetura da feature 004. Deriva do `spec.md`, das fontes normativas
> (`docs/notas-implementacao.md`, `docs/baseline.md`, XSDs em `docs/official/xsd/`) e das
> regras `.harness/rules/` (architecture, domain-model, dependency-injection, testing,
> toolchain). Este documento decide **como** o `core/` será estruturado; o `plan` quebra
> isso em tarefas verificáveis.

---

## 1. Architectural Decisions

### 1.1 Dois pacotes XSD carregados por `@versao` — nunca por inferência de conteúdo

- **Escolha:** `core/xsd.py` carrega **dois** validadores independentes —
  `docs/official/xsd/1.01/` e `docs/official/xsd/1.02/` — e seleciona qual aplicar lendo o
  atributo `versao` do elemento raiz (`DPS`, `NFSe`, `evento`, `pedRegEvento`).
  - `1.00` ou `1.01` → pacote 1.01 (é o que `TVerNFSe` do pacote 1.01 permite: `1\.00|1\.01`).
  - `1.02` → pacote 1.02 (`TVerNFSe` 1.02 = `1\.02`).
  - ausente ou fora de `{1.00, 1.01, 1.02}` → `E1235`.
- **Trade-off:** carregar dois schemas custa memória e um dicionário de dispatch, mas é a
  única forma de aceitar os dois leiautes (os `TVerNFSe` são mutuamente exclusivos — não há
  um pacote único capaz de validar ambos). Inferir a versão pela forma da chave foi
  explicitamente rejeitado no baseline: uma chave 1.02 só numérica é indistinguível de uma
  1.01 por regex (`docs/baseline.md` §3.1).
- **Localização dos XSDs (decisão de empacotamento):** os arquivos continuam como dados-fonte
  versionados em `docs/official/xsd/`. `core/xsd.py` **não** embute caminhos absolutos do
  repositório: recebe os dois diretórios (dois `pathlib.Path`) por injeção explícita no
  carregador. Quem decide de onde vêm (futuro `config.py` / composition root da feature
  `api/`) é o único ponto que conhece o filesystem. Isso respeita "explicit dependency
  injection from a single composition root" sem criar módulo fora da lista.
- **Integridade dos bytes oficiais:** o patch `TSSerieDPS` é aplicado **em memória**
  (`lxml.etree`), nunca reescreve os XSDs versionados; `docs/official/**` permanece
  byte-idêntico.

### 1.2 Patch `TSSerieDPS` somente no pacote 1.01

- O defeito `^0{0,4}\d{1,5}$` (âncoras literais) existe só em
  `tiposSimples_v1.01.xsd:161` (`^`, `\d` e `$` fora de classes XSD regex). O 1.02 já saiu
  corrigido (`[0-9]{1,4}|[0-8][0-9]{4}`, `tiposSimples_v1.02.xsd:163`).
- O loader aplica a correção `^0{0,4}[0-9]{1,5}$` **apenas** ao pacote 1.01 e só se o padrão
  literal defeituoso for encontrado; qualquer divergência inesperada falha alto (não patch
  cego). Nenhum patch ao 1.02.

### 1.3 Separação leitura × escrita via `typing.Protocol` (CQS), sem entidades ainda

- `core/ports.py` é o único dono das abstrações de persistência. Cada agregado tem **dois**
  ports: um de comando (escrita) e um de consulta (leitura) — nunca um port misto, nunca
  `ABC`, nunca nome `I*`.
- **Trade-off de escopo:** os builders de domínio (`core/nfse.py`, `core/eventos.py`) e o
  catálogo `errors.py` são a **feature seguinte**. Para não criar módulos fora da whitelist
  nem deixar os ports sem tipo, esta feature define em `ports.py` os **registros de troca**
  (`@dataclass(frozen=True)`) que os ports carregam — já tipados com os value objects `Chave`
  e `IdDps` (`core/ids.py`). Quando as entidades ricas chegarem, o mapeamento
  agregado ⇄ registro fica no builder, e os ports/`store.py` permanecem estáveis. É a menor
  superfície que satisfaz "CQS + frozen + core owns the ports" sem invadir a próxima feature.

### 1.4 Exceções de domínio locais ao módulo, carregando `E####` como dado

- **Escolha:** cada módulo em escopo define exceções **específicas e contextuais** com um
  atributo `codigo: str` (ex.: `"E1225"`). Não há hierarquia compartilhada de exceção nem
  catálogo central nesta feature.
- **Trade-off:** `.harness/rules/domain-model.md` ilustra um `DomainException` base, mas a
  spec proíbe criar módulo fora da lista (o catálogo `errors.py` é a próxima feature). A base
  comum e a tradução `E####`→resposta ficam para `errors.py`; aqui as exceções já carregam o
  código como dado, o que o shell futuro precisa. Nenhuma tradução HTTP/JSON nesta feature;
  nenhuma exceção é capturada dentro do core (só propaga).

### 1.5 `codec.py`, `ids.py` e `ports.py` 100% stdlib; `xsd`/`signature`/`store`/`certs` como adaptadores

- `core/codec.py`, `core/ids.py` e `core/ports.py` não fazem I/O e não importam nada além de
  stdlib (`ports.py` não está na linha "puro" da tabela de `.harness/rules/architecture.md`,
  mas é tratado como tal — só `dataclasses`/`typing`/`datetime`); `core/xsd.py` é o único
  módulo com `lxml`; `core/signature.py`, o único com `signxml`; `core/store.py`, o único com
  `sqlite3`; `certs/`, o único lugar com `cryptography`.
- A pureza é **executada por um teste de boundary de importação** (ver §4), não por convenção.

### 1.6 Algoritmos de assinatura/digest configuráveis, nunca constantes fixas

- Nenhuma fonte oficial nomeia digest/signature/canonicalização (`docs/notas-implementacao.md`
  §4.4). `core/signature.py` recebe os URIs (digest, signature, canonicalização, transforms) e
  o `id` de referência por injeção (um dataclass congelado `ConfigXmlDsig`). A hipótese
  RSA-SHA256 + C14N fica **fora** do core como valor padrão parametrizável — decisão de
  implementação, não regra oficial, e trocável sem editar lógica.

---

## 2. Component & Sequence Flow

### 2.1 Dependências entre componentes (fluxo unidirecional `api → core`)

```mermaid
flowchart TD
    subgraph core["src/nfse_sandbox/core (propriedade do domínio)"]
      ports["ports.py<br/>(Protocol CQS + registros frozen)"]
      codec["codec.py<br/>(stdlib puro)"]
      ids["ids.py<br/>(stdlib puro)"]
      xsd["xsd.py<br/>(só lxml)"]
      signature["signature.py<br/>(só signxml)"]
      store["store.py<br/>(só sqlite3)"]
    end
    subgraph certs["src/nfse_sandbox/certs"]
      gen["generate.py<br/>(cryptography)"]
      insp["inspect.py<br/>(cryptography)"]
    end
    docs["docs/official/xsd/1.01 + 1.02<br/>(bytes intactos)"]

    ports --> ids
    store --> ids
    store --> ports
    gen --> insp
    signature --> gen
    signature --> insp
    xsd --> docs
    xsd -. "valida após" .-> codec
    signature -. "valida após" .-> xsd

    style codec fill:#eef,stroke:#336
    style ids fill:#eef,stroke:#336
```

> Setas cheias indicam dependência de código; tracejadas, a ordem do pipeline (não import).
> Note: `xsd`, `signature` e `store` são adaptadores (podem I/O), mas continuam dentro de
> `core/` segundo a tabela de pureza; `certs/` é pacote irmão.

### 2.2 Pipeline de processamento de payload (emissão / evento), chamado pelo shell futuro

```mermaid
sequenceDiagram
    participant Shell as Camada api/ (feature seguinte)
    participant Codec as core/codec.py
    participant Xsd as core/xsd.py
    participant Sig as core/signature.py
    participant Store as core/store.py

    Shell->>Codec: decodificar(payload_base64)
    Codec-->>Shell: texto XML UTF-8 | E1225/E1226/E1228/E1229
    Shell->>Xsd: validar(xml, versa)
    Xsd-->>Shell: documento válido (pacote selecionado) | E1235
    Shell->>Sig: verificar_assinatura(xml, config)
    Sig-->>Shell: ok | E0714/E0717/E0718
    Shell->>Store: persistir(nfse/dps/evento) / proximo_nsu(...)
    Store-->>Shell: IDs / estado persistido
```

A orquestração acima é da **feature seguinte**; nesta feature os módulos são construídos e
testados isoladamente para que esse encadeamento apenas os invoque.

### 2.3 Fluxo de certificados (geração e inspeção)

```mermaid
flowchart LR
    gen["certs/generate.py"] -->|PEM CA/teste cli/servidor| pem[(arquivos ou bytes)]
    pem --> insp["certs/inspect.py"]
    insp -->|CNPJ/CPF do OID 2.16.76.1.3.3| titular["TitularCertificado (tipo + documento)"]
```

---

## 3. Data Contracts & Error Handling

### 3.1 `core/codec.py` — stdlib puro (sem I/O)

- **Contrato:** `decodificar(payload: str) -> str`. Entrada = base64(gzip(xml UTF-8)).
  Sequência: base64 → gzip → decodificar UTF-8. Saída = texto XML (string).
- **Erros (exception com `codigo`):**
  | Código | Condição |
  |---|---|
  | `E1225` | falha em base64 ou gzip (payload não é gzip+base64 válido) |
  | `E1229` | bytes pós-gzip não decodificam como UTF-8 |
  | `E1226` | XML malformado (checagem de well-formedness via stdlib `xml.etree`) |
  | `E1228` | uso de prefixo de namespace no payload |
- **Ponto de atenção (decisão de implementação, não norma):** o bloco `ds:Signature` do
  XMLDSig é legítimo e **usa** o prefixo `ds:`. A detecção de `E1228` deve mirar prefixos no
  **payload** (elementos/atributos) e **não** o prefixo sancionado `ds:`. Como `codec.py` é
  stdlib puro, a checagem usa `xml.etree`/varredura textual e uma whitelist explícita do
  prefixo `ds:`. Se o sentido oficial divergir, o ajuste fica localizado aqui (e no teste).

### 3.2 `core/xsd.py` — só `lxml`

- **Contrato:** `carregar_validadores(dir_101: Path, dir_102: Path) -> ValidadoresXml`,
  seguido de `ValidadoresXml.validar(xml: str) -> None` (levanta em erro). O `@versao` decide
  o pacote; o patch `TSSerieDPS` é aplicado apenas ao 1.01 no carregamento.
- **Erros:** `SchemaInvalido` → `E1235` (versão ausente/desconhecida **ou** documento inválido
  contra o pacote selecionado).

### 3.3 `core/ids.py` — stdlib puro, value objects imutáveis

- **Tipos (frozen dataclasses):** `Leiaute` (enum `V1_01`/`V1_02`), `Chave` (literal `NFS` +
  50 posições) e `IdDps` (literal `DPS` + 42 posições). `parse(valor, leiaute)` e `build(...)`
  devolvem novas instâncias; o leiaute é **parâmetro explícito**.
- **Dois leiautes:** 1.01 numérico (`NFS[0-9]{50}`); 1.02 com posições alfanuméricas 10–23
  (inscrição) e 46–49 (código aleatório) → `NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`.
  A forma não escolhe o leiaute.
- **DV (módulo 11, caso 1.01 numérico — verificado em DANFSe real):** pesos `2..9` cíclicos da
  direita para a esquerda sobre os 49 primeiros dígitos; `dv = 11 - (soma % 11)`. Vetor
  sintético anonimizado `resto=2 → dv=9` (derivado do DANFSe real; nunca o vetor real).
- **Lacunas declaradas (não implementadas como fato):**
  - `resto ∈ {0, 1, 10}` → a fórmula crua produz 11/10 (dois dígitos); o clamp oficial **não
    está documentado**. O módulo deixa explícito no código e em teste marcado como não
    verificado; nenhum clamp é inventado.
  - 1.02 **alfanumérico** (letras): o "módulo 11 sobre representação numérica" é citado, o
    mapeamento não. A validação com letras fica **declarada como lacuna**; só o subconjunto
    numérico 1.02 usa o algoritmo verificado.
- **Códigos cobertos:** `E0004` (IdDps fora do formato), `E1263` (chave ≠ concatenação/DV),
  `E0042` (DV da chave substituída). Cada um é atributo `codigo` da exceção correspondente.

### 3.4 `core/signature.py` — só `signxml`

- **Contrato:** `assinar(xml, certificado/chave, ConfigXmlDsig) -> str` (enveloped
  `Reference #Id`); `verificar(xml, ConfigXmlDsig, aceita_dps_sem_assinatura) -> None`.
  O `accept bool` configura o fluxo Emissor Web (DPS opcional).
- **ConfigXmlDsig (frozen):** URIs de digest, signature, canonicalização e transforms, plus o
  nome do atributo `Id` de referência (`atributo_id`) e o caminho até o nó do emitente no
  documento (`caminho_emitente`) — usados por `E0718`. Tudo obtido por injeção, sem constantes
  fixas.
- **Erros:** `AssinaturaInvalida` → `E0714` (integridade/reference/digest); `AssinaturaAusente`
  → `E0717` (quando não configurada a aceitação); `AssinanteDivergente` → `E0718` (CNPJ do
  certificado, extraído via `certs/inspect.py`, divergindo do emitente no documento).

### 3.5 `core/store.py` — o único módulo com `sqlite3`; `core/ports.py` — Protocol CQS

- **Ports (principais, com registros frozen associados):**
  | Agregado | Comando (escrita) | Consulta (leitura) |
  |---|---|---|
  | NFS-e | `NfseCommandPort` (persistir) | `NfseQueryPort` (por chave, existe) |
  | DPS | `DpsCommandPort` (persistir, vincular chave) | `DpsQueryPort` (por IdDps) |
  | Evento | `EventoCommandPort` (persistir) | `EventoQueryPort` (por NFS-e/NSU) |
  | NSU | `NsuCommandPort` (`proximo_nsu(inscricao)`) | `NsuQueryPort` (`nsu_atual(inscricao)`) |
- **Registros (frozen, em `ports.py`):** `RegistroNfse`, `RegistroDps`, `RegistroEvento`,
  `RegistroNsu` — usando `Chave`/`IdDps` onde couber. `store.py` converte para colunas SQLite
  (TEXT/INTEGER, campos primitivos) e de volta.
- **Tabelas:** `nfse` (chave PK, id_dps, versao, xml, dh_emissao), `dps` (id_dps PK, versao,
  xml, chave FK opcional), `evento` (id/NSU, chave_ref, codigo_evento, xml), `nsu` (inscricao
  PK, valor). `proximo_nsu` é atômico e **persiste** (`UPDATE ... RETURNING` ou transação) —
  o NSU sobrevive a reinício e é monotônico por inscrição.
- **Ciclo de vida:** `conectar(path) -> Connection`; `criar_esquema(conn)` idempotente;
  reexecução recria sem corromper quando o arquivo é apagado. Dataclasses congeladas de linha;
  comandos nunca retornam dados computados de domínio (CQS); estado cresce apenas por comando.

### 3.6 `certs/generate.py` e `certs/inspect.py` — só `cryptography`

- **Geração:** CA de teste autoassinada → e-CNPJ/e-CPF de cliente (SAN `otherName` OID
  `2.16.76.1.3.3`, valor = CNPJ 14 dígitos ou CPF 11, `IA5String` ou `UTF8String`) →
  certificado de servidor. Saída em PEM (bytes/str), com metadados (CN, validade, serial)
  injetados; sem escrita implícita em disco.
- **Inspeção:** `inspecionar_titular(cert: bytes) -> TitularCertificado` (frozen
  `tipo ∈ {"CNPJ","CPF"}`, `documento: str`). Aceita `IA5String` **e** `UTF8String`.
  Ausência do OID → `CertificadoSemCnpjCpf` (`E1209`).

### 3.7 Tratamento de erros e limites

- Toda regra vira exceção de domínio **levantada no core**, de propósito, sem `try/except` no
  core (o shell futuro traduz). Cada exceção carrega `codigo` com o literal `E####`.
- Nenhum módulo captura exceção alheia; adaptadores (`xsd`/`signature`/`store`) propagam
  falhas de infraestrutura como erros próprios contextualizados, não como regra de negócio.

---

## 4. Testing Strategy

Seguindo `.harness/rules/testing.md` (TDD, pirâmide unit ≥70% / integração ≤25%).

### 4.1 Unit (≥70%, zero setup, <100ms, sem mock do core)

| Alvo | Casos |
|---|---|
| `codec.py` | base64 inválido→E1225; gzip inválido→E1225; UTF-8 inválido→E1229; XML malformado→E1226; prefixo de namespace→E1228; `ds:` **não** mascarado como E1228; roundtrip feliz |
| `ids.py` | parse/build nos dois leiautes; leiaute explícito (1.02 numérico rejeitado como 1.01 e vice-versa em DV/formato); DV do vetor sintético anonimizado (`resto=2 → dv=9`); `resto 0/1/10` marcado não verificado; padrão alfanumérico 1.02; E0004/E1263/E0042 |
| `ports.py` | fakes à mão implementam cada Protocol; contract tests para cada método; CQS respeitado (query sem efeito, command sem retorno de domínio) |
| boundary de importação | `core/{ids,codec,ports}` (e `core/__init__`) sem imports de I/O/terceiros; `sqlite3` só em `store.py`; `lxml` só em `xsd.py`; `signxml` só em `signature.py`; `cryptography` só em `certs/` |
| exceções | cada exceção carrega o `codigo` esperado |

### 4.2 Integration (≤25%, adaptadores reais, nunca mock do domínio)

| Alvo | Recurso real |
|---|---|
| `xsd.py` | `lxml` real + XSDs versionados reais de `docs/official/xsd/`; seleção por `@versao` (1.00→1.01, 1.01→1.01, 1.02→1.02, ausente/outro→E1235); patch `TSSerieDPS` **só no 1.01**; bytes do XSD inalterados após carregamento |
| `signature.py` | `signxml` real + certificados gerados por `certs/generate.py`; assinar→verificar roundtrip; E0714 (integridade quebrada), E0717 (DPS sem assinatura configurável), E0718 (cert de CNPJ ≠ emitente) |
| `store.py` | SQLite temporário real; persistência sobrevive a reabertura da conexão; idempotência de esquema; NSU monotônico entre reinícios; fakes como leitura em `ports` |
| `certs/` | certificados gerados localmente; inspetor lê CNPJ/CPF de OID em `IA5String` **e** `UTF8String`; ausência→E1209 |

### 4.3 O que NÃO é testado aqui

- FastAPI/`httpx` (a `api/` é a feature seguinte); código de evento/`rules.py`; builds de
  NFS-e/eventos; e2e emissão→consulta→ADN; cobertura global da fase final.

### 4.4 Verificação de ferramentas

- `uv run task lint` (ruff com `PLR0913`/`PLR0915`), `uv run task typecheck` (`ty`), `uv run
  task test` limpos; marcadores `unit`/`integration` em `--strict-markers`. Pre-commit e
  pre-push via `node .harness/cli.mjs check`.

---

## Decisões e trade-offs — resumo

1. **Dois validadores XSD escolhidos por `@versao`**, sem inferência; XSDs ficam em `docs/`
   e são injetados por caminho (composition root decide o filesystem).
2. **Patch `TSSerieDPS` só no 1.01, em memória, idempotente e checado** — bytes oficiais intactos.
3. **Ports CQS por agregado**, com registros frozen em `ports.py` como ponte para as entidades
   da feature seguinte — muda só o builder, não o store.
4. **Exceções locais ao módulo** carregando `E####` como `codigo`; base comum e catálogo ficam
   para `errors.py` (respeitando a whitelist de módulos da spec).
5. **Algoritmos de assinatura configuráveis** por injeção (nenhuma fonte oficial nomeia); DV
   numérico 1.01 verificado contra DANFSe real; lacunas (`resto 0/1/10`, mapeamento
   alfanumérico) declaradas, nunca inventadas.
6. **Pureza executada por teste de boundary de importação** — `core/{codec,ids}=stdlib`,
   `store=sqlite3`, `xsd=lxml`, `signature=signxml`, `certs=cryptography`.