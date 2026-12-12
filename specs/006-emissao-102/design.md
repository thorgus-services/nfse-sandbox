# Technical Design: Emissão de NFS-e no leiaute 1.02

> Segundo caminho do gerador de NFS-e fixado em `docs/baseline.md` §3.5 — uma DPS `@versao="1.02"`
> válida passa a produzir uma NFS-e 1.02 válida, sem rebaixar 1.02 a 1.01 e sem inventar regra
> ausente nas fontes oficiais.

## 1. Architectural Decisions

### AD-1 — Dois caminhos reais no builder (`core/nfse.py`)
- **Abordagem escolhida:** o builder passa a ser **version-aware**. `_VERSOES_DE_EMISSAO` aceita
  `{"1.00", "1.01", "1.02"}` e o leiaute da chave deixa de ser uma constante
  (`_LEIAUTE_DE_EMISSAO`) e passa a ser **selecionado pela versão** — `1.00`/`1.01` → `V1_01`,
  `1.02` → `V1_02` (mesma tabela que `Operacao.leiaute_de` já usa).
- O corpo do `infNFSe` 1.02 difere do 1.01 numa posição da sequência e em um campo de `valores`
  (ver §3). O caminho 1.01/1.00 fica **inalterado**; o 1.00 continua validando/emitindo pelo pacote
  1.01 (baseline §1).
- `exigir_leiaute_de_emissao` deixa de rejeitar 1.02; `LeiauteEmissaoNaoSuportado` só dispara para
  versão **desconhecida** (fora de `{1.00, 1.01, 1.02}`), nunca mais para 1.02.

### AD-2 — Formação 1.02 da chave (`core/ids.py` + `core/use_cases.py`)
- **Abordagem escolhida:** `ids.py` já conhece os dois formatos (`Chave.build`/`calcular_dv` já
  conferem forma 1.02 e já levantam `LacunaMapeamentoAlfanumerico` para corpo com letras). O que
  falta fica em quem **compõe** o corpo: `use_cases._corpo_da_chave` torna-se version-aware.
- Tail da chave por leiaute:

  | Leiaute | Tail (posições 41–49) | Origem |
  |---|---|---|
  | 1.01/1.00 | `Cód.Num.` (9 numérico) | `codigo_numerico_da_chave()` injetado |
  | 1.02 | `Série da DPS` (5) + `Cód.Aleat.` (4 alfanumérico) | `fatos.serie.zfill(5)` + **novo** `codigo_aleatorio_da_chave()` injetado |

- Novo callable injetado `codigo_aleatorio_da_chave() → str` (4 posições). O serializer da borda
  `app.py` ganha um gerador **numérico** de 4 posições: um `Cód.Aleat.` todo numérico é subconjunto
  válido do pattern `[0-9A-Z]{4}` **e** mantém o DV módulo 11 computável — então o caminho 1.02
  numérico reusa exatamente a retry-loop que já cobre os restos 0/1/10 do módulo 11.
- O retry-loop continua capturando só `LacunaDvNaoDocumentada`; `LacunaMapeamentoAlfanumerico`
  (corpo com letras) **propaga** como rejeição — ver AD-3.

### AD-3 — DV alfanumérico: **não forjar, rejeitar**
- **Abordagem escolhida:** para corpo 1.02 **somente numérico** (CNPJ numérico + `Cód.Aleat.`
  numérico), aplica-se o módulo 11 já verificado (`DV = 11 − resto`, pesos 2..9 da direita para a
  esquerda; sem clamp nos restos 0/1/10 — `docs/notas-implementacao.md` §7.1).
- Para corpo 1.02 **com letras** (CNPJ tipo C alfanumérico, ou `Cód.Aleat.` com letras), o
  mapeamento alfanumérico→numérico do DV **não tem regra escrita** nas fontes (Anexo I v1.02
  `LEIAUTE DPS_NFS-e 1.02`!I5 só nomeia "representação numérica"; `xs:appinfo` de `TSIdNFSe`
  `tiposSimples_v1.02.xsd`:37–40 idem). O simulador **não inventa** o mapeamento nem o apresenta
  como oficial.
