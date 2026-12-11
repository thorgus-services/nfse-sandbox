# Current State: Implementation — complete
- **Active Feature:** `specs/004-core`
- **SDD Phase:** Implementation complete (`tasks.md` 8/8)
- **Progress:** 8/8 tasks completed
- **Last Commit:** T08 — teste de boundary de importação (pureza) + verificação final
- **Sensor Status:** `uv run task check` (85 testes) e pre-commit/pre-push passando

## Immediate Next Step
- `retro` — destilar lições em `.harness/lessons.md` e resetar o estado ativo.
- Antes do retro, revisar e mesclar o PR de `feat/004-core` (rebase) se ainda aberto.

## Critical Context (Do Not Forget)
- T08 entregou `tests/unit/core/test_import_boundary.py` (8 casos): lê o pacote com `ast`
  (nenhum import executado) e faz valer a tabela de pureza de
  `.harness/rules/architecture.md` — whitelist do layout canônico (raiz
  `__init__/config/errors`; `core/*` da tabela; `certs/{__init__,generate,inspect}`; qualquer
  módulo sob `api/`), stdlib puro para `core/{__init__,ids,codec,ports}` (proíbe módulos de
  I/O e import dinâmico além de terceiros), exclusividade `sqlite3`→`core/store.py`,
  `lxml`→`core/xsd.py`, `signxml`→`core/signature.py`,
  `cryptography`→`certs/{generate,inspect}.py`, e `core` sem
  `fastapi`/`pydantic`/`starlette`/`uvicorn` nem `nfse_sandbox.api`.
  - Imports relativos são resolvidos pelo pacote do arquivo; o teste falha se aparecer
    `__import__` ou `importlib.import_module`, para a varredura estática não ser burlável.
  - `core/ports.py` é tratado como puro (stdlib) apesar de não estar na tabela explícita.
    `core/signature.py` importa `nfse_sandbox.certs` (permitido pelo design §2.1).
  - A whitelist já inclui módulos canônicos futuros (`rules`, `nfse`, `eventos`), então a
    feature seguinte não precisa editá-la para criar módulos previstos.
- AC #9 verificada por inspeção: `docs/notas-implementacao.md` §7.1 mantém o vetor real do
  DANFSe fora do repositório (arquivo local não versionado); vetores de teste são sintéticos
  (inscrição zerada) e o único vetor "real" citado é o placeholder do contrato, com DV
  inválido. Não há camada `api/` nesta feature (nenhuma regra de negócio em borda).
- Feature 004 completa 8/8; todos os critérios de aceite de `spec.md` marcados — o sensor
  pre-commit exige tasks concluídas e AC verificados **no índice** (staged).
- T07 entregou `core/store.py` (único módulo com `sqlite3`): `conectar(caminho)` abre
  em `isolation_level=None` (autocommit) com `PRAGMA foreign_keys = ON`; `criar_esquema(conn)`
  é `CREATE TABLE IF NOT EXISTS` idempotente. Quatro repositórios implementam os oito ports
  de `core/ports.py` — `RepositorioNfseSqlite` (`persistir`/`por_chave`/`existe`),
  `RepositorioDpsSqlite` (`persistir`/`vincular_chave`/`por_id`),
  `RepositorioEventoSqlite` (`persistir`/`por_nfse`/`por_nsu`) e `SequenciaNsuSqlite`
  (`proximo_nsu`/`nsu_atual`). Não há classe única porque os ports reutilizam o nome
  `persistir` com tipos distintos; separar por agregado preserva a checagem estrutural do
  `ty`.
  - Reconstrução de `Chave`/`IdDps` usa o `versao` da linha (`1.00`/`1.01`→`V1_01`,
    `1.02`→`V1_02`), **nunca** a forma da string. A tabela `evento` não guarda versão: a
    consulta faz `LEFT JOIN nfse` para obter `versao` da NFS-e referenciada (layout correto
    inclusive para chave 1.02 só numérica). Órfão → `RegistroAusente` (não deveria ocorrer
    com FK ativa).
  - `dh_emissao` é persistido como ISO 8601 TEXT e relido com `datetime.fromisoformat`
    (roundtrip preserva tz). `proximo_nsu` é uma única instrução atômica
    `INSERT ... ON CONFLICT (inscricao) DO UPDATE SET valor = valor + 1 RETURNING valor`;
    primeira alocação = 1, `nsu_atual` inexistente = 0, monotônico entre reinícios.
  - `vincular_chave` de DPS inexistente levanta `RegistroAusente` (LookupError local, sem
    `E####` — não é erro de contrato). FKs ativas exigem NFS-e persistida antes de vincular
    DPS ou gravar evento. `persistir` é `INSERT` estrito (duplicata → `sqlite3.IntegrityError`).
  - Testes: `tests/integration/core/test_store.py` (12 casos) cobrem roundtrip 1.00/1.01/1.02,
    CQS sem efeito em consulta (`total_changes`), NSU monotônico entre reinícios,
    idempotência do esquema, recriação após apagar o arquivo e FK/registro ausente.
