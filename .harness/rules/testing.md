# Testing Strategy

## Purpose
TDD with a fast, deterministic test pyramid: most tests hit the pure core with zero setup; adapters are tested at the boundaries; full workflows are covered sparingly.

## TDD cycle (mandatory)

1. **Red**: write a failing acceptance test against the primary port/use case.
2. **Green**: minimal implementation to pass — no refactoring yet.
3. **Refactor**: improve structure with tests green.

Never write implementation before tests "to explore the problem"; never merge `# TODO: write test`.

## Test pyramid

| Level | Share | Scope | Rules |
|---|---|---|---|
| Unit | ≥70% | Pure core only | No mocks, no setup, <100ms each. Name: `test_<function>_<scenario>_<expectation>`. |
| Integration | ≤25% | Core + adapter | Real adapters (temp SQLite, real certs) or fakes — never mock domain logic. FastAPI via `httpx`/TestClient, no live servers. |
| End-to-end | ≤5% | Critical workflows | Emissão → consulta → evento → ADN; production-like environment. |

- Acceptance tests call primary ports/use cases directly, bypassing HTTP/CLI.
- Unit tests use hand-written fakes for driven ports (`InMemoryNfseRepository`); max 2 test doubles per test.
- Contract tests for every polymorphic implementation of a port.
- Test behavior in business language, not implementation details; cover edge cases and error paths, never happy-path only.

```python
def test_emitir_com_tpAmb_producao_rejeita_E0006():
    handler = EmitirNfseHandler(repo=InMemoryNfseRepository(), signer=FakeSigner())
    with pytest.raises(TpAmbInvalido) as exc:
        handler(dps_com_tpAmb(1))
    assert exc.value.codigo == "E0006"
```

## Project verification anchors (from the OpenAPI contract)

- Every contract error code (`E####`) implemented has a test proving it fires.
- `tpAmb=1` rejected with `E0006`; all responses carry `tipoAmbiente=2`.
- Generated examples (`examples/dps`, `examples/nfse`) validate against the official XSDs.
- Actor extraction from client certificate covered (E1209/E0718/E2243/E2245).

## Refactoring safety

- No refactoring on critical paths with <80% branch coverage or without characterization tests for legacy behavior.
- Each PR improves at least one of: shorter function, better name, extracted pure function, polymorphism replacing `if/else` chain, data clump → value object, new edge-case test, lower complexity.

## Anti-Patterns
❌ Mocking core logic (`mock.patch("core.calculate_total")`)
❌ `time.sleep()`, global state, or order-dependent tests
❌ Tests without assertions; checking implementation details instead of behavior
❌ Acceptance tests that start/stop HTTP servers
❌ Happy-path-only coverage; merged TODO tests
❌ Slow unit tests touching network/database (keep pre-commit sensors fast)