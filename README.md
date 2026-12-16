# Custodian AI

**Governed multi-agent accounts payable for synthetic financial operations.** Custodian AI processes invoices, checks purchase orders and goods receipts, flags fraud signals, cites applicable policies and allows independent reviewers to authorize sandbox settlements.

The workbench is designed around the evidence a finance operator or reviewer needs to verify a case. It links extraction findings, policy version, review decision, balanced journal entries and audit history through the case ID.

![Operations overview showing the processed synthetic cases and sandbox balances](docs/screenshots/operations-overview.png)

[Invoice approval screenshot](docs/screenshots/invoice-approval.png) · [Governance centre screenshot](docs/screenshots/governance-centre.png)

## Quick start

From the repository root, with Docker Compose v2 installed:

```sh
docker compose up --build -d --wait
python scripts/smoke.py
```

Open the [workbench](http://127.0.0.1:3000) and select a synthetic operator session. Seed the sample cases. A clean invoice can be paid automatically. A higher-value invoice pauses for independent review. Switch to a manager session, review the evidence and supply a reason. Inspect the payment, its balanced postings and the audit chain.

[Native Windows, macOS and Linux setup](docs/DEPLOYMENT.md) · [Guided demonstration](docs/DEMO_GUIDE.md) · [Interactive API](http://127.0.0.1:8000/docs)

## Architecture

```mermaid
flowchart LR
  Person --> Workbench[Next.js workbench]
  Workbench --> API[FastAPI]
  API --> Queue[(SQLite or PostgreSQL case and queue state)]
  Queue --> Graph[LangGraph]
  Graph --> Checkpoints[(Checkpoints)]
  Graph --> Evidence[Extraction, matching, fraud and policy citations]
  Graph --> Review[Independent human review]
  Graph --> Gate[Deterministic policy and optional OPA]
  Gate --> Ledger[(Sandbox payment and journal)]
  Ledger --> Audit[(Hash-linked audit)]
```

| Stage | Output |
|---|---|
| Supervisor and intake | Durable case, execution scope and document evidence |
| Validation and fraud triage | Structured checks and risk indicators |
| RAG and routing | Effective-dated citations and a deterministic route |
| Human review | Independent decision with role and reason |
| Payment and reporting | Sandbox settlement, journal, notifications and audit trail |

## Governance and operation

- **Identity and data.** Tenant-scoped bearer sessions, role checks, restricted original-document access and bounded parsing.
- **Model and policy.** Deterministic offline mode, optional allowlisted LiteLLM advisory output, deterministic rules and an optional fail-closed OPA gate.
- **Runtime and operations.** Checkpoints, bounded retries, a tenant emergency stop, Prometheus metrics and provisioned Grafana panels.
- **Financial integrity.** Transactional posting, duplicate settlement protection, controlled reversal and journal reconciliation.

| Configuration | Purpose |
|---|---|
| Core | Synthetic data, offline model, Next.js, FastAPI and local durable state |
| Live | Approved LiteLLM gateway configuration through environment variables |
| Enterprise and monitoring | Optional Keycloak and OPA profile, plus separate Prometheus and Grafana profile |

[Configuration and environment variables](docs/DEPLOYMENT.md) · [Threat model](docs/THREAT_MODEL.md) · [Governance controls](docs/AI_GOVERNANCE.md) · [Integration status](docs/LIMITATIONS.md)

## Measured checks

- 44 backend tests passed with 88.41% statement coverage overall and 92.02% across core database, governance, payments, API and workflow modules.
- Four browser tests passed and the production Next.js build succeeded.
- 10 OPA policy tests passed. The native OPA and API smoke run verified five case branches, a denied unauthorized review, independent approval, reconciliation after reversal and an intact audit chain.
- Offline extraction matched 27 of 27 checked fields. All 18 returned policy citations matched their source clauses across seven queries.
- The native health route handled 250 requests with zero failures and a p95 of 47.25 ms at eight concurrent clients.
- Synthetic logistic regression achieved 0.839 F1 on a vendor-disjoint test set of 836 invoices.

[Testing](docs/TEST_REPORT.md) · [Evaluation protocol](docs/EVALUATION_REPORT.md) · [Benchmark](docs/benchmarks/NATIVE_API.md) · [Delivery report](docs/FINAL_DELIVERY_REPORT.md)

## Project documentation

[Architecture](docs/ARCHITECTURE.md) · [Agent design](docs/AGENT_DESIGN.md) · [Policy retrieval](docs/RAG_PIPELINE.md) · [Database](docs/DATABASE_DESIGN.md) · [Interview guide](docs/RESUME_AND_INTERVIEW_GUIDE.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)

Custodian AI is an original implementation inspired by the publicly described accounts payable governance project. It uses synthetic data and a sandbox journal. [Public project description](https://www.krishnaik.in/project/sss) · [Reference catalogue](https://www.krishnaik.in/projects)
