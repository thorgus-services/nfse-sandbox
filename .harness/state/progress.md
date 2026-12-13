# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `3/6 tasks completed`
- **Last Commit:** T03 — `scripts/gen_examples.py` (emissão #4 com `subst` + os dois eventos
  `105102`/`101101` pedidos por `pedRegEvento`) +
  `tests/integration/scripts/test_gen_examples.py` (49 testes)
- **Sensor Status:** `uv run task check` verde (1066 passed, 13.8 s); `ruff format --check` limpo;
  nenhum `call` de teste >1 s → sem marcador `slow` (custo RSA nas fixtures: 2.02 s `gerado`,
  0.58 s `replay`)

## Immediate Next Step
- T04 — DPS 1.02 numérica #5 (`nDPS=500`) + variante 1.01 **sem** assinatura #6 (DPS-only), nos
  mesmos dois arquivos; o E0717 × `aceita_dps_sem_assinatura` é provado em bancada própria do
  teste (em processo)

## Critical Context (Do Not Forget)
- **AD-8 (nova decisão, registrada em `design.md` + ACs de T03/T05): a emissão de uma DPS com
  `subst` NÃO gera o `105102` na app montada.** `EmitirNfse._conferir_substituicao`
  (`core/use_cases.py:1080`) devolve `None` se `Operacao.autor_evento_fiscal` não estiver
  configurado, e `app.py::_operacao` nunca o passa — `config.Settings` não tem o campo. Medido:
  #4 → `201` e `select ... from evento` vazio. O script portanto **pede** os dois eventos por
  `POST /SefinNacional/nfse/{chave}/eventos`. Levado ao `retro` como lacuna de wiring (ciclo
  próprio); `specs/005-api/spec.md` AC de "`105102` gerado por DPS com `subst``" só é verdade no
  unitário que injeta o valor. Fidelidade menor: o autor do `105102` passa a ser o emitente
  (`MEmis` seria o município) → documentar no `examples/README.md` (T05).
- **Ganchos do script:** `_EMISSOES` (4 `_Emissao`) e `_EVENTOS` (2 `_Evento`), onde
  `_Evento.montar: Callable[[Mapping[str, str]], tuple[str, str]]` devolve
  `(chave da rota, texto do pedido)` — a rota tem de mirar a mesma `chNFSe` ou o core levanta
  `PedidoForaDaRota`. `_Gerador.executar()` itera `_EMISSOES` e depois `_EVENTOS`;
  `_Gerador.registrar` = assinar (`_CONFIG_DSIG_PEDIDO`) → `validar` → `codificar` → POST →
  `_esperar(201)` → grava pedido + evento + request. Para T04 basta acrescentar `_dps_102(...)`
  como 5º `_Emissao` com `leiaute=ids.Leiaute.V1_02`; a variante **sem assinatura não é
  `_Emissao`** (DPS-only: sem `nfse/`, sem `requests/`) — precisa de gravação própria em
  `executar()` (AD-4).
- **Árvore atual (T03):** `dps/` 4, `eventos/` 4 (`pedido-`/`evento-` × `substituicao-105102`,
  `cancelamento-101101`), `nfse/` 4, `requests/` 6. T04 leva para 6/4/5/7 (falta `dps-102-numerica.xml`,
  `dps-101-sem-assinatura.xml`, `nfse-102-numerica.xml`, `emissao-102.json`); T05 só commita + README.
- **Templates de pedido:** `_pedido(codigo, chave, grupo)` monta `pedRegEvento versao="1.01"` com
  `infPedReg/@Id = PRE{chave}{codigo}`, `tpAmb=2`, `verAplic=CONTRIBUINTE-1.0`,
  `dhEvento=2026-12-02T09:00:00-03:00`, `CNPJAutor=11222333000181`, `chNFSe={chave}`. Os `xDesc`
  são **enumeração do XSD** e têm de ser exatos: `Cancelamento de NFS-e` e
  `Cancelamento de NFS-e por Substituição`. `e101101`: `cMotivo=1` (enum `1|2|9`) + `xMotivo`;
  `e105102`: `cMotivo=99` (enum 2 dígitos `01..05|99`) + `xMotivo` + `chSubstituta`.
- `subst` da DPS vai **depois de `cLocEmi` e antes de `prest`** (`TCInfDPS`), e o `cMotivo` é
  `TSCodJustSubst` de 2 dígitos — `99` = Outros (o DV da `chSubstda` é conferido por
  `Chave.parse_substituida` → `E0042`; o XSD só vê 50 dígitos).
