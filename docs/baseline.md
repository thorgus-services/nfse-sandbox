# Baseline de leiaute do simulador — 1.01 e 1.02

- **Feature:** `specs/003-atualizacao-baseline-102` (T04)
- **Data da decisão:** 2026-12-11
- **Estado:** decidido — o simulador aceita **os dois leiautes**, selecionados pelo atributo
  `versao` do documento.
- **Fontes versionadas:** `docs/official/xsd/1.01/`, `docs/official/xsd/1.02/`,
  `docs/official/anexos-layout/1.01/`, `docs/official/anexos-layout/1.02/`; diff estrutural em
  `docs/official/README.md` (seção "Diff estrutural v1.01 → v1.02").

## 1. Decisão

O Sistema Nacional mantém **1.01 e 1.02 em operação paralela** desde 08/12/2026. O simulador
espelha essa realidade: em vez de escolher um leiaute, valida cada documento contra o pacote da
versão que ele declara.

| `@versao` no documento | Pacote XSD | Situação |
|---|---|---|
| `1.00` | `xsd/1.01/` | aceito pelo `TVerNFSe` do pacote 1.01 (`1\.00\|1\.01`), sem regras próprias |
| `1.01` | `xsd/1.01/` | baseline anterior; chave com `Cód.Num.` numérico de 9 posições |
| `1.02` | `xsd/1.02/` | baseline nova; chave com inscrição e código aleatório alfanuméricos |

Regras da decisão:

1. A versão vem do atributo `versao` do elemento raiz (`DPS`, `NFSe`, `evento`, `pedRegEvento`) e
   **seleciona o pacote**; não há detecção automática por conteúdo.
2. Versão ausente ou fora de {1.00, 1.01, 1.02} → rejeição de schema (`E1235` no catálogo do
   contrato; texto proposto em §4).
3. A NFS-e gerada **herda a versão da DPS**: uma DPS `1.01` produz NFS-e validável apenas contra o
   pacote 1.01, e uma DPS `1.02` apenas contra o 1.02. Os `TVerNFSe` dos dois pacotes são
   mutuamente exclusivos (`tiposSimples_v1.01.xsd`:10 = `1\.00|1\.01`;
   `tiposSimples_v1.02.xsd`:10 = `1\.02`).
4. `1.00` não recebe tratamento próprio: é validado pelo pacote 1.01, exatamente como o schema
   oficial permite. Não haverá casos de teste novos para 1.00.

## 2. Justificativa

- **Produção paralela:** a página `documentacao-atual` lista, ao mesmo tempo, os pacotes 1.01
  (20260209) e 1.02 (20261208) e os anexos I/II de cada versão. Um simulador que aceitasse só um
  deles deixaria de reproduzir metade das requisições reais.
- **Compatibilidade do schema:** o pacote 1.02 rejeita `versao="1.01"` e o pacote 1.01 rejeita
  `versao="1.02"`. Para aceitar ambos é necessário carregar os dois pacotes — não existe um único
  pacote capaz de validar as duas versões.
- **Tráfego legado real:** o crítico de DANFSe de 02/12/2026 (anonimizado em
  `docs/notas-implementacao.md` §7.1) ainda usa o layout antigo. Documentos 1.01 continuam
  circulando e precisam ser aceitos.
- **Mudança normativa:** a NT 009 v1.02 (itens 2.1 e 2.17) altera o tipo dos CNPJs e a formação do
  identificador. Rejeitar 1.02 impediria testar a integração no leiaute vigente.
- **Correção na origem:** o defeito de `TSSerieDPS` (`^`/`$` literais) foi corrigido em 1.02
  (`tiposSimples_v1.02.xsd`:165 → `[0-9]{1,4}|[0-8][0-9]{4}`). O patch em memória continua
  necessário **apenas** para validar documentos contra o pacote 1.01.
