# Agentic SDD Harness

A lightweight, deterministic, and **CLI-agnostic** framework for AI-assisted software development using **Spec-Driven Development (SDD)** and externalized Git state.

Runs natively on **Windows, Linux, and macOS (Intel/ARM)** with any coding agent (Qwen Code, Claude Code, Codex CLI, OpenCode, Cursor).

## Why use it?
- **Survives reboots and `/clear`:** Execution state lives in `.harness/state/` and `specs/`, letting you wipe the LLM context window between tasks without losing progress.
- **Deterministic Sensors:** Enforces linting, tests, and state updates via cross-platform Git hooks (`pre-commit` and `pre-push`).
- **Continuous Learning:** Distills mistakes and architectural decisions into `.harness/lessons.md` after every feature.

## Quick Start

1. Copy `.harness/`, `AGENTS.md`, and `specs/` into your repository root.
2. Initialize Git hooks and default state (coding agents read `AGENTS.md` natively):
   ```bash
   node .harness/cli.mjs init
   ```
3. Configure your project's validation commands in `.harness/config.json`:
   ```json
   {
     "enforceStateOnCommit": true,
     "sensors": {
       "pre-commit": ["task lint", "task test-unit"],
       "pre-push": ["task test-tox"]
     }
   }
   ```

## Workflow Triggers

Open your preferred coding CLI and use the short triggers defined in `AGENTS.md`:

1. **`spec <feature description>`** — Creates `specs/<NNN-slug>/spec.md` and pauses for human review.
2. **`design`** *(Optional)* — Generates `specs/<NNN-slug>/design.md` for complex architectural changes.
3. **`plan`** — Breaks the spec (and design, if present) into atomic checkboxes in `specs/<NNN-slug>/tasks.md`.
4. **`next`** — Executes **one** unchecked task, runs `pre-commit` sensors, updates `progress.md`, and creates an atomic commit. *(Safe to run `/clear` or reboot between tasks).*
5. **`status`** — Displays current feature phase and task completion count.
6. **`retro`** — Distills lessons learned into `.harness/lessons.md` and resets active state.
