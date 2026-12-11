# Task Plan: Núcleo de Domínio (core)

- **Spec:** `./spec.md`
- **Design:** `./design.md`

## Tasks

- [x] **T01:** Value objects imutáveis de identificação — `core/ids.py`
  - **Files:** `src/nfse_sandbox/core/__init__.py`, `src/nfse_sandbox/core/ids.py`,
    `tests/unit/core/test_ids.py`
  - **Acceptance:**
    - `Leiaute` (enum `V1_01`/`V1_02`), `Chave` (literal `NFS` + 50 posições) e `IdDps`
      (literal `DPS` + 42 posições) como dataclasses `frozen=True`, com `parse(valor, leiaute)`
      e `build(...)` devolvendo novas instâncias; leiaute é parâmetro explícito, nunca inferido
      da forma.
    - Dois leiautes: 1.01 `NFS[0-9]{50}`; 1.02
      `NFS[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`. Forma não escolhe leiaute.
    - DV da chave (módulo 11, caso numérico 1.01): pesos `2..9` cíclicos da direita para a
      esquerda sobre as posições 1–49; `dv = 11 - (soma % 11)`; testado contra um vetor
      sintético anonimizado com `resto = 2 → dv = 9` (nunca o vetor real, nunca o placeholder
      do contrato — fonte: `docs/notas-implementacao.md` §3.2/§3.4).
    - Lacunas declaradas, não inventadas: `resto ∈ {0, 1, 10}` e o mapeamento
      alfanumérico→numérico 1.02 ficam explícitos no código e em teste marcado como lacuna.
    - Códigos `E0004` (IdDps fora do padrão), `E1263` (chave ≠ concatenação/DV) e `E0042`
      (DV substituído) carregados como atributo `codigo` das exceções correspondentes,
      cobertos por teste unitário.
    - Teste de imutabilidade (mutação falha) e de unidade do DV numérico; leiaute explícito
      testado (1.02 numérico rejeitado como 1.01 e vice-versa em DV/formato).

- [x] **T02:** Ports CQS + registros frozen — `core/ports.py`
  - **Files:** `src/nfse_sandbox/core/ports.py`, `tests/unit/core/test_ports.py`
  - **Acceptance:**
    - Ports `typing.Protocol` de propriedade do core, separados por CQS por agregado:
      `NfseCommandPort`/`NfseQueryPort`, `DpsCommandPort`/`DpsQueryPort`,
      `EventoCommandPort`/`EventoQueryPort`, `NsuCommandPort`/`NsuQueryPort`. Sem `ABC`, sem
      nome `I*`, nenhum port misto de leitura e escrita.
    - Registros `@dataclass(frozen=True)` em `ports.py`: `RegistroNfse`, `RegistroDps`,
      `RegistroEvento`, `RegistroNsu`, reutilizando `Chave`/`IdDps` de `core/ids.py`.
    - Contract tests com fakes escritos à mão (ex.: `InMemoryNfseRepository`) para cada
      método de cada port; CQS respeitado (query sem efeito colateral; command sem retornar
      dado de domínio). Nenhum mock do core.

- [x] **T03:** Codec de payload `gzip + base64` — `core/codec.py`
  - **Files:** `src/nfse_sandbox/core/codec.py`, `tests/unit/core/test_codec.py`
  - **Acceptance:**
    - `decodificar(payload: str) -> str` stdlib puro (sem I/O, sem terceiros): base64 → gzip →
      UTF-8 → XML texto.
    - Erros como exceção com `codigo`: `E1225` (base64 ou gzip inválido), `E1229` (bytes não
      UTF-8), `E1226` (XML malformado via `xml.etree`), `E1228` (prefixo de namespace no
      payload). Prefixo sancionado `ds:` **não** dispara `E1228`; a checagem usa whitelist
      explícita do `ds:`.
    - Testes unitários para cada código + roundtrip feliz (`gzip`+base64 produz XML UTF-8) e
      caso `ds:` não mascarado.

- [x] **T04:** Validação XSD dual por `@versao` + patch `TSSerieDPS` — `core/xsd.py`
  - **Files:** `src/nfse_sandbox/core/xsd.py`, `tests/integration/core/test_xsd.py`
  - **Acceptance:**
    - `carregar_validadores(dir_101: Path, dir_102: Path) -> ValidadoresXml` com injeção
      explícita dos dois diretórios (sem path absoluto embutido); `ValidadoresXml.validar(xml)`
      seleciona o pacote por `@versao` do elemento raiz: `1.00`/`1.01`→1.01, `1.02`→1.02,
      ausente/outro→`E1235`.
    - Patch em memória de `TSSerieDPS` aplicado **somente** ao pacote 1.01: o padrão defeituoso
      `^0{0,4}\d{1,5}$` (âncoras e `\d` literais na regex XSD) vira `0{0,4}[0-9]{1,5}` — a
      regex XSD já casa o valor inteiro, então as âncoras precisam sair para o patch surtir
      efeito. Aplicado apenas se o padrão literal defeituoso for encontrado (qualquer
      divergência falha alto). Nenhum patch ao 1.02.
    - Testes de integração com `lxml` real e XSDs reais de `docs/official/xsd/`; seleção por
      `@versao` (1.00/1.01/1.02/ausente/outro), documento inválido→`E1235`, patch só no 1.01
      (série sem zeros à esquerda aceita no 1.01, rejeitada no 1.02), e bytes dos XSDs
      versionados inalterados após carregamento (conferido por checksum/diff).

