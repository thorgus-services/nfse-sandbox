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
| `tiposSimples_v1.01.xsd` | `TSChaveNFSe` (:199), `TSCodigoEventoNFSe` (:1533) |
| `tiposComplexos_v1.01.xsd` | `TCNFSe` (:6–11), `TCDPS` (:736–741) — posição de `ds:Signature` |
| `tiposEventos_v1.01.xsd` | choice de 16 eventos (:130–207), complexTypes `TE…*` (:218+) |
| `xmldsig-core-schema.xsd` | 318 linhas (vs. 92 no pacote 1.00 — schema completo em 1.01) |

### 1.4 Swaggers oficiais (`docs/official/swagger/`) e contrato do simulador

- `sefin-nacional.json`, `adn-contribuinte.json`: seção de padrões de comunicação —
  "Padrão de assinatura dos documentos XML: XMLDSIG (https://www.w3.org/TR/xmldsig-core/)",
  certificado ICP-Brasil A1/A3 com "Autenticação do Cliente", GZip + base64binary.
  Nenhum algoritmo concreto (digest/signature method) é nomeado.
- `Contrato` (`docs/nfse-nacional-simulador.openapi.yaml`): catálogo `E####` e exemplos —
  âncoras em §7.

---

## 2. Mapa de onde vive cada regra

| Regra | Fonte primária | Fontes de apoio |
|---|---|---|
| DV da chave de acesso | Manual decisão adm./judicial, p. 7 (campo `id`) — "módulo 11" | XSD 1.01, `tiposSimples`:199 (`TSChaveNFSe`); Contrato:74 (chave de exemplo) |
| Composição da chave (50 díg.) | Manual decisão adm./judicial, p. 7 | `manual-contribuintes-...-out2025.pdf`, p. 4 (identificação da DPS); Anexo I, `LEIAUTE DPS_NFS-e `!G112/G114 |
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
  faturas `chnfcom` (NFS-e municipal RS). Nenhum descreve o cálculo do DV da chave de 50 dígitos.
  Lacuna confirmada: T02 exige fonte externa (Portal NFS-e / Manual de Orientação do Contribuinte).
- **Composição:** 7 (Cód.Mun) + 1 (Amb.Ger) + 1 (Tp.Inscr) + 14 (Inscr) + 13 (nNFSe) + 4 (AnoMes)
  + 9 (Cód.Num) + 1 (DV) = 50, com prefixo `NFS` totalizando 53 posições (Manual, p. 7) — bate com
  `Contrato:164–165` (`^[0-9]{50}$`; "Chave de acesso da NFS-e (50 dígitos = Id da NFS-e sem o
  prefixo 'NFS')", repetido em :259, :313, :551, :924, :986, :1018).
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
- **Contrato:** exemplos/erros de referência — chave `Contrato:74`
  (`25075072211222333000181000000000000126111234567890`), `idDps` `Contrato:870–871`
  (`^DPS[0-9]{42}$` + formação "'DPS' + município emissor (7) + tipo de inscrição (1) +
  inscrição federal (14) + série (5) + número (15)"; schema em :921), erros de assinatura
  `Contrato:118–122` (E0714/E0717/E0718), cancelamento `Contrato:293–297` (E0822 prazo,
  E0823 valor, E0714), evento `Contrato:249` e `:321` (101101).
- **Manual p. 4 (`...-out2025.pdf`)** descreve o fluxo de substituição que gera
  "Evento de Cancelamento de NFS-e por Substituição" vinculado à NFS-e original — contexto
  comportamental para `core/eventos.py`.
