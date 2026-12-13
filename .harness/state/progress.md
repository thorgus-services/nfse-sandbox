# Current State — Feature 008: Geradores de certificados e exemplos (fase 5)
- **Active Feature:** `specs/008-geradores`
- **SDD Phase:** implementation
- **Progress:** `1/6 tasks completed`
- **Last Commit:** T01 — `scripts/gen_certs.py` + testes de integração (commit inclui
  `design.md`/`tasks.md`/state, antes não commitados); `scripts/.gitkeep` removido
- **Sensor Status:** `uv run task check` verde (1017 passed); pre-commit verde no commit

## Immediate Next Step
- T02 — `scripts/gen_examples.py`: bancada efêmera + emissões #1–#3 (1.01)

## Critical Context (Do Not Forget)
- T01 entregue: argparse com `type=` valida só forma (14/11 dígitos) → exit 2 **antes**
  de mkdir/geração; validade fixa 2020–2100 UTC; nomes `ca`/`emitente`/`servidor`/
  `tomador` `.crt`/`.key`; script só importa `certs/generate.py` + stdlib (AD-1).
- Padrão de teste dos scripts (reusar em T02–T04): subprocess
  `[sys.executable, str(_RAIZ / "scripts" / ...), ...]` com caminho **absoluto** do
  script e `cwd=tmp_path`; `sys.executable` herda o `.venv` (install editable →
  `nfse_sandbox` importável de qualquer cwd). Teste mais lento medido: 0.65 s < 1 s →
  sem marcador `slow` (design §4).
- Pre-commit roda só `tests/unit`; a integração entra via `uv run task check`
  (`task test` = `pytest -m 'not slow'`) — rodar ambos antes do commit.
- Scripts = adapters de borda; `core/`/`api/` intocados; sem imports de
  cryptography/lxml/signxml/sqlite3/pydantic nos scripts (teste de fronteira varre só
  `src/`; disciplina por convenção — AD-1).
- Emitente único `11222333000181` + município `3550308`; ordem fixa #1..#5 (nDPS
  100/200/300/400/500, série 1); cancelamento `101101` mira NFS-e #2 (#1 é cancelada
  pelo `105102` da substituição #4).
- `105102` é persistido com `chave_ref=substituida` (`use_cases._gerar_substituicao`),
  seq 1 → leitura via `GET /SefinNacional/nfse/{chave#1}/eventos/105102/1`.
- Determinismo (AD-5): requests/chaves/Ids replayáveis (datas fixas no passado, gzip
  MTIME=0); XML de nfse/eventos são snapshots (RSA efêmero + dhProc variam). Testes
  nunca comparam bytes de assinatura/timestamps.
- Variante sem assinatura = DPS-only (AD-4); E0717 × aceite provado em teste com
  `Settings(aceita_dps_sem_assinatura=...)` — não mudar `__main__.py`/`config.py`.
- T06: task `examples = "pytest tests/integration/examples -q"` entra no pre-push;
  `.gitignore`: ancorar `var/` → `/var/`.
- Lições: pre-commit lê o índice staged (`git add` tasks.md/progress.md antes do
  check); `ruff format` nos tocados (lint verde ≠ format limpo); nunca dados fiscais
  reais; dirs gitignored ancorados com `/`.