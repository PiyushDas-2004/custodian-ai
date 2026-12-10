# Decision log

| Decision | Reason | Sources |
|---|---|---|
| Financial controls outside model | Deterministic checks and durable evidence are required at settlement | [ADR 001](../docs/adr/001-authority-outside-model.md) |
| Local SQLite default | Reproducible demos and one transactional state boundary | [ADR 002](../docs/adr/002-local-durable-runtime.md) |
| Default offline model | Evaluations should run without credentials or external cost | [Cost analysis](../docs/COST_ANALYSIS.md) |
| Optional OPA | Permit independent policy validation where configured and fail closed on errors | [Policy](../infrastructure/opa/settlement.rego) |
| Local demonstration exposure | Keep passwordless synthetic roles on loopback and configure OIDC for a shared deployment | [Deployment](../docs/DEPLOYMENT.md) |