- **Decisão:** rejeitar a emissão com erro descritivo **sem `E####`** (`LacunaMapeamentoAlfanumerico`
  → 400 `EMISSAO_INVALIDA`, com detalhe no `complemento`). A alternativa de "hipótese documentada e
  marcada como não verificada" (autorizada pelo baseline §3.1) fica explicitamente **fora** deste
  ciclo: fabricar um DV "que parece válido" enganaria integradores testando o comportamento real.
- Resultado para os ACs: o CNPJ tipo C é **aceito e reproduzido** no `Id` da DPS e no **corpo** da
  chave (posições 10–23), mas a emissão 1.02 com letras **rejeita no DV** sem forjar código.

### AD-4 — Amplitude dos grupos RTC/IBS-CBS (decisão de escopo)
- **Preservados via DPS embutida** (nenhum parse/reconstrução no builder): `finNFSe`
  (`TSRTCFinNFSe`, obrigatório em `TCInfDPS` :830), `indDest`/`dest` (`TCRTCInfoDest`), o grupo
  `IBSCBS` **declarado** da DPS (`infDPS/IBSCBS` = `TCRTCInfoIBSCBS`), `vAjusteBC`
  (`TCInfoAjusteBC`) e `nDUIMP`/`nDUE` (comércio exterior em `serv`). Todos vivem **dentro de
  `infDPS`**, que o builder embute verbatim (`_dps_embutida`) com a assinatura `ds` do cliente
  preservada.
- **Não gerados pelo simulador** (elementos de `TCInfNFSe`, todos `minOccurs=0`): o grupo `IBSCBS`
  da NFS-e (`TCRTCIBSCBS` — "informações **geradas pelo sistema** referentes ao IBS e à CBS") e
  `verCalcIBSCBS` (versão da calculadora). Produzi-los exigiria a calculadora nacional de IBS/CBS,
  que é roadmap (baseline §6.4). Uma NFS-e 1.02 **sem** esses elementos é válida contra
  `xsd/1.02/`.
- **Reproduzidos se presentes** (capacidade nova, omitidos por padrão): `emitRepres`
  (`TCEmitRepres` :233) e `verCalcIBSCBS`, a partir de campos opcionais novos em `InfosEmissao`
  (ver §3). O composition root atual não alimenta esses campos → omitidos na produção do simulador;
  testes os exercitam para provar o round-trip.

### AD-5 — `valores` da NFS-e 1.02: ajuste de base de cálculo no lugar de dedução/redução
- **Abordagem escolhida:** o campo de saída troca de nome e de fonte, mas a aritmética do ISSQN é a
  mesma. A leitura `_deducao` (1.01, `valores/vDedRed`) ganha um correlato 1.02 (`_ajuste_issqn`)
  que lê `valores/vAjusteBC` (`TCInfoAjusteBC` :1918):
  - `vAjusteBCISSQN` direto, ou `pAjusteBCISSQN` % sobre `vServ`, ou a soma de
    `documentos/docAjusteBC/vAjusteAplic` (o análogo de `docDedRed/vDeducaoReducao`).
  - O elemento emitido troca de `vCalcDR` (1.01) para **`vCalcAjusteBCISSQN`** (1.02,
    `TCValoresNFSe` :251).
  - `vAjusteBCIBSCBSComExt` (comércio exterior, IBS/CBS) fica **fora** da amplitude (AD-4).
- `tpBM`/`vCalcBM` (`trib/tribMun/BM`, `TCBeneficioMunicipal`) e `vTotalRet`/`vLiq` permanecem
  inalterados — `tribMun/tpRetISSQN` e `tribFed` não mudaram de posição em 1.02.

