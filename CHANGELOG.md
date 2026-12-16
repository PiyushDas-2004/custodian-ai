# Changelog

## 0.2.0

- Display recorded decisions and reasons in the invoice workbench for the submitter and authorized reviewers or auditors. Show review actions based on the current route and role, and add a filter for reversed invoices.
- Add Keycloak browser sign-in and verify tenant isolation and OPA-gated approval. Provision the Prometheus datasource and Grafana operations dashboard in Compose.
- Verify PostgreSQL/pgvector policy indexing, restricted retrieval, and recovery after container replacement.
- Add opt-in JSON Schema constraints for advisory responses, verified through a live LiteLLM proxy with local Ollama inference and controlled fallbacks.
- Remove the affected `orjson` dependency by adopting the upstream LangGraph and LangSmith security updates. [LangChain advisory](https://trust.langchain.com/)

See the [test report](docs/TEST_REPORT.md) and [limitations](docs/LIMITATIONS.md).

## 0.1.0

Initial synthetic accounts payable release with invoice processing, independent approvals, a sandbox ledger, and an audit trail. [GitHub release](https://github.com/PiyushDas-2004/custodian-ai/releases/tag/v0.1.0)
