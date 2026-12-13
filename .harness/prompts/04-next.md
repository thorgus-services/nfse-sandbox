# Playbook: 04 - Execute Next Task (Atomic Cycle)

Execute exactly one pending task from the active feature, validate against sensors, and persist state to disk.

Follow these steps in exact order:

1. **Sync State & Verify Disk:**
   - Read `.harness/state/active.json` to get `activeFeatureDir`. If `null`, inform the user there is no active feature and stop.
   - Read `.harness/state/progress.md`, `<activeFeatureDir>/tasks.md`, and `.harness/lessons.md`.
   - Run `git status` and `git log -n 2` to confirm the working tree is clean and aligned with `progress.md`. If unexpected dirty files exist, stop and report.
   - Confirm the current branch is the feature branch (not `main`); if on `main`, stop and switch to `<type>/<NNN-slug>` first.

2. **Select Single Task:**
   - Find the first unchecked task (`- [ ]`) in `<activeFeatureDir>/tasks.md`.
   - If no unchecked tasks remain:
     - Push the feature branch: `git push -u origin <branch>`.
     - Open a Pull Request against `main`: `gh pr create --base main --head <branch> --title "<type>(<slug>): <summary>" --body "<generated description>"`.
     - Inform the user that implementation is complete and the PR is open for review; run **`retro`** after the PR is merged.
   - Read only the relevant `.harness/rules/` files scoped to this task. Do **not** re-read `spec.md`/`design.md` here — `tasks.md` must already carry the task's `Files:` and `Acceptance:` (see the `plan` playbook). Open `spec.md`/`design.md` only if a task's acceptance is ambiguous.

3. **Implement & Validate Sensors:**
   - Write the production code and automated tests required by the task's acceptance criteria.
   - Run `node .harness/cli.mjs check --stage=pre-commit` (and any fast test commands specified in `AGENTS.md`).
   - If any sensor fails, fix the issues until all checks pass 100%.

4. **Persist Handover & Atomic Commit:**
   - Mark the completed task as `- [x]` in `<activeFeatureDir>/tasks.md`.
   - Rewrite `.harness/state/progress.md` containing:
     - Active feature and updated count (`X/Y tasks completed`).
     - Concise summary of changes and modified files.
     - Next unchecked task (`T0X`) or completion notice.
     - Any edge cases or pitfalls discovered during this task (under *Critical Context*).
   - Create an atomic commit:
     `git add . && git commit -m "feat(<slug>): <short description> [<task-id>]"`

5. **Clean Termination:**
   - Confirm that the commit and updated state are saved to disk.
   - Inform the user that they can safely **close and relaunch the CLI** — recommended, because the OTel resource attributes in `.qwen/.env` (refreshed by the pre-commit sensor to point at the next task) only load in a new process; `/clear` alone keeps the previous task's telemetry. Clearing context (`/clear`) remains safe for state, just not for per-task telemetry attribution.
