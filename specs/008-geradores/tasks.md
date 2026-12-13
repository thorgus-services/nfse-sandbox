# Task Plan: Geradores de certificados e exemplos (008)

- **Spec:** `./spec.md`
- **Design:** `./design.md`

## Tasks
- [x] **T01:** `scripts/gen_certs.py` — gerador de certificados de teste (CLI + integração)
  - **Files:** `scripts/gen_certs.py`, `tests/integration/scripts/test_gen_certs.py`
  - **Acceptance:** TDD: teste de integração primeiro (`pytestmark = pytest.mark.integration`;
    execução via subprocess `[sys.executable, "scripts/gen_certs.py", ...]` com `cwd=tmp_path`).
    CLI `argparse`: `--cnpj` obrigatório (exatamente 14 dígitos), `--cpf` opcional (exatamente
    11 dígitos), `--certs-dir` (default `<raiz>/certs`, raiz = `Path(__file__).resolve().parents[1]`,
    padrão de `__main__._RAIZ`). Documento malformado (não-dígito/tamanho errado) →
    `parser.error` → exit 2 **antes** de gerar qualquer chave/arquivo. O script só orquestra
    `certs/generate.py` (imports proibidos no script: `cryptography`/`lxml`/`signxml`/`sqlite3`/
    `pydantic` — AD-1; o teste de fronteira varre só `src/`, disciplina por convenção):
    `gerar_autoridade_certificadora(ConfiguracaoCertificado(nome, valido_de, valido_ate))` →
    `ca.crt`/`ca.key`; `gerar_certificado_cliente(cfg, ca, DocumentoCertificado("CNPJ", cnpj))` →
    `emitente.crt`/`emitente.key`; `gerar_certificado_servidor(cfg, ca)` →
    `servidor.crt`/`servidor.key`; com `--cpf`: `gerar_certificado_cliente(cfg, ca,
    DocumentoCertificado("CPF", cpf))` → `tomador.crt`/`tomador.key`. Grava
    `MaterialCertificado.certificado_pem`/`chave_privada_pem` (bytes); `mkdir(parents=True,
    exist_ok=True)`; reexecução sobrescreve com exit 0. Validade fixa `2020-01-01 → 2100-01-01`
    UTC (tz-aware; lição signxml: `notBefore`/`notAfter` são checadas mesmo sem cadeia).
    O script valida **só forma**, não DV (AD-6: core não tem validador de DV de CNPJ/CPF;
    DV garantido pelos fictícios `11222333000181`/`12345678909`). Testes: 6 arquivos com
    `--cnpj 11222333000181`; 8 com `--cpf 12345678909`; PEM carregável e titular correto via
    `certs/inspect.inspecionar_titular`; validade 2020–2100; `--cnpj`/`--cpf` malformado →
    exit 2 sem arquivos; reexecução exit 0; `create_app` com `Settings(certs_dir=<dir gerado>,
    db_path=tmp, xsd_dir_101=<raiz>/docs/official/xsd/1.01, xsd_dir_102=.../1.02, modo_mtls=...,
    aceita_dps_sem_assinatura=False, versao_aplicativo=...)` monta sem erro (prova compatibilidade
    dos nomes com `__main__.py`; sem servidor HTTP vivo). `ruff format` nos tocados;
    `uv run task check` verde; marcar `slow` só se medição mostrar >1 s por teste (design §4).

