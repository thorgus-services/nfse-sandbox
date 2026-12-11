# Feature: Extração de Regras

## 1. Objective
Extrair dos manuais/XSDs oficiais as regras de negócio que **não estão nos XSDs** e que a
implementação do core precisará: algoritmo do **DV da chave de acesso** (50 dígitos),
**algoritmo exato de assinatura XMLDSig** e **códigos de evento** (cancelamento e substituição).
Resultado: `docs/notas-implementacao.md` com cada regra descrita de forma implementável e
citando a fonte (arquivo + página/seção ou tipo XSD). Nenhum código de negócio nesta feature.

## 2. Scope
- **In Scope:**
  - **DV da chave**: composição dos 50 dígitos
    (Cód.Mun 7 + Amb.Ger 1 + Tp.Inscrição 1 + Inscrição 14 + Nº NFS-e 13 + AnoMes 4 + Cód.Num 9 + DV 1);
    extrair do manual o cálculo do DV (pesos, módulo, tratamento de resto) com exemplo de
    cálculo se o manual fornecer; validar contra chave de exemplo do contrato, se existir.
  - **Assinatura**: confirmar ou corrigir a hipótese inicial de RSA-SHA256; documentar algoritmo
    de digest e de assinatura, canonicalização, transform enveloped e Reference `#Id` conforme
    manual + XSD 1.01; registrar exigências para DPS assinada vs. Emissor Web sem assinatura (E0717).
  - **Eventos**: confirmar `101101` (cancelamento) no XSD 1.01; identificar o código de
    cancelamento por substituição com fonte; listar os demais tipos de evento do domínio
    oficial e marcar quais o simulador NÃO suportará (erro "não suportado" documentado).
  - **Regras acessórias descobertas** durante a extração que a implementação do core/API
    precisará (ex.: detalhes de formação dos Ids `DPS`+42 / `NFS`+50, semântica de prazo/valor
    de cancelamento E0822/E0823): registrar como achados citados, sem implementar.
  - `docs/notas-implementacao.md` em PT-BR, com versão/data do material de origem e
    divergências explícitas entre manual, XSD e contrato do simulador.
- **Out of Scope:** qualquer módulo de negócio (`core/`, `api/`, `certs/`) e seus testes;
  data files de parametrização/subsets dos Anexos A/B; scripts permanentes de extração
  (extração é ad-hoc via dev deps `pypdf`/`openpyxl` já instaladas); copiar manuais/anexos
  para o repo (permanecem locais, citados no NOTICE); atualizar `docs/official/` (bytes intactos).

## 3. Architectural Impact
- **Target Modules/Files:** `docs/notas-implementacao.md` (novo, único artefato versionado).
- **Contracts & Dependencies:** fontes = manuais PDF em `~/Documents/Thorgus/NFSe/docs/Manuais/`
  (contribuintes API + ADN), AnexosLayout (Anexo II — eventos), `docs/official/xsd/1.01/`
  e `docs/nfse-nacional-simulador.openapi.yaml` (cross-check do catálogo `E####`);
  consumidores futuros = `core/ids.py`, `core/signature.py`, `core/eventos.py`.
  Ferramentas: `pypdf`/`openpyxl` (dev deps existentes); nenhuma dependência nova.

## 4. Global Acceptance Criteria
- [ ] `docs/notas-implementacao.md` descreve o algoritmo do DV passo a passo (entradas, pesos,
      módulo, casos de borda) de forma implementável sem reabrir o PDF, com citação de fonte;
      exemplo do manual reproduzido e conferido, se existir.
- [ ] Algoritmo de assinatura documentado (digest + signature method, canonicalização,
      transforms, Reference `#Id`) com citação; hipótese inicial RSA-SHA256 confirmada ou corrigida.
- [ ] Códigos de evento documentados com fonte: `101101` confirmado no XSD 1.01, código de
      cancelamento por substituição identificado, tipos não suportados listados.
- [ ] Toda regra registrada tem fonte verificável (arquivo + página/seção ou tipo/linha XSD);
      divergências manual × XSD × contrato sinalizadas explicitamente.
- [ ] Nenhum código de negócio adicionado; único artefato novo versionado é
      `docs/notas-implementacao.md` (+ esta spec/tasks do harness).
- [ ] All `pre-commit` and `pre-push` sensors pass with zero errors.