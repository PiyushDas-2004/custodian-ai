# Test report

## Full backend suite

The final Windows run enabled the OCR and pgvector integrations and passed **44 of 44 tests** in 53.14 seconds, with no skips. Statement coverage was **88.28%** overall (1,296 of 1,468 statements) and **92.00%** for the weighted core (863 of 938 statements in the database, governance, payments, API and workflow modules).

The suite covers automatic and human-review routes, duplicate and blocked-vendor cases, purchase-order and input failures, approval and rejection, model fallback, unauthorized and cross-tenant access, concurrent submission or review, replay safety, audit verification, durable workflow restart, ledger reconciliation, and OPA failure behavior. Python lint and type checks passed. The pinned runtime dependency audit reported no known vulnerabilities at the time of the run.

## Verified infrastructure and operational checks

| Check | Observed result |
|---|---|
| OPA 1.23.2 Rego policy | 10 passed, official Windows binary checksum verified |
| API, LangGraph and live local OPA gate | Five seeded cases reached expected states, operator review returned 403, manager approval paid, compliance reversal posted, all three payments reconciled and audit chain verified |
| Browser end-to-end | 3 passed in 56.0 seconds on Windows Edge. Verified role restrictions and policy citations; PDF upload through independent approval, reconciliation and audit download; mobile navigation and theme |
| Production frontend build | Next.js 16.5.1 with webpack and Node 22.24.0 passed |
| Live vector integration | 1 passed separately using the actual pgvector extension through an ephemeral PGlite PostgreSQL-compatible TCP server with psycopg 3.3.10 |
| Native OCR integration | 3 passed in 4.39 seconds. PNG, JPEG and scanned PDF with Tesseract 5.5.4 via the tesserocr 2.13.0 fallback and the official English model |
| Deployment manifests | Eight YAML and JSON configuration files parsed; Docker Hub image tags verified active |
| Delivery scripts | Ruff passed |
| Native API benchmark | 250 requests and zero failures; p50 31.56 ms and p95 47.25 ms |

## Pending verification

Docker and Podman are absent on this host, and WSL access is denied. Container startup, Keycloak JWT issuance from a running realm, Prometheus scrapes and Grafana rendering require a supported host. No paid LLM was invoked. [Evaluation report](EVALUATION_REPORT.md) · [Native benchmark](benchmarks/NATIVE_API.md)
