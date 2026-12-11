# Feature: Núcleo de Domínio (core)

## 1. Objective
Construir o núcleo funcional do simulador NFS-e Nacional — os módulos puros de regra de
negócio (`ports`, `codec`, `ids`), os adaptadores de fronteira (`xsd`, `signature`, `store`,
`certs`) e a persistência (SQLite) — como fundação sobre a qual a camada `api/` será erguida na
feature seguinte. Cada módulo entrega responsabilidades determinísticas, validadas por testes que
seguem `.harness/rules/architecture.md`, `.harness/rules/domain-model.md` e
`.harness/rules/testing.md`, e cada regra implementada cita a fonte oficial de onde foi extraída
(`docs/notas-implementacao.md`, `docs/baseline.md`, XSDs versionados em `docs/official/xsd/`).
Nenhuma regra é inventada: lacunas oficiais (clamp do DV, mapeamento alfanumérico, algoritmo de
assinatura) permanecem declaradas como tais, nunca preenchidas por inferência.

## 2. Scope
- **In Scope:**
  - `core/ports.py` — abstrações de fronteira (ports) de propriedade do core, declaradas como
    `typing.Protocol` e separadas por CQS (leitura x escrita). Cobrem a persistência necessária
    ao domínio: NFS-e, DPS, eventos e sequência de NSU por inscrição (distribuição/ADN).
    Nenhum port de leitura e escrita misturados; nenhum `ABC`/nome `I*`.
  - `core/codec.py` (stdlib puro) — decodificar payloads `gzip + base64` em texto XML UTF-8 e
    rejeitar com os códigos do contrato: `E1225` (falha ao descompactar gzip/base64),
    `E1226` (XML malformado), `E1228` (uso de prefixo de namespace), `E1229` (XML fora de UTF-8).
  - `core/xsd.py` (somente `lxml`) — carregar os pacotes XSD `1.01` e `1.02` de
    `docs/official/xsd/` e validar o documento contra o pacote **selecionado pelo atributo
    `@versao`** do elemento raiz (`1.00`/`1.01` → pacote 1.01; `1.02` → pacote 1.02; ausente ou
    fora do conjunto → rejeição). Aplicar o patch em memória de `TSSerieDPS`
    (`^0{0,4}\d{1,5}$` com âncoras literais) **apenas** para o pacote 1.01 — o defeito foi
    corrigido na origem em 1.02. Rejeição de schema = `E1235`.
  - `core/ids.py` (stdlib puro) — value objects imutáveis para identificação: chave de acesso
    (`NFS`+50) e Id DPS (`DPS`+42), com parsing/build e validação de **dois leiautes**
    (1.01 numérico; 1.02 alfanumérico nas posições 10–23 e 46–49). O leiaute é **entrada
    explícita**, nunca inferido da forma da string. DV da chave via módulo 11 conforme
    `docs/notas-implementacao.md` §3.2; cases de borda (resto 0/1/10) e o mapeamento
    alfanumérico→numérico do 1.02 permanecem lacunas declaradas, não implementadas como fato.
  - `core/signature.py` (somente `signxml`) — assinar e verificar XMLDSig enveloped com
    `Reference #Id`: integridade/digest/reference (`E0714`), assinante diferente do emitente
    (`E0718`) e aceite configurável de DPS sem assinatura (`E0717`, fluxo Emissor Web).
    Algoritmos (digest/signature/canonicalização) são **configuráveis**, não constantes fixas —
    nenhuma fonte oficial nomeia o algoritmo (decisão de implementação, conforme `docs/baseline.md`).
  - `core/store.py` (único módulo com `sqlite3`) — persistir NFS-e, DPS, eventos e a sequência de
    NSU por inscrição em tabelas próprias; linhas modeladas como dataclasses frozen; comandos e
    consultas separados (CQS); estado sobrevive a reinício (recriação suportada).
  - `certs/generate.py` (somente `cryptography`) — gerar CA de teste + certificados de cliente
    e-CNPJ/e-CPF + certificado de servidor, com SAN `otherName` OID `2.16.76.1.3.3`
    carregando o documento do titular (CNPJ 14 dígitos ou CPF 11, codificado em `IA5String`
    ou `UTF8String`).
  - `certs/inspect.py` (somente `cryptography`) — extrair CNPJ/CPF do `otherName` OID
    `2.16.76.1.3.3` do certificado de cliente (aceita IA5String e UTF8String); ausência = `E1209`.
  - Domain exceptions específicas e contextuais, levantadas no core e **carregando o código
    `E####` como dado** (não traduzidas para HTTP/JSON aqui). Testes unitários dos módulos puros
    e testes de fronteira dos adaptadores (`xsd`, `signature`, `store`, `certs`) com recursos
    locais reais (SQLite temporário, certificados gerados, lxml/signxml reais) — nunca mock do
    core.
