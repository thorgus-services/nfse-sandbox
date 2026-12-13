# Technical Design: Eventos de NFS-e no leiaute 1.02

> Blueprint do **segundo caminho do gerador de eventos** (spec 009). O leiaute é sempre entrada
> explícita (`@versao` do documento), nunca inferido da forma da string. Nada aqui rebaixa 1.02 a
> 1.01 nem forja `E####`/DV ausente nas fontes oficiais.

## 1. Architectural Decisions

- **Chosen Approach:** estender o gerador existente em `core/eventos.py` com um segundo caminho
  real roteado pelo `@versao`, reaproveitando `ids.Chave` (forma + DV), `core/rules.py` (regras de
  negócio já roteiam 1.02) e `core/xsd.py` (recepção já escolhe o pacote 1.02). Sem novo módulo, sem
  nova dependência, sem porta nova: o fluxo `api → core` e a injeção de assinatura permanecem.

- **Trade-offs:** manter um único gerador com roteamento por versão (em vez de um builder 1.02
  separado) evita duplicar a concatenação `PRE`/`EVT`, a sequência de `TCInfEvento`/`TCInfPedReg` e
  a embutição literal do pedido assinado — que são idênticas nos dois leiautes. O custo é tocar
  pontos compartilhados (conferência de chave, `InfosSubstituicao`, chave de rota), exigindo
  regressão 1.00/1.01 explícita.

### AD-1 — Dois caminhos reais, versão herdada do documento
`_VERSOES_DE_EVENTO` passa a `{"1.00", "1.01", "1.02"}` e ganha um mapa
`_LEIAUTE_POR_VERSAO = {"1.00": V1_01, "1.01": V1_01, "1.02": V1_02}` (mesma convenção de
`rules._LEIAUTE_POR_VERSAO` e `use_cases._LEIAUTE_POR_VERSAO`). `construir_evento` herda o literal
do `pedRegEvento` (`1.00`→`1.00`, `1.01`→`1.01`, `1.02`→`1.02`); `construir_pedido_substituicao`
herda o da DPS. `LeiauteEventoNaoSuportado` permanece para versão ausente/desconhecida (ex.: `1.03`),
**sem rebaixar**. O produto 1.02 só valida contra o pacote `xsd/1.02/` (teste de validação cruzada).

### AD-2 — Conferência de forma via `ids.Chave` (só forma); o DV permanece no use case
`_cabe_em_TSChaveNFSe` (50 dígitos) é substituído por um **predicado só-de-forma** em `ids.Chave`
(p.ex. `Chave.cabe_no_leiaute(posicoes, leiaute) -> bool`), que reusa `_FORMATOS_CHAVE` — a mesma
regex que o value object usa. `_conferir_evento` (`chNFSe`/`chSubstituta`) e `_chave_substituida`
(`chSubstda`) chamam esse predicado com o leiaute do `@versao` (AD-1); forma inválida →
`PedidoIncompativel`/`DpsInaptaParaSubstituicao` (sem `codigo`). O 1.01 continua estritamente
numérico; o 1.02 aceita a forma alfanumérica de `TSChaveNFSe`
(`[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`). O DV de `chSubstda` segue conferido por
`ids.Chave.parse_substituida` (`E0042`), como hoje.

- **Por que só forma (recomendação):** o builder é um montador puro que roda depois de
  codec/xsd/rules/rota/assinatura; a invariantes documentada
  (`test_construir_evento_nao_confere_o_dv_da_chave_do_pedido`) é "o builder só vê as 50 posições;
  o DV é do use case (`E1263`/`E1831`)". O DV já é conferido a montante (rota para `chNFSe`,
  `parse_substituida` para `chSubstda`), então reconfirmá-lo no builder é redundante e mudaria o
  contrato do 1.01. Um predicado só-de-forma em `ids.Chave` satisfaz "via `ids.Chave`" (é um método
  de `Chave`, fonte única da forma), atende "não rejeitar 1.02 válido com o erro errado" e mantém
  "1.01 inalterado" no sentido forte — nenhuma teste de invariantes existente muda.
- **Alternativa considerada (rejeitada):** `Chave.parse` no builder traria o DV módulo 11 para corpos
  numéricos, delegando-o a `ids` dentro do builder e exigindo reescrever a invariantes unitária.
  Embora o comportamento visível ao cliente não mudasse (o use case rejeita antes), isso altera o
  contrato documentado do 1.01 e duplica a conferência de DV — fora do escopo "adicionar geração
  1.02". Fica registrada caso o review prefira a leitura literal de `parse`.

