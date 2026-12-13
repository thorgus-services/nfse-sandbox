# Playbook: 03 - Execution Plan (Atomic Tasks)

Break the specification (and design, if present) into small, sequential, and verifiable tasks.

Follow these steps in exact order:

1. **Enter Plan Phase & Load Artifacts:**
   - Read `.harness/state/active.json` to get `activeFeatureDir`.
   - Set `"phase": "plan"` in `.harness/state/active.json` (keep `activeFeatureDir` and any `milestone` unchanged). This attributes the task-generation work to `sdd.phase=plan` (both `cli.mjs` and the ai-observer proxy map `plan→plan`); without it, planning is reported as `spec`/`design` and then jumps to `execution`, never `plan`. The transition to `implementation` in step 3 closes the plan phase.
   - Read `<activeFeatureDir>/spec.md` and `.harness/lessons.md`.
   - Check if `<activeFeatureDir>/design.md` exists; if so, read it as the mandatory technical blueprint.

2. **Generate `tasks.md`:**
   - Break the implementation into atomic tasks (`T01`, `T02`, ...). Each task must be small enough to be coded, tested, and committed within **a single clean context window**.
   - Make each task **self-contained**: its `Files:`/`Acceptance:` lines must carry enough detail to implement without re-reading `spec.md`/`design.md` (the `next` playbook reads only the task entry). Embed any design decision the task depends on directly in those fields.
   - Write `<activeFeatureDir>/tasks.md` strictly following `.harness/templates/tasks.md` (all checkboxes `- [ ]`).

3. **Initialize Execution Handover:**
   - Set `"phase": "implementation"` in `.harness/state/active.json`.
   - Rewrite `.harness/state/progress.md` with:
     - Active feature path (`<activeFeatureDir>`).
     - Progress: `0/<Total> tasks completed`.
     - Immediate next step: `T01 - <Title of T01>`.

4. **Human Checkpoint (Stop):**
   - Display the list of generated tasks.
   - Inform the user that the plan is saved on disk and they can safely clear context (`/clear`) and enter **`next`** to start `T01`.
