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

3. **Create Feature Branch:**
   - `main` is protected on `origin`: never commit or push directly to it.
   - Ensure the working tree is clean and on an up-to-date `main`, then create and switch to the feature branch:
     `git switch -c <type>/<NNN-slug>` (e.g., `feat/001-emissao`, `docs/003-baseline`, `chore/002-setup`).
   - All subsequent commits for this feature land on this branch; merging into `main` happens via a Pull Request.

4. **Activate State Pointer:**
   - Update `.harness/state/active.json`:
     ```json
     {
       "activeFeatureDir": "specs/<NNN-slug>",
       "phase": "specify"
     }
     ```
   - If the user names a milestone (marco) for this feature, add `"milestone": "<slug>"` to `active.json`; otherwise omit it (SDD telemetry defaults to `standalone`).
   - Update `.harness/state/progress.md` noting that `spec.md` is created and awaiting human review.

5. **Human Checkpoint (Stop):**
   - Present a concise summary of `spec.md`.
   - Inform the user of the two possible next steps:
     - Enter **`design`** if the feature requires architectural modeling (`design.md`).
     - Enter **`plan`** to skip design and break the spec directly into `tasks.md`.