- T06 entregou `core/signature.py` (único módulo com `signxml`, sem import direto de
  `lxml`): `assinar(xml, MaterialCertificado, ConfigXmlDsig) -> str` (enveloped,
  `Reference #Id`) e `verificar(xml, ConfigXmlDsig, aceita_dps_sem_assinatura) -> None`.
  `ConfigXmlDsig` frozen injeta `assinatura_uri`, `digest_uri`, `canonicalizacao_uri`,
  `transforms`, `atributo_id` e `caminho_emitente`; URIs são validadas no `__post_init__`
  contra os enums do signxml. Algoritmo é decisão de implementação (nenhuma fonte nomeia),
  nunca constante embutida.
  - Para assinar enveloped sem `import lxml`, o módulo usa
    `XMLSignatureProcessor().get_root(xml)` (parse preserva o namespace default) e serializa
    com `elemento.getroottree().write(BytesIO)`; `_tostring` privado **não** é usado.
  - `verificar` confere a assinatura com o certificado embutido em `ds:X509Certificate`
    (`x509_cert=PEM` evita a validação de cadeia, que o contrato ignora), mas o signxml ainda
    checa validade: testes usam certificados 2020–2100 para passar independente da data.
  - Erros com `codigo`: `AssinaturaInvalida` E0714 (digest/integridade/transforms/config
    divergentes; captura `exceptions.SignXMLException`), `AssinaturaAusente` E0717 (sem
    `ds:Signature`, quando `aceita_dps_sem_assinatura=False`), `AssinanteDivergente` E0718
    (documento do certificado via `certs/inspect.py` ≠ texto em `caminho_emitente`).
  - A checagem de transforms compara a lista de `ds:Transform/@Algorithm` com
    `ConfigXmlDsig.transforms` (config é a fonte; não é só decorativa).
  - `ds:X509Certificate` vem com quebras de linha: remover whitespace antes do
    `base64.b64decode(..., validate=True)`.
- T05 entregou `certs/` (único pacote com `cryptography`; `__init__.py` reexporta a API):
  `generate.py` gera CA autoassinada, e-CNPJ/e-CPF de cliente e certificado de servidor,
  sempre PEM em memória (`MaterialCertificado(certificado_pem, chave_privada_pem)`, bytes),
  com CN/validade/serial injetados por `ConfiguracaoCertificado`; `DocumentoCertificado`
  valida tipo+tamanho (CNPJ 14 / CPF 11 dígitos) e codificação. O documento do cliente vai
  no SAN `otherName` OID `2.16.76.1.3.3` como `IA5String` (0x16) ou `UTF8String` (0x0C)
  DER. `inspect.py` aceita as duas codificações, deriva `tipo` do tamanho (14→CNPJ,
  11→CPF) e levanta `CertificadoSemCnpjCpf` com `codigo == "E1209"` quando o OID/documento
  não existe. Validade/cadeia não são verificadas (contrato). Testes em
  `tests/integration/certs/test_certs.py` usam fixtures module-scoped (RSA-2048).
- IMPORTANTE (`.gitignore`): o padrão genérico `certs/` ignorava também
  `src/nfse_sandbox/certs/` e `tests/integration/certs/`. Foi trocado por `/certs/`
  (apenas a pasta de saída na raiz). Não reintroduzir o padrão sem âncora.
