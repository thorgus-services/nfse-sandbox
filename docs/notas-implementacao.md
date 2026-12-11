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
  baixada e arquivada em `~/Documents/Thorgus/NFSe/docs/NotasTecnicas/` (local, não versionada).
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
| **Algoritmo** do DV | **não documentado em texto** — única menção oficial: Manual decisão adm./judicial, p. 7 ("módulo 11"). **Validado empiricamente** em §7.1 contra chave real de DANFSe | Anexo I, `RN DPS_NFS-e`!D7 (E1263) e !D170 (E0042) exigem validar |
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

### 7.1 Crítico real obtido (DANFSe do validador nacional, 2026-12-11)

> **Dados anonimizados de propósito.** A chave real, os CNPJs, o número da NFS-e, o município e as
> datas deste crítico ficam **fora deste repositório**, em arquivo local não versionado
> (`~/Documents/Thorgus/NFSe/vetores/chave-danfse-2026-12-11.md`), porque o documento é uma nota
> fiscal efetivamente emitida entre duas empresas reais. As conclusões abaixo não dependem de
> publicar esses valores.

Crítico único: um DANFSe v2.0 gerado pelo validador nacional para uma **NFS-e Gerada** em produção,
baixado em 2026-12-11. É o primeiro crítico verdadeiro do projeto: a **composição e o DV passam de
hipótese a fato verificável**.

Decomposição conferida **campo a campo contra o que o documento imprime** (valores omitidos):

| Posição | O que se confirmou |
|---|---|
| 1–7 Cód.Mun. | igual ao código IBGE do município do **emitente** impresso no DANFSe (e presente em Anexo A, `TAB.MUN_IBGE`) |
| 8 Amb.Ger. | igual ao "Ambiente Gerador" impresso |
| 9 Tp.Inscr. | `2`, coerente com emitente pessoa jurídica (CNPJ) |
| 10–23 Inscrição | igual ao **CNPJ do emitente** (14 posições) — **não** o do tomador |
| 24–36 nNFSe | igual ao "Número da NFS-e" impresso, completado com zeros à esquerda até 13 |
| 37–40 AnoMes | ano/ mês da **data de emissão**, **não** da competência (no crítico são meses distintos, o que decide a questão) |
| 41–49 Cód.Num. | 9 posições aleatórias, sem contraparte impressa |
| 50 DV | reproduzido pelo cálculo abaixo |

Isso decide três dúvidas que os materiais de terceiros deixavam em aberto: a inscrição é a do
**emitente**; o município é o do **emitente** (o tomador tem município em UF diferente e não
aparece na chave — o que sepulta a alegação "município de incidência" do primeiro validador); e
`AnoMes` é de **emissão**, não de competência.

Cálculo do DV que reproduz o dígito real:

1. Tome os 49 primeiros caracteres.
2. Multiplique cada dígito por pesos **2, 3, 4, 5, 6, 7, 8, 9** aplicados ciclicamente, começando
   peso 2 no **último** dígito (posição 49) e avançando da direita para a esquerda, reiniciando em
   2 depois de 9.
3. Some os produtos e calcule `resto = soma % 11`. No crítico, `resto = 2`.
4. `DV = 11 − resto` → **9**, que casa com o dígito 50 do documento.
   Convenção idêntica à do CNPJ: aplicando o mesmo cálculo às duas inscrições impressas
   (emitente e tomador), os dígitos verificadores conferem — o que valida a implementação local do
   módulo 11 e confirma que o documento é íntegro.
   **Casos-limite não decididos por um único crítico:** resto 0 e resto 1 (DV = 0?) e resto 10
   (DV = 1 ou 10→0?). A fórmula crua produz valores não-dígito nesses casos, logo existe um clamp,
   mas seu valor não é observável com `resto = 2`. **A NT 009 v1.02 não define nada** (zero
   ocorrências de "módulo"/"verificador" nas 25 páginas); o candidato para a regra escrita é o
   `ANEXO_I-SEFIN_ADN-DPS_NFSe-SNNFSe-v1.02` (20261210), ainda não baixado — ver §7.3. Até lá,
   registrar como regra condicionada e não chutar.

Sob o mesmo esquema, as fontes anteriores falham: a chave do blog (esperado `0`, calcula `7`) e o
fixture do contrato (esperado `0`, calcula `7`). **Ambos são fabricados/placeholders.**

### 7.2 Defeito no contrato do simulador

`Contrato:74` e `:405` usam `25075072211222333000181000000000000126111234567890`, cuja composição é
plausível mas cujo **DV é inválido** (o algoritmo verificado exige `7`, o exemplo traz `0`).
Consequência: qualquer teste de fase 3 que use esse exemplo como chave legítima, ou que valide DV,
falha contra a nossa própria doc de exemplo. Corrigir os exemplos do contrato exige decisão do
usuário (o contrato é a fonte de verdade do comportamento) — **fora do escopo desta feature**.

### 7.3 Mudança normativa da chave (NT 009 v1.02, item 2.17) — baseline do repo está atrás

**Fonte:** NT SE/CGNFS-e nº 009, Versão 1.02, 23/10/2026, **item 2.17, p. 23**, "Alteração na
Formação do Identificador ("id") da NFS-e". Transcrição do novo texto normativo:

