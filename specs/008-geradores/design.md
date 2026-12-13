# Technical Design: Geradores de certificados e exemplos (008)

> Blueprint dos dois scripts prometidos pelo README (`scripts/gen_certs.py`,
> `scripts/gen_examples.py`) e do corpus commitado `examples/`. Pré-requisito: `spec.md`
> aprovado. Nenhuma mudança de regra de negócio em `core/`/`api/` — os scripts são adapters
> de borda que reusam a stack existente.

## 1. Architectural Decisions

### AD-1 — Scripts como adapters finos de borda; `core/` intocado
- **Chosen Approach:** `scripts/` é camada de shell (I/O permitido): `gen_certs.py` traduz
  CLI → `certs/generate.py` → PEM em disco; `gen_examples.py` compõe `create_app` +
  `TestClient` e grava artefatos. Criptografia só via `certs/`, assinatura só via
  `core/signature.assinar`, transporte só via `core/codec`, identificadores só via
  `core/ids`, validação só via `core/xsd`. Nenhum import direto de
  `cryptography`/`lxml`/`signxml`/`sqlite3`/`pydantic` nos scripts.
- **Trade-offs:** o teste de fronteira de imports (`tests/unit/core/test_import_boundary.py`)
  varre apenas `src/` — a disciplina em `scripts/` é garantida por revisão + os mesmos
  limites do `AGENTS.md`, não pelo teste. Alternativa (estender o teste a `scripts/`) foi
  rejeitada: mudaria um teste de arquitetura sem decisão de arquitetura nova; os scripts
  seguem a mesma tabela por convenção. `scripts/` já está em `task lint|format|typecheck`.

### AD-2 — `gen_examples` em processo, com recursos efêmeros
- **Chosen Approach:** `tempfile.TemporaryDirectory` para SQLite + certificados de teste
  gerados na hora via `certs/generate.py` (mesmo padrão de `tests/integration/test_app.py`);
  `Settings(modo_mtls=False, aceita_dps_sem_assinatura=False, ...)` apontando para os XSDs
  oficiais em `docs/official/xsd/{1.01,1.02}`; `create_app(settings)` + `TestClient` (sem
  servidor HTTP, sem uvicorn). O ator é inferido do payload — exatamente o modo `--no-mtls`
  do fluxo de curl do README.
- **Trade-offs:** não exige `certs/` nem `var/` pré-existentes e não toca o banco do
  usuário; em contrapartida, os exemplos assinados carregam um certificado efêmero (não o
  `emitente.crt` que o usuário gera com `gen_certs`). Isso é correto: o simulador não valida
  cadeia, e o corpus não deve depender de material local gitignored. Reusar a bancada de
  `test_app.py` diretamente foi rejeitado (fixtures de teste não são API de script); o
  script replica o padrão mínimo (certs → Settings → create_app → TestClient).

### AD-3 — Matriz de cenários: um único emitente, ordem fixa de emissão
- **Chosen Approach:** todas as DPS usam o mesmo emitente fictício
  `CNPJ 11222333000181` (DV válido, o mesmo do contrato) e o município `3550308`
  (caminho feliz da parametrização — sem prazo/limite apertados de E0822/E0823).
  Cenários variam `regTrib`/`toma`/`subst`/`versao`, não o emitente. Ordem de emissão
  fixa (contadores do `app.py` começam do zero a cada `create_app`):

  | # | DPS | Cenário | NFS-e | Evento gerado |
  |---|-----|---------|-------|---------------|
  | 1 | `dps-101-regime-normal.xml` | regime normal (`opSimpNac=1`), com alíquota | sim | — |
  | 2 | `dps-101-mei-simples.xml` | MEI/Simples (`opSimpNac=2`), **sem alíquota** (E0625) | sim | — |
  | 3 | `dps-101-tomador-cpf.xml` | tomador e-CPF fictício `12345678909` (DV válido) | sim | — |
  | 4 | `dps-101-substituicao.xml` | `subst/chSubstda` = chave da NFS-e #1 | sim | `105102` **pedido** contra a NFS-e #1 (AD-8) |
  | 5 | `dps-102-numerica.xml` | leiaute 1.02, CNPJ/chave somente numéricos | sim | — |
  | 6 | `dps-101-sem-assinatura.xml` | variante Emissor Web (sem `ds:Signature`) | **não** (AD-4) | — |

  Os dois eventos do corpus são `pedRegEvento` assinados pelo emitente: o `105102`
  sobre a **NFS-e #1** (vinculado à #4) e o `101101` (`cancelamento.json`) sobre a
  **NFS-e #2** — a #1 já foi cancelada pelo `105102` da substituição. `nDPS` distintos
  (100/200/300/400/500, série `1`) para não disparar E0014 (unicidade
  município/emitente/série/número).
