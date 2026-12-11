# Architecture

## Purpose
Enforce the functional-core / hexagonal boundaries of the simulator: pure business logic in `core/`, framework and I/O at the edges, dependencies flowing strictly inward. The canonical layout below is the approved project structure — do not invent alternative layer structures.

## Canonical layout and module purity

```
src/nfse_sandbox/
├── api/          # Boundary: FastAPI routers, pydantic models, cert/actor deps
├── core/         # Business logic + persistence (purity rules below)
├── certs/        # Certificate generation/inspection (cryptography)
├── data/         # Static JSON datasets (municípios, serviços, parametrização)
├── config.py     # Settings dataclass, single configuration source
└── errors.py     # E#### error catalog from the OpenAPI contract
```

| Module | Allowed dependencies |
|---|---|
| `core/rules.py`, `core/ids.py`, `core/codec.py`, `core/nfse.py`, `core/eventos.py` | Pure Python stdlib only. No I/O, no frameworks, no third-party imports. |
| `core/store.py` | The ONLY module that touches `sqlite3`. |
| `core/xsd.py`, `core/signature.py`, `certs/` | The ONLY places `lxml`, `signxml`, `cryptography` may appear. |
| `api/` | FastAPI, pydantic, `core/`. Contains no business rules. |

Dependency flow is strictly unidirectional: `api → core`. `core` never imports `api`, FastAPI, or pydantic. No circular imports between modules or packages.

## Functional core, imperative shell

Core functions must be:
- Pure: no I/O, no mutation of inputs, no `datetime.now()`/random, no global state.
- Small: ≤15 statements, ≤3 parameters (enforced by ruff `PLR0915`/`PLR0913`).
- Named verb + domain object; CQS: queries (`calculate_total`) never mutate, commands (`update_status`) never return computed domain data.
- Free of `try/except`: raise specific domain exceptions and let them propagate.

Shell functions (routers, CLI, store wrappers) must be:
- Thin (≤25 lines): I/O, error translation, logging, retries only.
- The only place `try/except` lives; translate domain exceptions into contract error responses (`E####`).
- Free of business rules — "if premium, apply discount"-style conditionals belong in core.

## Use-case orchestration (service layer)

- Entry points (routers, `__main__`) are thin: parse input → call use case → translate result/errors.
- Use-case/service signatures accept primitives or DTOs, not pydantic models; return IDs, DTOs, or primitives — never domain entities to entry points.
- Services are stateless or hold explicit injected dependencies; they orchestrate (transaction boundary → domain call → persist → emit events), never implement business rules.
- Transaction boundaries wrap store writes; domain events are persisted in the same transaction and processed after commit.

## Ports (when an abstraction is needed)

- Ports are `typing.Protocol` interfaces owned by core; adapters implement them. Never `ABC` for ports, never `IService`/`IHandler` names.
- Primary (driving) ports: `*CommandPort`, `*QueryPort` — tested by calling the port directly.
- Secondary (driven) ports: `*RepositoryPort`, `*GatewayPort`, `*PublisherPort` — tested with fakes (e.g., in-memory store).
- Never use the same port for reading and writing (CQS); adapters never call other adapters directly.

## Commands, queries, and events

- Commands: imperative names (`EmitirNfse`, `CancelarNfse`), modify one aggregate, return only IDs/status, processed synchronously.
- Queries: noun names (`GetNfse`, `ListEventos`), side-effect free, return DTOs/primitives only.
- Domain events (cancelamento, substituição) are immutable `@dataclass(frozen=True)` with validated invariants; carry IDs and deltas, not full entity state.
- This simulator is single-process: no message bus, no Redis, no denormalized read models, no eventual consistency machinery. Events are rows in SQLite, written transactionally.

## Package rules

- No `utils/`, `helpers/`, or `common/` packages with random utilities.
- No package with >20 files without sub-packages; prefer flat namespaces over deep nesting.
- Stable packages (core) must not depend on unstable ones (api, scripts).
- No imports inside functions except for genuinely optional dependencies.

## Anti-Patterns
❌ Business rules in routers or services (fat controllers, transaction scripts)
❌ Anemic domain model (logic drained into services)
❌ `core` importing infrastructure/framework packages, or pydantic models passed into core
❌ Adapters calling adapters directly, bypassing core
❌ Service locator or hidden global dependencies
❌ Commands returning domain data; queries with side effects
❌ Circular dependencies; `utils/` grab-bag packages
❌ Message-bus/CQRS infrastructure not required by the approved specs