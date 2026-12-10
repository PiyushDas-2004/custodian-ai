# Test report

## Full backend suite

The release-candidate Windows run enabled the OCR and pgvector integrations and passed **44 of 44 tests** in 59.70 seconds, with no skips. Statement coverage was **88.41%** overall (1,304 of 1,475 statements) and **92.02%** for the weighted core (865 of 940 statements in the database, governance, payments, API and workflow modules).

The suite covers automatic and human-review routes, duplicate and blocked-vendor cases, purchase-order and input failures, approval and rejection, model fallback, unauthorized and cross-tenant access, concurrent submission or review, replay safety, audit verification, durable workflow restart, ledger reconciliation, and OPA failure behavior. Python lint and type checks passed. The pinned runtime dependency audit reported no known vulnerabilities at the time of the run.

## Verified infrastructure and operational checks

| Check | Observed result |
|---|---|
| OPA 1.23.2 Rego policy | 10 passed, official Windows binary checksum verified |
| API, LangGraph and live local OPA gate | Five seeded cases reached expected states, operator review returned 403, manager approval paid, compliance reversal posted, all three payments reconciled and audit chain verified |
| Browser end-to-end | 4 passed in 49.3 seconds on Windows Edge. Verified role restrictions, independent approval after PDF upload, reconciliation, audit download, mobile navigation, theme and grounded retrieval after tenant policy publication |
| Production frontend build | Next.js 16.5.1 with webpack and Node 22.24.0 passed |
| Production npm dependency audit | 0 vulnerabilities reported for the runtime dependency lock |
| Live vector integration | 1 passed separately using the actual pgvector extension through an ephemeral PGlite PostgreSQL-compatible TCP server with psycopg 3.3.10 |
| Native OCR integration | 3 passed in 4.39 seconds. PNG, JPEG and scanned PDF with Tesseract 5.5.4 via the tesserocr 2.13.0 fallback and the official English model |
| Deployment manifests | Eight YAML and JSON configuration files parsed. Docker Hub image tags verified active |
| CI workflow static validation | actionlint 1.7.12 passed |
| GitHub Actions | All six jobs passed on the runtime candidate `ba76877`. Hosted Compose built both images and passed startup and the complete seeded workflow smoke. The earlier run exposed a missing route-type generation step in a fresh frontend checkout. The corrected run passed frontend type checking and build. [Hosted run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48517913863) |
| Delivery scripts | Ruff passed |
| Native API benchmark | 250 requests and zero failures. p50 31.56 ms and p95 47.25 ms |

## Pending verification

Docker and Podman are absent on this Windows host, and WSL access is denied. The default containers passed the hosted Linux smoke test. Keycloak JWT issuance from a running realm, Prometheus scrapes and Grafana rendering remain unverified. Live-provider verification is pending. [Evaluation report](EVALUATION_REPORT.md) · [Native benchmark](benchmarks/NATIVE_API.md)
