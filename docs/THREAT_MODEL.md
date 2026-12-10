# Threat model

## Assets and trust boundaries

Protected assets include original documents, identity claims, policy decisions, journal records, audit records, tenant metadata and provider credentials. Separate the browser, API, work queue, parser, retrieval sources, model gateway and sandbox ledger. Treat invoices and policy text as untrusted, and authenticate callers using resource-scoped checks. [NIST Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final)

| Threat | Design control | Residual risk |
|---|---|---|
| A user accesses another tenant's object | Derive tenant scope from verified identity and apply it inside persistence queries | Shared process and operator access |
| An invoice attempts to invoke a privileged tool | Keep tools outside document interpretation and authorize payment independently | A model can still produce misleading advisory text |
| Malformed or oversized uploads exhaust resources | Restrict content size and supported formats and bound extraction | Native parsers remain a resource and patching concern |
| Duplicate job or concurrent approval posts twice | Database uniqueness and a transaction around payment, journal and state | Deployment-specific locking and retry behavior need tests |
| An operator approves their own elevated case | Compare durable submitter and reviewer identities | Colluding human actors |
| A stale policy or unavailable engine authorizes settlement | Re-evaluate current policy at the protected boundary and fail closed | Configuration errors and policy omissions |
| Someone rewrites financial history | Audit hash verification and transactional ledger evidence | A privileged writer can recompute a chain without external anchoring |
| Data or secrets enter model logs | Minimize provider payload and omit raw prompts from metrics | Redaction gaps and provider retention |
| A stale credential accesses a tenant | Validate token lifetimes and scope and rotate secrets | Revocation gaps without short TTLs or introspection |

## Verification strategy

Use direct invariant tests against this repository's own code and fixtures. Check that untrusted document text remains data, wrong-tenant lookups fail, unauthorized approval is denied, replays produce a single journal, and audit verification detects an altered event. Use dependency and secret scanning in CI and record which checks actually ran. [OWASP prompt injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html), [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework)
