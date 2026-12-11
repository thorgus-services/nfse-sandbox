# Lessons Learned & Repository Pitfalls

> Maintained via the `retro` playbook (`.harness/prompts/05-retro.md`). Read before planning or implementing any task. Keep rules concise, actionable, and reusable.

## Architecture & Conventions
- Official material in `docs/official/` must stay byte-identical: keep `docs/official/** -text` in `.gitattributes` (global `core.autocrlf=input` silently normalizes CRLF in git blobs). Verify with `git show :<path> | cmp - <source>`, not just the working tree.
- `PLANO.md` is local-only (gitignored, stripped from history): never commit or push it; public docs reference `specs/`. It dissolves into specs at the end of implementation.
- No `QWEN.md`/`CLAUDE.md` aliases at root: agents read `AGENTS.md` natively; `cli.mjs init` must not recreate them.

## Git & Workflow
- `main` on `origin` is protected (direct push rejected). Never commit or push to `main`: create the feature branch `<type>/<NNN-slug>` at `spec` time and open a Pull Request against `main` once all feature tasks are verified.
- `git filter-branch` also deletes rewritten paths from the working tree: restore local-only files from `refs/original/...` BEFORE deleting backup refs and purging objects.
- After a PR is rebase-merged, the old branch's merge-base diverges: cherry-pick follow-up commits onto a fresh branch from updated `origin/main` instead of reusing the old branch.
- A bare `dir/` in `.gitignore` matches at any depth, silently swallowing same-named source/test packages (`certs/` hid `src/nfse_sandbox/certs/` and `tests/integration/certs/`). Anchor generated output dirs with a leading slash (`/certs/`).

## Testing & Sensors
- Register sensors only when their targets exist: pytest on an empty dir exits 5 and blocks hooks. Integration/XSD-example sensors enter in phases 3–6; until then pre-push = `uv run task check`.
- Simulator-contract examples are not test vectors: the 50-digit `chave` in the OpenAPI is well-formed but carries a placeholder (invalid) DV. Derive test vectors from a real exported document (DANFSe) or from the official rule — never from inline contract examples.
- signxml still checks certificate `notBefore`/`notAfter` even when `x509_cert=PEM` skips chain validation: generate long-lived test certs (e.g. 2020–2100) so signature tests pass regardless of the clock.

## Library Integrations
- signxml enveloped signing without importing `lxml`: parse with `XMLSignatureProcessor().get_root(xml)` (preserves the default namespace) and serialize via `elemento.getroottree().write(BytesIO)`; do not use the private `_tostring`.
- PEM/base64 blobs pulled out of signed XML (e.g. `ds:X509Certificate`) carry line breaks: strip whitespace before `base64.b64decode(..., validate=True)`.

## Official Source Material
- XSD packages can reindent files between versions (v1.02 switched `tiposComplexos` spaces→tabs): diff by normalized indentation or per-type content, never raw `diff -u`, which prints the whole file.
- Official download filenames are inconsistent (Anexo I uses `_`, Anexo II uses `-`). Copy the URL basename verbatim to preserve provenance; do not normalize or rename.
- A rule may be *named* in multiple official sources yet still lack its algorithm (e.g., "módulo 11" without weights/clamp/alphanumeric mapping). When only the name is given, record it as "named but unspecified" — never infer the rest.

## Domain Rules & Baseline
- A tiny XSD enumeration is often a field-type restriction, not the domain catalog (5 `codEvento` codes vs the 16-event `choice`). Confirm which element a simpleType binds to before treating it as "the" enumeration.
- An identifier's shape may not identify its layout version (a 1.02 numeric-only key satisfies the 1.01 regex). Treat layout version as explicit input to parsing, never infer it from the string.
- Persist the layout version as `str`, not the `Leiaute` enum, to preserve the literal `1.00`; reconstruct value objects from the persisted version column, never from the shape of the stored string.