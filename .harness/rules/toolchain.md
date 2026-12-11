# Python Toolchain

## Purpose
One deterministic toolchain for every machine and CI: **uv** (deps/run), **ruff** (format/lint), **ty** (types), **pytest** (tests), **taskipy** (task runner). Rules that a machine can check live in tool config and harness sensors — not in prose, not in the agent's context.

## Dependency management — uv

- Python 3.12 pinned via `.python-version`; `uv.lock` committed for deterministic builds.
- `uv add` / `uv add --dev` / `uv sync` / `uv run` — never `pip`, `python -m venv`, or manual installs.
- Precise version constraints; runtime vs dev dependencies separated (`pytest`, `httpx`, `ruff`, `ty`, `taskipy` are dev).

## Formatting and lint — ruff

Config in `pyproject.toml` (`[tool.ruff]`), created in phase-1 setup:

```toml
[tool.ruff]
line-length = 88

[tool.ruff.lint]
select = ["E", "F", "I", "B", "C4", "T20", "C90", "PLR0913", "PLR0915"]
ignore = ["E501"]

[tool.ruff.lint.mccabe]
max-complexity = 10

[tool.ruff.lint.pylint]
max-args = 3
max-statements = 15

[tool.ruff.lint.per-file-ignores]
"__init__.py" = ["F401"]
"tests/**" = ["PLR0913", "PLR0915"]
```

- Double quotes; consistent import order; no unused imports/variables; no `print` (use logging).
- No imports inside functions except optional dependencies.

## Type checking — ty

- `uv run ty check src tests scripts` must be clean before reporting any task done.
- Strictest expectations on `core/`; relaxations for tests configured in `pyproject.toml` (`[tool.ty]`), never ad-hoc.
- Type-ignore comments only with a justification.

## Tests — pytest

- `tests/` mirrors `src/` layout; markers `unit`, `integration`, `slow`; `--strict-markers`.
- Coverage ≥80% on core; no `sleep()`, no network in unit tests.

## Task runner — taskipy

Tasks in `pyproject.toml` (`[tool.taskipy.tasks]`), run with `uv run task <name>`:

| Task | Command |
|---|---|
| `lint` | `ruff check src tests scripts` |
| `format` | `ruff format src tests scripts` |
| `typecheck` | `ty check src tests scripts` |
| `test` | `pytest -m "not slow"` |
| `check` | `task lint && task typecheck && task test` |

Wire these into `.harness/config.json` sensors during phase-1 setup:
- `pre-commit`: `uv run task lint`, `uv run task typecheck`, fast unit tests.
- `pre-push`: `uv run task check` + integration suite + example/XSD verification.

## Deterministic rules → sensors (not prose)

| Rule | Sensor |
|---|---|
| Import order, unused imports/vars | ruff `I`, `F` |
| No prints | ruff `T20` |
| Mutable default args, bugbears | ruff `B` |
| Function ≤15 statements, ≤3 args | ruff `PLR0915`, `PLR0913` |
| Cyclomatic complexity ≤10 | ruff `C901` |
| Typing | `ty check` |
| `core/` purity, no infra imports outside allowed modules | import-boundary test in the unit suite |
| Coverage ≥80% core | pytest-cov |

## Anti-Patterns
❌ pip/venv/manual installs outside the uv workflow; unversioned dependencies
❌ Poetry, tox, mypy, or other parallel toolchains (this project standardized on the above)
❌ Type ignores without justification; hardcoded configuration values in source
❌ Different formatting rules between machines; bypassing sensors (`--no-verify`)
❌ Re-stating lintable rules as prose in AGENTS.md instead of encoding them in config