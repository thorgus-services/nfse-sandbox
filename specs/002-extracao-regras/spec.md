# Feature: Extração de Regras

## 1. Objective
Pesquisar e documentar as regras de negócio que **não estão nos XSDs** e que a implementação do
core precisará: algoritmo do **DV da chave de acesso** (50 dígitos), **algoritmo exato de
assinatura XMLDSig** e **códigos de evento** (cancelamento e substituição). A extração partiu
dos manuais/Anexos/XSDs oficiais, mas **nem todas as regras estão documentadas em texto**: o DV
foi validado empiricamente contra um DANFSe real e a hipótese de assinatura RSA-SHA256
permanece sem confirmação textual. A pesquisa também revelou que o baseline versionado no repo
(1.01) está atrás do leiaute 1.02 em produção — lacuna registrada como pré-condição para a
feature 003.

Resultado: `docs/notas-implementacao.md` com inventário de fontes, mapa de regras, algoritmo do
DV validado empiricamente (com casos de borda em aberto), achados de assinatura/eventos e
lacuna do baseline 1.02. Cada regra cita a fonte verificável (arquivo + página/seção ou tipo
XSD). Nenhum código de negócio nesta feature.

## 2. Scope
- **In Scope:**
  - **DV da chave**: composição dos 50 dígitos confirmada com fonte oficial
    (Cód.Mun 7 + Amb.Ger 1 + Tp.Inscrição 1 + Inscrição 14 + Nº NFS-e 13 + AnoMes 4 + Cód.Num 9 + DV 1);
    algoritmo validado empiricamente contra DANFSe real (pesos 2..9 cíclicos, módulo 11,
    DV=11−resto) com os casos de borda (resto 0/1/10) em aberto — a fonte oficial não documenta
    pesos nem clamp e a NT 009 v1.02 não contém a regra. Cross-check com exemplos do contrato
    revelou DV placeholder (inválido).
  - **Assinatura**: hipótese RSA-SHA256 **não confirmada nem refutada** por fonte oficial textual
    (zero ocorrências de `RSA`/`SHA-256`/`c14n`/`canonical` nos 6 manuais e 5 planilhas);
    estrutura confirmada via XSD (`ds:Signature` obrigatório/opcional por tipo de documento);
    exigências E0714/E0717/E0718 documentadas com citação.
  - **Eventos**: `101101` confirmado no XSD 1.01; cancelamento por substituição = `105102`
    (Anexo II + XSD); 16 eventos no choice vs. 5 na enumeração `TSCodigoEventoNFSe`;
    divergências 1.00→1.01 documentadas.
  - **Regras acessórias**: formação dos Ids `DPS`+42 / `NFS`+50 documentada com fonte;
    semântica de prazo/valor de cancelamento E0822/E0823; divergência de prefixo `ID` vs `NFS`
    (Anexo I × XSD); CNPJ alfanumérico (NT 009 v1.02 item 2.1).
  - **Lacuna do baseline 1.02**: descoberta de que o portal mantém 1.01 e 1.02 em paralelo na
    produção (08/12/2026); nova formação da chave com 4 posições alfanuméricas (NT 009 item 2.17);
    consequências documentadas para `core/ids.py`, `Contrato` e XSDs versionados.
  - `docs/notas-implementacao.md` em PT-BR, com versão/data do material de origem e
    divergências explícitas entre manual, XSD e contrato do simulador.
- **Out of Scope:** qualquer módulo de negócio (`core/`, `api/`, `certs/`) e seus testes;
  data files de parametrização/subsets dos Anexos A/B; scripts permanentes de extração
  (extração é ad-hoc via dev deps `pypdf`/`openpyxl` já instaladas); copiar manuais/anexos
  para o repo (permanecem locais, citados no NOTICE); atualizar `docs/official/` (bytes intactos —
  a atualização para 1.02 é escopo da feature 003).

## 3. Architectural Impact
- **Target Modules/Files:** `docs/notas-implementacao.md` (novo, único artefato versionado).
- **Contracts & Dependencies:** fontes = manuais PDF em `~/Documents/Thorgus/NFSe/docs/Manuais/`
  (contribuintes API + ADN), AnexosLayout (Anexo I e II, planilhas `.xlsx`), `docs/official/xsd/1.01/`,
  swaggers oficiais (`docs/official/swagger/`) e contrato do simulador
  (`docs/nfse-nacional-simulador.openapi.yaml`). Fontes externas: portal gov.br (documentação atual)
  e NT 009 v1.02 (PDF, 23/10/2026, local, não versionada). Consumidores futuros = `core/ids.py`,
  `core/signature.py`, `core/eventos.py`. Ferramentas: `pypdf`/`openpyxl` (dev deps existentes);
  nenhuma dependência nova.

## 4. Global Acceptance Criteria
- [x] `docs/notas-implementacao.md` contém inventário de fontes com versão/data de cada material
      e mapa de onde vive cada regra (arquivo + página/seção/tipo XSD).
- [x] Composição da chave de 50 dígitos documentada com fonte oficial (XSD + Anexo I); algoritmo
      do DV validado empiricamente contra DANFSe real (pesos 2..9 cíclicos, módulo 11,
      DV=11−resto) com os casos de borda (resto 0/1/10) explicitamente marcados como em aberto.
- [x] Hipótese de assinatura RSA-SHA256 registrada como **não confirmada textualmente** em fonte
      oficial, com a evidência negativa documentada (varredura exaustiva dos 6 manuais e 5
      planilhas); estrutura XMLDSig confirmada via XSD; exigências E0714/E0717/E0718 documentadas.
- [x] Códigos de evento documentados com fonte: `101101` confirmado no XSD 1.01, cancelamento por
      substituição = `105102` (Anexo II + XSD), divergência choice (16) × enumeração (5)
      registrada, evento `e907202` removido em 1.01 documentado.
- [x] Lacuna do baseline 1.02 documentada (portal mantém 1.01/1.02 em paralelo; nova formação da
      chave na NT 009 itens 2.1 e 2.17; CNPJ alfanumérico; consequências para XSDs/Contrato
      versionados).
- [x] Regras acessórias (formação Ids, E0822/E0823, divergência prefixo ID/NFS) registradas com
      fonte; divergências manual × XSD × contrato sinalizadas explicitamente.
- [x] Nenhum código de negócio adicionado; único artefato novo versionado é
      `docs/notas-implementacao.md` (+ esta spec/tasks do harness).
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.