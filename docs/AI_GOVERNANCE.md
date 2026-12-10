# AI governance

| Layer | Design and inspection point |
|---|---|
| Identity | Tenant claims, roles, audience validation and identity-dependent service checks |
| Data | Restricted uploads, tenant-scoped queries and reduced model payloads |
| Model | Offline mode and an optional allowed gateway route with structured output validation |
| Policy | Versioned deterministic routing plus optional OPA denial |
| Agent runtime | Bounded workflow and human interrupt, restricted authority and emergency stop |
| Operations | Health and readiness checks, metrics and refusal and settlement evidence |

The fictional approval rules govern activities inside the synthetic ledger. The knowledge base provides contextual citations. A retrieved document or model recommendation has no authority to override the rules. See the [security assessment](SECURITY_ASSESSMENT.md) for evaluated controls and [limitations](LIMITATIONS.md) for service gaps.
