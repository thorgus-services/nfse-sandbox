# Lessons Learned & Repository Pitfalls

> Maintained via the `retro` playbook (`.harness/prompts/05-retro.md`). Read before planning or implementing any task. Keep rules concise, actionable, and reusable.

## Architecture & Conventions
- Official material in `docs/official/` must stay byte-identical: keep `docs/official/** -text` in `.gitattributes` (global `core.autocrlf=input` silently normalizes CRLF in git blobs). Verify with `git show :<path> | cmp - <source>`, not just the working tree.
- `PLANO.md` is local-only (gitignored, stripped from history): never commit or push it; public docs reference `specs/`. It dissolves into specs at the end of implementation.
- No `QWEN.md`/`CLAUDE.md` aliases at root: agents read `AGENTS.md` natively; `cli.mjs init` must not recreate them.

## Git & Workflow
- `git filter-branch` also deletes rewritten paths from the working tree: restore local-only files from `refs/original/...` BEFORE deleting backup refs and purging objects.
- After a PR is rebase-merged, the old branch's merge-base diverges: cherry-pick follow-up commits onto a fresh branch from updated `origin/main` instead of reusing the old branch.

## Testing & Sensors
- Register sensors only when their targets exist: pytest on an empty dir exits 5 and blocks hooks. Integration/XSD-example sensors enter in phases 3–6; until then pre-push = `uv run task check`.