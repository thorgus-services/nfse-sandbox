# Dependency Injection & SOLID Boundaries

## Purpose
Keep dependencies explicit and pointing inward: core owns the abstractions, adapters implement them, and a single composition root wires everything. No hidden dependencies, no DI frameworks.

## Ports and adapters

- Core defines interfaces as `typing.Protocol` (structural typing); never `ABC` for ports.
- Adapters (store, signature, external integrations) implement core protocols — never the reverse.

```python
# core/ports.py
class NfseRepositoryPort(Protocol):
    def add(self, nfse: Nfse) -> str: ...
    def get_by_chave(self, chave: Chave) -> Nfse | None: ...

# core/store.py
class SqliteNfseRepository:  # satisfies NfseRepositoryPort structurally
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
```

## Composition root

- Exactly one place wires concrete dependencies: the app factory / `__main__` bootstrap.
- Inject via constructor parameters or function arguments; `functools.partial` for simple function injection, handler classes for complex dependency sets.
- Settings come from `config.py` (dataclass) and are passed explicitly — no module-level singletons, no `get_current_*()` locators.
- Never instantiate infrastructure objects outside the composition root.

```python
def create_app(settings: Settings) -> FastAPI:
    repo = SqliteNfseRepository(connect(settings.db_path))
    emitter = EmitirNfseHandler(repo=repo, signer=XmlSigner(settings.certs_dir))
    app = FastAPI()
    app.state.handlers = {"emitir": emitter}
    return app
```

## SOLID essentials (Python idiom)

- **SRP**: functions ≤15 statements, classes ≤5 public methods, one reason to change; compose collaborators instead of accumulating responsibilities. No "Manager"/"Helper" grab-bag classes.
- **OCP**: composition over inheritance; variant behavior via strategy protocols (`TaxStrategy`), not `if/elif` type chains.
- **LSP**: never strengthen preconditions or weaken postconditions in implementations; no `isinstance()` flow control in domain code — polymorphism instead.
- **ISP**: small role-based protocols (`OrderQueryPort` vs `OrderCommandPort`); one implementation may satisfy several; no fat interfaces with methods some clients don't use.
- **DIP**: core owns protocols, adapters implement, root injects (above).

## Testing with DI

- Unit tests use hand-written fakes implementing the ports (`InMemoryNfseRepository`), never `mock.patch` as the primary strategy.
- Integration tests use real adapters (temp SQLite, real certs); contract tests verify every implementation of a protocol honors the same behavior.
- The composition root is tested with different configurations (e.g., `--no-mtls`).

## Anti-Patterns
❌ Service locator, global state, module-level singletons
❌ Concrete infrastructure instantiated inside domain classes
❌ `isinstance()` checks outside the composition root
❌ DI frameworks that obscure the dependency flow
❌ `mock.patch` hiding dependencies instead of explicit fakes
❌ Base classes with empty "not needed" methods; fat interfaces
❌ ABCs where a Protocol suffices