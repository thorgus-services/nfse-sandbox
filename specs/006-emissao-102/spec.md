# Feature: Emissão de NFS-e no leiaute 1.02

## 1. Objective
O simulador já **valida** DPS `@versao="1.02"` contra o pacote `xsd/1.02/` (decisão de baseline),
mas **não emite** nesse leiaute: `core/nfse.py` restringe a geração a `1.00`/`1.01`
(`_VERSOES_DE_EMISSAO`) e levanta `LeiauteEmissaoNaoSuportado`, traduzido na borda para 400 sem
código. Esta feature completa o **segundo caminho do gerador** fixado em `docs/baseline.md` §3.5:
uma DPS 1.02 válida passa a produzir uma **NFS-e 1.02 válida** — herdando `@versao`, carregando os
elementos obrigatórios novos (`finNFSe`, grupos RTC/IBS-CBS, ajuste de base de cálculo) e formando
chave/Id segundo as regras 1.02 — **sem rebaixar 1.02 a 1.01** e sem inventar regra ausente nas
fontes oficiais.

## 2. Scope
- **In Scope:**
  - **Segundo caminho de emissão** em `core/nfse.py`: `@versao="1.02"` passa a gerar `infNFSe`
    1.02 inteiro, herdando a versão da DPS. O caminho 1.01/1.00 permanece inalterado (1.00 segue
    validando/emitindo como 1.01, como fixado no baseline).
  - **Elementos 1.02 obrigatórios/novos** reproduzidos do DPS e exigidos pelo `xsd/1.02/`
    (`tiposComplexos_v1.02.xsd`): `finNFSe` obrigatório em `TCInfDPS` (:830); grupos
    **RTC/IBS-CBS** (locação de imóveis, condomínios, bens móveis, tributos IBS/CBS); substituição
    de dedução/redução por **ajuste de base de cálculo** (`TCInfoAjusteBC` no lugar de
    `TCInfoDedRed`/`TCListaDocDedRed`/`TCDocDedRed`, com `TSRTCTpAjusteBC`); comércio exterior com
    `nDUIMP`/`nDUE` no lugar de `nDI`/`nRE`; `emitRepres`/`verCalcIBSCBS` quando presentes em
    `TCInfNFSe`.
  - **Identificadores 1.02**: `TSIdNFSe`/`TSChaveNFSe` com `Série da DPS(5) + Cód. Aleat.(4)
    alfanumérico` e CNPJ **tipo C** (`[0-9A-Z]{14}`), conforme `xsd/1.02/tiposSimples_v1.02.xsd`
    e NT 009 v1.02 itens 2.1/2.17; o DPS (`TSIdDPS`) admite CNPJ alfanumérico em 1.02. Validar e
    reproduzir o CNPJ alfanumérico na chave/Id, sem rejeitar letras quando `versao="1.02"`.
  - **DV módulo 11**: para chaves 1.02 **somente numéricas**, aplica-se o algoritmo 1.01 já
    verificado (Anexo I v1.02 `LEIAUTE DPS_NFS-e 1.02`!I5). O **mapeamento alfanumérico→numérico**
    do DV **não tem regra escrita** nas fontes — ver a AC que proíbe forjá-lo como oficial.
  - **Validação do produto**: o XML da NFS-e 1.02 (assinado, gzip+base64) valida contra o pacote
    `xsd/1.02/` (`NFSe`); a persistência e a consulta devolvem o documento 1.02 com a versão
    preservada.
  - **Regras do catálogo** continuam valendo para 1.02 (E0004/E0006/E0008/E0014/..., com os
    patterns 1.02 de identificador/chave no lugar dos 1.01 onde a fonte exige), sem falsos
    negativos para CNPJ alfanumérico nem falsos positivos para o formato 1.01.
  - **Testes** unitários (`core/nfse`, `core/ids`) e de integração (`api` via `TestClient`)
    cobrindo emissão 1.02 com chave numérica e com CNPJ alfanumérico, e regressão 1.00/1.01.
