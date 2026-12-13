# Agentic SDD Harness

A lightweight, deterministic, and **CLI-agnostic** framework for AI-assisted software development using **Spec-Driven Development (SDD)** and externalized Git state.

Runs natively on **Windows, Linux, and macOS (Intel/ARM)** with any coding agent (Qwen Code, Claude Code, Codex CLI, OpenCode, Cursor).

## Why use it?
- **Survives reboots and `/clear`:** Execution state lives in `.harness/state/` and `specs/`, letting you wipe the LLM context window between tasks without losing progress.
- **Deterministic Sensors:** Enforces linting, tests, and state updates via cross-platform Git hooks (`pre-commit` and `pre-push`).
- **Continuous Learning:** Distills mistakes and architectural decisions into `.harness/lessons.md` after every feature.

## Quick Start

1. Copy `.harness/`, `AGENTS.md`, and `specs/` into your repository root.
2. Initialize Git hooks and default state (coding agents read `AGENTS.md` natively):
   ```bash
   node .harness/cli.mjs init
   ```
3. Configure your project's validation commands in `.harness/config.json`:
   ```json
   {
     "enforceStateOnCommit": true,
     "sensors": {
       "pre-commit": ["task lint", "task test-unit"],
       "pre-push": ["task test-tox"]
     }
   }
   ```

## Workflow Triggers

Open your preferred coding CLI and use the short triggers defined in `AGENTS.md`:

1. **`spec <feature description>`** — Creates `specs/<NNN-slug>/spec.md` and pauses for human review.
2. **`design`** *(Optional)* — Generates `specs/<NNN-slug>/design.md` for complex architectural changes.
3. **`plan`** — Breaks the spec (and design, if present) into atomic checkboxes in `specs/<NNN-slug>/tasks.md`.
4. **`next`** — Executes **one** unchecked task, runs `pre-commit` sensors, updates `progress.md`, and creates an atomic commit. *(Safe to run `/clear` or reboot between tasks).*
5. **`status`** — Displays current feature phase and task completion count.
6. **`retro`** — Distills lessons learned into `.harness/lessons.md` and resets active state.

## Telemetria SDD (OTel)

O harness exporta o contexto SDD como **atributos de recurso OTel** para que métricas de
tokens/custo do CLI possam ser fatiadas por repo, marco, feature, fase e task no Grafana.
Nenhum wrapper de shell é necessário: o Qwen Code carrega `<repo>/.qwen/.env` nativamente
no startup (workspace confiável), e o arquivo é **derivado do estado do harness** — nunca
mantido à mão.

### Como funciona
- `node .harness/cli.mjs telemetry` deriva os atributos de `active.json` + `tasks.md` + git
  e escreve a linha `OTEL_RESOURCE_ATTRIBUTES` em `.qwen/.env` (gitignored; demais chaves
  do arquivo são preservadas). `--format=env` só imprime; `--phase=`, `--task=`,
  `--milestone=`, `--feature=` sobrescrevem (cenários ad-hoc como `pr-review` / `pr-142`).
- `status` e `check` regeneram o arquivo automaticamente — como o hook pre-commit roda
  `check` a cada commit atômico, o arquivo já aponta para a **próxima task** ao fim do ciclo.
- Mapeamento: `specify→spec`, `design→design`, `plan→plan`, `implementation→execution`,
  `retro→retro`, `idle→ad-hoc`; task = primeiro `T##` não marcado; milestone = campo
  opcional `milestone` de `active.json` (default `standalone`).

### Setup único por máquina
1. Telemetria do CLI (o alias `qwen` existente já cobre, ou `~/.qwen/settings.json`):
   `telemetry.enabled: true`, `telemetry.otlpEndpoint: "http://localhost:4317"`,
   `telemetry.otlpProtocol: "grpc"`.
2. `llm.provider` (estático por provedor): `telemetry.resourceAttributes` em
   `~/.qwen/settings.json` — mescla **sobre** o env, chave a chave. Ao trocar de provedor
   via aliases, defina por alias ou ajuste o settings.
3. Defaults fora de repo: `~/.qwen/.env` com
   `OTEL_RESOURCE_ATTRIBUTES=sdd.repo=none,sdd.milestone=standalone,sdd.feature=none,sdd.phase=ad-hoc,sdd.task=none`.
   Dentro de um repo harness, o `.qwen/.env` do projeto é carregado primeiro e vence.

### Matriz de cenários
| Cenário | sdd.repo | sdd.milestone | sdd.feature | sdd.phase | sdd.task |
|---|---|---|---|---|---|
| Pergunta rápida fora de qualquer repo | none | standalone | none | ad-hoc | none |
| Comando avulso dentro de um repo | `<repo>` | standalone | none | ad-hoc | none |
| PR Review avulso (sem spec) | `<repo>` | standalone | none | pr-review | pr-142 |
| Feature isolada no harness | `<repo>` | standalone | `<NNN-slug>` | spec…retro | T01 / none |
| Feature parte de um Marco | `<repo>` | `<marco>` | `<NNN-slug>` | execution | T02 |

PR review avulso: `node .harness/cli.mjs telemetry --phase=pr-review --task=pr-142` antes
de lançar o CLI (ou relançar em seguida). O override não sobrevive a `status`/`check`
posteriores (regeneram o arquivo a partir do estado derivado); a sessão em curso não é
afetada — o Resource é fixo no start e o proxy deixa `phase=pr-review` passar.

### Disciplina de relaunch (importante)
Atributos de recurso OTel são **fixos no start do processo**. `/clear` limpa o contexto mas
não recarrega o env — para atribuir tokens à task correta, **saia e relance o CLI** a cada
ciclo `next` (o passo 5 do playbook já recomenda isso). Sessões longas ficam com a fase/task
do momento do launch.

**Com o proxy SDD do ai-observer ativo** (OTLP em `localhost:4317`), essa limitação deixa de
existir: o proxy reescreve `sdd.feature/phase/task/milestone` a partir do estado em disco a
cada export (10s) — `/clear` e mudanças de fase na mesma sessão refletem em ≤10s, sem
relaunch. Ver `ai-observer/README.md` (caveat: atribuição na fronteira da transição é
aproximada, ≤10s de tokens).

### Outros CLIs (adapters futuros)
O schema `sdd.*` é neutro; só o mecanismo de injeção muda:
- **Claude Code**: enablement/endpoint no `~/.claude/settings.json` (projeto não pode setar
  variáveis OTel de exporter — restrição de segurança); `OTEL_RESOURCE_ATTRIBUTES` pode ir
  no `env` de `.claude/settings.local.json` (não está na lista de ignoradas).
- **OpenCode**: `experimental.openTelemetry` + env OTel padrão, ou plugin
  `@devtheops/opencode-plugin-otel`; sem bloco de env em settings → launcher node
  (`cli.mjs` spawn com env calculado) como fallback universal.
- **Gemini CLI**: mesmo mecanismo do Qwen (`.gemini/.env`).

### Backend (ai-observer)
Proxy SDD (gRPC 4317, enriquecimento dinâmico) → Collector OTel (gRPC direto 4327, HTTP 4318)
→ Prometheus → Grafana. No exporter Prometheus,
`resource_constant_labels.included` deve listar `ai_agent`, `service.name`, `sdd.repo`,
`sdd.milestone`, `sdd.feature`, `sdd.phase`, `sdd.task`, `llm.provider` (labels chegam como
`sdd_repo`, `sdd_phase`, … — pontos viram underscores). No collector 0.167+, o processor
`batch` está Deprecated; use `queue_batch` (bloco `batch:` aninhado com
`enabled/sizer/min_size/flush_timeout`).
