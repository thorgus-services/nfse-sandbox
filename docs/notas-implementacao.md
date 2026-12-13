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

### 1.1 Manuais PDF (versionados em `docs/official/manuais/`)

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

### 1.2 Anexos de layout (versionados em `docs/official/anexos-layout/`)

| Arquivo | Versão/data | Abas relevantes |
|---|---|---|
| `anexo_i-sefin_adn-dps_nfse-snnfse-v1-01-20260209.xlsx` | v1.01, 2026-02-09 | `RN_RECEPCAO_DPS`, `LEIAUTE DPS_NFS-e `, `RN DPS_NFS-e` |
| `anexo_ii-sefin_adn-pedregevt_evt-snnfse-v1-01-20260122.xlsx` | v1.01, 2026-01-22 | `TIPO EVENTOS DE NFSe`, `RN EVENTOSxEVENTOS`, `LEIAUTE EVENTO_PED.REG.EVENTO`, `RN EVENTO_PED.REG.EVENTO` |
| `anexo_i-sefin_adn-dps_nfse-snnfse-v1-02-20261210.xlsx` | v1.02, 2026-12-10 | `RN_RECEP_DPS`, `LEIAUTE DPS_NFS-e 1.02`, `RN DPS_NFS-e 1.02` |
| `anexo-ii-sefin-adn-pedregevt-evt-snnfse-v1.02-20261208.xlsx` | v1.02, 2026-12-08 | `TIPO EVENTOS DE NFSe`, `RN EVENTOSxEVENTOS`, `LEIAUTE EVENTO_PED.REG.EVENTO`, `RN EVENTO_PED.REG.EVENTO` |

Metadados dos anexos v1.02 (baixados em 2026-12-11, T02 da feature 003; **versionados** em
`docs/official/anexos-layout/1.02/`, como os v1.01 em `1.01/`):

- `anexo_i-sefin_adn-dps_nfse-snnfse-v1-02-20261210.xlsx` — 256.638 bytes, SHA-256
  `8cfdca673129cba16ec570a6cc87a13251b367f14947f7e6c11e6f82ca068f6a`; origem
  <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/anexo_i-sefin_adn-dps_nfse-snnfse-v1-02-20261210.xlsx>.
- `anexo-ii-sefin-adn-pedregevt-evt-snnfse-v1.02-20261208.xlsx` — 209.327 bytes, SHA-256
  `134e0cc3a449c7b74b7148148d8a25345d81d7b419146faaf5269332a88ca37c`; origem
  <https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/anexo-ii-sefin-adn-pedregevt-evt-snnfse-v1.02-20261208.xlsx>.

Nomes de aba em v1.02: os do Anexo I mudaram (`RN_RECEPCAO_DPS` → `RN_RECEP_DPS`,
`LEIAUTE DPS_NFS-e ` → `LEIAUTE DPS_NFS-e 1.02`, `RN DPS_NFS-e` → `RN DPS_NFS-e 1.02`); no
Anexo II os nomes permanecem.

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

- **Portal oficial** `gov.br/nfse/pt-br/biblioteca/documentacao-tecnica` (+ subpáginas `…/rtc`,
  `…/documentacao-atual`). **Correção de um erro deste doc:** em revisão anterior afirmei aqui que
  "1.02" seria apenas a versão do documento da NT 009, não um leiaute. **Está errado.** A
  `…/documentacao-atual` lista, em **operação paralela na produção**, duas versões de cada artefato:
  `NFSe-ESQUEMAS_XSD-v1.01` (20260209) e **`NFSe-ESQUEMAS_XSD-v1.02` (20261208)**;
  `ANEXO_I-SEFIN_ADN-DPS_NFSe-SNNFSe-v1.01` (20260209) e **`v1.02` (20261210)**;
  `ANEXO_II-SEFIN_ADN-PEDREGEVT_EVT-SNNFSe-v1.01` (20260122) e **`v1.02` (20261208)**.
  Consequência para o repositório em §7.3. Obs.: neste portal "RTC" significa **Reforma Tributária
  do Consumo** (anexos de IBS/CBS), não "Regras de Tecnologia da Comunicação".
