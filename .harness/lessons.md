# Lessons Learned & Repository Pitfalls

> Maintained via the `retro` playbook (`.harness/prompts/05-retro.md`). Read before planning or implementing any task. Keep rules concise, actionable, and reusable.

## Architecture & Conventions
- Example: Never import infrastructure/database clients directly inside domain modules.
- Official material in `docs/official/` must stay byte-identical: keep `docs/official/** -text` in `.gitattributes` (global `core.autocrlf=input` silently normalizes CRLF in git blobs). Verify with `git show :<path> | cmp - <source>`, not just the working tree.

## Testing & Sensors
- Example: Isolate external HTTP calls in unit tests so `pre-commit` checks finish within seconds.