- **Out of Scope:**
  - **Eventos 1.02** (`evento`/`pedRegEvento` com `@versao="1.02"`): permanece não suportado em
    `core/eventos.py`; emissão de eventos 1.02 é ciclo próprio.
  - DANFSe, CNC, manutenção municipal (POST de parâmetros) e decisão judicial — fora do contrato do
    contribuinte (como na 005).
  - **Reconciliação do catálogo `E####`** com os 567 códigos dos anexos 1.02 — ciclo próprio; a
    feature usa o catálogo atual sem acrescentar código não oficial.
  - Edição do contrato (`docs/nfse-nacional-simulador.openapi.yaml`) além do mínimo para documentar
    a aceitação de `@versao="1.02"`; se houver, formalizar como item esgotável, sem reescrever o
    catálogo.
  - **Inventar o mapeamento alfanumérico do DV** e apresentá-lo como regra oficial.

## 3. Architectural Impact
- **Target Modules/Files:** `src/nfse_sandbox/core/nfse.py` (segundo caminho do gerador e
  `_VERSOES_DE_EMISSAO`), `src/nfse_sandbox/core/ids.py` (formação 1.02 da chave/Id, CNPJ tipo C,
  DV), `src/nfse_sandbox/core/codec.py` (parse/preservação dos campos 1.02),
  `src/nfse_sandbox/errors.py` (somente se o caso alfanumérico do DV for rejeitável sem código),
  `api/sefin.py`/`app.py` (tradução residual da borda); testes em `tests/unit/` e
  `tests/integration/`.
- **Contracts & Dependencies:**
  - Fontes normativas (read-only): `docs/official/xsd/1.02/` (esquemas),
    `docs/official/anexos-layout/1.02/` (regras RTC/IBS-CBS e DV), `docs/baseline.md` §3.5/§3.6,
    `docs/official/README.md` ("Outras mudanças estruturais"), NT 009 v1.02 itens 2.1/2.17.
  - Fluxo de dependências estritamente `api → core` inalterado; sem novas dependências de terceiros;
    módulos `core/*` seguem stdlib puro.
  - A decisão sobre o **DV alfanumérico** e a amplitude dos grupos RTC/IBS-CBS que o simulador
    reproduz deve ser registrada em `docs/` (baseline/notas), nunca como regra "oficial" quando não
    houver fonte que a defina.

## 4. Global Acceptance Criteria
- [x] `emitir_nfse` aceita DPS `@versao="1.02"` e devolve `201` com `chaveAcesso` 1.02 (DV módulo 11
      válido para a parte numérica) e `nfseXmlGZipB64` que **valida contra o pacote `xsd/1.02/`**
      (`NFSe`) — o pipeline completo (decode/XSD/assinatura/regras/DV) cobre 1.02.
- [x] O gerador tem **dois caminhos reais**: uma DPS 1.02 produz NFS-e `@versao="1.02"` que só
      valida contra o pacote 1.02 (nunca contra 1.01), e uma DPS 1.01/1.00 continua no caminho
      1.01 — sem rebaixamento silencioso (teste de validação cruzada entre os dois pacotes).
- [x] `finNFSe` obrigatório, os grupos **RTC/IBS-CBS**, o **ajuste de base de cálculo**,
      `nDUIMP`/`nDUE` e `emitRepres`/`verCalcIBSCBS` são preservados do DPS 1.02 para o `infNFSe`
      1.02, conformes ao `tiposComplexos_v1.02.xsd` (validados por teste).
- [x] CNPJ **tipo C** (`[0-9A-Z]{14}`) é aceito em 1.02 e reproduzido na chave/Id; o caminho 1.01
      continua estritamente numérico (regressão).
- [x] DV módulo 11 é válido para chaves 1.02 **somente numéricas**; para chave 1.02 **com letras**, o
      simulador **não forja DV**: adota hipótese **documentada** ou rejeita com erro descritivo sem
      `E####` — a decisão fica registrada em `docs/` e há teste que garante o invariante (nunca
      apresentar o mapeamento como regra oficial).
- [x] A persistência e `consultar_nfse`/`consultar_dps` devolvem NFS-e/DPS 1.02 com a versão
      preservada; o estado sobrevive a reinício do processo.
- [x] As regras do catálogo seguem valendo para 1.02 com os patterns corretos (E0004 identificador
      42 posições admitindo CNPJ alfanumérico, E0006 ambiente, etc.), sem falsos negativos nem
      positivos.
- [x] Testes unitários e de integração cobrem emissão 1.02 (chave numérica e CNPJ alfanumérico) e
      regressão 1.00/1.01; 1.02 tratado como 1.01 é reprovado.
- [x] All `pre-commit` and `pre-push` sensors pass with zero errors.