### AD-3 — DV alfanumérico no fluxo de evento: aceitar a forma, registrar a lacuna, rejeitar por referência
Para chave 1.02 **com letras**, o mapeamento alfanumérico→numérico do DV **não tem regra escrita**
(baseline AD-3, `ids.LacunaMapeamentoAlfanumerico`). Decisão do fluxo de evento, coerente com o AD-3
da emissão ("rejeitar, não forjar"):
- `ids.Chave` já **pula o DV** para corpos com letras e expõe `dv_verificado=False` — a lacuna fica
  registrada no value object, nunca apresentada como regra oficial.
- Como o simulador **só gera NFS-e 1.02 numéricas** (AD-3 da emissão rejeita letras), uma `chNFSe`
  com letras referencia nota inexistente → `E1831` (referência), nunca aceitação forjada.
- A decisão é documentada em `docs/baseline.md` §3.5 (AD-3) e `docs/notas-implementacao.md` §5.3,
  com teste garantindo o invariante (nenhum DV alfanumérico calculado/apresentado como oficial).
- `chSubstda` **numérica** com DV inválido → `E0042` via `ids.Chave.parse_substituida` com o leiaute
  correto; `chSubstda` 1.02 com letras → forma aceita, DV não forjado (lacuna).

### AD-4 — Chave de rota aceita a forma alfanumérica 1.02
`use_cases._chave_de_rota` hoje exige 50 dígitos e interpreta no leiaute de origem (1.01); uma chave
com letras morre em `ChaveDeRotaInvalida` **antes** de alcançar `E1831`. Novo roteamento determinístico:
- 50 posições **numéricas** → `Chave(..., V1_01)` (inalterado; DV conferido, `E1263` se divergente).
- 50 posições **com letras** que casam a forma 1.02 → `Chave(..., V1_02)` (DV pulado, `dv_verificado=False`).
  Letras são **inequívocas**: só o 1.02 as admite — não é inferência de leiaute em caso ambíguo.
- Qualquer outra forma → `ChaveDeRotaInvalida` (inalterado).
Isto habilita o AC "`chNFSe` com letras → `E1831`". **Consequência documentada** nas rotas compartilhadas
(`consultar_nfse`/`consultar_evento`/`distribuir_eventos_por_chave`): uma chave com letras bem-formada
e inexistente passa a responder 404 (`CHAVE_NAO_ENCONTRADA`) em vez de 400 (`CHAVE_FORA_DO_PADRAO`) —
mais fiel ao contrato (a forma é válida; a referência não existe). O store busca por `chave.valor`
(texto), independente do enum de leiaute, então a consulta casa com a nota persistida.

### AD-5 — `InfosSubstituicao` e o pedido autorado roteiam pelo leiaute da DPS
`InfosSubstituicao.__post_init__` deixa de travar em `V1_01` e aceita `V1_01`/`V1_02`; a conferência de
**coerência** move-se para `construir_pedido_substituicao`: `chave_substituta.leiaute` deve igualar o
leiaute do `@versao` da DPS (a substituta é a NFS-e recém-emitida por essa DPS), senão
`DpsInaptaParaSubstituicao`. `cnpj_autor` permanece 14 posições **numéricas** (CNPJ do município/fisco).
`_chave_substituida` usa o leiaute da DPS: forma via `ids.Chave` e DV via `parse_substituida` (`E0042`).
A teste `test_infos_substituicao_recusam_chave_de_outro_leiaute` é reescrita: a rejeição de leiaute
descasado passa a vir do builder (DPS 1.01 + substituta 1.02), não da construção.

### AD-6 — Ids `PRE`/`EVT`: composição inalterada (Anexo II é a fonte)
`infPedReg/@Id` = `PRE` + chave(50) + código(6); `infEvento/@Id` = `EVT` + chave(50) + código(6) +
`nSeqEvento`(3). Os patterns 1.02 (`TSIdPedRegEvt`/`TSIdEvento`) são alfanuméricos na parcela da chave,
mas a **concatenação é a mesma** — a chave (numérica ou alfanumérica) flui como texto, sem mudança no
código de composição. `IdPedidoDivergente` (sem `E####` forjado) permanece para `@Id` divergente.

