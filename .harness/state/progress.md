# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `4/6 tasks completed`
- **Last Commit:** T04 — `scripts/gen_examples.py` (DPS 1.02 numérica #5 + variante 1.01
  sem assinatura #6, DPS-only) + `tests/integration/scripts/test_gen_examples.py`
  (60 testes, 11 novos: 1.02 no pacote 1.02, sem `ds:Signature`, E0717 × aceite)
- **Sensor Status:** `uv run task check` verde (1077 passed, 14.0 s); `ruff format --check`
  limpo; nenhum `call` de teste >1 s → sem marcador `slow`

## Immediate Next Step
- T05 — rodar `uv run scripts/gen_examples.py` na raiz e commitar `examples/` (dps 6,
  nfse 5, eventos 4, requests 7) + `examples/README.md` (ordem de replay, AD-8, AD-5,
  fronteira do Emissor Web); conferir nomes prometidos pelo README raiz

## Critical Context (Do Not Forget)
- **Árvore gerada pelo script (T04, medida):** `dps/` 6 (`101` ×4 + `dps-102-numerica.xml`
  + `dps-101-sem-assinatura.xml`), `nfse/` 5, `eventos/` 4, `requests/` 7. `_EMISSOES`
  agora tem 5 `_Emissao` (a 1.02 usa `leiaute=ids.Leiaute.V1_02`); `_Gerador.executar`
  itera emissões → `publicar_sem_assinatura()` → eventos.
- **Variante Emissor Web (AD-4):** `publicar_sem_assinatura` reusa `_dps(_Conteudo(100))`
  (mesmo `infDPS/@Id` da #1) sem `ds:Signature`, valida no XSD e grava **só** em `dps/`
  (sem NFS-e/request). Provado por `_bancada_do_aceite` (create_app real em processo):
  `aceita_dps_sem_assinatura=False` → 400 `E0717`; `True` → 201 com DV conferido.
  `_certs_efimeros` da instância em processo é reusado pelas duas bancadas de aceite.
- **DPS 1.02 (#5):** `nDPS=500`, `versao="1.02"`, CNPJ numérico, `finNFSe=0` depois de
  `tpEmit` e `indDest=0` depois de `prest`, `IBSCBS` mínimo (`CST=000`/`cClassTrib=000000`)
  após `valores`; sem `pAliq` (opSimpNac=1 não dispara E0625). Assinada com
  `CONFIG_DSIG_DPS` e validada no pacote `docs/official/xsd/1.02`; a NFS-e sai
  `@versao="1.02"` e `ids.Chave.parse(..., V1_02)` confere o DV.
- **Replay:** `_ORDEM_DE_REPLAY` = 5 requests de emissão + 2 de evento; a #5 entra depois
  de `emissao-substituicao.json` e antes do `105102`. `test_replay_*_reproduz_as_chaves`
  compara as 5 chaves com `nfse/*.xml`.
- **AD-8 (decisão de T03, vale no README de T05):** a emissão com `subst` **não** gera o
  `105102` na app montada; o script **pede** os dois eventos. `MEmis` seria o autor
  oficial do `105102`; no corpus o autor é o emitente (`CNPJAutor`) — documentar.
- **Templates de pedido:** `_pedido(codigo, chave, grupo)` monta `pedRegEvento versao="1.01"`
  com `infPedReg/@Id = PRE{chave}{codigo}`, `tpAmb=2`, `verAplic=CONTRIBUINTE-1.0`,
  `dhEvento=2026-12-02T09:00:00-03:00`, `CNPJAutor=11222333000181`, `chNFSe={chave}`.
  `xDesc` é enumeração do XSD: `Cancelamento de NFS-e` e
  `Cancelamento de NFS-e por Substituição`. `e101101`: `cMotivo=1`; `e105102`:
  `cMotivo=99` + `chSubstituta`.
- **T05:** `uv run scripts/gen_examples.py` na raiz → commitar `examples/` + README com
  ordem de replay: `emissao.json` → `emissao-mei-simples.json` → `emissao-tomador-cpf.json`
  → `emissao-substituicao.json` → `emissao-102.json` → `substituicao.json` (105102 sobre a
  #1, `chSubstituta` = #4) → `cancelamento.json` (mira a #2). Instância `--no-mtls` **nova**
  (`E0014` na reemissão). `requests/` + chaves/Ids replayáveis; XML de `nfse/`/`eventos/`
  são snapshots (RSA efêmero + `dhProc`); variante sem assinatura é DPS-only (E0717).
- **T06:** task `examples = "pytest tests/integration/examples -q"` no `pyproject.toml`;
  `.harness/config.json` pre-push `["uv run task check", "uv run task examples"]`;
  `.gitignore` `/var/` ancorado; `examples/` rastreado.
- **Medido no corpus gerado (T03/T04):** NSU `1..5` = emissões, `6` = `105102`, `7` =
  `101101`; eventos com `nSeqEvento=001`; `infEvento/@Id = EVT{chave}{codigo}001`;
  `verAplic` do evento é `simulador-1.0` (o do pedido é `CONTRIBUINTE-1.0`); `ambGer=2`.
- **Teste de fail-fast:** carrega o script em processo (`importlib`, nome `gen_examples`),
  troca `_bancada` por `_Gerador` real com transporte falso (app 400 → exit 1, corpo no
  stderr, nada gravado). `_esperar` levanta `FalhaDeGeracao`; `principal` escreve em
  `sys.stderr` e devolve 1 (ruff `T20` bloqueia `print`).
- **Chaves/Ids estáveis entre regenerações; `requests/*.json` diferem byte a byte**
  (certificado efêmero na assinatura) — AD-5: replayável ≠ byte-estável.
- **Armadilha de import:** `JSONResponse` sai de `fastapi.responses`, não de `fastapi`.
- Scripts = adapters; `core/`/`api/`/`config.py` intocados; sem imports de
  cryptography/lxml/signxml/sqlite3/pydantic nos scripts (o teste de fronteira varre só
  `src/`; `xml.etree`/stdlib são livres).
- Emitente único `11222333000181` + `3550308`; nDPS 100/200/300/400/500; série `1`;
  `dhEmi=2026-12-01T12:00:00-03:00`, `dCompet=2026-12-01`; `versao_aplicativo="simulador-1.0"`;
  `verAplic` da DPS `CONTRIBUINTE-1.0`.
- Lições vivas: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do
  check); `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais reais;
  dirs gitignored ancorados com `/`; `@contextmanager` anota `-> Generator[X]`.
