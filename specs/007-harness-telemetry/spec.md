# Feature: Telemetria SDD via atributos de recurso OTel

## 1. Objective
Permitir governança de tokens/custo por fase e por tarefa do SDD no stack ai-observer
(OTel Collector → Prometheus → Grafana), exportando `sdd.repo`, `sdd.milestone`,
`sdd.feature`, `sdd.phase` e `sdd.task` como atributos de recurso OTel a partir do CLI
de coding. O harness deriva esses atributos deterministicamente do seu próprio estado
e os injeta via `.qwen/.env` (carregado nativamente pelo Qwen Code), sem wrappers de
shell específicos de SO — o alias existente no `.zshrc` permanece intacto.

## 2. Scope
- **In Scope:**
  - Comando `node .harness/cli.mjs telemetry`: deriva os atributos de git +
    `.harness/state/active.json` + `<feature>/tasks.md`; escreve/atualiza a linha
    `OTEL_RESOURCE_ATTRIBUTES` em `.qwen/.env` preservando as demais chaves;
    `--format=env` imprime a linha sem escrever; overrides `--phase`, `--task`,
    `--milestone`, `--feature` para cenários ad-hoc (ex.: `pr-review` / `pr-142`).
  - Regeneração automática em `status` e `check` (o hook pre-commit mantém o arquivo
    apontando para a próxima tarefa após cada commit atômico).
  - Campo opcional `milestone` em `active.json` (default `standalone`).
  - Mapeamento de fases: `specify→spec`, `design→design`, `plan→plan`,
    `implementation→execution`, `retro→retro`, `idle→ad-hoc`; task = primeiro `T##`
    não marcado em `tasks.md` (`none` se não houver); feature = basename de
    `activeFeatureDir`; repo = basename do toplevel git (`none` fora de repo).
  - `/.qwen/.env` no `.gitignore`; testes `node:test` em `.harness/tests/`; sensor
    pre-commit `node --test .harness/tests/` em `.harness/config.json`.
  - Documentação: seção de telemetria no `.harness/README.md` (setup, matriz de
    cenários, disciplina de relaunch); `04-next.md` passo 5 passa a recomendar
    sair e relançar o CLI; `01-specify.md` menciona o campo opcional `milestone`.
- **Out of Scope:**
  - Adapters para Claude Code / OpenCode / Codex (mecanismo documentado no README;
    CLIs não instalados nesta máquina).
  - Mudanças no ai-observer (collector e dashboard já corrigidos fora deste repo).
  - Mudanças no `.zshrc` ou em qualquer shell do usuário.
  - Atualização de atributos no meio da sessão (o Resource OTel é fixo no start do
    processo; tratado pela disciplina de relaunch, não por código).
  - Qualquer mudança no código Python do simulador.

## 3. Architectural Impact
- **Target Modules/Files:** `.harness/cli.mjs`, `.harness/tests/telemetry.test.mjs`
  (novo), `.harness/config.json`, `.gitignore`, `.harness/prompts/01-specify.md`,
  `.harness/prompts/04-next.md`, `.harness/README.md`, `.harness/state/active.json`
  (schema: campo opcional `milestone`).
- **Contracts & Dependencies:** Qwen Code carrega `<repo>/.qwen/.env` no startup
  (workspace confiável) e mescla `OTEL_RESOURCE_ATTRIBUTES` no Resource OTel de
  metrics/spans/logs; valores com `,`/`=`/`%` devem ser percent-encoded;
  `llm.provider` vem de `telemetry.resourceAttributes` no settings do usuário
  (mesclado sobre o env). Sem novas dependências de runtime (stdlib do node).

## 4. Global Acceptance Criteria
- [ ] `telemetry` deriva e escreve os 5 atributos `sdd.*` conforme o mapeamento;
      chaves não relacionadas de `.qwen/.env` são preservadas; `--format=env` imprime
      sem escrever; overrides têm precedência sobre o estado derivado.
- [ ] Suíte `node:test` cobre: `implementation→execution` + primeira task pendente,
      milestone default/definido, `idle→ad-hoc/none`, overrides, preservação do merge
      no `.env`, basename do repo (fixture git) e `none` (fora de repo).
- [ ] `status` e `check` regeneram `.qwen/.env`; o arquivo está gitignored; o sensor
      pre-commit executa os testes node.
- [ ] Evidência end-to-end: um processo qwen lançado deste repo exporta labels `sdd.*`
      observáveis no endpoint Prometheus do collector (smoke registrado em `progress.md`).
- [ ] README documenta setup + matriz de cenários + disciplina de relaunch;
      `04-next` recomenda relaunch; `01-specify` menciona `milestone`.
- [ ] All `pre-commit` and `pre-push` sensors pass with zero errors.