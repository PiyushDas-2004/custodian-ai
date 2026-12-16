# Limitations

| Area | Delivery status |
|---|---|
| Core synthetic workflow | See the verified paths in the [test report](TEST_REPORT.md) |
| Application state | SQLite is the default. PostgreSQL supports application state, the sandbox journal and LangGraph checkpoints. Migration requires downtime and an empty target. PostgreSQL writes are serialized to preserve audit and settlement ordering. |
| Optional vector index | PostgreSQL 17.12 with pgvector 1.0.0 passed hosted Docker checks for retrieval, outage handling, and persistence across container replacement. |
| Scaling | The distributed Compose profile supports multiple API replicas and Celery workers on one host with a loopback gateway and one Beat scheduler. HTTP metrics and request limits are per replica. Production throughput, multi-host operation, and automatic broker, database, and gateway failover remain unverified. |
| Enterprise profile | Real Keycloak browser sign-in, tenant isolation, and OPA-gated sandbox approval passed in hosted Docker. The bundled realm is loopback development configuration. |
| Monitoring | Live Prometheus scrape and data from all six provisioned Grafana panels passed in hosted Docker. |
| Live provider | Real LiteLLM requests to local Ollama passed. External providers, commercial model behavior, and production budgets remain outside this verification. |
| Advanced governance | SPIRE, Infisical and OpenMetadata integrations remain outstanding |
| Additional observability | End-to-end Langfuse and OpenTelemetry exports remain outstanding unless confirmed in the [test report](TEST_REPORT.md) |
| Data protection | Use synthetic data only. Production retention, encryption controls and generalized Microsoft Presidio integration remain outstanding |
| Model evaluation | Synthetic scores measure generated fixture behavior. Model generalization, calibration and production drift remain unverified |
| Financial scope | Balances and settlement remain within a fictional sandbox ledger |

See the [final delivery report](FINAL_DELIVERY_REPORT.md) for exact publication and acceptance status.
