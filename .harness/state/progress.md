# Current State — Feature 007: Telemetria SDD via atributos de recurso OTel
- **Active Feature:** `specs/007-harness-telemetry`
- **SDD Phase:** implementation
- **Progress:** 3/3 tasks completed (T01–T03 done) — feature completa
- **Last Commit:** `feat(007-harness-telemetry): regeneração automática do .qwen/.env e playbooks [T02]`
- **Sensor Status:** pre-commit verde (node --test 11/11, lint, typecheck, 851 unit)

## Immediate Next Step
- Feature completa: `check --stage=pre-push`, push da branch `chore/007-harness-telemetry`
  e PR contra `main`. Rodar `retro` após o merge (retro 006 também pendente).

## Evidência end-to-end (T03)
- Smoke real: `qwen -p` lançado deste repo (telemetry via env, atributos via `.qwen/.env`)
  exportou `ai_observer_ai_agent_token_usage_total{ai_agent="qwen-code",
  sdd_repo="nfse-sandbox", sdd_milestone="standalone", sdd_feature="007-harness-telemetry",
  sdd_phase="execution", sdd_task="T03", model="qwen4-max", type="input"}` no endpoint
  Prometheus do collector (localhost:8889).
- Precedência projeto > home verificada: após criar `~/.qwen/.env` com defaults ad-hoc,
  nova sessão do repo manteve `sdd_repo="nfse-sandbox"` (contador cresceu na mesma série;
  nenhuma série `sdd_repo="none"` para qwen-code).
- Smoke sintético OTLP (ai-observer): labels `sdd_*` + `llm_provider` confirmadas no
  Prometheus; série sintética `ai_agent="sdd-smoke-test"` expira em 1h (metric_expiration).

## Critical Context (Do Not Forget)
- T01: `cli.mjs` ganhou `telemetry` (deriveTelemetry/writeQwenEnv/emitTelemetry + PHASE_MAP,
  overrides --phase/--task/--milestone/--feature, --format=env só imprime); 10 testes
  node:test em `.harness/tests/telemetry.test.mjs`; sensor pre-commit `node --test .harness/tests/`.
- T02: `status`/`check` regeneram `.qwen/.env` (refreshTelemetryEnv, falha só avisa);
  `/.qwen/.env` gitignored; 01-specify menciona `milestone` opcional; 04-next passo 5
  recomenda relaunch do CLI (atributos OTel só refrescam em processo novo).
- T03: README ganhou seção "Telemetria SDD (OTel)" (setup, matriz, relaunch, adapters
  futuros, backend ai-observer); `~/.qwen/.env` criado com defaults ad-hoc (máquina do
  usuário, fora do repo); `llm.provider` fica a cargo do usuário (settings/alias por provedor).
- Pós-T03 (follow-up aprovado): proxy OTLP de enriquecimento dinâmico no ai-observer
  (`sdd-proxy`, gRPC 4317; collector direto 4327) — reescreve sdd.feature/phase/task/milestone
  do estado em disco a cada export (10s); `/clear` e troca de fase na mesma sessão funcionam.
  README do harness atualizado (relaunch vira opcional com o proxy ativo).
- Stack ai-observer já corrigido e verificado fora deste repo (não é repo git):
  collector com `transform` no nível certo + `queue_batch` (batch está Deprecated no
  collector 0.167.0; queue_batch é o substituto Beta, schema com bloco `batch:` aninhado);
  `resource_constant_labels.included` cobre ai_agent, service.name, sdd.repo/milestone/
  feature/phase/task e llm.provider. Smoke OTLP sintético confirmou as labels no Prometheus.
- Dashboard Grafana v4: variáveis agent/model/repo/milestone/feature/phase/task/provider
  (allValue ".*" para alcançar séries históricas sem labels sdd) + painéis por fase/task.
  v4 corrige o erro PromQL "vector cannot contain metrics with the same labelset": os
  seletores casavam os dois nomes de métrica (ai_agent|qwen_code) e, para sessões ativas
  durante a correção do transform, o mesmo contador existia sob ambos os nomes com labels
  idênticos; increase() remove __name__ → colisão de labelset. Seletores agora usam só o
  nome canônico ai_observer_ai_agent_* (séries qwen_code legadas são artifact do smoke
  pré-fix de hoje; fora deste repo, em ai-observer/grafana/provisioning).
- Pós-review do PR #13 (follow-up): repoName() suprime o stderr do git fora de repo
  (stdio ignore — antes vazava "fatal: not a git repository"); testes node limpam os
  fixtures temporários (t.after + rmSync) e checam stderr vazio no cenário idle; README
  nota que overrides ad-hoc não sobrevivem a status/check posteriores.
- Qwen Code carrega `.qwen/.env` do repo no startup (workspace confiável); OTEL_RESOURCE_ATTRIBUTES
  é mesclado no Resource de metrics/spans/logs; settings.resourceAttributes vence por chave.
- Atributos OTel são fixos no start do processo: `/clear` NÃO refresca; relaunch por task.
- Alias do usuário no .zshrc permanece intacto (não seta OTEL_RESOURCE_ATTRIBUTES).
- 006 mergeada (PR #12); retro 006 ainda pendente — lessons de 006 já registradas durante o ciclo.