- **Objetivo do projeto:** o simulador existe para desenvolvimento de integrações; recusar
  documentos que a Sefin real aceita produziria falsos negativos nos testes dos clientes.

## 3. Consequências por componente

### 3.1 Chave de acesso (`core/ids.py`)

A chave tem 50 posições nos dois leiautes, mas as posições 41–49 mudaram de significado:

| Posições | 1.01 | 1.02 |
|---|---|---|
| 1–7 | Cód.Mun. (emitente) | igual |
| 8 | Amb.Ger. | igual |
| 9 | Tipo de Inscrição Federal (1=CPF, 2=CNPJ) | igual |
| 10–23 | Inscrição Federal (14, numérica) | Inscrição Federal (14, **alfanumérica** para CNPJ) |
| 24–36 | nNFSe (13) | igual |
| 37–40 | AnoMes de emissão (4) | igual |
| 41–49 | `Cód.Num.` aleatório (9, numérico) | Série da DPS (41–45) + código aleatório (46–49, **alfanumérico**) |
| 50 | DV | igual (regra não documentada — ver abaixo) |

Consequência explícita exigida pela spec: **`core/ids.py` precisa aceitar dois formatos de chave**.

- Regex de validação de forma (união dos dois leiautes):
  `^[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]$`. O padrão do 1.01 (`^[0-9]{50}$`) é subconjunto
  dele.
- **A forma não identifica o leiaute.** Uma chave 1.02 só de dígitos é indistinguível de uma 1.01
  pela regex. O leiaute precisa ser um dado explícito (herdado da versão do documento que gerou a
  chave), não uma inferência em `parse()`. Em consultas por chave isolada
  (`GET /SefinNacional/nfse/{chaveAcesso}`), o simulador deve localizar a NFS-e pelo valor e usar o
  leiaute gravado no registro para interpretar as posições 41–49.
- **DV — o que está provado e o que não está:**
  - 1.01: algoritmo verificado empiricamente contra chave real (pesos 2..9 cíclicos da direita
    para a esquerda, `DV = 11 − resto`), conforme `docs/notas-implementacao.md` §7.1. O tratamento
    de `resto` 0/1/10 (clamp) **não é observável** em um único vetor e continua sem fonte oficial.
  - 1.02: o texto oficial **confirma o módulo 11** e afirma que não há ajuste na regra de cálculo
    (Anexo I v1.02, `LEIAUTE DPS_NFS-e 1.02`!I5; replicado no `xs:appinfo` de `TSIdNFSe`,
    `tiposSimples_v1.02.xsd`:37–40). Mas **não define pesos, clamp nem o mapeamento
    alfanumérico→numérico**. A NT 009 v1.02 não contém "módulo" nem "verificador".
  - Para chaves 1.02 **somente numéricas**, o algoritmo verificado do 1.01 se aplica sem alteração
    (é o que o texto oficial afirma). Para chaves 1.02 **com letras**, a validação do DV fica
    declarada como **não documentada**; o simulador não deve inventar um mapeamento e apresentá-lo
    como regra oficial. Se precisar gerar uma chave 1.02 com letras, a hipótese adotada deve ficar
    explícita no código e em teste marcado como não verificado (decisão da 002).

### 3.2 CNPJ e CPF

- 1.02: `TSCNPJ` = `[0-9A-Z]{14}` (`tiposSimples_v1.02.xsd`:368); `TSCPF` continua `[0-9]{11}`
  (:378); `TSCAEPF` continua numérico. O tipo de inscrição em `TSIdDPS` distingue CPF
  (`1` + 14 dígitos) de CNPJ (`2` + 14 alfanuméricos) —
  `DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}` (:58).
- O simulador **não pode rejeitar letras** em campos CNPJ quando `versao="1.02"`. Sob 1.01, o
  pattern antigo continua valendo.
- O contrato já aceita CNPJ alfanumérico na consulta (`^[0-9A-Z]{14}$`, linha 378) e CPF numérico
  (:385); esses dois pontos não precisam de mudança.
