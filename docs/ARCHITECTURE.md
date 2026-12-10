# Architecture

The diagrams describe the core design and intended integration boundaries. See [deployment](DEPLOYMENT.md) and [limitations](LIMITATIONS.md) for current service availability.

## System

```mermaid
flowchart LR
  User --> Dashboard
  Dashboard --> API[FastAPI]
  API --> DB[(Business state)]
  API --> Queue[Durable invoice queue]
  Queue --> Graph[Workflow]
  Graph --> DB
  Graph --> Policy[Governance rules]
  Graph --> Ledger[(Sandbox ledger)]
  Graph --> Evidence[(Audit and notifications)]
  API --> Metrics[Operational metrics]
```

## Components

```mermaid
flowchart TD
  API --> Identity
  API --> DocumentService
  API --> ReviewService
  API --> Reporting
  DocumentService --> Extract
  ReviewService --> Workflow
  Workflow --> Evaluate[Validation, fraud, and policy]
  Workflow --> Authorization
  Authorization --> Journal
  Reporting --> Audit
```

## Agent stages

```mermaid
flowchart TD
  Supervisor --> Extract
  Extract --> Validate
  Validate --> Fraud
  Fraud --> PolicyRetrieval
  PolicyRetrieval --> Risk
  Risk --> Route
  Route -->|review| Human
  Route -->|eligible| Authorize
  Human -->|approved| Authorize
  Route -->|blocked| Audit
  Human -->|rejected| Audit
  Authorize --> Audit
  Audit --> Notify
```

## Data relationships

Tenant is a logical identity scope stored on business rows.

```mermaid
erDiagram
  TENANT ||--o{ CASE : owns
  VENDOR ||--o{ CASE : supplies
  CASE ||--o{ WORKFLOW_EVENT : records
  CASE ||--o{ REVIEW : receives
  CASE ||--o{ PAYMENT : settles
  PAYMENT ||--|{ JOURNAL_ENTRY : posts
  TENANT ||--o{ AUDIT_EVENT : records
```

## Identity

```mermaid
sequenceDiagram
  participant R as Requester
  participant K as OIDC issuer
  participant A as API
  participant D as Tenant-scoped persistence
  R->>K: Obtain an access token for the API audience
  K-->>R: Signed token with role and tenant claims
  R->>A: Call route with Bearer token
  A->>K: Resolve signing key from configured JWKS
  A->>A: Validate issuer, audience, timing, signature and claims
  A->>D: Query using verified tenant and permitted role
  D-->>A: Scoped result
  A-->>R: Response
```

## Independent approval

```mermaid
sequenceDiagram
  participant R as Reviewer
  participant A as API
  participant S as Tenant store
  participant W as Worker
  R->>A: Authenticated review with reason
  A->>A: Verify identity and required role
  A->>S: Scope by tenant and compare submitter
  A->>S: Persist decision and queue transition
  A-->>R: Accepted decision
  W->>S: Load durable decision and checkpoint
  W->>W: Resume workflow and recheck policy
```

## Governance enforcement

```mermaid
flowchart TD
  Request --> Identity{Authorized identity?}
  Identity -->|yes| Evidence{Current evidence and policy allow?}
  Evidence -->|yes| Pause{Operations enabled?}
  Pause -->|yes| Transaction[Start settlement transaction]
  Transaction --> Unique{Settlement absent?}
  Unique -->|yes| Journal[Write payment, journal, status, audit]
  Unique -->|no| Existing[Return stored result or conflict]
  Identity -->|no| Block
  Evidence -->|no| Block
  Pause -->|no| Block
```

## Sandbox posting

```mermaid
sequenceDiagram
  participant G as Sandbox payment node
  participant P as Policy gate
  participant S as Transactional store
  G->>S: Open transaction and load case and settlement state
  G->>P: Check current route, amount, approval and service identity
  P-->>G: Permit or deny
  G->>S: Register original payment and matched receipt
  G->>S: Debit accounts payable and credit sandbox cash
  G->>S: Update case and append hash-linked audit event
  S-->>G: Commit one consistent result
```

## Docker services

```mermaid
flowchart LR
  Browser --> Frontend
  Browser --> Backend
  Frontend --> Backend
  Backend --> Data[(Persistent volume)]
  Backend -. optional policy decision .-> OPA
  Backend -. optional signing keys .-> Keycloak
  Backend -. optional vector ranking .-> PostgreSQL
  Prometheus -. optional scrape .-> Backend
  Grafana -. optional queries .-> Prometheus
```