- **NT SE/CGNFS-e nº 009, Versão 1.02, 23 de outubro de 2026** (PDF oficial, 25 p., 733.215 bytes) —
  baixada e arquivada em `docs/official/notas-tecnicas/` (versionada).
  Contém a mudança normativa da chave (§7.3). **Não contém a palavra "módulo" nem
  "verificador" em nenhuma página**: o texto desta NT não define o cálculo do DV.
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
| **Algoritmo** do DV | **não documentado em texto** — as duas menções oficiais (Manual decisão adm./judicial, p. 7, e Anexo I v1.02, `LEIAUTE DPS_NFS-e 1.02`!I5) dizem apenas "módulo 11". **Validado empiricamente** em §7.1 contra chave real de DANFSe | Anexo I, `RN DPS_NFS-e`!D7 (E1263) e !D170 (E0042) exigem validar |
| Composição da chave (50 díg.) | **XSD 1.01, `tiposSimples`:31–43 (`TSIdNFSe`)**; Anexo I, `LEIAUTE DPS_NFS-e `!H5 e `RN DPS_NFS-e`!D7 | Manual decisão adm./judicial, p. 7 (mesma formação); `tiposSimples_v1.00.xsd`:48–58 |
| Regras que **exigem** validar o DV | Anexo I, `RN DPS_NFS-e`!D7/H7 (**E1263**) e !D170/H170 (**E0042**) | Contrato:164–165 (pattern) |
| Assinatura XMLDSig | XSD 1.01, `tiposComplexos`:9/:739 e `tiposEventos`:14/:72; `xmldsig-core-schema.xsd` | Swaggers (padrão XMLDSig); Anexo I, `RN_RECEPCAO_DPS`!A2:A9; Contrato:118–122 |
| Códigos de evento | Anexo II, `TIPO EVENTOS DE NFSe`!A1:M18 | XSD 1.01, `tiposSimples`:1533 e `tiposEventos`:130–207; Contrato:249,321 |

---

## 3. DV da chave de acesso (50 dígitos)

### 3.1 Composição confirmada (fonte oficial)

**Fontes:** XSD 1.01, `tiposSimples_v1.01.xsd`:31–43 (`TSIdNFSe`, `pattern NFS[0-9]{50}`) —
estável desde `tiposSimples_v1.00.xsd`:48–58. Anexo I, `LEIAUTE DPS_NFS-e `!H5 e
`RN DPS_NFS-e`!D7. Manual decisão adm./judicial, p. 7.

Formação de 53 posições (50 dígitos sem o prefixo `NFS`):

| Posições | Campo | Tamanho | Fonte |
|---|---|---|---|
| 1–3 | Literal `"NFS"` | 3 | XSD `:34`, manual p. 7 |
| 1–7 | Cód.Mun. (IBGE do **emitente**) | 7 | `RN DPS_NFS-e`!D7 |
| 8 | Amb.Ger. (1=Sist.Próprio, 2=Sefin Nacional) | 1 | `LEIAUTE DPS_NFS-e `!H15 |
| 9 | Tp.Inscr. (1=CPF, 2=CNPJ) | 1 | `RN DPS_NFS-e`!D7, `LEIAUTE`!I102 |
| 10–23 | Inscrição Federal (CNPJ 14 ou CPF c/ zeros à esq.) | 14 | idem |
| 24–36 | Nº NFS-e (zero à esquerda até 13) | 13 | idem |
| 37–40 | AnoMês da **emissão** (não competência) | 4 | validado no crítico real (§7.1) |
| 41–49 | Cód.Num. (9 posições aleatórias numéricas) | 9 | `LEIAUTE DPS_NFS-e `!H5 |
| 50 | DV (módulo 11) | 1 | Manual p. 7 |

A inscrição é a do **emitente**, não do tomador. O município é o do **emitente**
(endereço), não o de incidência do ISS. AnoMês é o da **data de emissão**, não da
competência — as três confirmações vieram do DANFSe real (§7.1).

### 3.2 Algoritmo do DV (validado empiricamente)

A **única** menção textual em fonte oficial: "O dígito verificador deve ser calculado
segundo o algoritmo do módulo 11" (Manual decisão adm./judicial, p. 7). **Nenhum**
documento oficial define pesos, ordem de aplicação nem tratamento de resto.