- [x] **T02:** `scripts/gen_examples.py` — bancada efêmera + emissões #1–#3 (1.01)
  - **Files:** `scripts/gen_examples.py`, `tests/integration/scripts/test_gen_examples.py`
  - **Acceptance:** TDD: teste de integração primeiro. Script sem argumentos obrigatórios;
    flag opcional `--out` (default `<raiz>/examples`, raiz = `Path(__file__).resolve().parents[1]`)
    para os testes apontarem `tmp_path`; teste via subprocess com `cwd=tmp_path`, **sem**
    `certs/`/`var/` pré-existentes, sem tocar o banco/certs do repositório. Bancada efêmera
    (AD-2, padrão de `tests/integration/test_app.py`): `tempfile.TemporaryDirectory` para
    SQLite + certs gerados na hora via `certs/generate.py` (CA + emitente e-CNPJ
    `11222333000181` + servidor; validade 2020–2100 UTC); `Settings(porta=8000, db_path=<tmp>,
    certs_dir=<tmp>, xsd_dir_101=<raiz>/docs/official/xsd/1.01, xsd_dir_102=<raiz>/docs/official/
    xsd/1.02, modo_mtls=False, aceita_dps_sem_assinatura=False, versao_aplicativo="simulador-1.0")`;
    `create_app(settings)` + `fastapi.testclient.TestClient` (sem uvicorn/servidor vivo).
    Ordem de emissão fixa (contadores zeram a cada `create_app`): #1 `dps-101-regime-normal`
    (`nDPS=100`, `regTrib/opSimpNac=1`, `tribMun/pAliq` presente, ex. `5.00`), #2
    `dps-101-mei-simples` (`nDPS=200`, `opSimpNac=2`, **sem** `pAliq` — E0625), #3
    `dps-101-tomador-cpf` (`nDPS=300`, tomador CPF fictício `12345678909`). Série `1`;
    emitente único `11222333000181`; `cLocEmi`/`cLocPrestacao` `3550308`; `tpAmb=2`; datas
    fixas `dhEmi=2026-12-01T12:00:00-03:00`, `dCompet=2026-12-01` (AD-5: E0008/E0015 nunca
    disparam). DPS = template string, namespace `http://www.sped.fazenda.gov.br/nfse`,
    `versao="1.01"`, `infDPS Id="DPS35503082{CNPJ}00001{nDPS:015d}"`. Cada DPS:
    `core.signature.assinar(xml, material_emitente, CONFIG_DSIG_DPS)` (de `config.py`) →
    `core.xsd.carregar_validadores(dir_101, dir_102).validar(xml)` → `POST
    /SefinNacional/nfse` com `{"dpsXmlGZipB64": core.codec.codificar(xml_assinado)}` → espera
    `201 {chaveAcesso, nfseXmlGZipB64}`; resposta ≠ esperada aborta com corpo em stderr e
    exit 1 (fail-fast, sem retry/fallback). Chave conferida com `core.ids.Chave.parse(chave,
    leiaute 1.01)` — DV via `core/ids`, nunca o placeholder do contrato. Artefatos desta fase:
    `dps/dps-101-{regime-normal,mei-simples,tomador-cpf}.xml` (assinadas),
    `nfse/nfse-101-{regime-normal,mei-simples,tomador-cpf}.xml`
    (`codec.decodificar(nfseXmlGZipB64)`; `@versao="1.01"` herdada; `infNFSe/@Id` = chave),
    `requests/{emissao,emissao-mei-simples,emissao-tomador-cpf}.json` com shape exato
    `{"dpsXmlGZipB64": "..."}` (sem campos extras). Testes: exit 0; árvore completa desta
    fase; todo XML valida no XSD do leiaute; DV ok; `@versao` herdada;
    `codec.decodificar(payload do request)` == texto do XML de `dps/` correspondente;
    reexecução exit 0 (idempotência de execução, não de bytes — AD-5: RSA efêmero/`dhProc`
    variam; nunca comparar bytes de assinatura/timestamps). Sem imports de
    `cryptography`/`lxml`/`signxml`/`sqlite3`/`pydantic` no script; `core/`/`api/` intocados.
    `ruff format`; `uv run task check` verde; `slow` só se >1 s medido.

