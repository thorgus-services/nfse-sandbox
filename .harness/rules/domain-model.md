# Domain Model

## Purpose
Model the NFS-e domain (DPS, NFS-e, eventos, chave, inscrições) with immutable, self-validating value objects and behavior-rich entities in pure Python — no external dependencies in domain code.

## Value objects (default choice)

- Always `@dataclass(frozen=True)`; validate invariants in `__post_init__` or a factory method.
- Transformations return new instances (`with_amount`, `add`), never mutate.
- Collections are `tuple`/`frozenset` or defensive copies — never expose mutable lists/dicts.
- Prefer typed structures over primitives: domain concepts (CNPJ/CPF, chave de acesso, Id DPS, Money) get value objects, not raw `str`/`int`/`dict`.

```python
@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self):
        object.__setattr__(self, "amount", self.amount.quantize(Decimal("0.01")))
        if self.amount < 0:
            raise ValueError("Money cannot be negative")
        if len(self.currency) != 3:
            raise ValueError("Currency must be ISO 3-letter code")

    def add(self, other: "Money") -> "Money":
        if self.currency != other.currency:
            raise ValueError("Cannot add different currencies")
        return Money(self.amount + other.amount, self.currency)
```

## Entities and aggregates

- Entities have explicit identity, equality by identity, private attributes, and state changes only through behavior methods (no public setters, no `order.status = "shipped"`).
- Business rules live in domain objects, not in services.
- Exactly one aggregate root per boundary; the root enforces all invariants; external code references only the root; root methods return DTOs or primitives.
- Internal collections stay private; expose copies or immutable views.

```python
class Nfse:  # aggregate root
    def cancelar(self, motivo: str) -> None:
        if self._status != Status.ATIVA:
            raise InvalidNfseState(self._chave, self._status, "cancelar")
        self._status = Status.CANCELADA
        self._record_event(NfseCancelada(chave=self._chave, motivo=motivo))

    def collect_events(self) -> list[DomainEvent]:
        events = self._events.copy()
        self._events.clear()
        return events
```

## Domain exceptions

- Specific and contextual, defined in core, carrying the data needed for the contract error response (`E####` catalog in `errors.py`).

```python
class OutOfStock(DomainException):
    def __init__(self, sku: str):
        self.sku = sku
        super().__init__(f"Out of stock for sku {sku}")
```

- Raise them in core; never catch them there. Translation to HTTP/JSON happens only at the shell (`api/`).

## Boundary rule: pydantic

- Pydantic models exist ONLY at the API boundary (`api/models.py`: Sefin camelCase, ADN PascalCase).
- Convert pydantic → immutable dataclasses immediately after validation; never pass pydantic models into core.
- No `from pydantic import ...` anywhere under `core/`.

## Testing domain code

- Test behavior in business language, not implementation details; 100% testable without infrastructure.
- Cover constructor validation, immutability (attempted mutation fails), and transformations producing new instances.

```python
def test_nfse_nao_pode_cancelar_duas_vezes():
    nfse = NfseFactory.ativa()
    nfse.cancelar("erro")
    with pytest.raises(InvalidNfseState):
        nfse.cancelar("de novo")
```

## Anti-Patterns
❌ Mutable dataclasses (missing `frozen=True`) or mutation of input parameters
❌ Primitive obsession: raw strings for chave/CNPJ, dicts for domain data
❌ Public setters or exposed internal collections (`nfse.eventos.append(...)`)
❌ Mutable default arguments (`def __init__(self, items=[])`)
❌ `.save()`/I/O methods on domain objects; infrastructure imports in domain code
❌ God objects with multiple responsibilities; complex business logic hidden in properties
❌ Pydantic models leaking past the API boundary