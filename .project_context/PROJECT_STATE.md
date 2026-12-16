# Project state

| Area | Current evidence |
|---|---|
| Design | PRD, system design, architecture, implementation plan, threat model and decisions |
| Core | Native LangGraph and FastAPI verify synthetic intake through payment and independent review |
| Verification | 44 backend tests passed, including native OCR and pgvector. Statement coverage reached 88.41% overall and 92.02% for core modules |
| Policy | OPA 1.23.2 passes 10 rules tests and native HTTP integration |
| ML and retrieval | Offline evaluation completed, with results and boundaries recorded |
| Deployment | The default, enterprise, monitoring, PostgreSQL/pgvector and local LiteLLM configurations passed hosted Docker verification. [Gateway run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588) |
| PostgreSQL workflow and ledger | The offline SQLite importer preserved active approvals, the sandbox journal and audit history. Hosted PostgreSQL 17.12 retained the imported records after container replacement. [Cutover run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813139) |
| Distributed workflows | Hosted Docker verified Redis 8.8.6 and two Celery 5.7.0 worker containers, including broker outage, worker loss, and task replay. [Worker recovery run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855436641) |
| Multiple API replicas | Hosted Docker verified two API replicas sharing PostgreSQL, concurrent approval and reversal requests, and gateway operation after one replica stopped. [Multi-replica run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204527) |
| Publication | `v0.4.0` is the latest public release. [GitHub release](https://github.com/PiyushDas-2004/custodian-ai/releases/tag/v0.4.0) |
| Hosted CI | All six workflows passed on the exact release commit, including the Redis and Celery recovery job and all six standard jobs. [Release verification](../docs/TEST_REPORT.md#v040-release-verification) |

See [task tracker](tasks.json) and [delivery report](../docs/FINAL_DELIVERY_REPORT.md) for the latest acceptance status.