- **Medido no corpus gerado:** NSU `1..4` = emissões, `5` = `105102`, `6` = `101101`; os dois
  eventos com `nSeqEvento=001`; `infEvento/@Id = EVT{chave}{codigo}001`; `verAplic` do evento é
  `simulador-1.0` (o do pedido é `CONTRIBUINTE-1.0`); `ambGer=2`.
- **Replay determinístico provado por teste:** `replay` (fixture de módulo) reabre
  `script._bancada(...)` — instância zerada — e POSTa os 6 requests na ordem do futuro
  `examples/README.md`; as 4 chaves reproduzidas são **idênticas** às de `nfse/*.xml` e o
  `GET .../105102/1` devolve 200. A rota de cada request de evento vem da `chNFSe` do pedido
  commitido (`_PEDIDO_DO_REQUEST`), não de chave recalculada.
- **Teste de fail-fast (padrão novo):** carrega o script em processo via
  `importlib.util.spec_from_file_location("gen_examples", _SCRIPT)` (nunca `__main__`),
  `monkeypatch.setattr(script, "_bancada", ...)` e cede um `_Gerador` **real** com
  `TestClient(app_stube)` onde o app responde 400 → `principal(["--out", ...]) == 1`, corpo
  (`E0014`) no stderr e nada gravado. Só o transporte HTTP é falso; `assinar`/`validar`/`codec`
  são os de produção. Material de assinatura basta `gerar_autoridade_certificadora` (1 chave RSA;
  `assinar` não inspeciona o titular — quem inspeciona é `verificar`).
- **Armadilha de import:** `JSONResponse` **não** sai de `fastapi` (0.167) —
  `from fastapi.responses import JSONResponse`.
- `_esperar` levanta `FalhaDeGeracao`; `principal` captura, escreve em `sys.stderr` (`print` é
  bloqueado por ruff `T20` mesmo em `scripts/`) e devolve 1. O request JSON é gravado com o XML
  **sem newline** dentro do payload: `codec.decodificar(payload) == (arquivo).read_text()`.
- Chaves/Ids são **estáveis entre regenerações**; os `requests/*.json` **diferem byte a byte**
  (certificado efêmero embutido na assinatura) — AD-5: replayável ≠ byte-estável.
- A API publica `chaveAcesso` **sem** o literal `NFS` (50 posições); `infNFSe/@Id` traz `NFS` + 50
  (`_LITERAL_CHAVE`); conferido por `ids.Chave.parse`, nunca o placeholder do contrato.
- Cenários 1.01: #1 `opSimpNac=1` + `pAliq=5.00`; #2 `opSimpNac=2` **sem** `pAliq` (a NFS-e omite
  o trio `vBC`/`pAliqAplic`/`vISSQN`); #3 tomador `<toma><CPF>12345678909</CPF><xNome>…</xNome>`;
  #4 `subst` sobre a #1.
- T04 (1.02): CNPJ/chave **somente numéricos**; a DPS 1.02 exige `finNFSe` e `indDest` e aceita
  `IBSCBS` opcional (ver `_dps_102` em `tests/integration/api/test_sefin.py`); valida no pacote
  `docs/official/xsd/1.02`; não forjar DV. Bancada própria para E0717:
  `Settings(aceita_dps_sem_assinatura=False)` → 400 `E0717`; `True` → 201 — **não** mudar
  `__main__.py`/`config.py`.
- T05: `uv run scripts/gen_examples.py` na raiz → commitar `examples/` (dps 6, eventos 4, nfse 5,
  requests 7) + `examples/README.md` (ordem de replay acima + AD-8 + fronteira de determinismo).
- T06: task `examples = "pytest tests/integration/examples -q"` no `pyproject.toml`;
  `.harness/config.json` pre-push `["uv run task check", "uv run task examples"]`; `.gitignore`
  `/var/` ancorado.
- Pre-commit roda só `tests/unit`; a integração entra via `uv run task check` — rodar ambos.
- Scripts = adapters; `core/`/`api/`/`config.py` intocados; sem imports de
  cryptography/lxml/signxml/sqlite3/pydantic nos scripts (o teste de fronteira varre só `src/`;
  `xml.etree`/stdlib são livres).
- Emitente único `11222333000181` + `3550308`; nDPS 100/200/300/400 usados (T04 usa 500); série `1`;
  `dhEmi=2026-12-01T12:00:00-03:00`, `dCompet=2026-12-01`; `versao_aplicativo="simulador-1.0"`;
  `verAplic` da DPS `CONTRIBUINTE-1.0`.
- Lições vivas: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do check);
  `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais reais; dirs
  gitignored ancorados com `/`; `@contextmanager` anota `-> Generator[X]` (ty deprecia `Iterator`).
