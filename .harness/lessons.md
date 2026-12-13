# Lessons Learned & Repository Pitfalls

> Maintained via the `retro` playbook (`.harness/prompts/05-retro.md`). Read before planning or implementing any task. Keep rules concise, actionable, and reusable.

## Architecture & Conventions
- Official material in `docs/official/` must stay byte-identical: keep `docs/official/** -text` in `.gitattributes` (global `core.autocrlf=input` silently normalizes CRLF in git blobs). Verify with `git show :<path> | cmp - <source>`, not just the working tree.
- `PLANO.md` is local-only (gitignored, stripped from history): never commit or push it; public docs reference `specs/`. It dissolves into specs at the end of implementation. Specs and committed docs must be self-contained — never cite `PLANO.md` or its phase numbers.
- No `QWEN.md`/`CLAUDE.md` aliases at root: agents read `AGENTS.md` natively; `cli.mjs init` must not recreate them.
- Embed signed XML by copying the original text (minus the `<?xml …?>` declaration), never by re-serializing with `xml.etree`: reparsing changes prefixes/attribute order and breaks the client's `ds:Signature`.
- In `api/models.py`, a pydantic field named like a module-level `Literal` alias shadows it in the class namespace and crashes at import; annotate with a private alias (`_EventoAdn = TipoEvento`) while keeping the contract casing on the field. Feeding a core `str` DTO into a `Literal` field is a `ty` error — build a plain dict and call `Model.model_validate(...)` instead of `cast`.
- Keep shared version→layout maps as a single source in `ids` (`LEIAUTE_POR_VERSAO`, `MappingProxyType`) and import them from `rules`/`use_cases`/`eventos`/`store` — a review caught 4 duplicate copies of the same map across pure core modules.
- Pure assemblers (e.g. `construir_evento`) check key shape only (`Chave.cabe_no_leiaute`) and never re-verify DV — DV lives upstream in the use case (`_chave_de_rota` → `E1263`, `parse_substituida` → `E0042`); re-checking duplicates work and breaks the documented 'builder only sees form' invariant.

## Git & Workflow
- `main` on `origin` is protected (direct push rejected). Never commit or push to `main`: create the feature branch `<type>/<NNN-slug>` at `spec` time and open a Pull Request against `main` once all feature tasks are verified.
- Each SDD playbook must set its own `phase` in `.harness/state/active.json` (enter at the start, transition at the end). A skipped phase silently misattributes telemetry: `03-plan.md` went `specify`/`design` → `implementation` and never `plan`, the same gap the retro playbook had before `fix/harness-retro-phase-telemetry`.
- `git filter-branch` also deletes rewritten paths from the working tree: restore local-only files from `refs/original/...` BEFORE deleting backup refs and purging objects.
- After a PR is rebase-merged, the old branch's merge-base diverges: cherry-pick follow-up commits onto a fresh branch from updated `origin/main` instead of reusing the old branch.
- A bare `dir/` in `.gitignore` matches at any depth, silently swallowing same-named source/test packages (`certs/` hid `src/nfse_sandbox/certs/` and `tests/integration/certs/`). Anchor generated output dirs with a leading slash (`/certs/`).

## Testing & Sensors
- Register sensors only when their targets exist: pytest on an empty dir exits 5 and blocks hooks. Integration/XSD-example sensors enter in phases 3–6; until then pre-push = `uv run task check`.
- Simulator-contract examples are not test vectors: the 50-digit `chave` in the OpenAPI is well-formed but carries a placeholder (invalid) DV. Derive test vectors from a real exported document (DANFSe) or from the official rule — never from inline contract examples.
- signxml still checks certificate `notBefore`/`notAfter` even when `x509_cert=PEM` skips chain validation: generate long-lived test certs (e.g. 2020–2100) so signature tests pass regardless of the clock.
- `check --stage=pre-commit` reads the **staged index**: `git add` `tasks.md`, `progress.md` and the checked ACs in `spec.md` before running it, or it reports stale state. Only `.harness/`, `specs/` and `AGENTS.md`/`QWEN.md`/`CLAUDE.md` count as harness meta, so a code-only `chore` still needs `progress.md` staged in the same index.
- pytest 9 aborts collection when two test files share a basename in different directories; keep `--import-mode=importlib` in `addopts` for such layouts.
- The import-boundary test compares the exact importer set (`_EXCLUSIVOS`): a new module importing FastAPI/pydantic/sqlite3/lxml/signxml/cryptography outside the table fails by design — update it only together with the architecture decision.
- `ruff check` green ≠ `ruff format` clean (there is no format gate): format touched files and verify with `ruff format --check`; a repo-wide sweep belongs in its own `chore:` commit.
- `execSync` leaks the child's stderr to the parent even inside `try/catch`: expected-failure shell probes in `cli.mjs` (e.g. `git rev-parse --show-toplevel` outside a repo) must pass `stdio: ['ignore','pipe','ignore']`, or handled cases print `fatal:` noise.
- `node:test` temp fixtures (`mkdtempSync`) must register `t.after(() => fs.rmSync(dir, {recursive:true, force:true}))`: the pre-commit sensor runs them on every commit, so uncleaned dirs accumulate in `os.tmpdir()`.
- Cross-layout XSD rejection tests (1.01 × 1.02) must compile via the `core.xsd` resolver and assert on the `attribute 'versao'` message: a raw XSD 1.01 compile already fails on `serie` due to the `TSSerieDPS` literal-anchor defect, unrelated to version.