Validação contra um DANFSe real (produção, 02/12/2026, emissão no leiaute 1.01):

1. Tome os 49 primeiros dígitos (posições 1–49, sem o prefixo `NFS`).
2. Multiplique cada dígito por pesos **2, 3, 4, 5, 6, 7, 8, 9** aplicados ciclicamente,
   começando peso 2 no **último** dígito (posição 49) e avançando da direita para a
   esquerda, reiniciando em 2 depois de 9.
3. Some os produtos e calcule `resto = soma % 11`.
4. `DV = 11 − resto`.

No crítico real: `resto = 2` → `DV = 9`, que casa com o dígito 50 impresso no DANFSe.
A implementação local do módulo 11 foi validada de forma independente conferindo os DVs
dos CNPJs do emitente e do tomador contra os mesmos documentos.

**Casos de borda em aberto** (um único vetor com `resto = 2` não os decide):

- `resto = 0` → `DV = 0`? (fórmula crua produz 11, inválido como dígito único)
- `resto = 1` → `DV = 0`? (fórmula crua produz 10)
- `resto = 10` → `DV = 1`? ou `DV = 0`? (fórmula crua produz 1)

A NT 009 v1.02 (25 p.) **não contém** as palavras "módulo", "verificador" ou "peso"
— não define o algoritmo. O `ANEXO_I-SEFIN_ADN-DPS_NFSe-SNNFSe-v1.02` (20261210) foi
baixado e inspecionado na feature 003: **confirma o módulo 11, mas sem definir pesos,
clamp nem o mapeamento alfanumérico** (ver §7.3 e `docs/baseline.md`).

### 3.3 Obrigatoriedade da validação

Validar o DV **não é opcional** — o Anexo I exige verificação como regra de rejeição:

| Regra | Mensagem | Fonte |
|---|---|---|
| Identificador ≠ concatenação (inclusive DV) | **E1263** | `RN DPS_NFS-e`!D7/H7 |
| Chave substituída inválida (Verificar DV) | **E0042** | `RN DPS_NFS-e`!D170/H170 |

### 3.4 Vetores de teste

- **DANFSe real (§7.1):** vetor verdadeiro, composição e DV conferidos campo a campo.
  Dados anonimizados por sigilo — valores reais em arquivo local não versionado.
- **Contrato:74 e :405:** `25075072211222333000181000000000000126111234567890` — composição
  plausível mas **DV inválido** (algoritmo exige `7`, o exemplo traz `0`). É placeholder da
  fase 1 — não serve como vetor de teste. Ver §7.2.
- **Chave de blog (3106200…):** CNPJ embutido com DV inválido e DV de chave que nenhum
  esquema reproduz. Fabricada — não usar.
- **Swaggers oficiais:** não contêm nenhuma chave de 50 dígitos — só `pattern`.

## 4. Algoritmo de assinatura XMLDSig

### 4.1 Hipótese RSA-SHA256 — sem confirmação textual

A hipótese inicial (RSA-SHA256, C14N, enveloped transform, Reference `#Id`) **não foi
confirmada nem refutada** por fonte oficial textual. Varredura exaustiva (2026-12-11):

| Fonte | Escopo | Resultado |
|---|---|---|
| 6 manuais PDF | Palavras inteiras: `RSA`, `SHA-256`, `SHA256`, `XMLDSIG`, `c14n`, `canonical`, `DigestMethod` | **Zero ocorrências** |
| 5 planilhas Anexo I/II (v1.01) | Idem + `algoritmo`, `verificador`, `peso`, `módulo 11`, `digest`, `xmldsig` | **Zero ocorrências** |
| Swaggers oficiais | Seção "Padrão de assinatura" | XMLDSig citado como padrão, mas sem algoritmo concreto (digest/signature method) |