### AD-7 — Pureza, assinatura e escopo
`core/eventos.py` segue stdlib puro (`xml.etree`, sem `lxml`/`signxml`); a assinatura é injetada pelo
use case (`respostas.assinar_evento`) e o evento só valida após assinar (`TCEvento` exige `ds:Signature`).
O pedido é embutido como texto literal (menos a declaração `<?xml>`), preservando a assinatura do autor.
`tpAmb=2`/`ambGer=2` travados. **Fora de escopo:** wiring do autor automático do `105102`
(`autor_evento_fiscal`/`Settings`/`app.py`), os outros 14 tipos do `choice`, reconciliação do catálogo
`E####`, exemplos 1.02 no corpus. O `105102` 1.02 é exercitado por `pedRegEvento` assinado explícito.

## 2. Component & Sequence Flow

```mermaid
sequenceDiagram
    participant C as Cliente (mTLS)
    participant B as api/sefin (borda)
    participant U as RegistrarEvento (use case)
    participant X as core/xsd (pacote 1.02)
    participant R as core/rules (1.02)
    participant G as core/eventos (gerador)
    participant S as signature (injetado)
    participant D as core/store (SQLite)
    C->>B: POST /nfse/{chave}/eventos (pedRegEvento 1.02 gzip+b64)
    B->>U: PedidoDeEvento(chave, payload, ator)
    U->>U: decodificar + validar_xml (XSD 1.02)
    U->>R: fatos_do_pedido_evento (versao, autor, chNFSe, código)
    U->>U: _chave_de_rota (numérica→1.01 / letras→1.02)
    U->>D: por_chave (referência)
    alt NFS-e inexistente (ex.: chNFSe com letras)
        D-->>U: None
        U-->>B: NfseInexistenteParaEvento (E1831)
        B-->>C: 400 E1831
    else existe
        U->>R: conferir_titularidade + conferir_evento (E0812/E0822/E0823)
        U->>S: verificar_pedido (assinatura do autor)
        U->>G: construir_evento(pedido, infos) [herda @versao=1.02]
        G-->>U: evento 1.02 (sem assinar)
        U->>S: assinar_evento
        U->>X: validar_xml (evento 1.02, pacote 1.02)
        U->>D: persistir (versao preservada)
        U-->>B: DtoEventoRegistrado
        B-->>C: 201 evento 1.02 (gzip+b64)
    end
```

```mermaid
flowchart TD
    P[pedRegEvento / DPS @versao] --> V{_VERSOES_DE_EVENTO}
    V -->|1.00 / 1.01| L1[Leiaute.V1_01 — caminho atual inalterado]
    V -->|1.02| L2[Leiaute.V1_02 — segundo caminho]
    V -->|ausente / desconhecida| E[LeiauteEventoNaoSuportado sem rebaixar]
    L1 --> K[conferência de chave via ids.Chave no leiaute]
    L2 --> K
    K --> ID[concatenação PRE/EVT — Anexo II, inalterada]
    ID --> OUT[evento @versao herdado — assina e valida no pacote correspondente]
```

## 3. Data Contracts & Error Handling

- **Inputs / Outputs:**
  - Entrada: `pedRegEvento` `@versao="1.02"` (101101/105102) gzip+base64; `chNFSe`/`chSubstituta`/
    `chSubstda` = 50 posições sem o literal `NFS`, numéricas ou alfanuméricas conforme `TSChaveNFSe` 1.02.
  - Saída: `evento` `@versao="1.02"` assinado, gzip+base64, válido **somente** no pacote `xsd/1.02/`;
    `DtoEventoRegistrado`/`DtoEventoConsultado`/`DocumentoDistribuido` com a versão preservada.
  - Persistência: tabela `evento` (`chave_ref`, `codigo_evento`, `num_seq_evento`, `xml`, `inscricao`,
    `nsu`); a versão vive na NFS-e referenciada (coluna `versao` TEXT) e sobrevive a reinício.
  - DTOs de evento continuam exigindo `chave` numérica (`_exigir_digitos`): `chave_ref` é sempre a nota
    persistida, que é numérica (AD-3 da emissão) — invariante preservada, sem mudança.

