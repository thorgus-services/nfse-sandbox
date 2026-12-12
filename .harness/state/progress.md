# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 6/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06)
- **Last Commit:** T06 — `core/nfse.py`, o builder stdlib-puro da NFS-e 1.01/1.00 a partir da DPS

## Immediate Next Step
`T07 - Builder de eventos` — `src/nfse_sandbox/core/eventos.py`
(`construir_evento(...) -> str`, stdlib puro, a partir de `pedRegEvento`: cancelamento `101101` e
cancelamento por substituição `105102`; DPS com `subst` também dispara `105102`; os demais tipos do
`choice` de 16 → erro "não suportado" documentado, **nunca** código forjado). Reuse o padrão de
T06: documento **sem** declaração `<?xml>` (o assinador rejeita `str` com encoding declaration),
`@versao` herdado do documento de entrada, e `ds:Signature` obrigatório em `TEvento`
(`tiposEventos_v1.01.xsd`:14) — ou seja, o evento só valida no XSD depois de `signature.assinar`,
exatamente como a NFS-e. Teste: `tests/unit/core/test_eventos.py`.

## Changes in This Cycle (T06 — builder da NFS-e)
- **`core/nfse.py` (novo, stdlib puro — `re`, `xml.etree`, `xml.sax.saxutils`, `dataclasses`,
  `decimal`, `datetime`; importa só `core/ids`):** `construir_nfse(dps_xml, corpo_chave, infos)`.
- **Assinatura com 3 argumentos, não 4:** o `design.md` §3.4 escreve
  `construir_nfse(dps_xml, versao, chave, infos)`, mas `PLR0913` (`max-args = 3` no
  `pyproject.toml`) proíbe. Resolve-se sem perder informação: **`versao` não é parâmetro** — o
  builder lê o `@versao` literal da DPS (é isso que a aceitação pede: "herda o `@versao` da DPS"),
  então uma única fonte decide o leiaute; e **`chave` chega como as 49 posições do corpo** (sem
  `NFS`, sem DV), porque o `Cód.Num.` é sorteado fora do módulo puro. O DV sai daqui, via
  `ids.Chave.build`.
- **Sem `<?xml>` na saída (descoberta de integração que trava T09):** `signature.assinar` chama
  `XMLSignatureProcessor().get_root(xml)` → `lxml.etree.fromstring(str)`, e o lxml recusa `str`
  com declaração de encoding (`Unicode strings with encoding declaration are not supported`).
  Como o fluxo é `nfse.construir → signature.assinar → xsd.validar` (design §2.2), o builder
  produz `<NFSe …>` direto. Comprovado em `tests/integration/core/test_xsd.py`: assinado, o
  documento valida no pacote 1.01 e `verificar` aceita.
- **`TCNFSe`:6 exige `ds:Signature` depois de `infNFSe`** → o documento montado **nunca** é
  XSD-válido sozinho; a integração afirma exatamente isso (a única queixa do schema é a assinatura
  ausente), o que prova que nenhum elemento interno violou o pacote.
- **A DPS é embutida como recebida** (texto literal, só sem a declaração `<?xml>`), porque
  regravar com `xml.etree` muda prefixos/ordem de atributos e quebraria a `ds:Signature` do
  cliente sobre `infDPS`. Teste com bloco `ds:Signature` arbitrário preservado byte a byte.
- **Coerência chave × DPS (`E1263`, Anexo I `RN DPS_NFS-e`!D7/H7):** o corpo é conferido contra a
  DPS em 5 pontos — Cód.Mun. (1–7), Amb.Ger. (8, travado em `2` = Sefin Nacional), Tp.Inscr. (9),
  Inscrição (10–23, CPF com zeros à esquerda) e AnoMes (37–40). Divergência levanta
  `ChaveDivergenteDaDps`, sem `codigo`.
- **`AnoMes` é `AAMM` da EMISSÃO:** confirmado empiricamente no vetor local do DANFSe
  (`~/Documents/Thorgus/NFSe/vetores/…`, não versionado): emissão 02/12/2026 → `2612`, com
  competência 30/11/2026. Os dados reais não entraram no repositório.
- **Derivados da chave:** `nNFSe` (posições 24–36 sem zeros à esquerda, `TSNNFSe` exige `[1-9]`),
  `ambGer` e o `enderNac/cMun` do emitente — assim o documento bate com o próprio `@Id`.
- **`emit/xNome` e `emit/enderNac` vêm de `InfosEmissao`, não da DPS:** `TCEmitente` os exige e a
  DPS os proíbe para `tpEmit=1` (`E0121`/`E0128`); o use case resolve do cadastro municipal.
  CNPJ/CPF, `IM`, `fone` e `email` são lidos do `prest`.
- **`InfosEmissao` + `EnderecoEmitente` (frozen, invariantes em `__post_init__`):** só o que o
  simulador gera ou resolve — `numero_dfse`, `processado_em` (fuso inteiro −11..+12, porque
  `TSDateTimeUTC` não aceita `Z` nem meia hora), `ver_aplic`, `nome_emitente`, endereço, as
  descrições (`xLocEmi`/`xLocPrestacao`/`xTribNac`/`xTribMun`/`xNBS`/`xLocIncid`),
  `aliquota_aplicada` e os enums travados (`situacao`∈TStat, `tipo_emissao`∈TSTipoEmissao,
  `processo_emissao`∈TSProcEmissao, `tipo_beneficio`∈TBMISSQN).
