# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 7/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06, T07)
- **Last Commit:** T07 — `core/eventos.py`, o builder stdlib-puro do `evento` a partir do
  `pedRegEvento` (101101 / 105102, DPS com `subst` inclusa)

## Immediate Next Step
`T08 - Datasets estáticos` — `src/nfse_sandbox/data/municipios.json`, `servicos.json`,
`parametrizacao.json`. Subconjuntos mínimos, somente leitura, versionados: `municipios.json`
(código IBGE ↔ nome — a tabela oficial está em `docs/official/anexos-dominio/anexo_a-municipio_ibge-paises_iso2-v1-00-snnfse-20251210.xlsx`),
`servicos.json` (código de serviço / `cTribNac` — `anexo_b-nbs2-lista_servico_nacional-snnfse-v1-01-20260122.xlsx`)
e `parametrizacao.json` (convênio, alíquotas, regimes especiais, retenções, benefício por
município/serviço/competência). Tem de bastar para os 6 endpoints de `/parametrizacao/` **e** para
os cenários configuráveis de `rules.py` — `ParametrizacaoMunicipal` já fixa o shape consumido:
`municipio`, `convenio_aderente_ambiente_nacional`, `estabelecimento_no_municipio`,
`informacoes_complementares_no_cnc`, `tipos_beneficio` (nBM → `TBMISSQN`), `prazo_cancelamento`
(`timedelta`) e `limite_valor_cancelamento` (`Decimal`); `nfse.InfosEmissao` pede as descrições de
município/local de prestação/tributação nacional/NBS. **Nenhum dado fiscal real** (chave, CNPJ de
terceiro, número de documento). Teste de carga leve no composition root, sem escrita no `core/`.

## Changes in This Cycle (T07 — builder de eventos)
- **`core/eventos.py` (novo, stdlib puro — `re`, `xml.etree`, `xml.sax.saxutils`, `dataclasses`,
  `datetime`; importa só `core/ids`):** dois pontos de entrada, 2 args cada (respeita `PLR0913`):
  `construir_evento(pedido_xml, infos) -> str` e
  `construir_pedido_substituicao(dps_xml, infos) -> str` (texto pronto para o primeiro).
- **Concatenação dos Ids resolvida pelo Anexo II, não pelo XSD:** `infPedReg/@Id` =
  `PRE` + chave(50) + código(6) = **56 dígitos** (`LEIAUTE EVENTO_PED.REG.EVENTO`!C14/D14);
  `infEvento/@Id` = `EVT` + **o Id do pedido sem o literal `PRE`** + `nSeqEvento` (3, com zeros)
  = 62 posições (!C5/D5). O `<xs:documentation>` de `TSIdPedRegEvt`/`TSIdEvento` fala em
  `nPedRegEvento` (3), que o próprio `pattern PRE[0-9]{56}` nega — o anexo manda.
- **`chSubstituta` fica DENTRO de `e105102`**, não em `infPedReg` (`TE105102`: xDesc, cMotivo,
  xMotivo?, chSubstituta). A primeira versão do builder procurava em `infPedReg` e os testes
  pegaram; a conferência agora desce ao grupo do evento.
- **DPS com `subst` dispara o `105102` autorado pelo simulador:** `TIPO EVENTOS DE NFSe`!G3/H3
  marca o autor como `MEmis` (município emissor) e a assinatura do pedido como não obrigatória,
  então não existe `pedRegEvento` do cliente nesse fluxo — `construir_pedido_substituicao` monta
  um (`tpAmb=2`, `CNPJAutor` do município, `chNFSe` = `subst/chSubstda`, `chSubstituta` = a
  NFS-e recém-emitida, `xDesc` literal do `TE105102`, `cMotivo`/`xMotivo` copiados da DPS).
- **`E0042` é o único `codigo` que sai daqui**, e vem de `ids`: `Chave.parse_substituida` confere o
  DV de `chSubstda` (`RN DPS_NFS-e`!D170/H170) — o `xsd.validar` da DPS só vê 50 dígitos. Todo o
  resto é exceção **sem** código (`LeiauteEventoNaoSuportado`, `EventoNaoSuportado`,
  `PedidoIncompativel`, `DpsInaptaParaSubstituicao`, `IdPedidoDivergente`): `E1802`/`E1827`
  (concatenação), `E0845`/`E1963`/`E1274`/`E1278` não estão nos 39 do contrato.
- **Só `101101` e `105102` são gerados** (notas §5.3): os outros 14 do `choice` levantam
  `EventoNaoSuportado` com `codigo_evento` (14 casos parametrizados), nunca um código forjado.
- **`@versao` herdado do documento de entrada** (pedido no `construir_evento`, DPS no pedido
  autorado); `1.02` → `LeiauteEventoNaoSuportado` **sem rebaixar** — o pacote 1.02 só aceita
  `versao="1.02"`, que o simulador não gera (design §1.9).
