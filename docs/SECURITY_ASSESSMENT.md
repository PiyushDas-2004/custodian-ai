# Security assessment

This assessment covers the repository's synthetic workflow. See the [test report](TEST_REPORT.md) for executed cases. See the [threat model](THREAT_MODEL.md) for the expected controls and residual risks.

Review deployment exposure before switching out of demo mode. Keep Keycloak admin and monitoring interfaces restricted. Keep OPA on the application network. Separate provider credentials from user identity and application logs. Use peer review with signed artifacts and managed secrets for a shared environment.

The audit chain detects changes when verified against trusted retained evidence. Compromise of the database and all retained chain heads can defeat the chain. A production design would use protected external anchors.