- **Out of Scope:**
  - `api/` inteira (routers FastAPI, models pydantic, use cases de orquestração, extração de
    ator via certificado na borda, CLI/`__main__`).
  - `core/rules.py` (catálogo das demais regras `E####`), `core/nfse.py` e `core/eventos.py`
    (builders de NFS-e e de eventos) — feature seguinte.
  - `config.py` e `errors.py` (catálogo `E####` na raiz do pacote e tradução para respostas na
    borda) — feature seguinte.
  - `scripts/` (geradores), `examples/`, `data/` (parametrização municipal/serviços), testes
    e2e e meta de cobertura global (fase final).

## 3. Architectural Impact
- **Target Modules/Files:** `src/nfse_sandbox/core/ports.py`, `core/codec.py`, `core/xsd.py`,
  `core/ids.py`, `core/signature.py`, `core/store.py`, `src/nfse_sandbox/certs/generate.py`,
  `certs/inspect.py`, mais os `__init__.py` de `core/` e `certs/`; testes em `tests/unit/` e
  `tests/integration/` espelhando `src/`.
- **Contracts & Dependencies:**
  - Fontes normativas (read-only): `docs/notas-implementacao.md`, `docs/baseline.md`,
    `docs/nfse-nacional-simulador.openapi.yaml` (códigos `E####`),
    `docs/official/xsd/1.01/` e `docs/official/xsd/1.02/` (bytes intactos).
  - Sem dependência nova: `cryptography`, `lxml`, `signxml` já estão em `pyproject.toml`;
    `sqlite3`/stdlib para o restante. Pureza por módulo conforme `.harness/rules/architecture.md`
    (`sqlite3` só em `store.py`; `lxml` só em `xsd.py`; `signxml` só em `signature.py`;
    `cryptography` só em `certs/`).
  - Fluxo de dependências estritamente `api → core` (sem import reverso); `core` não importa
    `api`, FastAPI nem pydantic.

## 4. Global Acceptance Criteria
- [x] Os módulos listados existem e respeitam a tabela de pureza de `.harness/rules/architecture.md`
      (nenhum import proibido; `ty check` limpo; `ruff` com `PLR0913`/`PLR0915` limpos).
- [x] `core/ports.py` expõe ports `typing.Protocol` de propriedade do core, com leitura e escrita
      separadas (CQS); os testes usam fakes escritos à mão, sem mock do core.
- [x] `core/codec.py` decodifica `gzip + base64` em XML UTF-8 e rejeita os cenários
      `E1225`/`E1226`/`E1228`/`E1229`, cada um coberto por teste.
- [x] `core/xsd.py` valida contra o pacote 1.01 ou 1.02 selecionado por `@versao`
      (`1.00`/`1.01`→1.01; `1.02`→1.02; ausente/outro→`E1235`), aplica o patch `TSSerieDPS`
      somente ao pacote 1.01 e nunca altera bytes dos XSDs versionados.
- [x] `core/ids.py` parseia/constrói chave (`NFS`+50) e Id DPS (`DPS`+42) nos dois leiautes,
      com leiaute sempre explícito; DV módulo 11 validado contra um vetor sintético
      anonimizado derivado do DANFSe real (caso numérico, `resto=2 → dv=9`) — nunca o vetor
      real nem o placeholder do contrato — e casos de borda/lacunas do alfanumérico
      declarados, não inventados; `E0004`/`E1263`/`E0042` cobertos.
- [x] `core/signature.py` assina e verifica enveloped `Reference #Id`, com `E0714` (assinatura
      inválida), `E0717` (DPS sem assinatura, configurável) e `E0718` (assinante ≠ emitente)
      testados e algoritmos configuráveis.
- [x] `core/store.py` persiste `nfse`, `dps`, `eventos` e a sequência de NSU por inscrição com
      dataclasses frozen e comandos/consultas separados; estado persiste entre reinícios e a
      recriação é suportada (testado com SQLite temporário real).
- [x] `certs/generate.py` + `certs/inspect.py` geram CA/e-CNPJ/e-CPF/server e extraem CNPJ/CPF
      do OID `2.16.76.1.3.3` (IA5String/UTF8String), com `E1209` para certificado sem CNPJ/CPF
      (testado com certificados gerados localmente).
- [x] Nenhum módulo de negócio fora da lista acima é criado (`core/__init__.py` e
      `certs/__init__.py` são os únicos arquivos adicionais, apenas marcador/reexportação);
      nenhuma regra de negócio vive em camada de borda; nenhum dado real de documento fiscal
      entra no repositório.
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.