- **Documento **sem** `<?xml>` e o pedido embutido como recebido** (mesmo padrão de T06), com o
  bloco `ds:Signature` do autor preservado byte a byte; `nSeqEvento` sai em 3 posições (`001`).
- **Integração que trava T09/T15** (`tests/integration/core/test_xsd.py`, +3): o `evento` montado
  **não** valida sozinho — a única queixa do pacote 1.01 é a `ds:Signature` ausente, o que prova
  que nenhum elemento interno violou o schema; assinado (`assinar` + `verificar` + `validar`), o
  `101101` **e** o `105102` autorado validam integralmente. Comprovado também que o primeiro
  `@Id` em DFS é o do `infEvento`: o `Reference URI` sai `#EVT…`, não `#PRE…`.
- **Terceiro `ConfigXmlDsig` necessário:** `_CONFIG_EVENTO` com
  `caminho_emitente=("infEvento","pedRegEvento","infPedReg","CNPJAutor")` (a integração usa
  `dataclasses.replace`; `config.py` hoje só tem `CONFIG_DSIG_DPS`).
- **Arquivos:** `src/nfse_sandbox/core/eventos.py`, `tests/unit/core/test_eventos.py`
  (113 casos), `tests/integration/core/test_xsd.py` (+3), `tests/unit/core/test_import_boundary.py`
  (`core/eventos.py` em `_MODULOS_PUROS`), `specs/005-api/tasks.md`.
- **Verificação:** `uv run pytest -q` → **587 passed** (era 471; +116); `ruff check src tests
  scripts` limpo; `ty check src tests scripts` limpo; `ruff format` aplicado **só** nos 4
  arquivos tocados (a varredura normalizou 4 quebras de linha pré-existentes neles, nada além).

## Critical Context
- **NSU do evento é da inscrição do EMITENTE, não do `CNPJAutor`.** `RegistroEvento.inscricao`
  indexia a sequência de distribuição (T03); no `105102` autorado o `CNPJAutor` é o CNPJ do
  município — T09 tem de alocar `proximo_nsu(inscricao_do_emitente)` e usar o MESMO valor em
  `nDFSe` (`numero_dfse`) e em `RegistroEvento.nsu`. Não confundir os dois documentos.
- **`num_seq_evento` nasce no store, não no builder:** o `nSeqEvento` entra em `InfosEvento` e é
  ele que compõe a cauda do `infEvento/@Id`; T09 calcula o próximo por (chave, tipo)
  (`EventoQueryPort.por_tipo_seq`/`por_nfse`) e converte `IntegrityError`
  (`UNIQUE (chave_ref, codigo_evento, num_seq_evento)`) em exceção própria.
- **A lacuna do DV alcança a substituição:** se `chSubstda` vier com resto 0/1/10 do módulo 11,
  `ids.calcular_dv` levanta `LacunaDvNaoDocumentada` (sem código → 500) em vez de `E0042`. Uma
  chave realmente emitida nunca cai aí (o DV dela veio desse algoritmo), mas T12 precisa mapear a
  exceção de forma consciente — não remapear para `E0042` sem critério.
- **`construir_evento` não confere o DV de `chNFSe` nem de `chSubstituta`** — só as 50 posições
  numéricas de `TSChaveNFSe`. Quem resolve a NFS-e do evento é o use case (`E1831`, e `E1263` para
  a chave da emissão). Teste explícito disso: `test_construir_evento_nao_confere_o_dv_da_chave_do_pedido`.
- **O builder não lê disco nem relógio:** `ver_aplic` ← `Settings`, `processado_em` ← o mesmo
  `agora` injetado em `rules` (vira `dhProc` do evento **e** `dhEvento` do pedido autorado),
  `numero_dfse` ← NSU, `num_seq_evento` ← store, `cnpj_autor` ← `data/parametrizacao.json`/convênio
  (T08) ou `Settings`.
- **Fluxo completo do `105102` de substituição (T09):** emissão com DPS que traz `subst` →
  `nfse.construir` → `signature.assinar` → **`construir_pedido_substituicao(dps, …)` →
  `construir_evento(pedido, …)`** → assinar o evento → `xsd.validar` → persistir NFS-e + evento com
  NSUs consecutivos da mesma inscrição. O `E0042` da chave substituída deve ser levantado **antes**
  de persistir qualquer coisa.
- **`consultar_evento` (T12) aceita `tipoEvento` do contrato que não existem no `choice`**
  (`467201`, `907201`): nada é armazenado sob eles, então a resposta correta é 404, não "não
  suportado". O `choice` do XSD (16 tipos) é a fonte do que o builder gera.
- **Emissão/evento 1.02 continuam fora de escopo:** `LeiauteEventoNaoSuportado` não tem `codigo`;
  a borda devolve a mensagem descritiva (422/400, design §1.9) em vez de remapear para 500/`E999`.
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
7. ~~`core/eventos.py` (builder eventos)~~ ✅ T07
8. `data/*.json` (datasets estáticos) ← **próximo (T08)**
9. `core/use_cases.py` (orquestração CQS)
10. `api/models.py` (pydantic)
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
