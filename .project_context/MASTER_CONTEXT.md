# Master project context

Custodian AI is an original, synthetic-only accounts payable workbench and AI governance portfolio project. It demonstrates invoice intake, deterministic matching, fraud triage, policy retrieval, LangGraph checkpointed orchestration, independent approval and sandbox financial operations.

The business and checkpoint stores use SQLite by default and can run on PostgreSQL. The offline importer moves both stores in one transaction and preserves pending approvals. A FastAPI process dispatches durable work. Next.js provides the reviewer workbench. OPA checks protected actions when configured. The workflow engine can be explicitly selected, and model calls remain disabled in the verified offline configuration. [Cutover instructions](../docs/DEPLOYMENT.md#postgresql-workflow-and-ledger-state)

Continue at [project state](PROJECT_STATE.md) and [next action](NEXT_ACTION.md). Derive actual results from [test report](../docs/TEST_REPORT.md) and [evaluation report](../docs/EVALUATION_REPORT.md). Preserve the project requirements and explain any substitute components before changing their status.