- [ ] **T05:** Geração e inspeção de certificados — `certs/generate.py` + `certs/inspect.py`
  - **Files:** `src/nfse_sandbox/certs/__init__.py`, `src/nfse_sandbox/certs/generate.py`,
    `src/nfse_sandbox/certs/inspect.py`, `tests/integration/certs/test_certs.py`
  - **Acceptance:**
    - `generate.py` (só `cryptography`): CA de teste autoassinada → e-CNPJ/e-CPF de cliente com
      SAN `otherName` OID `2.16.76.1.3.3` (`IA5String` = 14 dígitos CNPJ) → certificado de
      servidor; saída PEM (bytes/str) com metadados (CN, validade) injetados, sem escrita
      implícita em disco.
    - `inspect.py` (só `cryptography`): `inspecionar_titular(cert: bytes) ->
      TitularCertificado` (frozen `tipo ∈ {"CNPJ","CPF"}`, `documento: str`); aceita `IA5String`
      **e** `UTF8String`; ausência do OID → `CertificadoSemCnpjCpf` com `codigo == "E1209"`.
    - Testes de integração com certificados gerados localmente: CNPJ/CPF extraídos de ambos os
      encodings, ausência→`E1209`.

- [ ] **T06:** Assinatura e verificação XMLDSig — `core/signature.py`
  - **Files:** `src/nfse_sandbox/core/signature.py`, `tests/integration/core/test_signature.py`
  - **Acceptance:**
    - `assinar(xml, certificado/chave, ConfigXmlDsig) -> str` (enveloped `Reference #Id`);
      `verificar(xml, ConfigXmlDsig, aceita_dps_sem_assinatura) -> None`.
    - `ConfigXmlDsig` frozen com URIs de digest/signature/canonicalização/transforms e o `id` de
      referência — obtido por injeção, sem constantes fixas.
    - Erros com `codigo`: `AssinaturaInvalida`→`E0714` (integridade/digest/reference),
      `AssinaturaAusente`→`E0717` (quando aceitação não configurada), `AssinanteDivergente`→
      `E0718` (CNPJ do certificado via `certs/inspect.py` ≠ emitente).
    - Testes de integração com `signxml` real + certificados de `certs/generate.py`: roundtrip
      assinar→verificar, `E0714` (integridade quebrada), `E0717` (com/sem flag), `E0718`
      (certificado de CNPJ divergente).

- [ ] **T07:** Persistência SQLite com CQS — `core/store.py`
  - **Files:** `src/nfse_sandbox/core/store.py`, `tests/integration/core/test_store.py`
  - **Acceptance:**
    - Único módulo com `sqlite3`. `conectar(path)`/`criar_esquema(conn)` idempotente; tabelas
      `nfse`, `dps`, `evento`, `nsu` conforme `design.md` §3.5; linhas são dataclasses frozen
      convertidas de/para colunas SQLite (TEXT/INTEGER primitivos).
    - Implementa os ports de `core/ports.py`: comandos (escrita) sem retorno de domínio,
      consultas (leitura) sem efeito colateral; `proximo_nsu(inscricao)` atômico, persistente e
      monotônico por inscrição (`UPDATE ... RETURNING` ou transação).
    - Testes de integração com SQLite temporário real: reabertura de conexão preserva estado;
      esquema idempotente; recriação suportada quando o arquivo é apagado; NSU monotônico entre
      reinícios; fakes escritos à mão como leitura.

- [ ] **T08:** Teste de boundary de importação (pureza) + verificação final
  - **Files:** `tests/unit/core/test_import_boundary.py`
  - **Acceptance:**
    - Teste que faz valer a tabela de pureza de `.harness/rules/architecture.md`:
      `core/{ids,codec}` = stdlib puro (sem I/O/terceiros); `sqlite3` só em `core/store.py`;
      `lxml` só em `core/xsd.py`; `signxml` só em `core/signature.py`; `cryptography` só em
      `certs/`; `core` não importa `api`, FastAPI ou pydantic.
    - Nenhum módulo fora da whitelist criado; nenhuma regra de negócio em camada de borda;
      nenhum dado real de documento fiscal no repositório.
    - `uv run task lint` (ruff com `PLR0913`/`PLR0915`), `uv run task typecheck` (`ty`),
      `uv run task test` limpos; `node .harness/cli.mjs check --stage=pre-commit` zero erros.