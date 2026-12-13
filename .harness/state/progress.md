# Current State — Feature 007: Telemetria SDD via atributos de recurso OTel
- **Active Feature:** `specs/007-harness-telemetry`
- **SDD Phase:** implementation
- **Progress:** 2/3 tasks completed (T01–T02 done)
- **Last Commit:** `feat(007-harness-telemetry): comando telemetry deriva atributos SDD do estado [T01]`
- **Sensor Status:** pre-commit verde (node --test 11/11, lint, typecheck, 851 unit)

## Immediate Next Step
- T03 — Seção de telemetria no `.harness/README.md` + smoke end-to-end com `qwen -p` real (labels sdd.* no collector).

## Critical Context (Do Not Forget)
- T01: `cli.mjs` ganhou `telemetry` (deriveTelemetry/writeQwenEnv/emitTelemetry + PHASE_MAP,
  overrides --phase/--task/--milestone/--feature, --format=env só imprime); 10 testes
  node:test em `.harness/tests/telemetry.test.mjs`; sensor pre-commit `node --test .harness/tests/`.
- T02: `status`/`check` regeneram `.qwen/.env` (refreshTelemetryEnv, falha só avisa);
  `/.qwen/.env` gitignored; 01-specify menciona `milestone` opcional; 04-next passo 5
  recomenda relaunch do CLI (atributos OTel só refrescam em processo novo).
- Stack ai-observer já corrigido e verificado fora deste repo (não é repo git):
  collector com `transform` no nível certo + `queue_batch` (batch está Deprecated no
  collector 0.167.0; queue_batch é o substituto Beta, schema com bloco `batch:` aninhado);
  `resource_constant_labels.included` cobre ai_agent, service.name, sdd.repo/milestone/
  feature/phase/task e llm.provider. Smoke OTLP sintético confirmou as labels no Prometheus.
- Dashboard Grafana v3: variáveis agent/model/repo/milestone/feature/phase/task/provider
  (allValue ".*" para alcançar séries históricas sem labels sdd) + painéis por fase/task.
- Qwen Code carrega `.qwen/.env` do repo no startup (workspace confiável); OTEL_RESOURCE_ATTRIBUTES
  é mesclado no Resource de metrics/spans/logs; settings.resourceAttributes vence por chave.
- Atributos OTel são fixos no start do processo: `/clear` NÃO refresca; relaunch por task.
- Alias do usuário no .zshrc permanece intacto (não seta OTEL_RESOURCE_ATTRIBUTES).
- 006 mergeada (PR #12); retro 006 ainda pendente — lessons de 006 já registradas durante o ciclo.