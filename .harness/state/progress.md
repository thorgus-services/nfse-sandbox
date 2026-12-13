# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `5/6 tasks completed`
- **Last Commit:** T05 — corpus `examples/` gerado por `uv run scripts/gen_examples.py`
  (dps 6, nfse 5, eventos 4, requests 7) + `examples/README.md` (ordem de replay, AD-8,
  AD-5, variante Emissor Web, dados fictícios)
- **Sensor Status:** `node .harness/cli.mjs check --stage=pre-commit` verde; geração
  idempotente (2ª execução exit 0, IDs estáveis); README raiz confere com o entregue
  (nenhum ajuste necessário)

## Immediate Next Step
- T06 — `tests/integration/examples/test_exemplos_commitados.py` (XSD/parse do corpus
  commitado, validação cruzada 1.01↔1.02, `ids.Chave.parse`/`IdDps.parse`, shape e
  decode dos `requests`, sem comparar bytes de assinatura) + `examples` em
  `[tool.taskipy.tasks]` + `.harness/config.json` pre-push + `.gitignore` `/var/`

## Critical Context (Do Not Forget)
- **Corpus medido (T05):** `dps/` 6 (`101` ×4 + `dps-102-numerica.xml` +
  `dps-101-sem-assinatura.xml`), `nfse/` 5, `eventos/` 4 (`pedido-`/`evento-` ×
  `substituicao-105102`/`cancelamento-101101`), `requests/` 7
  (`emissao.json`, `emissao-mei-simples.json`, `emissao-tomador-cpf.json`,
  `emissao-substituicao.json`, `emissao-102.json`, `substituicao.json`,
  `cancelamento.json`). Geração em ~1.6 s.
- **`examples/README.md` é escrito à mão** (o script não o sobrescreve; só as subpastas).
  Documenta: replay em instância `--no-mtls` **nova** (`--reset`/sem `var/`; senão
  `E0014`); `105102` **pedido**, não gerado pela emissão (AD-8); `requests/`+chaves/Ids
  replayáveis vs. XML de `nfse/`/`eventos/` snapshots (RSA efêmero + `dhProc`) — AD-5;
  variante sem assinatura DPS-only (`E0717`, CLI sem flag Emissor Web); eventos 1.02
  ainda não suportados (a #5 é 1.02 e é emitida/consultável; os eventos seguem 1.01).
- **T06 sensor:** `examples = "pytest tests/integration/examples -q"` em
  `[tool.taskipy.tasks]`; `.harness/config.json` pre-push
  `["uv run task check", "uv run task examples"]`; pre-commit inalterado (o teste novo
  também roda em `task test` via `tests/`); `.gitignore` ancorar `var/` → `/var/`
  (`/certs/` já ancorado); `examples/` permanece rastreado.
- **T06 teste:** pacote XSD escolhido pelo `@versao` da raiz
  (`docs/official/xsd/1.01`/`1.02`); validação cruzada reprovada nos dois sentidos
  (NFS-e 1.02 contra 1.01 e vice-versa; `lxml` permitido em teste); `infNFSe/@Id` e
  `infDPS/@Id` via `core/ids`; chave embutida no `infEvento/@Id` confere com a NFS-e
  referenciada (`EVT` + chave + código + `001`); `codec.decodificar` dos requests ==
  texto de `dps/`/`eventos/pedido-*`; nunca bytes de assinatura/timestamps.
- **Caminhos de artefato do script:** `_EMISSOES` 5 `_Emissao`; `_ORDEM_DE_REPLAY`
  equivalente = emissões → `publicar_sem_assinatura()` → `_EVENTOS`; 1.02 usa
  `ids.Leiaute.V1_02`; sem assinatura reusa `_Conteudo(100)` (mesmo `infDPS/@Id` da #1)
  e grava **só** `dps/`.
- **Chaves/Ids estáveis entre regenerações; `requests/*.json` diferem byte a byte**
  (certificado efêmero na assinatura) — AD-5: replayável ≠ byte-estável.
- **Armadilha de import:** `JSONResponse` sai de `fastapi.responses`, não de `fastapi`.
- Scripts = adapters; `core/`/`api/`/`config.py` intocados; sem imports de
  cryptography/lxml/signxml/sqlite3/pydantic nos scripts (o teste de fronteira varre só
  `src/`; `xml.etree`/stdlib são livres).
- Emitente único `11222333000181` + `3550308`; nDPS 100..500; série `1`;
  `dhEmi=2026-12-01T12:00:00-03:00`, `dCompet=2026-12-01`, `dhEvento=2026-12-02T09:00:00-03:00`;
  `versao_aplicativo="simulador-1.0"`; `verAplic` da DPS `CONTRIBUINTE-1.0`; evento
  `simulador-1.0`; NSU 1..5 emissões, 6 = `105102`, 7 = `101101`.
- **AD-8:** a emissão com `subst` não gera o `105102` na app montada
  (`Operacao.autor_evento_fiscal` nunca configurado); o script pede os dois eventos.
- Lições vivas: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do
  check); `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais
  reais; dirs gitignored ancorados com `/`; `@contextmanager` anota `-> Generator[X]`.
