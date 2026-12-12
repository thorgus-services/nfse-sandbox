# Current State
- **Active Feature:** `specs/005-api` — Camada de API do Simulador
- **SDD Phase:** `implementation`
- **Progress:** 9/16 tasks completed (T01 + refino, T02, T03, T04, T05, T06, T07, T08, T09)
- **Last Commit:** T09 — `core/use_cases.py` (orquestração CQS) + autorização ADN em `core/rules.py`,
  `Chave.municipio` em `core/ids.py`, `exigir_leiaute_de_emissao` em `core/nfse.py`

## Immediate Next Step
`T10 - Schemas pydantic do contrato` — `src/nfse_sandbox/api/__init__.py`,
`src/nfse_sandbox/api/models.py`, `tests/unit/api/test_models.py`. Pydantic **só** ali:
entradas (`NFSePostRequest.dpsXmlGZipB64`, `EventosPostRequest.pedidoRegistroEventoXmlGZipB64`) e
saídas com o casing literal do contrato — Sefin `camelCase` (`tipoAmbiente`, `chaveAcesso`,
`idDps`/`idDPS`, `erros[]`/`erro`, `alertas`), ADN `PascalCase` (`TipoConsulta`,
`StatusProcessamento`, `LoteDFe`, `DistribuicaoNSU` com `NSU`/`ChaveAcesso`/`TipoDocumento`/
`TipoEvento`/`ArquivoXml`/`DataHoraGeracao`, `MensagemProcessamentoAdn`), parametrização com a
mistura camelCase/PascalCase (`Aliquota.Aliq`/`Incidencia`/`DtIni`/`DtFim`) e o erro de grafia
oficial `permiteAproveitametoDeCreditos`. Cabeçalho fixo em toda resposta:
`versaoAplicativo` + `dataHoraProcessamento` (`timespec="seconds"`) + `tipoAmbiente=2` /
`TipoAmbiente=HOMOLOGACAO` — `errors.BaseResposta` já monta esses três campos, **não** duplique.
Os DTOs de `core/use_cases.py` são a fonte: converta para o schema na borda e nunca passe pydantic
para o core. Valide na borda o que o contrato declara sem código: chave de rota `^[0-9]{50}$`
(`MotivoSemCodigo.CHAVE_FORA_DO_PADRAO`), `IdDps` (`ID_DPS_INVALIDO`), enum `tipoEvento` de 18
valores (422). Envelope `application/json` com `format: byte` é **string** no JSON — não bytes.

## Changes in This Cycle (T09 — orquestração CQS)
- **`core/use_cases.py` (novo, ~1360 linhas):** 6 handlers (`EmitirNfse`, `RegistrarEvento`,
  `ObterNfse`, `ConsultarDps` + `.existe()` para o `HEAD`, `ListarEventos`, `DistribuirDFe`,
  `DistribuirPorChave`) + input objects frozen (`PedidoDeEmissao`, `PedidoDeEvento`,
  `ConsultaDe*`) + DTOs frozen (`DtoNfseEmitida`, `DtoEventoRegistrado`, `DtoNfseConsultada`,
  `DtoDpsConsultada`, `DtoEventoConsultado`, `DocumentoDistribuido`, `LoteDistribuido`).
- **Parâmetro-objeto em três camadas injetáveis:** `Resposta` (codec/xsd/assinatura:
  `decodificar`, `codificar`, `validar_xml`, `verificar_dps`, `verificar_pedido`, `assinar_nfse`,
  `assinar_evento`), `Regras` (13 callables de `rules`/`nfse`/`eventos` + resolutor de
  parametrização) e `Operacao` (`agora`, `Plataforma(ver_aplic, tamanho_maximo_do_lote)`,
  `codigo_numerico_da_chave`, `ficha_do_emitente`, `autor_evento_fiscal`) — `PLR0913`/`PLR0915`
  respeitados sem service locator.
- **Nenhuma regra implementada no orquestrador:** ordem do pipeline é recepção → XSD → assinatura
  do autor → projeção → regras → gate de leiaute → geração → `E1289` do documento → assinatura do
  simulador → XSD → escrita. A única decisão própria é *qual* NSU/seq alocar e *quando* escrever.
- **`rules.py`:** autorização de consulta (`autorizar_distribuicao`, `InscricaoAutorizada`,
  `conferir_referencia_da_chave`, `conferir_titularidade_da_consulta`) com `E2243`/`E2244`/
  `E2245`/`E2241` citando o Contrato e `AcessoDeTerceiro` **sem código** (a Sefin declara só
  status 403/401); `FatosDps.chave_substituida` (projeção bruta de `subst/chSubstda`).
