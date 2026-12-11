# Playbook: 02 - Technical Design (The How - Optional)

Create the architectural blueprint (`design.md`) for the active feature before breaking it into tasks.

Follow these steps in exact order:

1. **Sync Active Feature:**
   - Read `.harness/state/active.json` to get `activeFeatureDir`. If `null`, stop and ask the user to run `spec <idea>` first.
   - Read `<activeFeatureDir>/spec.md`, `AGENTS.md`, `.harness/lessons.md`, and relevant files in `.harness/rules/`.
   - Inspect existing source modules impacted by the spec.

2. **Generate `design.md`:**
   - Create `<activeFeatureDir>/design.md` strictly following `.harness/templates/design.md`.
   - Document architectural decisions, trade-offs, sequence/component diagrams (Mermaid), input/output contracts, error handling, and testing strategy.

3. **Update State:**
   - Set `"phase": "design"` in `.harness/state/active.json`.
   - Update `.harness/state/progress.md` noting that `design.md` is ready for review.

4. **Human Checkpoint (Stop):**
   - Summarize the key architectural decisions and trade-offs in `design.md`.
   - Instruct the user to review and enter **`plan`** when ready to generate tasks.