## Library Integrations
- signxml enveloped signing without importing `lxml`: parse with `XMLSignatureProcessor().get_root(xml)` (preserves the default namespace) and serialize via `elemento.getroottree().write(BytesIO)`; do not use the private `_tostring`.
- PEM/base64 blobs pulled out of signed XML (e.g. `ds:X509Certificate`) carry line breaks: strip whitespace before `base64.b64decode(..., validate=True)`.
- FastAPI sync handlers run in Starlette's threadpool: SQLite connections opened at startup need `check_same_thread=False` (`store.conectar(..., mesma_thread=False)`).
- uvicorn 0.56 does not publish the mTLS client cert in the ASGI scope; a custom `H11Protocol` must add `scope["client_cert"]` (see `tls.py`), or every mTLS call answers `E1209`/`E2210` despite a successful handshake.
- FastAPI path params arrive as `str`; pydantic `Literal[int]` compares by value and does not coerce, so numeric path params need an `int` annotation or an explicit validator.

## Official Source Material
- XSD packages can reindent files between versions (v1.02 switched `tiposComplexos` spaces→tabs): diff by normalized indentation or per-type content, never raw `diff -u`, which prints the whole file.
- Official download filenames are inconsistent (Anexo I uses `_`, Anexo II uses `-`). Copy the URL basename verbatim to preserve provenance; do not normalize or rename.
- A rule may be *named* in multiple official sources yet still lack its algorithm (e.g., "módulo 11" without weights/clamp/alphanumeric mapping). When only the name is given, record it as "named but unspecified" — never infer the rest.

## Domain Rules & Baseline
- A tiny XSD enumeration is often a field-type restriction, not the domain catalog (5 `codEvento` codes vs the 16-event `choice`). Confirm which element a simpleType binds to before treating it as "the" enumeration.
- An identifier's shape may not identify its layout version (a 1.02 numeric-only key satisfies the 1.01 regex). Treat layout version as explicit input to parsing, never infer it from the string.
- Persist the layout version as `str`, not the `Leiaute` enum, to preserve the literal `1.00`; reconstruct value objects from the persisted version column, never from the shape of the stored string.
- The OpenAPI `E####` catalogue covers only some operations: statuses the contract declares without a code must use `MotivoSemCodigo` with the official text — never forge an `E####`.
- Identity strategies that infer the actor from the payload need a fallback for bodyless routes (e.g. the configured emitter in `--no-mtls`), or GET/HEAD always answers 401/403.
- A layout that is validated but not generated (1.02) must be rejected explicitly with a descriptive 400 and no forged code, and contract descriptions must state the generated layout (1.01).
- In the mounted app a `subst` DPS does **not** auto-generate the `105102` cancellation-by-substitution event: `EmitirNfse._conferir_substituicao` returns `None` unless `Operacao.autor_evento_fiscal` is set, and the composition root (`app.py::_operacao`) never passes it (`Settings` has no field). Exercise `105102` by sending a signed `pedRegEvento`; wiring the author is its own cycle — never patch core in a generator/script task.
- An alphanumeric 1.02 key regex also matches the numeric 1.01 form, so route-key parsing must test the numeric/strict (1.01) branch first — regex overlap does not disambiguate, and branch order is what preserves original 1.01 semantics.

## Documentation
- The served operation surface includes explicit non-GET/POST methods (`HEAD /SefinNacional/dps/{id}` via `@router.head`, declared in the official Sefin swagger): count from the OpenAPI/route table, not a hand-written POST/GET list, or you undercount (13 → 14).
- Signed request fixtures replay on a fresh instance: the simulator verifies the XML signature against the signer's certificate embedded in `ds:X509Certificate` (no chain/validity check), so the generator's ephemeral key is irrelevant. Document them as replayable, not as non-replayable snapshots.