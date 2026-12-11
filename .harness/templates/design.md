# Technical Design: <Feature Name>

> Optional artifact created after `spec.md` approval for features with structural or architectural complexity.

## 1. Architectural Decisions
- **Chosen Approach:** <e.g., Strategy pattern / Event-driven worker / New REST resource>
- **Trade-offs:** <why this approach was selected over alternatives>

## 2. Component & Sequence Flow
```mermaid
sequenceDiagram
    participant Client
    participant Service
    Client->>Service: Request
    Service-->>Client: Response
```

## 3. Data Contracts & Error Handling
- **Inputs / Outputs:** `<payloads, DTOs, database schemas>`
- **Edge Cases & Fallbacks:** `<timeouts, idempotency, retries>`

## 4. Testing Strategy
- **Unit Tests:** `<isolated logic and mocked boundaries>`
- **Integration / Contract Tests:** `<end-to-end flows>`
