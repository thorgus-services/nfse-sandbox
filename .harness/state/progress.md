# Current State — Feature 007: Telemetria SDD via atributos de recurso OTel
- **Active Feature:** `specs/007-harness-telemetry`
- **SDD Phase:** implementation
- **Progress:** 0/3 tasks completed
- **Last Commit:** (setup do ciclo 007 em andamento)
- **Sensor Status:** pre-commit verde no main (006 mergeada via PR #12)

## Immediate Next Step
- T01 — Comando `telemetry` no cli.mjs (derivação, escrita em `.qwen/.env`, testes node:test, sensor).

## Critical Context (Do Not Forget)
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