### AD-6 — Bordas e persistência
- `api/sefin._erro_de_emissao` mapeia `LacunaMapeamentoAlfanumerico` → `resposta_sem_codigo(...,
  EMISSAO_INVALIDA)` (400 "Não foi possível criar a NFS-e", sem `E####`; o detalhe vai em
  `complemento`). Nenhum texto novo de swagger é forjado: `NFSe_Post` já declara esse 400.
- Persistência e consulta **não mudam**: a versão já é gravada como `str` literal (`RegistroNfse.
  versao = fatos.versao`), então `1.02` sobrevive a restart e `consultar_nfse`/`consultar_dps`
  devolvem o documento com `@versao` preservado. Só verificar nos testes (sem restrição de enum).
- Contrato (`docs/nfse-nacional-simulador.openapi.yaml`): **não editado** neste ciclo além do
  mínimo descritivo (o item é esgotável, conforme spec §2 Out of Scope).

## 2. Component & Sequence Flow

```mermaid
sequenceDiagram
    participant Cliente
    participant Borda as api/sefin.py
    participant core/use_cases.py
    participant core/nfse.py
    participant core/ids.py

    Cliente->>Borda: POST /SefinNacional/nfse (DPS 1.02 gzip+b64)
    Borda->>use_cases: decodificar + validar_xml (xsd/1.02) + verificar assinatura
    use_cases->>use_cases: fatos_da_dps (projeta serie, CNPJ, versao)
    use_cases->>nfse: exigir_leiaute_de_emissao("1.02")  # aceita agora
    use_cases->>ids: _corpo_da_chave 1.02 = mun+amb+tp+insc+nfse+anomes+serie(5)+cod_aleat(4)
    alt corpo numérico
        ids->>use_cases: DV módulo 11 computável
        use_cases->>nfse: construir_nfse(dps, corpo, infos)  # caminho 1.02
        nfse-->>use_cases: NFSe @versao="1.02" (vCalcAjusteBCISSQN, emitRepres/verCalcIBSCBS se houver)
        use_cases->>Borda: assinar_nfse + validar_xml (xsd/1.02)
        Borda-->>Cliente: 201 { chaveAcesso, nfseXmlGZipB64 }
    else corpo com letras (CNPJ tipo C)
        ids-->>use_cases: LacunaMapeamentoAlfanumerico
        use_cases-->>Borda: 400 sem E#### (EMISSAO_INVALIDA)
    end
```

O fluxo 1.01/1.00 não aparece no diagrama porque **não muda**: o mesmo `construir_nfse` escolhe o
ramo 1.01 e `Chave.build(corpo, V1_01)` continua estritamente numérico.

## 3. Data Contracts & Error Handling

### Inputs / Outputs

- **`InfosEmissao` (novos campos opcionais, `core/nfse.py`):**
  - `ver_calc_ibscbs: str | None = None` — versão da calculadora IBS/CBS (omitida→elemento ausente).
  - `emitente_representante: EmitenteRepresentante | None = None` — representante do emitente.
- **Nova dataclass frozen `EmitenteRepresentante`:**
  - `ind_representacao: str` ∈ `{"1","2","3"}`; `cnpj: str | None`; `cpf: str | None` (exatamente um
    de CNPJ/CPF; CNPJ aceita `[0-9A-Z]{14}`, CPF `[0-9]{11}`).
- **`Operacao` (novo callable injetado, `core/use_cases.py`):**
  - `codigo_aleatorio_da_chave: Callable[[], str]` — 4 posições do `Cód.Aleat.` 1.02. O composition
    root fornece `_gerador_de_codigos_aleatorios()` (numérico, 4 posições).
- **Saída invariante:** `<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse" versao="1.02"><infNFSe
  Id="NFS...">...</infNFSe></NFSe>`, assinada depois pelo passo `assinar_nfse`; a DPS entra embutida
  verbatim (sem declaração `<?xml?>`).