- T02 entregou `core/ports.py` (stdlib puro): 8 `typing.Protocol` por agregado —
  `NfseCommandPort.persistir` / `NfseQueryPort.por_chave|existe`,
  `DpsCommandPort.persistir|vincular_chave` / `DpsQueryPort.por_id`,
  `EventoCommandPort.persistir` / `EventoQueryPort.por_nfse|por_nsu`,
  `NsuCommandPort.proximo_nsu` / `NsuQueryPort.nsu_atual`. Registros frozen
  `RegistroNfse(chave, id_dps, versao, xml, dh_emissao)`, `RegistroDps(id_dps, versao, xml,
  chave=None)`, `RegistroEvento(nsu, chave_ref, codigo_evento, xml)` e `RegistroNsu(inscricao,
  valor)`, com `RegistroInvalido` para campo vazio/negativo. `versao` fica `str` (não
  `Leiaute`) para não perder `1.00`; `dh_emissao` é `datetime`.
- T03 entregou `core/codec.py` (stdlib puro): `decodificar(payload) -> str` faz
  base64 (com `validate=True` após remover whitespace) → gzip → UTF-8 → well-formedness +
  varredura de prefixos via `xml.etree.iterparse(events=("start-ns",))`. Exceções com
  `codigo`: `PayloadInvalido` E1225, `XmlMalformado` E1226, `PrefixoNamespaceInvalido`
  E1228, `XmlForaDeUtf8` E1229. Whitelist `_PREFIXOS_SANCIONADOS = {"", "ds"}`.
- T04 entregou `core/xsd.py` (único módulo com `lxml`): `carregar_validadores(dir_101,
  dir_102)` devolve `ValidadoresXml`, compila esquemas sob demanda por (pacote, raiz) —
  raízes `DPS`, `NFSe`, `evento`, `pedRegEvento` — e escolhe o pacote pelo `@versao`
  (`1.00`/`1.01`→1.01; `1.02`→1.02; ausente/desconhecida/raiz sem schema→`E1235`). O patch
  do `TSSerieDPS` é em memória, **só** no 1.01; a correção precisa REMOVER as âncoras
  (`0{0,4}[0-9]{1,5}`), pois a regex XSD já casa o valor inteiro. XSD divergente →
  `PatchXsdInesperado`. `from lxml import etree` exige `# type: ignore`. Teste de checksum
  garante `docs/official/**` byte-idêntico.
- T01 entregou `core/ids.py` (stdlib puro): `Leiaute` (`V1_01`/`V1_02`), `Chave`
  (NFS+50) e `IdDps` (DPS+42) frozen, com `parse`/`build` e leiaute sempre explícito.
  `calcular_dv(corpo)` usa pesos 2..9 da direita para a esquerda; vetor sintético
  (resto=2 → DV=9) fixado nos testes. Lacunas oficiais levantam exceções próprias:
  `LacunaDvNaoDocumentada` (resto 0/1/10) e `LacunaMapeamentoAlfanumerico` (letras 1.02).
  Chave 1.02 alfanumérica é aceita por formato com `dv_verificado == False`.
  `E0004`/`E1263`/`E0042` são atributos `codigo` das exceções.
- Primeira feature de código: core deve respeitar `.harness/rules/architecture.md` purity table
  (sqlite3 only in store.py; lxml only in xsd.py; signxml only in signature.py; cryptography only
  in certs/), immutable frozen dataclasses (`.harness/rules/domain-model.md`), CQS, and
  `typing.Protocol` ports owned by core.
- Baseline is dual (1.01 and 1.02): `core/ids.py` parses/builds two chave layouts with layout as
  explicit input (never inferred from shape); `core/xsd.py` selects package by `@versao` and patches
  `TSSerieDPS` for 1.01 only.
- Undocumented official gaps must stay declared (DV clamp 0/1/10, alphanumeric→numeric mapping,
  XMLDSig algorithm) — never invented. Sources: `docs/notas-implementacao.md`, `docs/baseline.md`.
- Test vectors: derive anonymized synthetic chave for DV (resto=2→dv=9), NEVER the real DANFSe
  vector or the contract placeholder. No real fiscal data in the repo.
- Branch: `feat/004-core` (created from up-to-date `main`). Do not touch the unmerged
  `chore/harness-branch-pr-guidance` work.