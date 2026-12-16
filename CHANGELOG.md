# Changelog

## 0.4.0

- Add the optional `distributed` Compose profile with Redis, Celery Beat, and scalable Celery workers backed by PostgreSQL.
- Lock workflow execution per invoice in PostgreSQL so a redelivered task checks the current state before it can advance a case.
- Verify recovery before and after payment commit, approval during a broker outage, and ledger integrity after replay.

See the [deployment runbook](docs/DEPLOYMENT.md#distributed-redis-and-celery-workers), [executed tests](docs/TEST_REPORT.md#redis-and-celery-workflow-processing), and [limitations](docs/LIMITATIONS.md).

## 0.3.0

- Add PostgreSQL for application state, approvals, the sandbox ledger, audit history, and LangGraph checkpoints. SQLite remains the default.
- Add an offline SQLite importer that copies both state stores in one transaction and preserves in-flight approvals, audit hashes, and existing settlement records.
- Add a PostgreSQL Compose profile and a hosted migration test that checks approval resumption, rollback, and persistence after database container replacement.

See the [migration runbook](docs/DEPLOYMENT.md#postgresql-workflow-and-ledger-state), [executed tests](docs/TEST_REPORT.md#postgresql-workflow-and-ledger-state), and [limitations](docs/LIMITATIONS.md).

## 0.2.0

- Display recorded decisions and reasons in the invoice workbench for the submitter and authorized reviewers or auditors. Show review actions based on the current route and role, and add a filter for reversed invoices.
- Add Keycloak browser sign-in and verify tenant isolation and OPA-gated approval. Provision the Prometheus datasource and Grafana operations dashboard in Compose.
- Verify PostgreSQL/pgvector policy indexing, restricted retrieval, and recovery after container replacement.
- Add opt-in JSON Schema constraints for advisory responses, verified through a live LiteLLM proxy with local Ollama inference and controlled fallbacks.
- Remove the affected `orjson` dependency by adopting the upstream LangGraph and LangSmith security updates. [LangChain advisory](https://trust.langchain.com/)

See the [test report](docs/TEST_REPORT.md) and [limitations](docs/LIMITATIONS.md).

## 0.1.0

Initial synthetic accounts payable release with invoice processing, independent approvals, a sandbox ledger, and an audit trail. [GitHub release](https://github.com/PiyushDas-2004/custodian-ai/releases/tag/v0.1.0)