- **Trade-offs:** um emitente único mantém o fluxo mTLS do README viável com um só
  `emitente.crt` (E0718 exige signatário = emitente); o cenário MEI com o mesmo CNPJ do
  regime normal é fictício por construção (o simulador não cruza cadastro RFB). MEI sem
  alíquota evita E0625; a ordem fixa é o que torna `emissao-substituicao.json` e
  `cancelamento.json` replayáveis (referenciam chaves determinísticas das emissões #1/#2).
  Alternativa (emitentes distintos por cenário) foi rejeitada: quebraria o curl mTLS com
  um certificado só e multiplicaria material de teste sem ganho de cobertura.

### AD-4 — Variante sem assinatura é artefato DPS-only
- **Chosen Approach:** `dps-101-sem-assinatura.xml` é commitado apenas como DPS (sem
  NFS-e correspondente, sem request JSON). A CLI (`__main__.py`) fixa
  `aceita_dps_sem_assinatura=False` e **não tem flag** para o modo Emissor Web; adicionar
  essa flag mudaria `__main__.py`/`config.py` (fora do escopo). O comportamento E0717 ×
  aceite é provado nos testes de integração em processo (`Settings` com a flag ligada).
- **Trade-offs:** o corpus não promete um fluxo de curl que a CLI não reproduz; em
  contrapartida a variante sem assinatura não tem NFS-e de exemplo. Aceitável: o cenário
  Emissor Web é material de teste de borda, não o caminho feliz do README.

### AD-5 — Fronteira de determinismo: payloads replayáveis, XML de resposta é snapshot
- **Chosen Approach:** datas fixas no passado nas DPS/pedido (`dhEmi=2026-12-01T12:00:00-03:00`,
  `dCompet=2026-12-01`, `dhEvento=2026-12-02T09:00:00-03:00`) — E0008/E0015 nunca disparam
  no replay. Determinísticos entre instâncias: chave/Id/DV (contadores + `core/ids`),
  número da NFS-e, e os payloads `requests/*.json` (`core/codec` fixa MTIME=0 no gzip).
  **Não** determinísticos entre regenerações: chaves RSA/serials dos certs efêmeros
  (logo `ds:Signature`/`ds:X509Certificate`) e `dhProc`/instantes de processamento
  (`datetime.now` no `app.py`). O corpus commitado é um snapshot; regenerar sobrescreve
  com exit 0 (idempotência de execução, não de bytes).
- **Trade-offs:** testes dos exemplos commitados verificam XSD + DV + composição da
  chave/Id + `@versao` herdada — nunca bytes de assinatura nem timestamps. E0822 não
  ameaça o replay: o prazo compara `agora` do request com `dhProc` da NFS-e (ambos
  "agora" na instância nova), não com o `dhEvento` fixo do pedido. Alternativa
  (injetar relógio/chaves fixas para byte-estabilidade) exigiria mudar `app.py` — fora
  do escopo.

### AD-6 — `gen_certs` valida forma, não DV
- **Chosen Approach:** CLI `argparse`: `--cnpj` (obrigatório, 14 dígitos), `--cpf`
  (opcional, 11 dígitos), `--certs-dir` (default `certs/`, nome alinhado com a CLI do
  servidor). Rejeita documento malformado (não-dígito/tamanho errado) via
  `parser.error` (exit 2) **antes** de gerar qualquer chave. Validade fixa
  `2020-01-01 → 2100-01-01` UTC (lição signxml: `notBefore`/`notAfter` são checadas
  mesmo sem validação de cadeia). Escrita idempotente (sobrescreve; `mkdir` exist_ok).
- **Trade-offs:** o DV dos documentos é garantido pela escolha dos valores fictícios
  (`11222333000181`, `12345678909`), não por validação no script: `core/` não implementa
  validador de DV de CNPJ/CPF (E2246/E2247 são deliberadamente não implementados) e
  inventar o algoritmo no script violaria "regras de negócio só no core". O script
  tampouco reimplementa criptografia — só orquestra `certs/generate.py` e grava PEM.

### AD-7 — Sensor dedicado de exemplos no pre-push; `.gitignore` ancorado
- **Chosen Approach:** nova task `examples = "pytest tests/integration/examples -q"` no
  `pyproject.toml`; `.harness/config.json` passa a
  `"pre-push": ["uv run task check", "uv run task examples"]`. O teste dos exemplos
  commitados também roda no `task test` (é rápido); o sensor dedicado torna o gate de
  exemplos explícito e independente de marcadores. `.gitignore`: ancorar `var/` →
  `/var/` (lição: `dir/` solto casa em qualquer profundidade); `/certs/` já está
  ancorado; `examples/` permanece rastreado.
- **Trade-offs:** redundância controlada (o teste roda duas vezes no pre-push) em troca
  de um gate nomeado e estável para as fases seguintes. `xmllint` fica como validação
  independente opcional do README — o sensor não depende de ferramenta externa.
  `.gitattributes` não muda: os XML de `examples/` nascem LF e a normalização
  `autocrlf=input` é inócua para material gerado (diferente de `docs/official/**`).

### AD-8 — `105102` é pedido pelo script, não gerado pela emissão com `subst`
- **Chosen Approach:** o corpus obtém o `105102` de um `pedRegEvento` assinado pelo emitente
  (`POST /nfse/{chave#1}/eventos`), exatamente como o `101101`. A DPS #4 continua declarando
  `subst/chSubstda` = chave da #1 (prova de que o campo é aceito e de que `E0042` passa com a
  nota já distribuída), mas **não** se conta com a geração automática do evento.
