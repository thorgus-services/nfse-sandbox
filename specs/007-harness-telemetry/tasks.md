# Task Plan: Telemetria SDD via atributos de recurso OTel

- **Spec:** `./spec.md`
- **Design:** N/A

## Tasks
- [x] **T01:** Comando `telemetry` no cli.mjs — derivação, escrita em `.qwen/.env`, testes e sensor
  - **Files:** `.harness/cli.mjs`, `.harness/tests/telemetry.test.mjs` (novo), `.harness/config.json`
  - **Acceptance:**
    - Nova função `deriveTelemetry(overrides)` em `cli.mjs`: repo = basename de
      `git rev-parse --show-toplevel` (`none` se falhar); feature = basename de
      `activeFeatureDir` ou `none`; milestone = campo `milestone` de `active.json` ou
      `standalone`; phase = mapa `{specify:spec, design:design, plan:plan,
      implementation:execution, retro:retro, idle:ad-hoc}` (fase desconhecida → `ad-hoc`);
      task = primeiro `- [ ] **T##:**` de `<feature>/tasks.md` (regex
      `/^- \[ \] \*\*(T\d+):/m`), `none` se não houver feature/tasks pendentes.
    - Overrides `--phase=`, `--task=`, `--milestone=`, `--feature=` têm precedência.
    - Valores percent-encoded para `%`, `,`, `=` (função pequena, sem dependências).
    - Comando `telemetry`: sem `--format=env`, escreve `.qwen/.env` preservando todas as
      outras linhas/chaves (substitui apenas a linha `OTEL_RESOURCE_ATTRIBUTES=...`,
      cria o diretório se preciso) e imprime a linha; com `--format=env`, só imprime.
    - Testes `node:test` (spawn de `node <cli absoluto> telemetry` em fixtures temporárias):
      implementation→execution + T02 pendente com T01 feita; milestone default e definido;
      idle→ad-hoc/none/standalone; overrides pr-review/pr-142; merge preserva chave
      existente no `.qwen/.env`; repo basename em fixture com `git init` e `none` sem git;
      `--format=env` não cria arquivo.
    - Sensor `node --test .harness/tests/` adicionado ao `pre-commit` em `config.json`.
    - `node --test .harness/tests/` verde; sensores pre-commit verdes.

- [x] **T02:** Regeneração automática em `status`/`check`, gitignore e playbooks
  - **Files:** `.harness/cli.mjs`, `.gitignore`, `.harness/prompts/01-specify.md`, `.harness/prompts/04-next.md`, `.harness/tests/telemetry.test.mjs`
  - **Acceptance:**
    - `showStatus()` e `runChecks()` chamam a escrita de `.qwen/.env` (mesma função do
      comando `telemetry`, sem overrides) antes de imprimir/rodar sensores; falha na
      escrita não derruba o comando (aviso em stderr).
    - `/.qwen/.env` adicionado ao `.gitignore` (ancorado com `/`, lição do repo).
    - `01-specify.md` passo 4: menciona campo opcional `"milestone"` em `active.json`
      quando o usuário nomeia um marco; omitido = `standalone`.
    - `04-next.md` passo 5: recomenda sair e relançar o CLI (atributos OTel só refrescam
      em processo novo; `/clear` sozinho mantém a telemetria da task anterior).
    - Teste novo: spawn de `status` em fixture implementation gera `.qwen/.env` com a
      task pendente; sensores pre-commit verdes.

- [ ] **T03:** Documentação no README e evidência end-to-end
  - **Files:** `.harness/README.md`, `.harness/state/progress.md`
  - **Acceptance:**
    - Seção "Telemetria SDD (OTel)" no README: como funciona (derivação automática,
      `.qwen/.env` gitignored), setup único por máquina (`~/.qwen/settings.json` com
      `telemetry.enabled/otlpEndpoint/otlpProtocol` e `telemetry.resourceAttributes`
      para `llm.provider`; `~/.qwen/.env` com defaults `sdd.repo=none,...,ad-hoc`),
      matriz dos 5 cenários (repo/milestone/feature/phase/task), disciplina de relaunch
      por task, e pointers dos adapters futuros (Claude: `settings.local.json` env;
      OpenCode: launcher node / plugin OTel).
    - Smoke end-to-end real: lançar `qwen -p` deste repo com telemetry habilitada e
      confirmar labels `sdd_feature="007-harness-telemetry"` no endpoint
      `http://localhost:8889/metrics` do collector; registrar o resultado (sem dados
      fiscais) em `progress.md`.
    - Sensores pre-commit e pre-push verdes.