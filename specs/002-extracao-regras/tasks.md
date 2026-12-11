# Task Plan: Extração de Regras

- **Spec:** `./spec.md`
- **Design:** N/A

## Tasks
- [x] **T01:** Inventário de fontes + mapa de seções (esqueleto do doc)
  - **Files:** `docs/notas-implementacao.md`
  - **Acceptance:** Doc criado em PT-BR com inventário das fontes (manuais PDF, Anexo II XLSX,
    XSD 1.01, contrato OpenAPI — versão/data conforme o próprio material) e mapa de
    página/seção/tipo XSD onde vivem DV da chave, assinatura e códigos de evento;
    extração ad-hoc via `pypdf`/`openpyxl` (dev deps existentes), sem scripts permanentes;
    nenhum código de negócio; sensores verdes.

- [x] **T02:** DV da chave de acesso (50 dígitos)
  - **Files:** `docs/notas-implementacao.md`
  - **Achieved:** Composição documentada com fonte oficial (XSD 1.01 `tiposSimples`:31–43 +
    Anexo I `RN DPS_NFS-e`!D7). Algoritmo **validado empiricamente** contra DANFSe real
    (pesos 2..9 cíclicos da direita para a esquerda, módulo 11, DV=11−resto) — registrado em
    §7.1. Casos de borda (resto 0/1/10) em aberto: a fonte oficial não documenta pesos nem
    clamp, e a NT 009 v1.02 não contém a regra. Cross-check com exemplos do contrato revelou
    DV placeholder. DV é obrigatório validar (E1263/E0042).

- [x] **T03:** Algoritmo de assinatura XMLDSig
  - **Files:** `docs/notas-implementacao.md`
  - **Achieved:** Hipótese RSA-SHA256 **não confirmada nem refutada** por fonte oficial
    textual — varredura exaustiva dos 6 manuais e 5 planilhas com zero ocorrências de
    `RSA`/`SHA-256`/`c14n`/`canonical`/`DigestMethod`. Estrutura confirmada via XSD:
    `ds:Signature` obrigatório em `NFSe`/`Evento` e opcional em `DPS`/`pedRegEvento`
    (`tiposComplexos`:9/:739, `tiposEventos`:14/:72). Exigências E0714/E0717/E0718
    documentadas. Registrado em §7 (âncoras).

- [x] **T04:** Códigos de evento (cancelamento e substituição)
  - **Files:** `docs/notas-implementacao.md`
  - **Achieved:** `101101` confirmado em `tiposSimples`:1540 e `tiposEventos`:130.
    Cancelamento por substituição = **105102** (Anexo II `TIPO EVENTOS DE NFSe`!B3/C3 +
    `tiposEventos`:135). Choice com 16 eventos vs. enumeração `TSCodigoEventoNFSe` com 5
    (`tiposSimples`:1540–1544). `e907202` presente em 1.00 e removido em 1.01. Registrado
    em §7 (âncoras).

- [x] **T05:** Regras acessórias + cross-check final de divergências
  - **Files:** `docs/notas-implementacao.md`
  - **Achieved:** Formação dos Ids `DPS`+42 / `NFS`+50 documentada. Regras E0822/E0823
    (prazo/valor de cancelamento) citadas. Divergência prefixo `ID` (Anexo I) × `NFS`
    (XSD/manual) — afeta `Reference URI` da assinatura. CNPJ alfanumérico (NT 009 item 2.1).
    **Lacuna principal:** baseline 1.02 em produção desde 08/12/2026 (nova formação da chave
    no item 2.17: série DPS 5 pos. + código aleatório alfanumérico 4 pos.). Consequências
    para XSDs/Contrato versionados e para `core/ids.py` (dois formatos). Registrado em §7.3.