- **Por quê (lacuna encontrada em T03):** `EmitirNfse._conferir_substituicao`
  (`core/use_cases.py`) devolve `None` quando `Operacao.autor_evento_fiscal` não está
  configurado, e o composition root (`app.py::_operacao`) nunca o passa — `config.Settings`
  não tem o campo. Medido: emissão #4 → `201` e `select … from evento` vazio. O fluxo só é
  exercitado hoje por testes unitários que injetam o valor.
- **Trade-offs:** o `105102` fica autorizado pelo `CNPJAutor` do emitente, enquanto o Anexo II
  marca o município emissor (`MEmis`) como autor desse evento — fidelidade menor, deliberada e
  a ser documentada no `examples/README.md` (T05). Alternativa rejeitada: ligar
  `autor_evento_fiscal` em `config.py`/`app.py`/`__main__.py`, que mudaria a stack
  (não-objetivo de 008: "lacuna de core encontrada vira ciclo próprio") e ainda dependeria de
  um CNPJ de município que nenhuma fonte do corpus nomeia. A lacuna vai para
  `.harness/lessons.md` no `retro` e para um ciclo próprio de wiring.

## 2. Component & Sequence Flow

```mermaid
flowchart LR
    subgraph scripts["scripts/ (shell, I/O)"]
        GC[gen_certs.py]
        GE[gen_examples.py]
    end
    subgraph stack["stack existente (intocada)"]
        CERTS[certs/generate.py]
        APP[app.create_app]
        SIG[core/signature.py]
        CODEC[core/codec.py]
        XSD[core/xsd.py]
        IDS[core/ids.py]
    end
    GC -->|orquestra| CERTS
    GC -->|PEM| DISCO[(certs/ gitignored)]
    GE -->|certs efêmeros| CERTS
    GE -->|Settings + TestClient| APP
    GE -->|assina DPS/pedido| SIG
    GE -->|gzip+b64| CODEC
    GE -->|valida XML| XSD
    GE -->|confere chave/DV| IDS
    GE -->|artefatos| EX[(examples/ commitado)]
```

```mermaid
sequenceDiagram
    participant S as gen_examples.py
    participant T as TemporaryDirectory
    participant A as create_app + TestClient
    participant X as core/xsd (ValidadoresXml)

    S->>T: certs efêmeros (CA/emitente/servidor) + SQLite
    S->>A: Settings(modo_mtls=False, aceita_sem_assinatura=False)
    loop ordem fixa #1..#5 (AD-3)
        S->>S: monta DPS (template string, datas fixas)
        S->>S: assinar(xml, material, CONFIG_DSIG_DPS)
        S->>X: validar DPS assinada (XSD do leiaute)
        S->>A: POST /SefinNacional/nfse {dpsXmlGZipB64}
        A-->>S: 201 {chaveAcesso, nfseXmlGZipB64}
        S->>S: Chave.parse(chave, leiaute) — DV conferido
        S->>S: grava dps/*.xml, nfse/*.xml (decodificado), requests/*.json
    end
    Note over S,A: os dois eventos são pedidos (AD-8) — a emissão #4 não gera o 105102
    S->>S: monta pedRegEvento 105102 (chNFSe #1, chSubstituta #4), assina (config pedido)
    S->>A: POST /nfse/{chave#1}/eventos {pedidoRegistroEventoXmlGZipB64}
    A-->>S: 201 {eventoXmlGZipB64} → eventos/{pedido,evento}-substituicao-105102.xml
    S->>S: monta pedRegEvento 101101 sobre chave #2, assina (config pedido)
    S->>A: POST /nfse/{chave#2}/eventos {pedidoRegistroEventoXmlGZipB64}
    A-->>S: 201 {eventoXmlGZipB64}
    S->>S: grava eventos/pedido-*.xml, evento-cancelamento-101101.xml, cancelamento.json
    S->>X: valida todo XML gravado (pacote do leiaute correto)
    S->>T: cleanup automático (exit 0)
```

