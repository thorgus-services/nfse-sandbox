# Notas de implementação — regras extraídas do material oficial NFS-e

Regras de negócio do Sistema Nacional NFS-e que **não estão nos XSDs** e que o core do
simulador precisará implementar: dígito verificador da chave de acesso, algoritmo de
assinatura XMLDSig e códigos de evento. Cada regra cita a fonte verificável
(arquivo + página/seção, planilha + célula, ou tipo XSD + linha).

- **Feature:** `specs/002-extracao-regras`
- **Consumidores futuros:** `core/ids.py` (chave/Ids), `core/signature.py` (XMLDSig),
  `core/eventos.py` (códigos de evento)
- **Nada aqui está implementado** — este documento é a especificação; o código vem nas fases
  seguintes do plano.

## Convenções de citação

| Prefixo | Significa |
|---|---|
| `Manual X, p. N` | Página do PDF do manual (numeração física do arquivo, não do rodapé) |
| `Anexo I/II, <planilha>!<célula>` | Planilha `.xlsx` do pacote AnexosLayout, aba e célula |
| `XSD 1.01, <arquivo>:<linha>` | Arquivo versionado em `docs/official/xsd/1.01/` |
| `Contrato:<linha>` | `docs/nfse-nacional-simulador.openapi.yaml` |

Os PDFs e `.xlsx` **não são redistribuídos** neste repositório (ver [NOTICE](../NOTICE));
as citações abaixo usam os nomes oficiais de arquivo. Cópias de trabalho locais:
`~/Documents/Thorgus/NFSe/docs/` (`Manuais/`, `AnexosLayout/`, `EsquemasXSD/`).

---

## 1. Inventário de fontes

### 1.1 Manuais PDF (local: `docs/Manuais/`, não versionados)

| Arquivo | Págs. | Data (metadado de criação) | Relevância |
|---|---|---|---|
| `manual-contribuintes-emissor-publico-api-emissao-decisao-administrativa-e-judicial.pdf` | 8 | 2026-02-13 | **Única fonte local com o DV** (p. 7) |
| `manual-contribuintes-emissor-publico-api-sistema-nacional-nfs-e-v1-2-out2025.pdf` | 6 | 2025-10-06 | APIs Sefin: DPS, eventos, substituição (p. 3–6) |
| `manual-municipios-emissor-publico-api-sistema-nacional-nfs-e-v1-2-out21025.pdf` | 6 | 2025-10-06 | Espelho do anterior para municípios |
| `manual-municipios-apis-adn-sistema-nacional-nfs-e-v1-1-20261103.pdf` | 5 | 2026-11-04 | ADN/DFe; DV só no sentido de CNPJ/CPF (p. 3) |
| `manual-contribuintes-apis-adn-sistema-nacional-nfse.pdf` | 3 | 2026-02-13 | ADN/contribuinte, visão geral |
| `manual-municipios-cnc-api-sistema-nacional-nfs-e-v1-2-out21025.pdf` | 5 | 2025-10-06 | CNC — fora do escopo das três regras |

Observações de inventário:

- Os manuais são curtos (3–8 páginas) e descrevem **APIs**, não leiautes: todos delegam os
  leiautes e as regras de negócio para os anexos (`manual-contribuintes-emissor-publico-api-...-out2025.pdf`,
  p. 3–5: "Estes itens estão disponíveis no AnexoI-LeiautesRN_DPS_NFSe-SNNFSe deste manual").
- Varredura por palavra inteira nos 6 PDFs: **nenhum** contém as strings `RSA`, `SHA-256`,
  `SHA256`, `XMLDSIG`, `c14n`, `canonical` ou `DigestMethod`. A hipótese de assinatura RSA-SHA256
  **não é confirmada pelos manuais** — ver §7.
- `out21025` nos nomes de arquivo é typo do próprio material oficial ("out/2025").

### 1.2 Anexos de layout (local: `docs/AnexosLayout/`, não versionados)

| Arquivo | Versão/data | Abas relevantes |
|---|---|---|
| `anexo_i-sefin_adn-dps_nfse-snnfse-v1-01-20260209.xlsx` | v1.01, 2026-02-09 | `RN_RECEPCAO_DPS`, `LEIAUTE DPS_NFS-e `, `RN DPS_NFS-e` |
| `anexo_ii-sefin_adn-pedregevt_evt-snnfse-v1-01-20260122.xlsx` | v1.01, 2026-01-22 | `TIPO EVENTOS DE NFSe`, `RN EVENTOSxEVENTOS`, `LEIAUTE EVENTO_PED.REG.EVENTO`, `RN EVENTO_PED.REG.EVENTO` |

