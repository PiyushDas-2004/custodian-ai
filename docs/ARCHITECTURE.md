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

## Identity and approval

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

## Governance and payment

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

## Docker services

```mermaid
flowchart LR
  Browser --> Frontend
  Browser --> Backend
  Frontend --> Backend
  Backend --> Data[(Persistent volume)]
  Prometheus -. optional scrape .-> Backend
  Grafana -. optional queries .-> Prometheus
```