Sequência de `TCInfNFSe` 1.02 respeitada na escrita (o que muda está em negrito):

`xLocEmi · xLocPrestacao · nNFSe · cLocIncid · xLocIncid · xTribNac · xTribMun · xNBS · verAplic ·
ambGer ·` **`verCalcIBSCBS`** `· tpEmis · procEmi · cStat · dhProc · nDFSe · emit ·` **`emitRepres`**
`· valores · xOutInf ·` **`IBSCBS` (omitido)** `· DPS`

### Edge Cases & Fallbacks

| Cenário | Comportamento |
|---|---|
| `@versao="1.02"` válido e CNPJ numérico | 201; chave 1.02 numérica com DV módulo 11 válido; NFS-e valida só contra `xsd/1.02` |
| `@versao="1.02"` com CNPJ tipo C (letras) | Id DPS aceito/reproduzido; emissão rejeita em `LacunaMapeamentoAlfanumerico` → 400 sem `E####` |
| `@versao` desconhecido | `LeiauteEmissaoNaoSuportado` → 400 `LEIAUTE_NAO_SUPORTADO` (comportamento atual preservado) |
| DPS 1.02 sem `finNFSe` / `serie` / etc. | é rejeitada antes, na validação de schema (`E1235`), nunca chega ao builder |
| Resto do DV 0/1/10 (corpo 1.02 numérico) | retry-loop de `Cód.Aleat.` até DV computável (mesmo mecanismo 1.01) |
| Reemissão da mesma `serie`/`nDPS`/município/emitente | regra de idempotência do catálogo existente continua valendo (E#### próprio) |

## 4. Testing Strategy

### Unit Tests
- **`core/ids`**: `Chave.build` 1.02 com corpo numérico → DV módulo 11; corpo com letras →
  `LacunaMapeamentoAlfanumerico`; forma 1.02 (`[0-9A-Z]`) rejeita corpo 1.01 malformado (e
  vice-versa). `TSIdDPS` 1.02 distingue CPF (numérico) de CNPJ (alfanumérico) — regressão.
- **`core/nfse`**: fixture de DPS 1.02 → `construir_nfse` emite `@versao="1.02"`, com
  `vCalcAjusteBCISSQN` no lugar de `vCalcDR`, `finNFSe`/`indDest`/`IBSCBS`-da-DPS presentes via
  embutida, e **sem** `IBSCBS`/`verCalcIBSCBS`/`emitRepres` quando ausentes. `emitRepres` e
  `verCalcIBSCBS` aparecem **apenas** quando `InfosEmissao` os carrega. DPS 1.01 → saída 1.01
  inalterada (`vCalcDR`).
- **`core/use_cases`**: `_corpo_da_chave` 1.02 = `serie` da DPS (5) + `Cód.Aleat.` injetado (4);
  CNPJ numérico → chave válida; CNPJ alfanumérico → `LacunaMapeamentoAlfanumerico`.

### Integration / Contract Tests (`api` via `TestClient`)
- Emissão 1.02 numérica → `201`, `chaveAcesso` com DV módulo 11 válido, `nfseXmlGZipB64` decodifica
  e **valida contra `xsd/1.02/` (`NFSe`)** e **falha contra `xsd/1.01/`** (validação cruzada).
- Emissão 1.02 com CNPJ alfanumérico → `400` sem `E####` (corpo `EMISSAO_INVALIDA`).
- Regressão 1.00/1.01 → `201`, valida só contra `xsd/1.01/`; 1.02 tratado como 1.01 é reprovado.
- Persistência: após `emitir_nfse`, `consultar_nfse(chave)` e `consultar_dps(id)` devolvem o
  documento com `@versao="1.02"`; sobrevive a restart do processo (SQLite).

### Verificação
- `node .harness/cli.mjs check --stage=pre-commit` e, ao abrir o PR,
  `node .harness/cli.mjs check --stage=pre-push`, ambos com zero erros.