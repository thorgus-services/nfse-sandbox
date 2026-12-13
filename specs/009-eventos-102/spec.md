# Feature: Eventos de NFS-e no leiaute 1.02

## 1. Objective
O simulador já **valida** `pedRegEvento`/`evento` `@versao="1.02"` contra o pacote `xsd/1.02/`
(`core/xsd.py` escolhe o pacote pelo `@versao`) e as regras de evento (`core/rules.py`) já mapeiam
`1.02 → Leiaute.V1_02`, mas **não gera** evento nesse leiaute: `core/eventos.py` restringe a geração
a `1.00`/`1.01` (`_VERSOES_DE_EVENTO`) e levanta `LeiauteEventoNaoSuportado`, traduzido na borda para
400 descritivo **sem** `E####`, sem rebaixar para 1.01. Esta feature completa o **segundo caminho do
gerador de eventos** (ciclo próprio diferido na spec 006): um `pedRegEvento` 1.02 válido passa a
produzir um `evento` 1.02 válido — herdando `@versao`, compondo os Ids `PRE`/`EVT` e conferindo as
chaves segundo as regras 1.02 (que admitem **letras**), **sem rebaixar 1.02 a 1.01** e sem inventar
regra ausente nas fontes oficiais.

## 2. Scope
- **In Scope:**
  - **Segundo caminho de geração** em `core/eventos.py`: `@versao="1.02"` passa a gerar `evento`
    1.02 inteiro, herdando a versão do `pedRegEvento`. O caminho 1.01/1.00 permanece inalterado
    (1.00 segue gerando como 1.01, como fixado no baseline). O leiaute é **entrada explícita**
    (o `@versao` do documento), nunca inferido da forma da string.
  - **Formato de chave alfanumérico no fluxo de evento**: `chNFSe`, `chSubstituta` e `chSubstda`
    são as 50 posições **sem** o literal `NFS`; em 1.02 admitem letras (CNPJ tipo C + Cód.Aleat.
    alfanumérico), conforme `TSChaveNFSe` 1.02 (`[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]`).
    A conferência de **forma** deixa de ser o teste numérico `_cabe_em_TSChaveNFSe` e passa a usar
    `ids.Chave` com o leiaute do documento (que já aceita o formato 1.02), para não rejeitar um
    documento 1.02 válido com o erro errado. O caminho 1.01 continua estritamente numérico.
    **Isto é aceitação de forma, não de referência:** o simulador só gera NFS-e 1.02 **numéricas**
    (AD-3 rejeita a emissão com letras — ver DV abaixo), então uma `chNFSe` com letras referencia
    uma NFS-e que não existe no store → `E1831`, nunca uma aceitação forjada.
  - **Ids `PRE`/`EVT` 1.02**: composição conforme o Anexo II (o anexo é a fonte, não o
    `<xs:documentation>` do XSD): `infPedReg/@Id` = `PRE` + chave(50) + código(6); `infEvento/@Id` =
    `EVT` + chave(50) + código(6) + `nSeqEvento`(3). Os patterns 1.02 são alfanuméricos na parcela da
    chave (`TSIdPedRegEvt` `PRE[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9][0-9]{6}`,
    `TSIdEvento` `EVT[0-9]{9}[0-9A-Z]{14}[0-9]{22}[0-9A-Z]{4}[0-9]{10}`). A divergência da
    concatenação continua sendo inconsistência interna (`IdPedidoDivergente`, sem `E####` forjado).
  - **DV módulo 11 (AD-3 do baseline — rejeitar, não forjar)**: para chaves 1.02 **somente
    numéricas**, aplica-se o algoritmo 1.01 já verificado. Para chaves 1.02 **com letras**, o
    mapeamento alfanumérico→numérico **não tem regra escrita**: o simulador **não forja DV**. Na
    emissão isso já é decidido e implementado (AD-3, `use_cases._corpo_do_leiaute_102` propaga
    `LacunaMapeamentoAlfanumerico` → 400 sem `E####`), de modo que **toda NFS-e 1.02 gerada é
    numérica e tem DV verificável**. No fluxo de evento a decisão para chaves com letras deve ser
    **documentada** (design): como o simulador não gera NFS-e com letras, o caminho feliz real usa
    chaves numéricas; para uma chave com letras vinda do cliente, registra-se a lacuna
    (`dv_verificado=False`) ou rejeita-se com erro descritivo sem `E####` — nunca se apresenta o
    mapeamento como regra oficial. O DV da chave substituída (`chSubstda`) é conferido como `E0042`
    via `ids.Chave.parse_substituida` com o leiaute correto (numérico).
  - **Tipos gerados**: apenas `101101` (cancelamento) e `105102` (cancelamento por substituição),
    como no 1.01; os demais 14 do `choice` continuam levantando `EventoNaoSuportado` (sem `E####`).
    O `105102` é exercitado por `pedRegEvento` assinado enviado pelo cliente (ver Out of Scope).
  - **`construir_pedido_substituicao`** passa a rotear o leiaute pelo `@versao` da DPS (1.02 incluso),
    mantendo a conferência de `chSubstda`/`chSubstituta` e o `cnpj_autor` exigido pelo fisco.
  - **Regras de recepção e de negócio** já existentes continuam valendo para 1.02: recepção
    (`RN_RECEP_PED.REG.EVENTO`: E1209/E1225/E1226/E1228/E1229/E1235, cobertas por codec/xsd/assinatura/ator)
    e negócio (`RN EVENTO_PED.REG.EVENTO`: E0812/E1831/E0822/E0823/E0714/E0717, em `rules.py`), sem
    falsos negativos para CNPJ/chave alfanumérica nem falsos positivos para o formato 1.01.
  - **Validação do produto**: o XML do `evento` 1.02 (assinado, gzip+base64) valida contra o pacote
    `xsd/1.02/` (`evento`); a persistência, a consulta de eventos e a distribuição ADN devolvem o
    documento 1.02 com a versão preservada; o estado sobrevive a reinício.
  - **Testes** unitários (`core/eventos`, `core/ids`) e de integração (`api` via `TestClient`)
    cobrindo evento 1.02 com chave numérica e com chave/CNPJ alfanumérico (101101 e 105102), e
    regressão 1.00/1.01 (inclusive validação cruzada entre os dois pacotes).
