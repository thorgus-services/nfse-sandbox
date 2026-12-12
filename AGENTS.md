# AGENTS.md

## Project overview
- Deterministic AI development harness using Spec-Driven Development (SDD) and externalized Git state.
- Active feature pointer lives in `.harness/state/active.json`.
- Current execution handover lives in `.harness/state/progress.md`.
- Feature specifications, optional designs, and task checklists live in `specs/<NNN-slug>/`.
- Distilled architectural lessons and historical pitfalls live in `.harness/lessons.md`.

## Quick triggers (Workflow shortcuts)
When the user enters one of the keywords below (alone or with context), execute the matching playbook immediately without asking for confirmation:
- `status`: Run `node .harness/cli.mjs status` or read `.harness/state/active.json` and `.harness/state/progress.md`, then summarize current phase, task progress, and next step in up to 4 lines.
- `spec <idea>`: Read and follow `.harness/prompts/01-specify.md` to create `specs/<NNN-slug>/spec.md`.
- `design`: Read and follow `.harness/prompts/02-design.md` to create `specs/<NNN-slug>/design.md` (optional architectural step).
- `plan`: Read and follow `.harness/prompts/03-plan.md` to generate `specs/<NNN-slug>/tasks.md`.
- `next`: Read and follow `.harness/prompts/04-next.md` (sync state, execute **only 1** unchecked task, run sensors, update state, and commit).
- `retro`: Read and follow `.harness/prompts/05-retro.md` (distill lessons into `.harness/lessons.md` and reset active state).

## Dev environment tips
- Initialize git hooks and state files across Windows, Linux, and macOS (Intel/ARM) with `node .harness/cli.mjs init` (coding agents read `AGENTS.md` natively; no alias files needed).
- Always read `.harness/lessons.md` before planning or modifying code to avoid repeating past mistakes.
- Read heavy/binary files by targeted range, never whole: never load `uv.lock` or `docs/official/**` PDFs/XLSX into context; open PDFs/XLSX by page/range and search with narrow patterns. `.rgignore` already keeps binaries and `uv.lock` out of code search.
- Keep context clean: complete only one task (`- [ ]`) from `tasks.md` per `next` cycle so the session can be safely cleared (`/clear`) or restarted.

## Code style guidelines
Inviolable rules (details and examples live in `.harness/rules/` — load only the file matching your task):
- Layout: `api/` is the boundary, `core/` holds business logic; dependencies flow `api → core`, never the reverse, no circular imports (canonical tree in `.harness/rules/architecture.md`).
- Pure core modules (`rules`, `ids`, `codec`, `nfse`, `eventos`) use stdlib only: no I/O, frameworks, input mutation, clocks/random, or global state.
- `sqlite3` only in `core/store.py`; `lxml`/`signxml`/`cryptography` only in `core/xsd.py`, `core/signature.py`, `certs/`.
- Pydantic only at the API boundary (`api/models.py`); convert to frozen dataclasses immediately; never pass pydantic into core.
- Domain dataclasses are immutable (`frozen=True`) and validate invariants at construction; no mutable collections exposed.
- Business rules live in domain objects/core functions — never in routers or services (no anemic model, no fat controllers).
- Explicit dependency injection from a single composition root; ports are `typing.Protocol` owned by core; no service locator or global state.
- CQS: commands use imperative names and return IDs/status; queries use noun names, are side-effect free, and return DTOs.
- Domain exceptions are specific and contextual (mapped to the `E####` catalog); raised in core, translated to responses only at the shell.
- No `utils/`/`helpers/`/`common` grab-bag packages; no imports inside functions except optional dependencies.
- Every behavior change ships with tests; use fakes for external dependencies, never mock core logic.
- Toolchain: uv + ruff + ty + pytest + taskipy. Deterministic style rules live in linter config and sensors, not prose; never bypass sensors.

Detailed guides — read on demand, only when the task touches the topic:
| Topic | File | Read when |
|---|---|---|
| Architecture | `.harness/rules/architecture.md` | Changing layout, layers, ports, entry points, use cases, or events |
| Domain model | `.harness/rules/domain-model.md` | Creating/modifying entities, value objects, aggregates, domain exceptions |
| Dependency injection | `.harness/rules/dependency-injection.md` | Wiring adapters, composition root, new ports, SOLID boundary questions |
| Testing | `.harness/rules/testing.md` | Writing or reviewing any test, refactoring safely |
| Toolchain | `.harness/rules/toolchain.md` | Dependencies, tool config, sensors, task runner, CI |

## Testing & sensor instructions
- Pre-commit sensor: Run `node .harness/cli.mjs check --stage=pre-commit` to validate fast checks (linting, unit tests) and harness state synchronization.
- Pre-push sensor: Run `node .harness/cli.mjs check --stage=pre-push` to execute full verification suites (type-checking, integration matrix, build) before pushing.
- Never bypass git hooks (`--no-verify` is strictly forbidden).
- Add or update automated tests for every behavior changed in the active task.

## Commit & PR instructions
- Commit format: `<type>(<scope>): <short description> [<task-id>]` (e.g., `feat(auth): add token validation [T02]`).
- `main` is a protected branch: never commit or push directly to it. Develop on a feature branch (`git switch -c <type>/<NNN-slug>`) and merge via a Pull Request against `main`.
- Before opening a Pull Request:
  1. Ensure all checkboxes in `specs/<NNN-slug>/tasks.md` are marked `- [x]`.
  2. Run `node .harness/cli.mjs check --stage=pre-push` and verify zero errors.
  3. Generate the PR description summarizing: **Objective** (from `spec.md`), **Completed Tasks** (from `tasks.md`), **Verification Evidence**, and **Known Risks**.
