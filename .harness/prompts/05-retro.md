# Playbook: 05 - Retrospective & Feature Closure

Audit the completed feature cycle, distill reusable lessons into `.harness/lessons.md`, and reset the active harness state.

Follow these steps in exact order:

1. **Full Cycle Audit:**
   - **Enter the retro phase first:** set `"phase": "retro"` in `.harness/state/active.json`, keeping `activeFeatureDir` unchanged. This attributes the retro work to `sdd.phase=retro` / `sdd.feature=<slug>` per the telemetry matrix (both `cli.mjs` and the ai-observer proxy map `retro→retro`); without it the retro stays `execution` and then jumps to `ad-hoc` on reset, never `retro`. The reset to `idle` in step 3 is the closure boundary that ends the feature (telemetry then goes `ad-hoc`/`none`).
   - Read `.harness/state/active.json` to locate `activeFeatureDir`.
   - Read `<activeFeatureDir>/spec.md`, `design.md` (if present), `tasks.md`, `.harness/state/progress.md`, and the feature's `git log`.
   - Identify sensor failures encountered during development, human review adjustments, and notes under *Critical Context* in `progress.md`.

2. **Distill Rules into `.harness/lessons.md`:**
   - Read `.harness/lessons.md`.
   - Append only short, actionable, and reusable rules (1–2 lines each) that prevent future agents from repeating mistakes. Exclude trivial details specific only to this feature.

3. **Reset Active State:**
   - Reset `.harness/state/active.json` to:
     ```json
     {
       "activeFeatureDir": null,
       "phase": "idle"
     }
     ```
   - Reset `.harness/state/progress.md` using the clean template from `.harness/templates/progress.md`.
   - *(Keep `specs/<NNN-slug>/` committed in the repository as living documentation and delivery history).*

4. **Final Commit & Summary:**
   - Commit the closure: `git add . && git commit -m "chore(harness): complete retro for <slug> and update lessons"`.
   - List the new rules added to `.harness/lessons.md` and confirm the harness is idle and ready for the next `spec`.