- **`ids.py`:** `Chave.municipio` (posições 1–7) — é assim que o evento resolve a parametrização
  do município da nota sem reler XML. **`nfse.py`:** `exigir_leiaute_de_emissao(versao)` público
  e `_versao_de_emissao` passando a chamá-lo (gate de §1.9 antes de alocar NSU).
- **`tests/unit/core/test_use_cases.py` (65 casos):** emissão feliz com rastro de chamadas e de
  escritas; chave/inscrição/`@versao` reais (builders de verdade); `E0006`/`E0084`/`E0120`/`E0014`/
  `E9996`/`E0004`/`E1225`/`E1226`/`E1235`/`E0714`/`E0717`/`E0812`/`E1831`/`E0042` propagando o
  código **com banco intacto**; `subst` encadeando `105102` com NSUs consecutivos (nota n, evento
  n+1) e `nSeqEvento` crescente por (chave, tipo); distribuição fundindo `NFSE`+`EVENTO` por NSU,
  exclusiva em `nsu_apos`, `lote=false`→1 documento, `E2220`/`E2230`/`E2240`/`E2241`/`E2243`/
  `E2244`/`E2245`; consultas sem efeito colateral; invariantes dos frozen.
- **Regra em teste real, não dublê:** `rules`, `ids`, `nfse`, `eventos` entram os módulos
  verdadeiros; só codec/XSD/assinatura/banco são fakes (assinatura fake = comentário XML, para o
  texto continuar parseável pelas regras seguintes).
- **Boundary estendido:** `use_cases` entrou em `_MODULOS_CORE` **e** em `_MODULOS_PUROS` de
  `test_import_boundary.py` → o orquestrador não pode importar `pathlib`/`sqlite3`/frameworks.
- **Verificação:** `uv run pytest -q` → **701 passed** (era 616; +85); `ruff check src tests
  scripts` limpo; `ty check src tests scripts` limpo; `ruff format` só nos arquivos novos.

## Critical Context
- **A lacuna do DV alcança a ordem do teste e do runtime:** `ids.calcular_dv` levanta
  `LacunaDvNaoDocumentada` para resto 0/1/10, então **o mesmo `Cód.Num.` não serve para todo
  NSU** (para `3550308`/`11222333000181`/`2612`: nsu 2 é inválido com `123456789`). T15 tem de
  entregar um código de 9 dígitos **novo a cada emissão**; em teste, o gerador precisa conhecer o
  NSU (`_gerador_de_codigo(banco)` no arquivo de teste) ou varrer até `Chave.build` aceitar.
- **Não chame `codigo_numerico_da_chave()` em `__post_init__`:** consumir um código na validação
  desloca a sequência e o DV do NSU seguinte passa a ser o do anterior. A forma é conferida em
  `_corpo_da_chave`, no uso (bug real capturado por este ciclo).
- **Composição da chave gerada:** `_corpo_da_chave` = município da DPS + `"2"` +
  `tipo_inscricao_emitente` + `documento_emitente.zfill(14)` + `str(nsu).zfill(13)` +
  `agora.strftime("%y%m")` + `Cód.Num.`; **o NSU é o `nNFSe` e o `nDFSe`**. A inscrição é a do
  **emitente da DPS**, nunca a do certificado (`--no-mtls` as faz coincidir por construção).
- **E0014 vem da DPS vinculada**, não de consulta por conjunto: `dps_consulta.por_id(...).chave
  is not None` → `CenarioEmissao.conjunto_ja_emitido`. Por isso a linha `dps` já é gravada **com**
  a chave (`_gravar_dps`), sem `vincular_chave` separado — re-emissão não aloca NSU.
- **`EmitirNfse` não usa `pedido.ator`:** nenhuma regra do catálogo cobre "transmissor ≠ emitente"
  no contexto de emissão; `Ator` continua no input porque a borda o valida (`E1209`, T11) e o
  evento o usa (`E0812`). **Não invente regra em T12** para isso.
