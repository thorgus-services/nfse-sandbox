# Project Rules & Domain Standards

Detailed, topic-scoped guides loaded progressively: `AGENTS.md` carries the short inviolable rules plus pointers; agents open a file here only when the task touches its topic.

## Current guides

| File | Topic |
|---|---|
| `architecture.md` | Layout, layer boundaries, functional core/shell, ports, commands/queries/events |
| `domain-model.md` | Entities, value objects, aggregates, domain exceptions, pydantic boundary |
| `dependency-injection.md` | Composition root, protocols/adapters, SOLID boundaries, fakes |
| `testing.md` | TDD, test pyramid, fakes vs mocks, verification anchors |
| `toolchain.md` | uv, ruff, ty, pytest, taskipy, sensor wiring |

## Adding a new rule module

1. One file per topic (e.g., `api-design.md`, `database.md`) — not one file per principle. Check the existing guides first; extend them instead of duplicating.
2. Keep it self-contained: Purpose → Guidelines (with short GOOD/BAD examples) → Anti-Patterns.
3. Add a pointer row to the table in `AGENTS.md` ("Read when" column) — an unreferenced file here is invisible to agents.
4. If a rule is machine-checkable (imports, size, complexity, typing, boundaries), encode it in linter config or a harness sensor instead of prose (see `toolchain.md`).
5. Never contradict the approved specs (`specs/`) or another guide; if a decision changes, update every affected file in the same commit.