- **Edge Cases & Fallbacks (exceção → status, sem forjar código):**

  | Situação | Exceção (core) | Resposta |
  |---|---|---|
  | `chNFSe` referencia nota inexistente (inclui chave com letras) | `NfseInexistenteParaEvento` | 400 `E1831` |
  | chave de rota numérica com DV divergente | `ChaveDivergente` | 400 sem código (`CHAVE_FORA_DO_PADRAO`) |
  | chave de rota fora de qualquer forma | `ChaveDeRotaInvalida` | 400/422 sem código (família da rota) |
  | `chSubstda` numérica com DV inválido | `ChaveSubstituidaInvalida` | `E0042` |
  | `@Id` do pedido ≠ concatenação | `IdPedidoDivergente` | sem `E####` (inconsistência interna) |
  | forma inválida no builder (pós-XSD/rota) | `PedidoIncompativel` | sem `E####` (inconsistência interna) |
  | tipo do `choice` não gerado (14 restantes) | `EventoNaoSuportado` | sem `E####` |
  | `@versao` ausente/desconhecida | `LeiauteEventoNaoSuportado` | sem `E####`, sem rebaixar |
  | substituta de leiaute descasado da DPS | `DpsInaptaParaSubstituicao` | sem `E####` |

  - **DV alfanumérico:** nunca calculado/apresentado como oficial; `dv_verificado=False` registra a
    lacuna (AD-3). Chave com letras → forma aceita, referência inexistente → `E1831`.
  - **`chSubstituta` no fluxo de evento:** aceita por **forma** (não é referência conferida por
    existência no registro de evento — essa conferência é do fluxo de emissão). Um `105102` 1.02 com
    `chNFSe` numérica existente e `chSubstituta` alfanumérica bem-formada → 201.
  - **Recepção/negócio 1.02 inalterados:** E1209/E1225/E1226/E1228/E1229/E1235 (codec/xsd/assinatura/ator)
    e E0812/E1831/E0822/E0823/E0714/E0717 (`rules.py`); `tpAmb=2`/`ambGer=2` travados; E0812 compara a
    base de 8 posições do CNPJ (string), sem falso negativo para CNPJ alfanumérico.
  - **Tradução residual da borda:** o caminho feliz 1.02 não levanta exceção nova; `api/sefin.py`/`app.py`
    não exigem mudança para gerar 1.02. Observação registrada: as exceções sem `codigo` do builder caem
    em `traduzir_erro` → resposta interna; o status descritivo sem código dessas situações permanece
    como está (fora do escopo desta feature alterá-lo).

## 4. Testing Strategy

- **Unit Tests (stdlib, sem mock de core):**
  - `tests/unit/core/test_eventos.py`: evento 1.02 com chave **numérica** e **alfanumérica** (101101 e
    105102); Ids `PRE`/`EVT` com a parcela alfanumérica e patterns `TSIdPedRegEvt`/`TSIdEvento` 1.02;
    `IdPedidoDivergente` sem código; `construir_pedido_substituicao` roteando 1.02 pela DPS e recusando
    substituta de leiaute descasado; `chSubstda` numérica DV inválido → `E0042`.
  - **Atualizações de invariantes (AD-5):** `test_infos_substituicao_recusam_chave_de_outro_leiaute`
    move a rejeição de leiaute descasado para o builder (DPS 1.01 + substituta 1.02). A invariantes
    `test_construir_evento_nao_confere_o_dv_da_chave_do_pedido` **permanece** (AD-2 é só forma).
  - `tests/unit/core/test_ids.py`: predicado `Chave.cabe_no_leiaute` (forma 1.02 alfanumérica aceita,
    1.01 com letras rejeitada, sem DV); forma 1.02 alfanumérica aceita, `dv_verificado=False`,
    nenhum DV alfanumérico forjado.
  - `tests/unit/core/test_use_cases.py` (rota): `_chave_de_rota` numérica→1.01, letras→1.02, forma inválida
    → `ChaveDeRotaInvalida`; chave com letras bem-formada → referência inexistente → `E1831`.
  - **Regressão 1.00/1.01:** geração e forma estritamente numérica inalteradas; 1.02 tratado como 1.01 é
    reprovado.

- **Integration / Contract Tests (TestClient, SQLite temporário, certs reais):**
  - `tests/integration/api/test_sefin.py`: `registrar_evento` 1.02 (101101 e 105102) → 201 com `evento`
    que valida **somente** no pacote 1.02 (validação cruzada 1.01 × 1.02); chave numérica e alfanumérica;
    `chNFSe` com letras → `E1831`; `105102` por `pedRegEvento` assinado explícito com `chSubstituta`
    alfanumérica; recepção/negócio 1.02 (E1209/E1225/E1226/E1235/E0812/E0822/E0823/E0714/E0717).
  - Persistência/consulta/ADN devolvem o documento 1.02 com a versão preservada; estado sobrevive a
    reabrir o SQLite (reinício do processo).
  - Regressão 1.00/1.01 ponta a ponta (emissão → evento → consulta → ADN).

- **Sensores:** `pre-commit` (lint + unit + estado) e `pre-push` (type-check + matriz de integração +
  build) com zero erros; exemplos do corpus permanecem 1.01 (exemplos 1.02 entram em ciclo posterior).