- **`valores` calculado da DPS com as fórmulas do próprio XSD:** `vCalcDR` (de `vDR`, `pDR` sobre o
  serviço, ou Σ `docDedRed/vDeducaoReducao`), `vCalcBM` (de `vRedBCBM`/`pRedBCBM`),
  `vBC = vServ − descIncond − dedução − benefício`, `vISSQN = vBC × pAliqAplic / 100` com
  ROUND_HALF_UP em 2 casas (idêntico a `rules.ValoresIssqn.conferir_proporcao`), `vTotalRet`
  (federais + ISSQN quando `tpRetISSQN` ∈ {2,3}) e `vLiq`. Resultado negativo ou ≥ 10¹⁵ →
  `SaidaForaDoLeiaute`.
- **`pAliqAplic` é a alíquota parametrizada**, não o `pAliq` declarado na DPS; `None` omite o trio
  inteiro (sem ele o `E1289` não é avaliável — `_valores_issqn` exige os três campos).
- **Arquivos:** `src/nfse_sandbox/core/nfse.py`, `tests/unit/core/test_nfse.py` (95 casos),
  `tests/integration/core/test_xsd.py` (+3: `1.00`/`1.01` sem assinatura e o round trip assinado),
  `tests/unit/core/test_import_boundary.py` (`core/nfse.py` em `_MODULOS_PUROS`),
  `specs/005-api/tasks.md`.
- **Verificação:** `uv run pytest -q` → **471 passed** (era 373; +98); `ruff check src tests
  scripts` limpo; `ty check src tests scripts` limpo; `ruff format` aplicado **só** nos dois
  arquivos novos (os tocados continuam com o ruído pré-existente de HEAD).

## Critical Context
- **A lacuna do DV agora alcança a emissão.** `ids.Chave.build` levanta `LacunaDvNaoDocumentada`
  (resto 0/1/10) em ~3 de cada 11 corpos — testado. Quem compõe o `Cód.Num.` (T09) **precisa**
  recalcular até cair num corpo com DV documentado, senão `emitir_nfse` falha de jeito
  aleatório (~27% por tentativa). A política de re-tente mora no use case, não no builder.
- **`construir_nfse` devolve só o XML `str`** (é o contrato da task). T09 precisa da chave para
  persistir: basta `Chave.build(corpo_chave, Leiaute.V1_01)` de novo (determinístico) ou ler
  `infNFSe/@Id` do documento. Não há DTO de retorno.
- **Referência da assinatura:** `signature.assinar` pega o primeiro `@Id` em DFS, que é o de
  `infNFSe` (`NFS…`) — **não** o `infDPS` embutido. Comprovado pela integração
  (`Reference URI="#NFS…` + `verificar` + `xsd.validar`). Para o evento (T07), confirme o mesmo
  antes de confiar.
- **`config.CONFIG_DSIG_DPS` tem `caminho_emitente=("infDPS","prest","CNPJ")`.** Para a NFS-e o
  caminho é `("infNFSe","emit","CNPJ")` — a integração usa `dataclasses.replace`. T15 precisa de
  um config de DSig para a NFS-e (e outro para o evento), não do de DPS puro.
- **O que a borda tem de resolver antes de chamar (T08/T09):** as descrições de município/serviço
  vêm de `data/*.json`; `numero_dfse` ← NSU alocado por inscrição (T03); `processado_em` ← o mesmo
  `agora` injetado em `rules` (sem relógio aqui); `aliquota_aplicada`/`tipo_beneficio` ←
  `ParametrizacaoMunicipal`. O builder não lê disco nem relógio.
- **Ainda é obrigatório chamar `rules.conferir_proporcao_issqn_do_documento(nfse_xml)`** (T09)
  antes de persistir — o trio nasce no `infNFSe`, e o builder garante a proporção por construção,
  então a conferência hoje só pega regressão futura do próprio builder.
- **Emissão 1.02 continua fora de escopo:** `LeiauteEmissaoNaoSuportado` não tem `codigo`; a borda
  devolve a mensagem descritiva (422/400, design §1.9) em vez de remapear para 500/`E999` sem
  critério. `errors.py` não conhece essa exceção — decisão de mapeamento fica em T09/T12.
- **`nsu` por inscrição** (T03) e **`codificar` como única saída comprimida** (T04) seguem valendo:
  T09 gera `nfseXmlGZipB64` a partir do texto devolvido aqui.
- **Os fakes de `tests/unit/core/test_ports.py` são o modelo de T09** — escritos à mão, nunca
  `mock.patch`.
- **Sensor lê o índice:** `tasks.md`/`progress.md` precisam estar `git add`-ed antes do
  `check --stage=pre-commit`.

## Task Order
1. ~~`errors.py` (catálogo/tradutor)~~ ✅ T01 (+ refino: textos oficiais, tabela explícita,
   `resposta_sem_codigo`)
2. ~~`config.py` (Settings)~~ ✅ T02 (+ `exigir_recursos`, `CONFIG_DSIG_DPS`)
3. ~~`core/ports.py` + `core/store.py` (NSU por inscrição + `num_seq_evento`)~~ ✅ T03
4. ~~`core/codec.py` (`codificar`)~~ ✅ T04
5. ~~`core/rules.py` (regras E####)~~ ✅ T05
6. ~~`core/nfse.py` (builder NFS-e)~~ ✅ T06
7. `core/eventos.py` (builder eventos) ← **próximo (T07)**
8. `data/*.json` (datasets estáticos)
9. `core/use_cases.py` (orquestração CQS)
10. `api/models.py` (pydantic)
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
