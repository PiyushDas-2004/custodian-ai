# Security assessment

This assessment covers the repository's synthetic workflow. See the [test report](TEST_REPORT.md) for executed cases. See the [threat model](THREAT_MODEL.md) for the expected controls and residual risks.

| Control checked | Evidence observed |
|---|---|
| Identity claims and tenant scope | Valid signed OIDC token path, rejected invalid access and no cross-tenant invoice result under controlled fixtures |
| Scope of document and policy material | Intake and advisory tests keep raw input outside the privileged action boundary and enforce policy citation visibility |
| Role segregation and replay | Unapproved settlement blocked, independent review required and concurrent calls preserve at most one original settlement |
| Optional policy availability | Real local OPA accepts permitted actions. Unavailable or invalid decisions block protected calls |
| Financial audit evidence | Reversal and payment postings reconcile. Audit verification detects altered evidence |
| Dependency scan | Pinned Python and runtime npm audits reported no known vulnerabilities during verification |

Review deployment exposure before switching out of demo mode. Keep Keycloak admin and monitoring interfaces restricted. Keep OPA on the application network. Separate provider credentials from user identity and application logs. Use peer review with signed artifacts and managed secrets for a shared environment.

The audit chain detects changes when verified against trusted retained evidence. Compromise of the database and all retained chain heads can defeat the chain. A production design would use protected external anchors.