- A validação do **DV do CNPJ alfanumérico** não é assunto dos documentos da NFS-e e não foi
  verificada aqui; não deve ser tratada como regra derivada deste baseline.

### 3.3 Códigos de evento

- O `xs:choice` de `tiposEventos` tem **16 elementos**, idênticos em 1.01 e 1.02
  (`tiposEventos_v1.02.xsd`:135–212); o Anexo II v1.02 lista os mesmos 16 eventos
  (`TIPO EVENTOS DE NFSe`!A1:G17).
- `TSCodigoEventoNFSe` (5 valores: `e101101`, `e105102`, `e105104`, `e105105`, `e305101`) **não é a
  enumeração do código do evento**: é o tipo do campo `codEvento` dentro de `TE305102` (bloqueio
  por ofício), que lista quais eventos o município pode rejeitar após o bloqueio
  (`tiposEventos_v1.02.xsd`:731–745). A "divergência 5 × 16" registrada na 002 é, portanto, de
  escopos diferentes: o código do evento é o **nome do elemento** escolhido no `choice`.
- 1.02 não altera códigos. Permanecem: cancelamento `101101`, cancelamento por substituição
  `105102`.

### 3.4 Assinatura XMLDSig

- Posições e obrigatoriedade **inalteradas** em 1.02: `ds:Signature` é obrigatório em `NFSe`
  (`tiposComplexos_v1.02.xsd`:9) e em `evento` (`tiposEventos_v1.02.xsd`:14); opcional
  (`minOccurs="0"`) em `DPS` (:778) e em `pedRegEvento` (:77).
- `xmldsig-core-schema.xsd` difere de 1.01 apenas pela remoção do `<!DOCTYPE ...>` W3C
  (`docs/official/README.md`); não há mudança de canonicalização ou de algoritmo.
- Nenhuma fonte oficial (manuais, swaggers, XSDs, anexos I/II, NT 009) nomeia algoritmo de digest
  ou de assinatura. A **ausência de regra escrita** deve ser declarada pela 002; a escolha
  concreta do simulador é decisão de implementação, não regra oficial.

### 3.5 Geração de NFS-e

- Como a resposta herda a versão da DPS, o gerador de NFS-e passa a ter **duas saídas**. O 1.02
  introduziu elementos obrigatórios e grupos novos (p. ex. `finNFSe` obrigatório em `TCInfDPS`,
  grupos RTC/IBS-CBS) — ver "Outras mudanças estruturais" em `docs/official/README.md`. Uma NFS-e
  1.02 gerada com corpo 1.01 falha na validação.
- Suportar 1.02 em emissão é custo de fases posteriores; este baseline apenas fixa que o caminho
  1.02 **não pode** ser tratado como 1.01.
- **AD-3 — DV alfanumérico: rejeitar, não forjar.** Para corpo 1.02 **somente numérico**
  (CNPJ numérico + `Cód.Aleat.` numérico) aplica-se o módulo 11 já verificado (§3.1;
  `docs/notas-implementacao.md` §7.1). Para corpo 1.02 **com letras**, o mapeamento
  alfanumérico→numérico do DV **não tem regra escrita** — as fontes só nomeiam "representação
  numérica" (`LEIAUTE DPS_NFS-e 1.02`!I5; `tiposSimples_v1.02.xsd`:37–40). A hipótese
  "documentada e marcada como não verificada" (baseline §3.1) fica explicitamente **fora** deste
  ciclo: o simulador **rejeita a emissão** (`LacunaMapeamentoAlfanumerico` → 400 sem `E####`,
  detalhe no `complemento`) em vez de inventar um DV que "parece válido". Não é regra oficial —
  é decisão de implementação.