Notas de fluxo:
- O `105102` **não** vem no corpo da emissão (`resposta_de_emissao` só carrega a NFS-e) e a
  rota automática (`EmitirNfse._conferir_substituicao`) está desligada na app montada — ver
  AD-8. O pedido assinado do próprio `105102` é o caminho do script; a leitura por
  `GET /nfse/{chave#1}/eventos/105102/1` é provada no teste de replay.
- `gen_certs.py` é linear: parse → validação de forma → CA → cliente(e-CNPJ) →
  servidor → (opcional e-CPF) → grava 6/8 arquivos PEM. Sem rede, sem banco.

## 3. Data Contracts & Error Handling

### Inputs / Outputs

**`gen_certs.py`** — CLI: `--cnpj` (14 dígitos, obrigatório), `--cpf` (11 dígitos,
opcional), `--certs-dir` (default `certs/`). Saída (PEM, chave privada PKCS8 sem senha):

| Arquivo | Conteúdo | Consumidor |
|---|---|---|
| `ca.crt` / `ca.key` | CA autoassinada de teste | `--ssl_ca_certs` do uvicorn / inspeção |
| `emitente.crt` / `emitente.key` | e-CNPJ do `--cnpj` (OID 2.16.76.1.3.3) | cliente mTLS do curl **e** material de assinatura do `create_app` |
| `servidor.crt` / `servidor.key` | cert de servidor assinado pela CA | handshake TLS do `__main__.py` |
| `tomador.crt` / `tomador.key` | e-CPF do `--cpf` (só com `--cpf`) | cliente mTLS alternativo |

**`gen_examples.py`** — sem argumentos obrigatórios; regenera `examples/` na raiz do
repositório (caminho derivado de `__file__`, como `__main__.py` faz com `_RAIZ`):

```
examples/
├── README.md                        # ordem de replay + fronteira de determinismo (AD-5)
├── dps/                             # 6 XML (4×1.01 + 1×1.02 + sem assinatura)
│   ├── dps-101-regime-normal.xml
│   ├── dps-101-mei-simples.xml
│   ├── dps-101-tomador-cpf.xml
│   ├── dps-101-substituicao.xml
│   ├── dps-102-numerica.xml
│   └── dps-101-sem-assinatura.xml
├── nfse/                            # 5 XML emitidos pelo simulador (@versao herdada)
│   ├── nfse-101-regime-normal.xml
│   ├── nfse-101-mei-simples.xml
│   ├── nfse-101-tomador-cpf.xml
│   ├── nfse-101-substituicao.xml
│   └── nfse-102-numerica.xml
├── eventos/                          # 4 XML: 2 pedidos assinados + 2 eventos do simulador
│   ├── pedido-substituicao-105102.xml    # pedRegEvento 105102 (chNFSe #1, chSubstituta #4)
│   ├── evento-substituicao-105102.xml    # evento assinado pelo simulador (201)
│   ├── pedido-cancelamento-101101.xml    # pedRegEvento assinado pelo "contribuinte"
│   └── evento-cancelamento-101101.xml    # evento assinado pelo simulador (201)
└── requests/                        # JSON do contrato, payload gzip+base64
    ├── emissao.json                 # DPS #1 — PRIMEIRA emissão de uma instância nova
    ├── emissao-mei-simples.json     # DPS #2
    ├── emissao-tomador-cpf.json     # DPS #3
    ├── emissao-substituicao.json    # DPS #4 (chSubstda = chave da NFS-e #1)
    ├── emissao-102.json             # DPS #5
    ├── substituicao.json            # pedRegEvento 105102 sobre a chave da NFS-e #1
    └── cancelamento.json            # pedRegEvento 101101 sobre a chave da NFS-e #2
```

- Shape dos requests: exatamente o corpo do contrato — `{"dpsXmlGZipB64": "..."}` e
  `{"pedidoRegistroEventoXmlGZipB64": "..."}` (`api/models.py`), sem campos extras.