A palavra "assinatura" aparece nas planilhas apenas como regra de correspondência
autor × certificado, tratando-a como opcional: `RN EVENTO_PED.REG.EVENTO`!D23/D25
("…deve corresponder ao mesmo CNPJ do certificado digital da assinatura,
**se informada no pedido**").

### 4.2 Estrutura confirmada via XSD

**Fontes:** XSD 1.01, `tiposComplexos_v1.01.xsd` e `tiposEventos_v1.01.xsd`.

| Documento | `ds:Signature` | Linha XSD |
|---|---|---|
| `NFSe` (`TCNFSe`) | **Obrigatório** | `tiposComplexos`:9 |
| `DPS` (`TCDPS`) | **Opcional** (`minOccurs="0"`) | `tiposComplexos`:739 |
| `Evento` (`TEvento`) | **Obrigatório** | `tiposEventos`:14 |
| `pedRegEvento` (`TPedRegEvento`) | **Opcional** (`minOccurs="0"`) | `tiposEventos`:72 |

O `xmldsig-core-schema.xsd` do pacote 1.01 tem 318 linhas (vs. 92 em 1.00 — schema
completo, não truncado).

### 4.3 Exigências do contrato

**Fonte:** `Contrato:118–122`.

| Código | Condição |
|---|---|
| **E0714** | Assinatura do documento não confere |
| **E0717** | Emissor Web envia DPS sem assinatura → **não é erro** (DPS opcional) |
| **E0718** | Assinatura obrigatória ausente (NFSe/Evento sem `ds:Signature`) |

### 4.4 Divergência de prefixo do Id (afeta `Reference URI`)

- XSD `tiposSimples`:34 e manual p. 7: identificador precedido do literal **`"NFS"`**
- Anexo I, `LEIAUTE DPS_NFS-e `!H5: "Informar o identificador precedido do literal **`'ID'`**"

Isso afeta diretamente o `Reference URI="#…"` da assinatura enveloped.
**Resolução pendente** — a decidir quando `core/signature.py` for implementado.

### 4.5 O que falta para fechar

O algoritmo concreto (digest method, signature method, canonicalization, transforms)
**não está documentado em nenhum lugar dos materiais 1.01**. As opções para fechar a
lacuna:

1. **Inspecionar uma NFS-e assinada real** (XML de produção) — revelaria os algoritmos
   pelos namespaces e elementos `ds:Signature`.
2. **Convenção de mercado:** NF-e/NFC-e usam RSA-SHA256 + C14N, e o ecossistema NFS-e
   tende a seguir o mesmo padrão. Mas isso é inferência, não fonte oficial.
3. **Anexo I v1.02** (20261210) — improvável (as planilhas 1.01 não contêm algoritmos).

**Recomendação para a implementação:** partir da hipótese RSA-SHA256 + C14N +
enveloped transform + Reference `#Id` (padrão NF-e), mas com switch explícito para
trocar os algoritmos quando houver evidência. Não codificar os URIs como constantes
imutáveis.

## 5. Códigos de evento (cancelamento e substituição)

### 5.1 Cancelamento simples — `101101` ✓

**Fonte:** XSD 1.01, `tiposSimples_v1.01.xsd`:1540 (`TSCodigoEventoNFSe`) e
`tiposEventos_v1.01.xsd`:130 (`e101101` "Evento de cancelamento de NFS-e").

Confirmado também no contrato: `Contrato:249` e `:321` referenciam `101101`.

### 5.2 Cancelamento por substituição — `105102`

**Fontes:**
- Anexo II, `TIPO EVENTOS DE NFSe`!B3/C3: "Cancelamento de NFS-e por Substituição" /
  código `1 05 1 02`
- XSD 1.01, `tiposEventos_v1.01.xsd`:135: `e105102` "Evento de cancelamento por
  substituição"
- Anexo II, `LEIAUTE EVENTO_PED.REG.EVENTO`!A25:C29: estrutura do evento

**Não é `101102`** — esse código não aparece em nenhuma fonte oficial.

### 5.3 Divergência: choice × enumeração

O choice de `tiposEventos_v1.01.xsd`:130–207 declara **16 eventos**.
A enumeração `TSCodigoEventoNFSe` em `tiposSimples_v1.01.xsd`:1540–1544 aceita
apenas **5**:

| Código | Nome no XSD | Suporte no simulador |
|---|---|---|
| `101101` | Cancelamento de NFS-e | Sim |
| `105102` | Cancelamento por substituição | Sim |
| `105104` | (evento adicional) | A decidir |
| `105105` | (evento adicional) | A decidir |
| `305101` | (evento adicional) | A decidir |

Os 11 eventos do choice que **não** estão na enumeração não serão gerados pelo
simulador (erro "não suportado"). A lista completa está em `tiposEventos`:130–207.

**No leiaute 1.02 (feature 009).** O gerador de eventos ganhou um **segundo caminho**,
selecionado pelo `@versao` do documento de entrada — sempre entrada explícita, nunca inferida da
forma da chave: `1.00`/`1.01` validam no pacote 1.01 e `1.02` no pacote 1.02. `101101` e `105102`
são gerados nos dois leiautes e a **composição dos Ids não muda**: `PRE` + 50 posições da chave +
código (6) e `EVT` + as 56 posições + `nSeqEvento` (3). A versão só escolhe o XSD de validação e a
forma de chave aceita (ver §5.6); a concatenação repetida continua sendo a regra `E1802`. A chave
1.02 **com letras** é aceita por forma (`ids.Chave.cabe_no_leiaute`) com `dv_verificado=False`;
referência inexistente → **`E1831`**, sem escrita — a forma não é tratada como prova de existência.
Os outros 14 eventos do `choice` seguem fora de escopo, como acima.

### 5.4 Mudança 1.00 → 1.01

`e907202` existia em `tiposSimples_v1.00.xsd`:1524 e foi **removido** em 1.01.
Nenhum material oficial explica a remoção.

### 5.5 Regras de negócio associadas (contrato)

| Código | Regra | Fonte |
|---|---|---|
| **E0822** | Cancelamento fora do prazo | `Contrato:293–297` |
| **E0823** | Valor de cancelamento divergente | `Contrato:293–297` |
| **E0714** | Assinatura do evento não confere | `Contrato:118–122` |

### 5.6 Fluxo de substituição (contexto comportamental)

O manual `...-out2025.pdf`, p. 4, descreve: o evento de "Cancelamento de NFS-e por
Substituição" é emitido contra a NFS-e original e vinculado à NFS-e substituta —
informação relevante para `core/eventos.py` quando for implementar o ciclo de vida.

**No 1.02 (feature 009).** A `chSubstda` segue a decisão AD-3 do baseline: forma 1.02 **com
letras** é aceita com `dv_verificado=False` (DV não forjado); numérica com DV inválido →
**`E0042`**. O leiaute da substituta precisa ser o mesmo `@versao` da DPS — DPS 1.02 com
substituinte 1.01 (ou o inverso) é inapta, recusada sem forjar `E####`. As fontes só nomeiam a
"representação numérica", sem pesos nem mapeamento (`LEIAUTE DPS_NFS-e 1.02`!I5;
`tiposSimples_v1.02.xsd`:37–40), então o simulador aceita a forma e omite o DV, nunca calcula um
valor que "parece válido".

## 6. Regras acessórias e lacuna do baseline 1.02

### 6.1 Formação dos identificadores

| Id | Formação | Pattern XSD | Fonte |
|---|---|---|---|
| `IdNFS-e` | `"NFS"` + 50 dígitos | `NFS[0-9]{50}` | `tiposSimples`:31–43 |
| `IdDPS` | `"DPS"` + Cód.Mun.(7) + Tp.Inscr.(1) + Inscr.(14) + Série(5) + Nº(15) | `DPS[0-9]{42}` | `tiposSimples`:44–56 |
| Chave (s/ prefixo) | 50 dígitos | `[0-9]{50}` | `Contrato:164` |

O contrato repete a formação da chave em `:164–165`, `:259`, `:313`, `:551`, `:924`,
`:986`, `:1018`.

### 6.2 Divergência de prefixo: `ID` vs `NFS`

| Fonte | Prefixo do identificador |
|---|---|
| XSD `tiposSimples`:34 | `"NFS"` |
| Manual decisão adm./judicial, p. 7 | `"NFS"` |
| Anexo I, `LEIAUTE DPS_NFS-e `!H5 | `"ID"` |

Essa divergência afeta o `Reference URI="#…"` da assinatura XMLDSig (§4.4) e a
geração de identificadores em `core/ids.py`. **Recomendação:** seguir o XSD
(`"NFS"`) como fonte normativa primária; o `"ID"` do Anexo I parece ser genérico
("Informar o identificador precedido do literal 'ID'") e não um literal concreto.

### 6.3 CNPJ alfanumérico (NT 009 v1.02, item 2.1)

**Fonte:** NT SE/CGNFS-e nº 009, Versão 1.02, 23/10/2026, item 2.1, p. 3.

> "Atualização dos campos 'CNPJ' para o 'TIPO' caractere (C) … **Todos os campos CNPJ
> tiveram seus tipos alterados: de numérico (N) para caractere (C).**"

Isso afeta os XSDs versionados: `TSCNPJ [0-9]{14}` (1.01) passa a aceitar letras;
`TSIdDPS DPS[0-9]{42}` também. O impacto no DV da chave não está documentado —
não se sabe se a conversão "ASCII − 48" citada em fontes de terceiros é oficial.

### 6.4 Lacuna do baseline 1.02 — mudança na formação da chave

**Fonte:** NT 009 v1.02, **item 2.17, p. 23**, "Alteração na Formação do Identificador
('id') da NFS-e".

Nova formação de 53 posições:

> `"NFS" + Cód.Mun.(7) + Amb.Ger.(1) + Tipo de Inscrição Federal(1) + Inscrição
> Federal(14) + nNFSe(13) + AnoMes Emis.(4) + **Série da DPS(5)** + **Cód.
> Aleat.(4)** + DV(1)`

Mudanças em relação ao leiaute 1.01:
- Posições 41–45: **Série da DPS** (5 posições — novo campo)
- Posições 46–49: **Código Aleatório** reduzido de 9 para 4 posições, **alfanumérico**
  ("permitida a utilização de caracteres alfanuméricos")
- Total: mantém 50 dígitos após o prefixo

Choque com os artefatos versionados neste repositório:

| Artefato | Estado (1.01) | Consequência sob 1.02 |
|---|---|---|
| `tiposSimples_v1.01.xsd`:41 | `pattern NFS[0-9]{50}` | Rejeita chave com letras |
| idem `:364`/`:374` | `TSCNPJ [0-9]{14}`, `TSCPF [0-9]{11}` | Diverge do tipo C |
| `Contrato:164` | `^[0-9]{50}$` | Rejeitaria NFS-e legítimas 1.02 |
| `Anexo I` local | v1.01 (20260209) | Não contém a redação 2.17 |

O portal gov.br mantém **1.01 e 1.02 em paralelo na produção** (verificado em
2026-12-11). O pacote 1.02 é de 08/12/2026:
- XSDs: `esquemas-xsd-v1.02-20261208.zip`
- Anexo I: `anexo_i-...-v1-02-20261210.xlsx`
- Anexo II: `anexo-ii-...-v1.02-20261208.xlsx`

O DANFSe real de §7.1 (emissão 02/12/2026) ainda usa o layout antigo (código numérico
de 9 posições) — coerente com a data.

**Consequência para `core/ids.py`:** precisará de **dois formatos** de chave
(1.01 numérico + 1.02 com série DPS e código alfanumérico), não de um. A atualização
do baseline é escopo da **feature 003**.

### 6.5 O candidato para fechar o DV

A NT 009 v1.02 **não contém** a regra do DV (zero ocorrências de "módulo" ou
"verificador" em 25 páginas). O `ANEXO_I-...-v1.02` (20261210) é o candidato natural
— as planilhas de regras de negócio, não as notas técnicas, são o lugar onde as
regras de validação vivem. **Baixado e inspecionado na T02/T04 da feature 003** — o
resultado (módulo 11 confirmado, sem pesos/clamp/mapeamento) está em §7.3 e em `docs/baseline.md`.

Decisão de implementação (feature 006): o simulador **rejeita** uma emissão 1.02 com **letras**
no corpo da chave (400 sem `E####`) em vez de fabricar o DV alfanumérico — o mapeamento
"ASCII − 48" citado em fontes de terceiros (§1.5) não é norma oficial; ver `docs/baseline.md`
§3.5 (AD-3) e as fontes que só nomeiam "representação numérica" (`LEIAUTE DPS_NFS-e 1.02`!I5;
`tiposSimples_v1.02.xsd`:37–40).

## 7. Questões em aberto e notas de verificação

### 7.1 Vetor real de validação (DANFSe)

> **Dados anonimizados de propósito.** A chave real, os CNPJs, o número da NFS-e, o município
> e as datas deste crítico ficam **fora deste repositório**, em arquivo local não versionado
> (`~/Documents/Thorgus/NFSe/vetores/chave-danfse-2026-12-11.md`), porque o documento é uma
> nota fiscal efetivamente emitida entre duas empresas reais.

Um DANFSe v2.0 gerado pelo validador nacional para uma NFS-e Gerada em produção (02/12/2026)
serviu como vetor de validação do DV (§3.2) e confirmou três pontos que fontes de terceiros
deixavam em aberto:
- A inscrição é a do **emitente** (o tomador tem município em UF diferente e não aparece)
- O município é o do **emitente** (não o de incidência do ISS)
- `AnoMes` é de **emissão** (não de competência — no crítico são meses distintos)

A emissão é de 02/12/2026, anterior ao pacote 1.02 (08/12/2026), portanto usa o leiaute
1.01 (código numérico de 9 posições, sem série da DPS).

### 7.2 Defeito no contrato do simulador

`Contrato:74` e `:405` usam `25075072211222333000181000000000000126111234567890`, cuja
composição é plausível mas cujo **DV é inválido** (o algoritmo verificado exige `7`, o
exemplo traz `0`). Consequência: qualquer teste que use esse exemplo como chave legítima,
ou que valide DV, falha contra a nossa própria doc de exemplo. Corrigir os exemplos do
contrato exige decisão do usuário (o contrato é a fonte de verdade do comportamento) —
**fora do escopo desta feature**.

### 7.3 Baseline 1.02 — respondido em 2026-12-11 (T04 da feature 003)

A atualização para 1.02 foi concluída; a decisão e a revisão do contrato (como proposta,
sem edição) estão em `docs/baseline.md`. Resumo das questões acima, verificadas contra o
material 1.02:

1. **DV — casos de borda:** o Anexo I v1.02 (`LEIAUTE DPS_NFS-e 1.02`!I5, replicado no
   `xs:appinfo` de `TSIdNFSe`, `tiposSimples_v1.02.xsd`:37–40) **confirma o módulo 11** e que
   alfanuméricos usam "representação numérica", mas **não define pesos, clamp nem o mapeamento**
   → a lacuna diminui, não fecha.
2. **DV — CNPJ alfanumérico:** citada a "representação numérica", **sem** o mapeamento
   (ex.: `ASCII − 48`). Continua não escrita.
3. **Assinatura:** nenhum algoritmo nomeado; `ds:Signature` inalterado e
   `xmldsig-core-schema.xsd` difere de 1.01 só pela remoção do `<!DOCTYPE ...>` W3C.
4. **Eventos:** `TSCodigoEventoNFSe` continua com 5 valores — é o tipo do campo `codEvento`
   de `TE305102` (bloqueio por ofício), não o catálogo; o `choice` tem 16 eventos.
5. **Prefixos:** `TSIdNFSe` mantém `NFS` e `TSIdDPS` mantém `DPS`; a divergência de redação
   `ID`×`NFS` (§6.2) permanece como divergência do Anexo I, não do XSD.
6. **Campos CNPJ:** `TSCNPJ` = `[0-9A-Z]{14}`, `TSCPF` = `[0-9]{11}`, `TSCAEPF` numérico.

### 7.4 Fontes esgotadas (não refazer)

Varredura exaustiva em 2026-12-11 — estes locais **não** serão revisitados:

- `~/Documents/Thorgus/NFSe/docs/`: 6 manuais PDF, 8 planilhas XLSX, 20 XSDs (1.00/1.01)
- `~/Downloads/`: 72 PDFs; chaves de 47 dígitos (municipais), nenhuma de 50
- Swaggers oficiais: `sefin-nacional.json`, `adn-contribuinte.json`
- Portal gov.br (documentação atual, RTC, leiautes antigos)
- NT 009 v1.02 (23/10/2026, 25 p.)
- Zip `esquemas-xsd-v1.01-20260209.zip` (idêntico ao pacote versionado)

**Fonte agora inspecionada (feature 003):** o pacote 1.02 completo (XSDs + Anexo I +
Anexo II) foi baixado, versionado e verificado — ver `docs/baseline.md` e a seção
"Diff estrutural v1.01 → v1.02" de `docs/official/README.md`.
