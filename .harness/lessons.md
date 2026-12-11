# Lessons Learned & Repository Pitfalls

> Maintained via the `retro` playbook (`.harness/prompts/05-retro.md`). Read before planning or implementing any task. Keep rules concise, actionable, and reusable.

## Architecture & Conventions
- Example: Never import infrastructure/database clients directly inside domain modules.

## Testing & Sensors
- Example: Isolate external HTTP calls in unit tests so `pre-commit` checks finish within seconds.