- Chaves/Ids/DV nascem do `core/ids` via emissão real — nunca o placeholder do contrato.
- `examples/README.md` documenta a ordem de replay (emissão #1 antes de
  `emissao-substituicao.json` e de `substituicao.json`; #2 antes de `cancelamento.json`) e
  que os XML de `nfse/`/`eventos/` são snapshots (assinatura/timestamps de geração),
  enquanto `requests/` + chaves são replayáveis numa instância `--no-mtls` nova.

### Edge Cases & Fallbacks
- **Documento malformado** (`gen_certs`): `parser.error` → exit 2, nada gerado.
- **Falha de geração/emissão** (`gen_examples`): qualquer resposta ≠ esperada aborta
  com o corpo do erro em stderr e exit 1 (fail-fast; corpus parcial sobrescrito é
  aceitável — a regeneração seguinte completa). Sem retry, sem fallback silencioso.
- **Idempotência**: ambos sobrescrevem arquivos existentes (`mkdir(parents=True,
  exist_ok=True)`); segunda execução termina exit 0. Bytes diferem entre execuções
  (AD-5) — isso é documentado, não é erro.
- **E0014** (duplicidade): `nDPS` distintos por cenário; replay na mesma ordem reproduz
  as mesmas chaves sem colidir com estado anterior **desde que a instância seja nova**
  (`--reset` ou `var/` inexistente) — documentado no `examples/README.md`.
- **E0008/E0015/E0822**: neutralizados por construção (AD-5: datas fixas no passado;
  prazo de cancelamento medido sobre `dhProc` recente).
- **E0625**: cenário MEI sem alíquota. **E0718**: emitente único = titular do cert
  efêmero que assina. **E0042**: `chSubstda` referencia NFS-e já emitida/distribuída (#1).
- **Validação cruzada de leiaute**: cada XML valida somente no pacote do seu `@versao`
  (`ValidadoresXml` escolhe o pacote pela raiz); NFS-e 1.02 contra 1.01 (e vice-versa)
  deve falhar — coberto por teste dedicado.
- **Dados fictícios**: apenas `11222333000181` / `12345678909` e textos sintéticos;
  nenhum dado fiscal real (lição permanente).

## 4. Testing Strategy

- **Unit Tests:** nenhum novo em `core/` (core intocado). Os scripts não têm lógica de
  negócio testável isoladamente — a validação de forma do CLI é coberta na integração.
- **Integration / Contract Tests** (TDD: teste primeiro, sempre):
  - `tests/integration/scripts/test_gen_certs.py` — geração em `tmp_path`: arquivos
    esperados existem (com/sem `--cpf`), PEM carregável, OID do documento correto via
    `certs/inspect.py`, validade 2020–2100, CNPJ/CPF malformado → exit 2 sem arquivos,
    reexecução sobrescreve sem erro.
  - `tests/integration/scripts/test_gen_examples.py` — execução em diretório temporário
    (sem `certs/`/`var/` pré-existentes): exit 0, árvore de artefatos completa, todo XML
    valida no XSD do leiaute, DV das chaves confere (`ids.Chave.parse`), `@versao`
    herdada, `emissao.json`/`cancelamento.json` com o shape do contrato, reexecução
    idempotente. Variante sem assinatura: E0717 com flag desligada e 201 com
    `aceita_dps_sem_assinatura=True` (bancada própria, mesmo padrão de `test_app.py`).
  - `tests/integration/examples/test_exemplos_commitados.py` — valida o corpus
    **commitado**: XSD do leiaute correto para todo XML, DV/shape de chave e Id,
    validação cruzada 1.01×1.02 reprovada nos dois sentidos, requests decodificáveis
    (`codec.decodificar`) e coerentes com os XML de `dps/`/`eventos/`. Nunca compara
    bytes de assinatura/timestamps (AD-5).
  - Replay de ponta a ponta (emissão #1 → substituição → cancelamento na ordem do
    `examples/README.md`) é exercido pelo teste de `gen_examples` via TestClient —
    sem servidor HTTP vivo (regra de teste do projeto).
- **Sensors:** `pre-commit` inalterado (só `tests/unit`); `pre-push` ganha
  `uv run task examples` (AD-7). Marcar `slow` apenas se a medição mostrar >1 s por
  teste de script (geração RSA domina o custo); o teste dos exemplos commitados deve
  permanecer rápido (só validação XSD/parse).
- **Ferramentas:** sem novas dependências; `httpx`/`TestClient` já no grupo dev.
  `ruff format` nos arquivos tocados (lição: lint verde ≠ format limpo).
