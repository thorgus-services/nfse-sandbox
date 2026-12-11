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

- [ ] **T02:** DV da chave de acesso (50 dígitos)
  - **Files:** `docs/notas-implementacao.md`
  - **Acceptance:** Composição dos 50 dígitos registrada + algoritmo do DV passo a passo
    (entradas, pesos, módulo, tratamento de resto, casos de borda) implementável sem reabrir
    o PDF, com citação arquivo + página; exemplo do manual reproduzido e conferido, se existir;
    cross-check com chave de exemplo do contrato, se existir; divergências sinalizadas.

- [ ] **T03:** Algoritmo de assinatura XMLDSig
  - **Files:** `docs/notas-implementacao.md`
  - **Acceptance:** Digest + signature method documentados com citação (manual + XSD 1.01);
    hipótese inicial RSA-SHA256 confirmada ou corrigida explicitamente; canonicalização,
    transform enveloped e Reference `#Id` registrados; exigências DPS assinada vs. Emissor Web
    sem assinatura (E0717) documentadas; cross-check com catálogo E0714–E0718 do contrato.

- [ ] **T04:** Códigos de evento (cancelamento e substituição)
  - **Files:** `docs/notas-implementacao.md`
  - **Acceptance:** `101101` confirmado no XSD 1.01 com citação de tipo/linha; código de
    cancelamento por substituição identificado com fonte (XSD/Anexo II/manual ADN); demais
    tipos de evento oficiais listados e marcados como suportados/não suportados pelo
    simulador; cross-check com o contrato; divergências sinalizadas.

- [ ] **T05:** Regras acessórias + cross-check final de divergências
  - **Files:** `docs/notas-implementacao.md`
  - **Acceptance:** Achados acessórios citados sem implementar (formação dos Ids `DPS`+42 /
    `NFS`+50, semântica de prazo/valor de cancelamento E0822/E0823, outras regras manual-only
    descobertas que o core/API precisará); toda regra do doc tem fonte verificável
    (arquivo + página/seção ou tipo/linha XSD); divergências manual × XSD × contrato
    explícitas; doc finalizado; nenhum código de negócio; sensores pre-commit/pre-push verdes.