- **Out of Scope:**
  - **Ligar o autor do `105102` automático** (`Operacao.autor_evento_fiscal` / campo em `Settings` /
    `app.py::_operacao`): a emissão de DPS com `subst` **não** dispara `105102` no app montado hoje;
    wiring do autor é ciclo próprio (lição do retro 008). Aqui o `105102` 1.02 é exercitado por
    `pedRegEvento` explícito; `construir_pedido_substituicao` é ajustado/testado no core, sem ligar o autor.
  - Os outros 14 tipos de evento do `choice` (permanecem `EventoNaoSuportado`).
  - **Reconciliação do catálogo `E####`** com os 567 códigos dos anexos 1.02 — ciclo próprio; a
    feature usa o catálogo atual sem acrescentar código não oficial.
  - DANFSe, CNC, manutenção municipal (POST de parâmetros) e decisão judicial — fora do contrato do
    contribuinte (como nas specs 005/006).
  - **Inventar o mapeamento alfanumérico do DV** e apresentá-lo como regra oficial.
  - Edição do contrato (`docs/nfse-nacional-simulador.openapi.yaml`) além do mínimo para documentar
    a aceitação de evento `@versao="1.02"`; se houver, formalizar como item esgotável, sem reescrever
    o catálogo.
  - **Exemplos de evento 1.02 no corpus** (`examples/eventos/`): entram depois deste ciclo (o corpus
    atual de cancelamento fica no 1.01, conforme a spec 008).

## 3. Architectural Impact
- **Target Modules/Files:** `src/nfse_sandbox/core/eventos.py` (segundo caminho do gerador,
  `_VERSOES_DE_EVENTO`, roteamento de leiaute, conferência de chave via `ids.Chave`,
  `InfosSubstituicao`/`construir_pedido_substituicao`); `src/nfse_sandbox/core/ids.py` e
  `src/nfse_sandbox/core/rules.py` (apenas se a conferência 1.02 exigir ajuste — já roteiam 1.02);
  `api/sefin.py`/`app.py` (tradução residual da borda, se houver); testes em `tests/unit/` e
  `tests/integration/`.
