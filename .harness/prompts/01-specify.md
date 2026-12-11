# Playbook: 01 - Specification (The What)

Transform the user's request into an isolated feature specification under `specs/<NNN-slug>/spec.md` and activate it in the harness state.

Follow these steps in exact order:

1. **Prior Context:**
   - Read `AGENTS.md` and `.harness/lessons.md`.
   - Check existing directories inside `specs/` to determine the next sequential 3-digit prefix (e.g., `001`, `002`).

2. **Create Feature Directory & Spec:**
   - Create `specs/<NNN-slug>/` using a short, descriptive kebab-case slug.
   - Generate `specs/<NNN-slug>/spec.md` strictly following `.harness/templates/spec.md`.
   - Focus strictly on **What** to build (objective, scope, business rules, and acceptance criteria). Avoid deep implementation details here.

3. **Activate State Pointer:**
   - Update `.harness/state/active.json`:
     ```json
     {
       "activeFeatureDir": "specs/<NNN-slug>",
       "phase": "specify"
     }
     ```
   - Update `.harness/state/progress.md` noting that `spec.md` is created and awaiting human review.

4. **Human Checkpoint (Stop):**
   - Present a concise summary of `spec.md`.
   - Inform the user of the two possible next steps:
     - Enter **`design`** if the feature requires architectural modeling (`design.md`).
     - Enter **`plan`** to skip design and break the spec directly into `tasks.md`.