> "A formação do identificador de 53 posições da NFS-e é:
> "NFS" + Cód.Mun. (7) + Amb.Ger. (1) + Tipo de Inscrição Federal (1) + Inscrição Federal
> (14 - CPF completar com 000 à esquerda) + nNFSe (13) + AnoMes Emis. (4) + **Série da DPS (5)** +
> **Cód. Aleat. (4)** + DV (1)"
>
> "…o código aleatório gerado automaticamente pelo sistema emissor da NFS-e, anteriormente composto
> por 9 (nove) posições numéricas, passa a ser composto por 4 (quatro) posições, **permitida a
> utilização de caracteres alfanuméricos**."

E no **item 2.1, p. 3** (CNPJ alfanumérico): "Atualização dos campos "CNPJ" para o "TIPO" caractere
(C) … **Todos os campos CNPJ tiveram seus tipos alterados: de numérico (N) para caractere (C)**."

Portanto, no leiaute 1.02: posições **41–45 = série da DPS** e **46–49 = código aleatório de 4
posições, alfanumérico**; e a inscrição (10–23) pode conter letras. O objetivo declarado é reduzir
duplicidade na geração do identificador em migração de ambiente de emissão.

Choque com o que está versionado neste repositório (por isso isto é decisão, não detalhe de redação):

| Artefato | Estado atual | Consequência sob o leiaute 1.02 |
|---|---|---|
| `docs/official/xsd/1.01/tiposSimples_v1.01.xsd`:41 | `pattern NFS[0-9]{50}` | **rejeita** chave com letras |
| idem :364 / :374 | `TSCNPJ [0-9]{14}`, `TSCPF [0-9]{11}` | diverge do tipo C da NT |
| `Contrato:164` (`^[0-9]{50}$`), `:870`/`:921` (`^DPS[0-9]{42}$`) | só dígitos | o simulador rejeitaria NFS-e legítimas emitidas no layout novo |
| `Anexo I` local | v1.01 (20260209) | não contém a redação 2.17 |

O crítico real de §7.1 (emissão 02/12/2026) ainda usa o layout antigo (código numérico de 9
posições) — coerente com a data: o pacote 1.02 é de 08/12/2026 e as versões operam **em paralelo**.
Ou seja, `core/ids.py` precisará de **dois formatos** de chave, não de um.

Ainda não verificado: se `ANEXO_I-...-v1.02` (20261210) traz a regra do DV (pesos e clamp) — é o
candidato natural para fechar §7.1, pois a NT 009 em si não a menciona. **Baixar material novo em
`docs/official/` está explicitamente fora do escopo desta feature** (spec §2, "atualizar
`docs/official/`"): a atualização do baseline para 1.02 deve virar feature própria, decidida pelo
usuário.


- **DV:** a única frase do material local é "O dígito verificador deve ser calculado segundo o
  algoritmo do módulo 11" (Manual decisão adm./judicial, p. 7). **Nenhum texto oficial dá os pesos
  nem o tratamento do resto** — o algoritmo registrado em §7.1 vem de validação empírica, não de
  documento.
  **Varredura exaustiva de 2026-12-11 (não refazer):** `~/Documents/Thorgus/NFSe/docs/`
  (6 PDFs, 8 XLSX, XSDs 1.00/1.01 e o zip `nfse-esquemas_xsd-v1-01-20260209.zip`, que contém
  apenas os 20 XSDs), `~/Downloads` (72 PDFs) e busca por nome em `~/Documents`, `~/Desktop`,
  `~/Public`. Único achado de "chave de acesso" fora do padrão: uma DANFE (47 dígitos) e faturas
  `chnfcom` municipais (47). Nenhum descreve o cálculo do DV da chave de 50 dígitos.
  **A lacuna é só do algoritmo, não da composição** (esta tem fonte oficial — ver §1.3/§2).
- **DV é obrigatório validar, não opcional:** o Anexo I exige verificação do DV como regra de
  rejeição — `RN DPS_NFS-e`!D7 (identificador da NFS-e ≠ concatenação, inclusive DV) → **E1263**,
  e `RN DPS_NFS-e`!D170 ("Chave de NFS-e a ser substituída é inválida. 1 - **Verificar DV** da
  chave … 2 - Verificar a correspondência exata dos campos Cód.Mun./Tipo de Inscrição/Inscrição")
  → **E0042**. Logo, "o simulador não valida DV" não é opção compatível com a regra oficial.
- **Vetores:** os swaggers oficiais (`docs/official/swagger/*.json`) não contêm **nenhuma** chave de
  50 dígitos — as 50 posições aparecem só como `pattern`. O único vetor verdadeiro é o DANFSe de
  §7.1; os exemplos do contrato (`Contrato:74` e `:405`) são fixture da fase 1 com DV placeholder
  (ver §7.2). Portanto o critério "cross-check com a chave de exemplo do contrato" **não prova** o
  algoritmo e foi substituído pelo vetor real.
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
- **CNPJ alfanumérico × leiaute 1.01 — RESOLVIDO a favor dos materiais de terceiros (§7.3):** o
  risco que esta seção apontava é real. A NT 009 v1.02, item 2.1 (p. 3), altera **todos os campos
  CNPJ de numérico (N) para caractere (C)**, e o item 2.17 (p. 23) faz o código aleatório das
  posições 46–49 admitir caracteres alfanuméricos. O pacote oficial `xsd/1.01` versionado aqui
  (`TSCNPJ [0-9]{14}`, `TSIdNFSe NFS[0-9]{50}`, `TSIdDPS DPS[0-9]{42}`) **é anterior** à mudança e
  por isso proíbe letras. Não é erro do XSD: é versão antiga. Decisão de baseline em §7.3.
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