- **AD-3 no fluxo de evento (009).** A mesma regra vale para eventos: a chave 1.02 **com letras**
  é aceita por **forma** (`ids.Chave.cabe_no_leiaute`, que reusa a regex do value object e nunca
  calcula nem confere DV) e segue com `dv_verificado=False`; se a NFS-e referenciada não existir,
  o registro é recusado com **`E1831`** — a forma bem-formada nunca é aceitação forjada. Em
  `chSubstda`, a forma 1.02 com letras é aceita com o DV **não forjado** (mesma lacuna), enquanto
  a numérica com DV inválido → **`E0042`**. O mapeamento alfanumérico→numérico continua **não
  implementado e não é apresentado como regra oficial**: o simulador aceita a forma e omite o DV
  em vez de inventar um valor calculado (coerente com a rejeição da emissão acima). Fontes que só
  nomeiam a "representação numérica": `LEIAUTE DPS_NFS-e 1.02`!I5; `tiposSimples_v1.02.xsd`:37–40.
- **AD-4 — amplitude dos grupos RTC/IBS-CBS.** `finNFSe`, `indDest`/`dest`, o grupo `IBSCBS`
  **declarado** da DPS, `vAjusteBC` e `nDUIMP`/`nDUE` são **preservados via DPS embutida**
  (vivem dentro de `infDPS`, que o builder embute verbatim com a assinatura do cliente). Já o
  grupo `IBSCBS` da NFS-e (`TCRTCIBSCBS`, "informações geradas pelo sistema") é
  **condicionado à calculadora**: `RN DPS_NFS-e 1.02` **E1515** o exige quando
  `ind_gIBSCBS = 1` e **E1517** o proíbe quando `= 0`. O simulador nunca o gera — correto para
  o cenário `CST=000` (não tributado, `ind_gIBSCBS = 0`), mas divergente para DPS com IBS/CBS
  tributável, que exigem a calculadora nacional (roadmap §6, item 4); sem o grupo, a NFS-e 1.02
  continua válida contra `xsd/1.02/`. Quanto a `verCalcIBSCBS`, a omissão é conforme: **E1293**
  só proíbe o campo quando `ambGer = 1`, e o simulador é Sefin Nacional (`ambGer = 2`).
  `emitRepres`/`verCalcIBSCBS` só são emitidos quando `InfosEmissao` os carrega (capacidade de
  round-trip, omitidos por padrão). Também é decisão de escopo, não regra oficial.

## 4. Revisão do contrato (`docs/nfse-nacional-simulador.openapi.yaml`)

**Nada foi editado nesta feature.** As mudanças abaixo são proposta para um ciclo próprio do
contrato.

