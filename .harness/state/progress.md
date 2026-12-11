# Current State: Implementation — in progress
- **Active Feature:** `specs/004-core`
- **SDD Phase:** Implementation (`tasks.md` created)
- **Progress:** 5/8 tasks completed
- **Last Commit:** T05 — geração e inspeção de certificados (`certs/generate.py` + `certs/inspect.py`)
- **Sensor Status:** `uv run task lint/typecheck/test` e pre-commit passando

## Immediate Next Step
- `next` — execute `T06 - Assinatura e verificação XMLDSig — core/signature.py`

## Critical Context (Do Not Forget)
- T01 entregou `core/ids.py` (stdlib puro): `Leiaute` (`V1_01`/`V1_02`), `Chave`
  (NFS+50) e `IdDps` (DPS+42) frozen, com `parse`/`build` e leiaute sempre explícito.
  `calcular_dv(corpo)` usa pesos 2..9 da direita para a esquerda; vetor sintético
  (resto=2 → DV=9) fixado nos testes. Lacunas oficiais levantam exceções próprias:
  `LacunaDvNaoDocumentada` (resto 0/1/10) e `LacunaMapeamentoAlfanumerico` (letras 1.02).
  Chave 1.02 alfanumérica é aceita por formato com `dv_verificado == False`.
  `E0004`/`E1263`/`E0042` são atributos `codigo` das exceções (`parse_substituida` cobre E0042).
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
  `codigo`: `PayloadInvalido` E1225 (etapas base64/gzip; payload vazio rejeitado no gzip),
  `XmlMalformado` E1226, `PrefixoNamespaceInvalido` E1228 (guarda `prefixos`),
  `XmlForaDeUtf8` E1229. Whitelist explícita em `_PREFIXOS_SANCIONADOS = {"", "ds"}`:
  namespace padrão e o `ds:` do XMLDSig não disparam E1228. Precedência: UTF-8 → XML
  malformado → prefixo.
- T04 entregou `core/xsd.py` (único módulo com `lxml`): `carregar_validadores(dir_101,
  dir_102)` devolve `ValidadoresXml`, que compila esquemas sob demanda por (pacote, raiz) —
  raízes suportadas `DPS`, `NFSe`, `evento`, `pedRegEvento` — e escolhe o pacote pelo
  `@versao` (`1.00`/`1.01`→1.01; `1.02`→1.02; ausente/desconhecida/raiz sem schema→`E1235`,
  assim como documento inválido ou XML malformado). O patch do `TSSerieDPS` é preparado no
  carregamento via `lxml.etree.Resolver` em memória, **só** no 1.01; XSD divergente →
  `PatchXsdInesperado` (RuntimeError, sem `E####`). ATENÇÃO: a correção precisa REMOVER as
  âncoras (`0{0,4}[0-9]{1,5}`), pois a regex XSD já casa o valor inteiro — com `^...$`
  literais a série continua inválida; o texto de aceitação do T04 foi corrigido por isso.
  Teste de checksum garante que `docs/official/**` fica byte-idêntico (patch só em memória).
  `from lxml import etree` exige `# type: ignore` (lxml 6 não publica `py.typed`).
  Fixtures de teste são DPS sintéticas (CNPJ todo zero) — nunca dado fiscal real.
- T05 entregou `certs/` (único pacote com `cryptography`; `__init__.py` reexporta a API):
  `generate.py` gera CA autoassinada, e-CNPJ/e-CPF de cliente e certificado de servidor,
  sempre PEM em memória (`MaterialCertificado(certificado_pem, chave_privada_pem)`, bytes),
  com CN/validade/serial injetados por `ConfiguracaoCertificado`; `DocumentoCertificado`
  valida tipo+tamanho (CNPJ 14 / CPF 11 dígitos) e codificação. O documento do cliente vai
  no SAN `otherName` OID `2.16.76.1.3.3` como `IA5String` (0x16) ou `UTF8String` (0x0C)
  DER. `inspect.py` aceita as duas codificações, deriva `tipo` do tamanho (14→CNPJ,
  11→CPF) e levanta `CertificadoSemCnpjCpf` com `codigo == "E1209"` quando o OID/documento
  não existe. Não há caminho que o simulador possa derivar sozinho: validade/cadeia não são
  verificadas (contrato). Funções de geração têm ≤3 parâmetros (PLR0913): CA recebe
  `ConfiguracaoCertificado`; cliente recebe também `MaterialCertificado` da CA e
  `DocumentoCertificado`; servidor recebe dados+CA. Testes em
  `tests/integration/certs/test_certs.py` usam fixtures module-scoped (RSA-2048) e cobrem
  CNPJ IA5, CPF UTF8, ausência→E1209, PEM/metadados, assinatura pela CA e EKU de servidor.
- IMPORTANTE (`.gitignore`): o padrão genérico `certs/` ignorava também
  `src/nfse_sandbox/certs/` e `tests/integration/certs/`. Foi trocado por `/certs/`
  (apenas a pasta de saída na raiz, usada pelo README com `--certs-dir certs/`). Não
  reintroduzir o padrão sem âncora.
- T06 usará `MaterialCertificado` de `certs/generate.py` e `inspecionar_titular` de
  `certs/inspect.py` (assinante ≠ emitente → E0718). `core/signature.py` será o único
  módulo com `signxml`; `ConfigXmlDsig` frozen com URIs/canonicalização/id injetados.
- Primeira feature de código: core deve respeitar `.harness/rules/architecture.md` purity table
  (sqlite3 only in store.py; lxml only in xsd.py; signxml only in signature.py; cryptography only
  in certs/), immutable frozen dataclasses (`.harness/rules/domain-model.md`), CQS, and
  `typing.Protocol` ports owned by core.
- Baseline is dual (1.01 and 1.02): `core/ids.py` parses/builds two chave layouts with layout as
  explicit input (never inferred from shape); `core/xsd.py` selects package by `@versao` and patches
  `TSSerieDPS` for 1.01 only.
- Undocumented official gaps must stay declared (DV clamp 0/1/10, alphanumeric→numeric mapping,
  XMLDSig algorithm) — never invented. Sources: `docs/notas-implementacao.md`, `docs/baseline.md`.
- Design decisions settled in `design.md`: dual XSD validators by `@versao`; `TSSerieDPS` patch
  only in 1.01; CQS ports + frozen records in `ports.py` as bridge to next-feature entities;
  module-local domain exceptions carrying `E####` (no `errors.py` yet); configurable XMLDSig
  algorithms; purity executed via an import-boundary test.
- Test vectors: derive anonymized synthetic chave for DV (resto=2→dv=9), NEVER the real DANFSe
  vector or the contract placeholder. No real fiscal data in the repo.
- Branch: `feat/004-core` (created from up-to-date `main`). Do not touch the unmerged
  `chore/harness-branch-pr-guidance` work.