- **Contexto decide o código:** `E0042`/`E1263`/`E0004` só têm status no contexto `EMISSAO`
  (`errors._ENTRADAS`). Por isso a nota substituída inexistente levanta
  `ChaveSubstituidaInexistente` (**codigo `E0042`**) na emissão — `E1831` só é válido em `EVENTO`.
  Nos contextos `CONSULTA`/`EVENTO`, exceções com código não declarado caem em **500**: T12 tem de
  traduzi-las explicitamente por `resposta_sem_codigo` — `IdDpsInvalido`→`ID_DPS_INVALIDO`,
  `ChaveDeRotaInvalida`→`CHAVE_FORA_DO_PADRAO`, `PedidoForaDaRota`→`REGRA_DE_NEGOCIO_EVENTO`,
  `AcessoDeTerceiro`→`CONSULTA_NAO_PERMITIDA` (403) ou `SEM_PERMISSAO_EVENTOS` (401),
  `ChaveDivergente`(E1263 numa rota de consulta)→`CHAVE_NAO_ENCONTRADA` (404).
- **O `105102` autorado pelo simulador NÃO passa por `conferir_evento`:** `E0812`/`E0822`/`E0823`
  são códigos do contexto `EVENTO` e o autor é o fisco, não o transmitidor. Só existence+DV
  (`E0042`) e o sequencial por (chave, tipo). Documentado em `_conferir_substituicao`.
- **`autor_evento_fiscal=None` desliga a substituição:** nenhuma fonte do corpus dá o CNPJ do
  município emissor e `parametrizacao.json` não tem `contribuintes`. T15 precisa de um CNPJ
  **sintético** (nunca real) ou manter o fluxo desligado; o DTO já traz
  `evento_substituicao: DtoEventoRegistrado | None` para o caso ligado.
- **`E2246`/`E2247` (DV do CNPJ/CPF da consulta) ficaram de fora de propósito:** o corpus não
  define o algoritmo desses DVs (as notas §3.2 só validam empiricamente o DV da **chave**). A
  autorização compara forma/base (`_mesmo_contribuinte`), e a ausência está registrada no
  docstring de `rules.py`. **Não complete isso de memória em T13** — se fechar, cite a fonte.
- **`DataHoraGeracao` do evento é `None`:** a tabela `evento` (T03) não persiste instante e o
  contrato admite null. Preencher exige coluna nova + `_VERSAO_ESQUEMA` 3, não parse de XML no
  orquestrador.
- **`ConsultaDeDFe.nsu` aceita 0** (= "do início"; a sequência começa em 1 e o ADN é exclusivo).
  Negativo → `NsuDistribuicaoInvalido` (sem código; a rota é `int64`). `lote` → `limite` por
  `_limite_do_lote(lote, plataforma.tamanho_maximo_do_lote)`: `False` ⇒ 1 documento.
- **Divisão de onde vive cada decisão ADN:** autorização por inscrição/chave está em `rules.py`
  (regra de negócio, com `E2243`/`E2244`/`E2245`/`E2241`); resultado de consulta (`E2220`/`E2230`/
  `E2240`) está em `use_cases.py` — não são regra de conteúdo, são o desfecho da leitura do lote.
- **`ListarEventos` aceita qualquer `TipoEvento` do enum** (inclusive `467201`/`907201`): nada é
  armazenado sob eles ⇒ tupla vazia ⇒ 404 na borda, nunca "não suportado". `DtoEventoConsultado`
  exige código conhecido (só o que o store guarda).
- **`ruff check --fix` converte `setattr(o, "campo", v)` em atribuição** (B010), o que quebra o
  `ty` em dataclass frozen. Padrão do repo: nome do campo em **variável** (`campo = "nsu"`).
- **Escritas são autocommit** (`store.isolation_level=None`): se `LacunaDvNaoDocumentada` estourar
  depois de `proximo_nsu`, a sequência ganha buraco e nenhuma NFS-e é gravada. T15 pode envolver
  `BEGIN IMMEDIATE` na composição; hoje é aceitável para um simulador de processo único.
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
8. ~~`data/*.json` (datasets estáticos)~~ ✅ T08 (+ `tests/unit/data/test_carga.py`)
9. ~~`core/use_cases.py` (orquestração CQS)~~ ✅ T09 (+ autorização ADN, `Chave.municipio`,
   `exigir_leiaute_de_emissao`)
10. `api/models.py` (pydantic) ← **próximo (T10)**
11. `api/deps.py` (ator do certificado)
12. `api/sefin.py` (router Sefin)
13. `api/adn.py` (router ADN)
14. `api/parametrizacao.py` (router read-only)
15. `app.py` + `__main__.py` (composition root + CLI)
16. Boundary de importação + verificação final