`anexo_iii` (CNC), `anexo_iv` (ADN) e `anexo_v` (painel) não contêm as regras deste doc.
Varredura das **5** planilhas, em todas as abas, por `SHA-256`, `c14n`, `canonical`, `digest`,
`xmldsig`, `algoritmo`, `verificador`, `peso`, `módulo 11`: **zero ocorrências**. As planilhas
tratam de campos, obrigatoriedade e regras de negócio — nunca de algoritmos criptográficos nem
do DV. A palavra "assinatura" aparece apenas como regra de correspondência autor × certificado,
tratando-a como opcional: `Anexo II, RN EVENTO_PED.REG.EVENTO`!D23/D25
("…deve corresponder ao mesmo CNPJ do certificado digital da assinatura, **se informada no
pedido**") e !I23/I25 (mensagens de rejeição correspondentes).

### 1.3 Esquemas XSD (`docs/official/xsd/1.01/`, pacote NT 009)

| Arquivo | O que ancora |
|---|---|
| `tiposSimples_v1.01.xsd` | **`TSIdNFSe` (:31–43)** — formação da chave no `<xs:documentation>` + `pattern NFS[0-9]{50}`; **`TSIdDPS` (:44–56)** — `pattern DPS[0-9]{42}`; `TSChaveNFSe` (:199); `TSCodigoEventoNFSe` (:1533) |
| `tiposComplexos_v1.01.xsd` | `TCNFSe` (:6–11), `TCDPS` (:736–741) — posição de `ds:Signature` |
| `tiposEventos_v1.01.xsd` | choice de 16 eventos (:130–207), complexTypes `TE…*` (:218+) |
| `xmldsig-core-schema.xsd` | 318 linhas (vs. 92 no pacote 1.00 — schema completo em 1.01) |

A mesma formação de `TSIdNFSe` já existia em `tiposSimples_v1.00.xsd`:48–58 (estável entre versões).

### 1.4 Swaggers oficiais (`docs/official/swagger/`) e contrato do simulador

- `sefin-nacional.json`, `adn-contribuinte.json`: seção de padrões de comunicação —
  "Padrão de assinatura dos documentos XML: XMLDSIG (https://www.w3.org/TR/xmldsig-core/)",
  certificado ICP-Brasil A1/A3 com "Autenticação do Cliente", GZip + base64binary.
  Nenhum algoritmo concreto (digest/signature method) é nomeado.
- `Contrato` (`docs/nfse-nacional-simulador.openapi.yaml`): catálogo `E####` e exemplos —
  âncoras em §7.

### 1.5 Fontes externas consultadas (não oficiais — não citáveis como norma)

Consultadas em 2026-12-11 para tentar fechar a lacuna do DV:

- **Portal oficial** `gov.br/nfse/pt-br/biblioteca/documentacao-tecnica` e a subpágina `…/rtc`.
  Confirmações: a **NT SE/CGNFS-e nº 009 é "versão 1.02", datada de 23/10/2026** — o "1.02" é a
  versão *do documento da nota técnica*, **não** um leiaute/XSD 1.02. O baseline do repositório
  (`docs/official/xsd/1.01/`) permanece correto; apenas a data da NT no parágrafo de procedência
  de `docs/official/README.md` ("NT 009, 20/10/2026") diverge do portal (23/10/2026) — conferir na
  fonte. Obs.: neste portal "RTC" significa **Reforma Tributária do Consumo** (anexos VI–VIII de
  IBS/CBS), não "Regras de Tecnologia da Comunicação" — a subpágina não contém especificação de
  assinatura nem de chave. A página também lista `Documentação Atual (Produção)` e
  `Atualizações e Implantações`, ainda não percorridas.
- **Página de ferramenta de terceiros** (validador de chave de acesso que roda no navegador),
  colada pelo usuário em 2026-12-11 a partir de site não oficial. Corroborações **confirmadas
  depois em fonte oficial**:
  composição em 50 posições e `Tipo de Inscrição: 1 = CPF, 2 = CNPJ`
  (ver oficial: Anexo I, `RN DPS_NFS-e`!D7 e `LEIAUTE DPS_NFS-e`!I102).
  **Afirmativa contradita pela fonte oficial:** a página diz que os 7 primeiros dígitos são o
  município de **incidência** do ISS; o Anexo I, `RN DPS_NFS-e`!D7 diz
  "**Cód.Mun.Emi. é o código do município do endereço do emitente** da NFS-e". Vale o oficial.
  Afirmativas ainda **não confirmadas** em fonte oficial (usar só como hipótese):
  (a) pesos e tratamento de resto do módulo 11; (b) a regra de que, com o CNPJ alfanumérico
  (vigente desde 01/07/2026), cada caractere seria convertido por `ASCII − 48` antes do módulo 11;
  (c) mudança das posições 41–49 (série da DPS + código alfanumérico) em produção.
- **Segundo material de terceiros (blog, colado em 2026-12-11):** traz duas chaves de exemplo e a
  mesma estrutura de posições. Avaliação empírica:
  - `31062001251235800000112230000000173023019580208160` (50 pos.) — o município **3106200 é real**
    (Anexo Domínio, `anexo_a-...-20251210.xlsx`, aba `TAB.MUN_IBGE` = Belo Horizonte/MG) e
    amb=1 / tpInscr=2 são válidos, mas o CNPJ embutido `51235800000112` tem **DV de CNPJ inválido**
    e **nenhuma variante de módulo 11** (pesos 2..9 em três ordens × quatro ajustes, sobre os 49
    primeiros ou só sobre o Cód.Num.) reproduz o DV `0` do exemplo. Chave bem formada, **fabricada**
    → não serve de vetor de teste.
  - `354890612A1B2C3D400015700000000123426070123456789` — tem **49**, não 50 posições (auto-inválida).
  - O blog contraria o material anterior no escopo do DV: ali "calculado sobre todos os
    anteriores"; aqui "dígito verificador **do código numérico**". Nenhum dos dois tem fonte oficial.
  - Corroborações úteis e **confirmadas em fonte oficial**: `Ambiente gerador: 1 = Sistema Próprio
    do Município, 2 = Sefin Nacional` (Anexo I, `LEIAUTE DPS_NFS-e `!H15) e
    `Cód.Mun. = município do endereço do emitente` (Anexo I, `RN DPS_NFS-e`!D7).
  - **Alegação incompatível com o leiaute 1.01 oficial** (ver §7): que a chave passa a conter
    letras por causa do CNPJ alfanumérico.

---

## 2. Mapa de onde vive cada regra

| Regra | Fonte primária | Fontes de apoio |
|---|---|---|
| **Algoritmo** do DV | **não documentado** — única menção: Manual decisão adm./judicial, p. 7 ("módulo 11") | Anexo I, `RN DPS_NFS-e`!D7 (E1263) e !D170 (E0042) exigem validar; nenhum vetor real disponível (§7) |
| Composição da chave (50 díg.) | **XSD 1.01, `tiposSimples`:31–43 (`TSIdNFSe`)**; Anexo I, `LEIAUTE DPS_NFS-e `!H5 e `RN DPS_NFS-e`!D7 | Manual decisão adm./judicial, p. 7 (mesma formação); `tiposSimples_v1.00.xsd`:48–58 |
| Regras que **exigem** validar o DV | Anexo I, `RN DPS_NFS-e`!D7/H7 (**E1263**) e !D170/H170 (**E0042**) | Contrato:164–165 (pattern) |
| Assinatura XMLDSig | XSD 1.01, `tiposComplexos`:9/:739 e `tiposEventos`:14/:72; `xmldsig-core-schema.xsd` | Swaggers (padrão XMLDSig); Anexo I, `RN_RECEPCAO_DPS`!A2:A9; Contrato:118–122 |
| Códigos de evento | Anexo II, `TIPO EVENTOS DE NFSe`!A1:M18 | XSD 1.01, `tiposSimples`:1533 e `tiposEventos`:130–207; Contrato:249,321 |

---

## 3. DV da chave de acesso (50 dígitos)

*(a preencher em T02)*

## 4. Algoritmo de assinatura XMLDSig

*(a preencher em T03)*

## 5. Códigos de evento (cancelamento e substituição)

*(a preencher em T04)*

## 6. Regras acessórias

*(a preencher em T05)*

## 7. Âncoras já localizadas e lacunas abertas

Achados do mapeamento (T01) — ainda não consolidados nas seções acima:

- **DV:** a única frase do material local é "O dígito verificador deve ser calculado segundo o
  algoritmo do módulo 11" (Manual decisão adm./judicial, p. 7). **Não há pesos, nem tratamento
  do resto, nem caso de resto 10/1** em lugar algum. Provável origem da regra completa: módulo 11
  com pesos 2..9 como na NF-e — **hipótese a confirmar, não implementar sem fonte**.
  **Varredura exaustiva de 2026-12-11 (não refazer):** `~/Documents/Thorgus/NFSe/docs/`
  (6 PDFs, 8 XLSX, XSDs 1.00/1.01 e o zip `nfse-esquemas_xsd-v1-01-20260209.zip`, que contém
  apenas os 20 XSDs), `~/Downloads` (72 PDFs) e busca por nome em `~/Documents`, `~/Desktop`,
  `~/Public`. Único achado de "chave de acesso" fora do padrão: uma DANFE (47 dígitos) e duas
  Nenhum descreve o cálculo do DV da chave de 50 dígitos.
  **A lacuna é só do algoritmo, não da composição** (esta tem fonte oficial — ver §1.3/§2).
- **DV é obrigatório validar, não opcional:** o Anexo I exige verificação do DV como regra de
  rejeição — `RN DPS_NFS-e`!D7 (identificador da NFS-e ≠ concatenação, inclusive DV) → **E1263**,
  e `RN DPS_NFS-e`!D170 ("Chave de NFS-e a ser substituída é inválida. 1 - **Verificar DV** da
  chave … 2 - Verificar a correspondência exata dos campos Cód.Mun./Tipo de Inscrição/Inscrição")
  → **E0042**. Logo, "o simulador não valida DV" não é opção compatível com a regra oficial.
- **Não existe vetor real de DV em material algum.** As 50 posições aparecem só como
  `pattern`; os swaggers oficiais (`docs/official/swagger/*.json`) não contêm **nenhuma** chave de
  50 dígitos. Os dois únicos exemplos (`Contrato:74` e `:405`) são fixture nosso da fase 1: a
  decomposição bate com a formação oficial (2507507 / amb 2 / tpInscr 2 / 11222333000181 /
  nNFSe 0000000000001 / AAMM 2611 / códNum 123456789 / DV 0), mas **nenhuma variante de módulo 11
  (pesos 2..9 nos dois sentidos, resto cru) produz DV=0** — o dígito foi posto como placeholder.
  Consequência para T02: o cross-check com o contrato **não serve como prova** do algoritmo; é
  preciso obter ao menos uma chave real emitida em produção/restrita, ou a fórmula oficial.
- **Composição (fonte oficial, não mais só o manual):** `"NFS" + Cód.Mun.(7) + Amb.Ger.(1) +
  Tipo de Inscrição Federal(1) + Inscrição Federal(14) + No.NFS-e(13) + AnoMes Emis.(4) +
  Cód.Num.(9) + DV(1)` = 53 posições / 50 dígitos — XSD 1.01, `tiposSimples`:31–43 (`TSIdNFSe`,
  `pattern NFS[0-9]{50}`), Anexo I, `LEIAUTE DPS_NFS-e `!H5 e `RN DPS_NFS-e`!D7; bate com
  `Contrato:164–165` ("50 dígitos = Id da NFS-e sem o prefixo 'NFS'", repetido em :259, :313,
  :551, :924, :986, :1018).
  `Tipo de Inscrição Federal`: **1 = CPF, 2 = CNPJ** (Anexo I, `RN DPS_NFS-e`!D7 e
  `LEIAUTE DPS_NFS-e `!I102) — o CPF é completado com zeros à esquerda para 14 posições.
  `Cód.Mun.Emi.` = município do **endereço do emitente** (`RN DPS_NFS-e`!D7), não de incidência.
  `Cód.Num.`: 9 posições **aleatórias** — Anexo I !H5 diz "gerado automaticamente pelo sistema
  gerador da NFS-e"; o manual do fluxo de decisão adm./judicial (p. 7) diz "deve ser gerado pelo
  contribuinte" (faz sentido no *bypass*, onde o contribuinte emite a NFS-e). Registrar a diferença.
- **Prefixo do identificador — divergência a resolver em T05:** `TSIdNFSe` (XSD :34) e o manual
  (p. 7) dizem "precedido do literal **'NFS'**"; o Anexo I, `LEIAUTE DPS_NFS-e `!H5 diz "Informar o
  identificador precedido do literal **'ID'**". Isso afeta direto o `Reference URI="#…"` da
  assinatura (T03) e a formação de Ids em `core/ids.py`.
- **Eventos — código de cancelamento por substituição:** `105102`
  (Anexo II, `TIPO EVENTOS DE NFSe`!B3/C3 = "Cancelamento de NFS-e por Substituição" / `1 05 1 02`;
  XSD 1.01, `tiposEventos`:135 `e105102` "Evento de cancelamento por substituição";
  Anexo II, `LEIAUTE EVENTO_PED.REG.EVENTO`!A25:C29). **Não é `101102`.**
- **Divergência a resolver em T04:** `e101103` (Solicitação de Análise Fiscal) existe no choice de
  `tiposEventos_v1.01.xsd`:140 e em `TSCodigoEventoNFSe`? **Não** — a enumeração de
  `tiposSimples_v1.01.xsd`:1540–1544 traz só `e101101, e105102, e105104, e105105, e305101`.
  O choice declara 16 eventos; a enumeração aceita 5. Registrar qual governa o simulador.
- **Divergência 1.00 → 1.01:** `e907202` presente em `tiposSimples_v1.00.xsd`:1524 e ausente em 1.01.
- **Assinatura — XSD:** obrigatória em `NFSe` (`tiposComplexos`:9) e em `Evento`
  (`tiposEventos`:14); **opcional** (`minOccurs="0"`) em `DPS` (`tiposComplexos`:739) e em
  `pedRegEvento` (`tiposEventos`:72) — consistente com `Contrato:120` (E0717 "Emissor Web envia
  DPS sem assinatura").
- **Risco de projeto — CNPJ alfanumérico × leiaute 1.01:** os dois materiais de terceiros afirmam
  que a chave passa a admitir letras (CNPJ alfanumérico, vigente desde 01/07/2026). O pacote
  oficial que versionamos **proíbe letras em todos esses pontos**: XSD 1.01 `tiposSimples`
  `TSCNPJ` = `[0-9]{14}` (:357/:364), `TSCPF` = `[0-9]{11}` (:367), `TSIdNFSe` = `NFS[0-9]{50}` (:41),
  `TSIdDPS` = `DPS[0-9]{42}` (:54), `TSIdEvento` = `EVT[0-9]{59}` (:1530) — e 1.00 é idêntico
  (`TSCNPJ` :363/:370). Nosso contrato segue o padrão (`^[0-9]{50}$`, `^DPS[0-9]{42}$`).
  Consequência se a alegação for verdadeira: o XSD/contrato rejeitariam chaves legítimas.
  **Não implementar nada com base nisso** — confirmar na NT/anexo oficial competente antes de
  congelar `core/ids.py` (T02/T05) e, se necessário, abrir feature própria para a migração.
- **Nenhum vetor real de chave de 50 dígitos no corpus local** (revalidado em 2026-12-11): XMLs de
  NFS-e não existem em `~/Documents`/`~/Downloads`; `~/Downloads/esquemas-xsd-v1.01-20260209.zip`
  é cópia idêntica do pacote já versionado; as faturas arquivadas (`gvtinv_*`, inclusive dentro de
  `43442520000167-vivofixa.zip`) trazem `chnfcom` municipal de **47** dígitos, não chave nacional.
- **Contrato:** exemplos/erros de referência — chave `Contrato:74`
  (`25075072211222333000181000000000000126111234567890`), `idDps` `Contrato:870–871`
  (`^DPS[0-9]{42}$` + formação "'DPS' + município emissor (7) + tipo de inscrição (1) +
  inscrição federal (14) + série (5) + número (15)"; schema em :921), erros de assinatura
  `Contrato:118–122` (E0714/E0717/E0718), cancelamento `Contrato:293–297` (E0822 prazo,
  E0823 valor, E0714), evento `Contrato:249` e `:321` (101101).
- **Manual p. 4 (`...-out2025.pdf`)** descreve o fluxo de substituição que gera
  "Evento de Cancelamento de NFS-e por Substituição" vinculado à NFS-e original — contexto
  comportamental para `core/eventos.py`.