| # | Local (linha) | Hoje | Exigência do 1.02 | Proposta |
|---|---|---|---|---|
| 1 | `info.description` (:19–20) | "XSDs do pacote **NT 009 (20/10/2026)**"; "XSDs de fevereiro/2026 têm o padrão da série quebrado" | NT 009 v1.02 é de **23/10/2026**; o pacote 1.02 é de **08/12/2026** e corrige `TSSerieDPS` | Descrever o baseline duplo; restringir a nota do pattern quebrado ao pacote 1.01 |
| 2 | `info.version` (:4) | `1.1.0-nt009` | — | Incrementar no ciclo de edição do contrato |
| 3 | `chaveAcesso` (:164, :259, :313, :551, :924, :986, :1018) | `^[0-9]{50}$` | `TSChaveNFSe` admite letras nas posições 10–23 e 46–49 | `^[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]$`; trocar "50 dígitos" por "50 posições" nas descrições |
| 4 | `IdDps` (:870, :921) e descrição (:871) | `^DPS[0-9]{42}$` | `TSIdDPS` distingue CPF (1, numérico) de CNPJ (2, alfanumérico) | `^DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}$`; a descrição ("série (5) + número (15)") continua correta |
| 5 | Descrições de schema (:895, :929, :1052, :1078) | `DPS_v1.01`, `NFSe_v1.01`, `pedRegEvento_v1.01`, `evento_v1.01` | Dois pacotes válidos, escolhidos por `@versao` | "schema `X_v1.01` ou `X_v1.02`, conforme `@versao`" |
| 6 | `E1235` (:117) | "XML inválido contra o XSD (DPS_v1.01, pacote NT 009)" | Validação depende da versão declarada | "XML inválido contra o XSD da versão informada em `@versao` (pacotes 1.01/1.02)" |
| 7 | `E0004` (:124–125) | "Id da DPS fora do formato (DPS + 42 dígitos)" | Continua 42 posições, mas admite letras no CNPJ | "Id da DPS fora do formato (DPS + 42 posições; 1.02 admite CNPJ alfanumérico)" |
| 8 | Catálogo `x-simulador-erros` | Não contém **E0042** nem **E1263** | Anexo I v1.02 exige validação de DV: `RN DPS_NFS-e 1.02`!H7 = **E1263** e !H183 = **E0042** | Incluir E0042 em `emitir_nfse` (substituição) e E1263 na regra de identificador; ambos existiam desde 1.01 e sempre faltaram no contrato |
| 9 | Catálogo | `E9996` (:148) | **Ausente** dos anexos 1.02 (constava do 1.01) | Reavaliar: remapear para o código vigente ou declarar explicitamente que é código próprio do simulador |
| 10 | Campo `versao` | Não existe como propriedade; o XML é opaco (gzip+base64) | `versao` seleciona o pacote | Documentar em `NFSePostRequest`/`EventosPostRequest` os valores aceitos (1.00–1.02) e acrescentar exemplos 1.02 |
| 11 | Exemplos de chave (:74, :405) | `25075072211222333000181000000000000126111234567890` — DV inválido (`docs/notas-implementacao.md` §7.2) | — | Corrigir no mesmo ciclo, para que teste de DV não falhe contra a própria doc |

Itens verificados **sem necessidade de mudança**: `cnpjConsulta` `^[0-9A-Z]{14}$` (:378),
`cpfConsulta` `^[0-9]{11}$` (:385) e `tipoEvento` `^[0-9]{6}$` (:320).

Reconciliação completa do catálogo `E####` **não** cabe neste ciclo: o contrato mantém um
subconjunto curado (37 códigos), enquanto os anexos 1.02 contêm 567 códigos distintos na união
I+II (contra 515 em 1.01: 105 novos e 53 removidos). A proposta acima cobre apenas as regras que
tocam o fluxo do contribuinte emissor.

## 5. Lacunas que a 002 herda

| Lacuna | Estado após esta feature | O que a 002 pode escrever |
|---|---|---|
| Pesos e clamp do DV | 1.02 confirma "módulo 11", mas **não** dá pesos, clamp nem mapeamento alfanumérico | Registrar o algoritmo verificado do 1.01; declarar ausência de regra para resto 0/1/10 |
| DV com letras (1.02) | "representação numérica" citada, mapeamento não definido | Declarar a lacuna; não inventar conversão como se fosse oficial |
| Eventos (5 × 16) | **Resolvido**: 16 eventos no `choice`; os 5 valores são o campo `codEvento` de `TE305102` | Documentar a enumeração real (16) e o escopo do tipo de 5 valores |
| Assinatura XMLDSig | Posições conhecidas; **nenhum algoritmo nomeado** em fonte oficial | Declarar a ausência e registrar a escolha do simulador como decisão de implementação |
| Patch `TSSerieDPS` | Corrigido na origem em 1.02; patch necessário só para 1.01 | Não aplicar patch ao pacote 1.02 |

Com isso a 002 fica destravada: as três lacunas originais (DV, eventos, assinatura) têm resposta
ou ausência de regra explicitamente declarada.

## 6. Sequência

1. Encerrar a 003 (`retro`) e devolver `active.json` para `specs/002-extracao-regras`.
2. Retomar a 002: T02 (DV) com o algoritmo verificado e as lacunas declaradas; T03 (assinatura);
   T04 (eventos, agora sem a falsa divergência 5 × 16).
