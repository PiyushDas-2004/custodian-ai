# Security policy

Custodian AI is a synthetic banking operations demonstration. Use synthetic documents and accounts exclusively.

Report suspected vulnerabilities privately using GitHub's private vulnerability reporting where available or contact a repository maintainer privately. Include the affected commit, configuration, impact and expected invariant. Keep tokens, actual financial data and private identity details out of reports.

The local demo creates synthetic role sessions with no password. Bind it to loopback. For a shared environment require validated OIDC tokens, replace demo defaults, enforce TLS, restrict internal services and exercise key rotation and recovery.

[Threat model](docs/THREAT_MODEL.md) · [Security assessment](docs/SECURITY_ASSESSMENT.md)
