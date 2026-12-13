# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `2/6 tasks completed`
- **Last Commit:** T02 — `scripts/gen_examples.py` (bancada efêmera + emissões #1–#3 1.01) +
  `tests/integration/scripts/test_gen_examples.py` (27 testes)
- **Sensor Status:** `uv run task check` verde (1044 passed); `ruff format --check` limpo;
  nenhum teste individual >1 s → sem marcador `slow` (design §4)

## Immediate Next Step
- T03 — substituição #4 + leitura do `105102` (GET) + cancelamento explícito `101101` da #2,
  nos mesmos dois arquivos (`gen_examples.py` cresce, o teste estende a árvore esperada)

## Critical Context (Do Not Forget)
- **Ganchos que T02 já deixou prontos para T03/T04:** `_Emissao(rotulo, leiaute, dps, nfse,
  request, montar)` onde `montar: Callable[[Mapping[str, str]], str]` recebe `emitidas`
  (rótulo → 50 posições da chave das emissões anteriores); `_EMISSOES` é a sequência fixa e
  `_Gerador.executar()` só itera essa tupla. Para T04 basta acrescentar `_dps_102(...)` com
  `leiaute=ids.Leiaute.V1_02`; a variante sem assinatura e os eventos **não** são `_Emissao`.
- `_Gerador.emitir` = assinar (`CONFIG_DSIG_DPS`) → `validadores.validar` → `codec.codificar` →
  `POST /SefinNacional/nfse` → `_esperar(resposta, 201, rotulo)` → decodifica/valida a NFS-e →
  `_conferir_chave` → grava. **`_esperar` levanta `FalhaDeGeracao`; `principal` captura, escreve
  no stderr (`sys.stderr.write` — `print` é bloqueado por ruff `T20`) e devolve 1**
  (`raise SystemExit(principal())`). É esse o caminho que o teste de T03 precisa provocar.
- O request JSON é gravado **sem newline no XML de `dps/`** (`write_text(conteudo)` cru): assim
  `codec.decodificar(payload) == (dps/*.xml).read_text()`. Qualquer newline abria o teste.
- Chaves/Ids são **estáveis entre regenerações** (medido: #1
  `NFS3550308221122333000181000000000000126120000000028`, #2 `...226120000000048`, #3
  `...326120000000068`; Ids `DPS355030821122233300018100001000000000000{1,2,3}00`), mas os
  `requests/*.json` **diferem byte a byte** entre execuções — o certificado efêmero vai embutido
  na assinatura. AD-5 continua valendo: replayável ≠ byte-estável.
- A API publica `chaveAcesso` **sem** o literal `NFS` (50 posições; `use_cases._posicoes_da_chave`),
  enquanto `infNFSe/@Id` traz `NFS` + 50. O script confere com `ids.Chave.parse(f"NFS{posicoes}",
  leiaute)` (constante local `_LITERAL_CHAVE`); o `chSubstda`/`chNFSe` do evento usa as 50 posições.
- Cenários 1.01 entregues: #1 `opSimpNac=1` + `pAliq=5.00` (a alíquota parametrizada de 3550308
  para `010101`); #2 `opSimpNac=2` **sem** `pAliq` → a NFS-e resultante **omite** o trio
  `vBC`/`pAliqAplic`/`vISSQN` (E0625 só avalia com `opSimpNac=3` + `regApTribSN=1`); #3 tomador
  `<toma><CPF>12345678909</CPF><xNome>…</xNome></toma>` (ordem XSD: `prest` → `toma` → `serv`).
- `105102` é persistido com `chave_ref=substituida` (`use_cases._gerar_substituicao`), seq 1 →
  leitura via `GET /SefinNacional/nfse/{chave#1}/eventos/105102/1`; cancelamento `101101` mira a
  **#2** (`CONFIG` do pedido = `dataclasses.replace(CONFIG_DSIG_DPS, caminho_emitente=("infPedReg","CNPJAutor"))`).
- Padrão de teste dos scripts: subprocess `[sys.executable, str(_SCRIPT), ...]` com caminho
  **absoluto** e `cwd` temporário; fixture de **módulo** roda o script **duas vezes** no mesmo
  destino (reexecução = exit 0) para que o custo do RSA fique no setup (1.64 s) e nenhum `call`
  passe de 1 s. `ElementTree.find` parte **do elemento raiz** (`DPS`/`NFSe`), então os caminhos
  aux sem o nome da raiz; `ds:Signature` exige o namespace XMLDSig.
- Pre-commit roda só `tests/unit`; a integração entra via `uv run task check` — rodar ambos.
- Scripts = adapters; `core/`/`api/` intocados; sem imports de
  cryptography/lxml/signxml/sqlite3/pydantic nos scripts (teste de fronteira varre só `src/`).
- Emitente único `11222333000181` + `3550308`; nDPS 100/200/300 (T03 usa 400, T04 500); série `1`;
  datas fixas `dhEmi=2026-12-01T12:00:00-03:00`, `dCompet=2026-12-01` (`dhEvento` do pedido
  2026-12-02T09:00:00-03:00); `versao_aplicativo="simulador-1.0"`; `verAplic` da DPS
  `CONTRIBUINTE-1.0`.
- T04: variante sem assinatura = DPS-only (AD-4); E0717 × aceite provado em bancada própria com
  `Settings(aceita_dps_sem_assinatura=...)` — não mudar `__main__.py`/`config.py`.
- T05: `uv run scripts/gen_examples.py` na raiz → commitar `examples/` + `examples/README.md`
  (ordem de replay #1→#5 e depois o cancelamento da #2).
- T06: task `examples = "pytest tests/integration/examples -q"` no pre-push; `.gitignore`
  `/var/` ancorado.
- Lições: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do check);
  `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais reais; dirs
  gitignored ancorados com `/`; `@contextmanager` anota `-> Generator[X]` (ty deprecia `Iterator`).