3. Aplicar §4 em um ciclo próprio de edição do contrato, com os testes correspondentes.
4. Suporte completo à emissão 1.02 (RTC/IBS-CBS) permanece no roadmap, fora desta feature.
   Isso inclui gerar o grupo `IBSCBS` da NFS-e quando a calculadora indicar tributação IBS/CBS
   (`ind_gIBSCBS = 1`): Anexo I v1.02 `RN DPS_NFS-e 1.02` **E1515** (exigência) / **E1517**
   (proibição quando `= 0`). Hoje o simulador nunca o gera — correto apenas para o cenário
   `CST=000` (não tributado, `ind_gIBSCBS = 0`); para DPS com IBS/CBS tributável a NFS-e emitida
   divergiria da Sefin real. `verCalcIBSCBS` já está conforme: **E1293** só proíbe o campo quando
   `ambGer = 1`, e o simulador é Sefin Nacional (`ambGer = 2`).
5. **E1302 (MEI):** para prestador optante do Simples Nacional do tipo MEI (`opSimpNac = 2`), só
   `vLiq` pode ser informado no grupo `valores` (`RN DPS_NFS-e 1.02`!H54). O builder de emissão
   emite `valores` completo incondicionalmente — divergência herdada do caminho 1.01 (não
   introduzida pela 006), a corrigir para manter a fidelidade ao comportamento oficial.

## 7. Procedência dos achados (verificados em 2026-12-11)

| Afirmação | Fonte |
|---|---|
| `TVerNFSe` 1.01 = `1\.00\|1\.01`; 1.02 = `1\.02` | `xsd/1.01/tiposSimples_v1.01.xsd`:10; `xsd/1.02/tiposSimples_v1.02.xsd`:10 |
| Formação 1.02 da chave (série 5 + código alfanumérico 4) | `xsd/1.02/tiposSimples_v1.02.xsd`:34–45; Anexo I v1.02 `LEIAUTE DPS_NFS-e 1.02`!H5; `RN DPS_NFS-e 1.02`!D7 |
| DV continua módulo 11; alfanumérico por "representação numérica" | Anexo I v1.02 `LEIAUTE DPS_NFS-e 1.02`!I5; `xsd/1.02/tiposSimples_v1.02.xsd`:37–40 |
| `TSIdDPS` distingue CPF de CNPJ alfanumérico | `xsd/1.02/tiposSimples_v1.02.xsd`:48–60 |
| `TSCNPJ` = `[0-9A-Z]{14}`; `TSCPF` = `[0-9]{11}` | `xsd/1.02/tiposSimples_v1.02.xsd`:361–378 |
| `TSSerieDPS` corrigido (sem âncoras) | `xsd/1.02/tiposSimples_v1.02.xsd`:162–165 |
| 16 eventos no `choice`; 16 linhas no Anexo II | `xsd/1.02/tiposEventos_v1.02.xsd`:135–212; Anexo II v1.02 `TIPO EVENTOS DE NFSe`!A1:G17 |
| `TSCodigoEventoNFSe` é o tipo de `TE305102/codEvento` | `xsd/1.02/tiposEventos_v1.02.xsd`:731–745; `tiposSimples_v1.02.xsd`:1582–1595 |
| `ds:Signature` inalterado (posições e `minOccurs`) | `xsd/1.02/tiposComplexos_v1.02.xsd`:9, :778; `tiposEventos_v1.02.xsd`:14, :77 |
| E1263 e E0042 exigem validação de DV | Anexo I v1.02 `RN DPS_NFS-e 1.02`!H7 e !H183 |
| Catálogo de códigos: 515 (1.01) → 567 (1.02); 105 novos, 53 removidos | união das abas das planilhas de `anexos-layout/1.01/` e `1.02/` (extração por `E[0-9]{4}`) |