- [x] **T03:** Substituição #4 + `105102` pedido + cancelamento explícito `101101`
  - **Files:** `scripts/gen_examples.py`, `tests/integration/scripts/test_gen_examples.py`
  - **Acceptance:** #4 `dps-101-substituicao.xml` (`nDPS=400`, mesmo emitente/município/datas
    fixas de T02) com `infDPS/subst/chSubstda` = chave da NFS-e #1 (já emitida — E0042 exige
    nota existente; o grupo vai depois de `cLocEmi`, antes de `prest`) + `cMotivo=99`/`xMotivo`
    sintéticos; emissão `201` → `nfse/nfse-101-substituicao.xml` +
    `requests/emissao-substituicao.json`. **AD-8:** a emissão com `subst` **não** gera o
    `105102` na app montada (`EmitirNfse._conferir_substituicao` exige
    `Operacao.autor_evento_fiscal`, que `app.py::_operacao` nunca configura), então o evento é
    **pedido**: `pedRegEvento versao="1.01"` com `infPedReg Id="PRE{chave#1}105102"`,
    `chNFSe={chave#1}`, `e105102` com
    `xDesc="Cancelamento de NFS-e por Substituição"`/`cMotivo=99`/`xMotivo`/`chSubstituta={chave#4}`
    → `POST /SefinNacional/nfse/{chave#1}/eventos` → `201 {eventoXmlGZipB64}` (mesmo caminho do
    cancelamento; a leitura `GET …/105102/1` é provada no teste de replay). Cancelamento
    explícito `101101` mira a **NFS-e #2** (#1 já cancelada pelo `105102`): `infPedReg
    Id="PRE{chave#2}101101"`, `tpAmb=2`, `CNPJAutor=11222333000181`, `chNFSe={chave#2}`,
    `dhEvento=2026-12-02T09:00:00-03:00`, `e101101` com
    `xDesc="Cancelamento de NFS-e"`/`cMotivo=1`/`xMotivo` sintético; os dois pedidos são
    assinados com `dataclasses.replace(CONFIG_DSIG_DPS, caminho_emitente=("infPedReg",
    "CNPJAutor"))` e enviados como `{"pedidoRegistroEventoXmlGZipB64": codec.codificar(pedido)}`.
    Artefatos: `eventos/pedido-{substituicao-105102,cancelamento-101101}.xml`,
    `eventos/evento-{substituicao-105102,cancelamento-101101}.xml` (respostas decodificadas),
    `requests/{substituicao,cancelamento}.json` com shape exato. E0822 não ameaça: o prazo
    compara o `agora` do request com o `dhProc` recente da NFS-e, não com o `dhEvento` fixo
    (AD-5). Testes (estendem T02): árvore com `eventos/` (4 XML) e `requests/` (6 nesta fase);
    todo pedido assinado + válido no XSD + `Id`/`chNFSe` correctos; todo evento válido no XSD
    com `infEvento/@Id` = `EVT` + chave + código + `001`; `codec.decodificar(request)` == texto
    do XML correspondente (`dps/` ou `eventos/pedido-*`); replay na ordem #1→#4 →
    `substituicao.json` → `cancelamento.json` em instância nova (`create_app` zerado) reproduz
    as mesmas chaves e ainda deixa ler o `105102` por `GET` → 200; resposta ≠ esperada → exit 1
    com o corpo no stderr e nada gravado (bancada em processo com transporte falso). Nunca
    comparar bytes de assinatura/timestamps. `ruff format`; `uv run task check` verde.

- [ ] **T04:** DPS 1.02 numérica #5 + variante sem assinatura #6 (E0717 × aceite)
  - **Files:** `scripts/gen_examples.py`, `tests/integration/scripts/test_gen_examples.py`
  - **Acceptance:** #5 `dps-102-numerica.xml` (`nDPS=500`, série `1`, mesmo emitente
    `11222333000181`/município `3550308`/datas fixas): `versao="1.02"`, CNPJ/chave **somente
    numéricos** (AD-3 do baseline: alfanumérico é rejeitado na emissão; não forjar DV);
    assinada; valida no pacote `docs/official/xsd/1.02`; emissão `201` →
    `nfse/nfse-102-numerica.xml` (`@versao="1.02"` herdada; `infNFSe/@Id` parseável por
    `ids.Chave.parse` no leiaute 1.02) + `requests/emissao-102.json`. #6
    `dps-101-sem-assinatura.xml`: variante 1.01 **sem** `ds:Signature` (modo Emissor Web),
    commitada **DPS-only** — sem NFS-e e sem request JSON (AD-4: `__main__.py` fixa
    `aceita_dps_sem_assinatura=False` e não tem flag Emissor Web; não mudar CLI/config).
    Comportamento E0717 × aceite provado em teste de integração com bancada própria (mesmo
    padrão de `tests/integration/test_app.py`, em processo): `Settings(aceita_dps_sem_assinatura=
    False)` + POST da DPS sem assinatura → `400` com `E0717`; `Settings(aceita_dps_sem_assinatura=
    True)` → `201`. Testes (estendem T02/T03): `dps/` com 6 XML e `nfse/` com 5; XML 1.02
    valida no pacote 1.02; variante sem assinatura não tem `ds:Signature`; árvore de
    artefatos completa conforme design §3 (falta só `examples/README.md`, que é T05).
    `ruff format`; `uv run task check` verde.

