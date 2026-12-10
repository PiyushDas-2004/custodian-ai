# Agent design

| Stage | Main output |
|---|---|
| Supervisor | Workflow routing and progress |
| Document intelligence | Typed invoice fields and extraction evidence |
| Validation | Vendor, purchase order, receipt and totals findings |
| Fraud | Rule-based signals and optional model features |
| Compliance retrieval | Cited policy evidence |
| Risk assessment | Severity, findings and missing evidence |
| Approval routing | Deterministic review or settlement route |
| Payment execution | Authoritative sandbox transaction or denied operation |
| Governance and audit | Decision evidence and hash-linked events |
| Notification | Operational and review messages |

Keep orchestration state serializable. A waiting workflow resumes with the persisted case identity and a decision already authorized by the API. Idempotent effects are required because an interrupted or failed node can run again. Bound the number of stages and keep model retries internal to advisory work. [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