- **Contracts & Dependencies:**
  - Fontes normativas (read-only): `docs/official/xsd/1.02/` (`evento_v1.02.xsd`,
    `pedRegEvento_v1.02.xsd`, `tiposEventos_v1.02.xsd`, `tiposSimples_v1.02.xsd`),
    `docs/official/anexos-layout/1.02/` (Anexo II v1.02, 5 abas: `TIPO EVENTOS DE NFSe`,
    `RN EVENTOSxEVENTOS`, `LEIAUTE EVENTO_PED.REG.EVENTO`, `RN_RECEP_PED.REG.EVENTO`,
    `RN EVENTO_PED.REG.EVENTO`), `docs/baseline.md` (AD-3, leiaute duplo), `docs/notas-implementacao.md`
    §5.3/§5.6, NT 009 v1.02 itens 2.1/2.17.
  - Fluxo de dependências estritamente `api → core` inalterado; sem novas dependências de terceiros;
    `core/eventos.py` segue stdlib puro (sem `lxml`/`signxml` — a assinatura é injetada pelo use case).
  - A decisão sobre o **DV alfanumérico** no fluxo de evento deve ser registrada em `docs/`
    (baseline/notas), nunca como regra "oficial" quando não houver fonte que a defina.
  - **Autoridade do baseline:** `docs/baseline.md` **AD-3 (§3.5)** é a decisão vigente —
    "rejeitar, não forjar" o DV alfanumérico na emissão (implementado em
    `use_cases._corpo_do_leiaute_102` / `api/sefin._erro_de_emissao`). O texto de **§3.1**
    ("hipótese adotada … marcada como não verificada") está **desatualizado** frente ao AD-3 e ao
    código: esta feature segue o AD-3 (emissão só gera chave numérica), não a redação antiga do §3.1.
    Os códigos de evento (§3.3: 16 no `choice`, `101101`/`105102` inalterados) e a assinatura (§3.4:
    `ds:Signature` obrigatório no `evento`, opcional no `pedRegEvento`) permanecem válidos em 1.02.

## 4. Global Acceptance Criteria
- [ ] `registrar_evento` aceita `pedRegEvento` `@versao="1.02"` (`101101`) e devolve `201` com
      `evento` 1.02 que **valida contra o pacote `xsd/1.02/`** (`evento`) — o pipeline completo
      (decode/XSD/regras/assinatura/DV/geração) cobre 1.02.
- [ ] O gerador tem **dois caminhos reais**: um `pedRegEvento` 1.02 produz `evento` `@versao="1.02"`
      que só valida contra o pacote 1.02 (nunca contra 1.01), e um `pedRegEvento` 1.01/1.00 continua
      no caminho 1.01 — sem rebaixamento silencioso (teste de validação cruzada entre os dois pacotes).
- [ ] O builder aceita a **forma** alfanumérica 1.02 (`chNFSe`, `chSubstituta`, `chSubstda`) via
      `ids.Chave` e compõe os Ids `PRE`/`EVT` com ela (teste unitário com chave alfanumérica
      construída); o caminho 1.01 continua estritamente numérico (regressão, sem falso positivo).
      Uma `chNFSe` com letras que referencia NFS-e inexistente é rejeitada por `E1831` — não há
      aceitação forjada (o simulador só gera NFS-e 1.02 numéricas, AD-3).
- [ ] Os Ids `PRE`/`EVT` 1.02 seguem a composição do Anexo II e os patterns alfanuméricos de
      `TSIdPedRegEvt`/`TSIdEvento` 1.02; `infPedReg/@Id` divergente da concatenação levanta
      `IdPedidoDivergente` (sem `E####` forjado).
- [ ] DV módulo 11 é válido para chaves 1.02 **somente numéricas** (o caminho feliz real, já que
      AD-3 só gera NFS-e numéricas); para chave 1.02 **com letras**, o simulador **não forja DV** —
      a decisão (lacuna registrada `dv_verificado=False` ou rejeição descritiva sem `E####`) fica
      documentada em `docs/` e há teste que garante o invariante (nunca apresentar o mapeamento como
      regra oficial). `chSubstda` numérica com DV inválido é rejeitada como `E0042`.
- [ ] `105102` 1.02 via `pedRegEvento` assinado explícito funciona (`chSubstituta` alfanumérica);
      `construir_pedido_substituicao` roteia o leiaute pela DPS (1.02 incluso) — o wiring do autor
      automático permanece fora de escopo.
- [ ] As regras de recepção (E1209/E1225/E1226/E1228/E1229/E1235) e de negócio
      (E0812/E1831/E0822/E0823/E0714/E0717) seguem valendo para evento 1.02, sem falsos negativos
      para alfanumérico nem falsos positivos para 1.01; `tpAmb=2`/`ambGer=2` travados.
- [ ] A persistência, `consultar_evento` e a distribuição ADN devolvem o `evento` 1.02 com a versão
      preservada; o estado sobrevive a reinício do processo.
- [ ] Testes unitários e de integração cobrem evento 1.02 (chave numérica e alfanumérica, 101101 e
      105102) e regressão 1.00/1.01; 1.02 tratado como 1.01 é reprovado.
- [ ] All `pre-commit` and `pre-push` sensors pass with zero errors.