- [ ] **T05:** Corpus commitado `examples/` + `examples/README.md` (ordem de replay)
  - **Files:** `examples/**` (gerado pelo script), `examples/README.md`, `README.md` (só ajuste mínimo se nome divergir)
  - **Acceptance:** Executar `uv run scripts/gen_examples.py` (sem argumentos) na raiz;
    exit 0; commitar a árvore completa: `dps/` (6 XML: 4×1.01 + 1×1.02 + sem assinatura),
    `nfse/` (5 XML emitidos pelo simulador), `eventos/` (4: `pedido-substituicao-105102.xml`,
    `evento-substituicao-105102.xml`, `pedido-cancelamento-101101.xml`,
    `evento-cancelamento-101101.xml`), `requests/` (7:
    `emissao.json`, `emissao-mei-simples.json`, `emissao-tomador-cpf.json`,
    `emissao-substituicao.json`, `emissao-102.json`, `substituicao.json`,
    `cancelamento.json`).
    `examples/README.md` documenta: ordem de replay numa instância `--no-mtls` **nova**
    (`--reset` ou `var/` inexistente — E0014 na reemissão): `emissao.json` (#1) →
    `emissao-mei-simples.json` (#2) → `emissao-tomador-cpf.json` (#3) →
    `emissao-substituicao.json` (#4, `chSubstda` = chave #1) → `emissao-102.json` (#5) →
    `substituicao.json` (105102 sobre a chave #1, `chSubstituta` = #4) →
    `cancelamento.json` (mira a chave #2); o `105102` é pedido, não gerado pela emissão (#4),
    por AD-8; fronteira de determinismo (AD-5):
    `requests/` + chaves/Ids/números são replayáveis (datas fixas no passado, gzip MTIME=0),
    XML de `nfse/`/`eventos/` são snapshots (RSA efêmero + `dhProc` variam por regeneração);
    variante sem assinatura é DPS-only (E0717; a CLI não tem flag Emissor Web). Todos os
    documentos fictícios com DV válido (`11222333000181`/`12345678909`); nenhum dado fiscal
    real. Conferir o README raiz: comandos/nomes prometidos (`gen_certs.py --cnpj`,
    `gen_examples.py`, `emissao.json`, `cancelamento.json`, `emitente.crt`/`emitente.key`,
    `servidor.*`, `ca.crt`) batem com o entregue; ajustar **só** se divergir (README final é
    da fase 7). `examples/` rastreado pelo git (não gitignored); regeneração sobrescreve com
    exit 0. Sensores pre-commit verdes no commit.

- [ ] **T06:** Teste dos exemplos commitados + sensor `examples` no pre-push + `.gitignore`
  - **Files:** `tests/integration/examples/test_exemplos_commitados.py`, `pyproject.toml`, `.harness/config.json`, `.gitignore`
  - **Acceptance:** Teste dedicado valida o corpus **commitado** (rápido: só XSD/parse, sem
    geração RSA; não marcar `slow`): todo XML de `examples/` valida via
    `core.xsd.carregar_validadores(<raiz>/docs/official/xsd/1.01, .../1.02).validar(xml)`
    (pacote escolhido pelo `@versao` da raiz); validação cruzada reprovada nos dois sentidos
    (NFS-e 1.02 contra o pacote 1.01 e vice-versa — usar o schema do pacote oposto no teste;
    `lxml` é permitido em testes, o teste de fronteira cobre só `src/`). `infNFSe/@Id`:
    `ids.Chave.parse(chave, leiaute correspondente)` — DV válido, não o placeholder do
    contrato; Id da DPS via `ids.IdDps.parse`; chave embutida nos Ids de evento confere com
    a NFS-e referenciada. `requests/*.json`: shape exato do contrato
    (`{"dpsXmlGZipB64": ...}` / `{"pedidoRegistroEventoXmlGZipB64": ...}`);
    `codec.decodificar(payload)` == texto do XML correspondente em `dps/` ou
    `eventos/pedido-*`; **nunca** comparar bytes de assinatura/timestamps (AD-5).
    `pyproject.toml` `[tool.taskipy.tasks]`: `examples = "pytest tests/integration/examples -q"`;
    `.harness/config.json` → `"pre-push": ["uv run task check", "uv run task examples"]`;
    pre-commit inalterado (o teste dos exemplos também roda em `task test`). `.gitignore`:
    ancorar `var/` → `/var/` (lição: `dir/` solto casa em qualquer profundidade); `/certs/`
    já ancorado; `examples/` permanece rastreado. `uv run task check` + `uv run task examples`
    verdes; `node .harness/cli.mjs check --stage=pre-push` com zero erros.
