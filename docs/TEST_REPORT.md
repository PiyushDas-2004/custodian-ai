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

## Enterprise and monitoring follow-up

The Windows workspace has no Docker runtime. Profile verification uses a fresh, disposable Docker Compose project on a GitHub-hosted Ubuntu runner. The job provisions synthetic realm users, generates runtime-only passwords, and runs Chromium against the built workbench and Grafana containers.

The final run tested `059a824` with Keycloak 26.8.2, OPA 1.23.2, Prometheus 3.5.0, and Grafana 13.4.0. Compose reported all six runtime services healthy. Both Chromium scenarios passed in 21.5 seconds. [Hosted profile run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578271049)

| Scenario | Observed result |
|---|---|
| Keycloak and enterprise workflow | Passed in 5.4 seconds. Three actual realm users across two tenants completed the workbench authorization-code flow with PKCE S256. The API accepted tokens with the configured issuer, audience, tenant, and role. Unauthenticated access returned 401, the operator's approval attempt returned 403, and the other tenant's invoice lookup returned 404. The authorized manager's OPA-gated approval settled one reconciled sandbox payment. Signing out returned to the workbench and the next sign-in prompted for credentials again. |
| Prometheus and Grafana | Passed in 15.5 seconds. Prometheus reported the API scrape target up, one paid invoice, at least one HTTP 403, and nonzero audit and request-duration counters. Grafana accepted the local admin login and loaded the provisioned Prometheus datasource and operations dashboard. All six queries returned data through Grafana, and Chromium displayed all six panels. |

Earlier failures and fixes:

- The first run found that Keycloak's non-root process could not open the H2 database under the named volume. Compose now applies the expected ownership to that volume in an isolated one-time service before starting Keycloak. [Initial startup failure](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48574734258)
- With the volume fix, both profiles started, the tenant profile and fixture users were provisioned, the operator signed in, and invoice submission returned HTTP 202. The test then stalled while Playwright read the upload response body. The corrected test checks the visible upload confirmation and retrieves the invoice ID through the authenticated list endpoint. [Intermediate browser run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48575550514)
- With the upload assertion corrected, the Keycloak scenario passed in 6.5 seconds. Prometheus reported the paid invoice and the rejected operator request, and Grafana authenticated the user and loaded the provisioned dashboard. The first Grafana query assertion encountered an empty frame. The revised check waits for two actual request counter samples and reports which panel is missing data. [Intermediate monitoring run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48577266396)

Local follow-up checks passed 22 workflow tests, frontend ESLint and TypeScript, and actionlint. The frontend runtime dependency audit reported zero known vulnerabilities. All six hosted regression jobs passed on `059a824`; an earlier run had been unable to resolve the Ubuntu Tesseract packages during installation. [Hosted regression run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578270899)

## CI notification follow-up

An earlier hosted runner could not resolve the Ubuntu Tesseract packages. The Compose smoke job now runs the OCR suite against the Tesseract engine included in the deployed API image. The first container-based attempt stopped on a malformed Compose command. After that command was corrected, all three OCR fixtures passed in 0.68 seconds and all six CI jobs passed on `5264719`. The Keycloak and Grafana profile rerun also passed both browser scenarios on the same application code. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48587552834) · [Profile rerun](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48586927967)

## PostgreSQL and pgvector Compose profile

The hosted Docker run on `a5810d6` used PostgreSQL **17.12**, pgvector **1.0.0**, and psycopg **3.3.10**. The database published no host port. Two executions of the bundled indexer left **17 policy clauses**, each with **256 dimensions**. [Vector profile run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48589119748)

| Scenario | Observed result |
|---|---|
| Retrieval through the web proxy | The operator received a grounded purchase-order and goods-receipt citation. The restricted risk policy appeared for Compliance and was withheld from the operator. |
| Controlled failure and persistence | Search returned HTTP 503 before indexing and while PostgreSQL was stopped. Recreating the database container with its existing volume restored citations without reindexing. |
| SQL adapter | One integration test passed in 0.18 seconds against PostgreSQL. It covered repeated indexing, role and tenant isolation, merging tenant additions, detecting a stale index, and recovery after reindexing. |
| Business workflow | Five synthetic invoices reached their expected branches in 0.542 seconds. The smoke test also verified a denied review, independent approval, reversal, ledger reconciliation and the audit chain. |
| Regression | All six standard jobs passed, including the default Compose and packaged OCR checks. The enterprise and monitoring profile also passed on the same application source. Local Ruff, mypy and workflow validation passed. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48589119666) · [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48589049414) |

The follow-up changed PostgreSQL readiness to use TCP and made configured vector failures return a controlled 503 instead of an unhandled server error. PostgreSQL stores bundled policy vectors. Case, approval and ledger state still use SQLite.

## Live LiteLLM advisory gateway

The hosted Docker job on `2b66f7a` verified the signed LiteLLM **1.113.1** image digest before starting it. Ollama **0.40.21** served `qwen2.5:0.5b-instruct` (model ID `a8b0c5157701`) on CPU. The gateway, model and error fixture ran on an internal Docker network. No paid provider was configured or called. LiteLLM rejected an invalid gateway credential with HTTP 401. [Gateway run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588)

| Scenario | Observed result |
|---|---|
| Real local inference | LiteLLM returned a schema-valid advisory on the first attempt. The API recorded 131 prompt tokens, 36 completion tokens and a configured cost estimate of USD 0. The high-value invoice still required independent review. Operator approval returned 403, manager approval posted a reconciled sandbox payment, and audit verification passed. |
| Invalid reply and allowed fallback | The test upstream accepted only the expected aggregate input fields. The primary returned an unauthorized approval field, which failed output validation. The allowlisted fallback returned valid advice. Across both attempts the API recorded 200 prompt and 20 completion tokens with an estimate of USD 0. The evidence hold remained in effect. |
| Upstream failure and offline fallback | An upstream error and invalid fallback exhausted two attempts. Custodian recorded deterministic offline fallback, kept the invoice on hold, and left aggregate usage and cost unknown because the failed call returned no usage. Audit events retained attempt metadata and omitted advisory observation text. |
| Regression | All six standard GitHub Actions jobs passed. Local Ruff and all 19 targeted intelligence test cases passed. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545420) |

In the first live run, the model returned JSON that failed the advisory schema in JSON-object mode. Custodian rejected that output. The fix added an opt-in JSON Schema response format for compatible gateways, with application-side validation in both modes. [Initial run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48592408828) · [Deployment](DEPLOYMENT.md#live-model-mode)

## v0.2.0 release verification

All four hosted workflows passed on the tagged source commit `6022d32`. Standard CI passed 41 backend tests, four Chromium browser scenarios, and three packaged Tesseract tests. The standard backend step skipped four container-dependent cases, which passed in the dedicated OCR and PostgreSQL runs. The dependency audit reported no known vulnerabilities after upgrading to upstream packages that use `meteorjson`. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49830406970) · [Dependency advisory](https://trust.langchain.com/)

- The workbench test displayed the recorded manager reason after settlement. Backend tests verified that submitters could see decisions and that analysts were excluded from review history.
- The enterprise and monitoring suite passed two Chromium scenarios in 31.3 seconds. It exercised Keycloak, OPA, Prometheus, and all six Grafana panels. [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49830407104)
- The vector run stored 17 policy clauses at 256 dimensions in PostgreSQL 17.12 and passed the SQL integration test in 0.22 seconds. [PostgreSQL vector profile](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49830407067)
- The LiteLLM run recorded 131 prompt tokens and 26 completion tokens for a schema-valid local advisory. The invalid-output and offline fallback scenarios passed. No paid provider was used. [LiteLLM advisory gateway](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49830407139)
- A local smoke test prepared a paused high-value invoice under v0.1.0 and resumed it under the patched v0.2.0 candidate. It recorded the review and reconciled one sandbox payment.

## Pending verification

Verification covers the loopback development profiles in hosted Linux. Production TLS, external identity federation, monitoring retention at scale, and external model providers were outside these checks. [Evaluation report](EVALUATION_REPORT.md) · [Native benchmark](benchmarks/NATIVE_API.md)

## PostgreSQL workflow and ledger state

On 16 December 2026, the Windows backend suite passed 42 tests against local PostgreSQL 17.12 with `python -m pytest backend/tests -q -s --tb=short` and a disposable `CUSTODIAN_TEST_STATE_DSN`. Three optional OCR cases and one pgvector case were skipped in that local invocation.

- The offline CLI imported 3 invoices, 2 existing review decisions, 2 payment records, 4 ledger entries, 18 audit events, 32 checkpoints and 61 pending or historical checkpoint writes. The test compared every application table, checked the original SQLite file hashes, compared the pending workflow's checkpoint history and verified the audit-chain prefix.
- A compliance approval paused after escalation and an approval already queued by another tenant both resumed after API restart. Two workers dispatched the two cases concurrently. Simultaneous submissions for the pending review returned HTTP 200 and 409. Each case posted exactly one reconciled sandbox payment. The original reversal remained idempotent and tenant isolation held.
- An incomplete checkpoint backup was rejected. A deliberately invalid checkpoint ID triggered rollback after application rows had been copied, and all destination data tables remained empty. A second import into the populated destination was rejected.
- A separate smoke test started from the published `v0.2.0` tag. The SQLite source contained 5 invoices, 55 checkpoints and 101 checkpoint writes. The migrated approval used the existing manager session and invoice ID, posted one reconciled payment and retained the original audit events.
- A separate `--engine local` drill imported 5 invoices from the SQLite state machine with zero graph checkpoints. PostgreSQL resumed the pending approval and posted one reconciled payment.

GitHub Actions ran the same cutover test in the packaged API against PostgreSQL 17.12 on Debian. It passed in 2.90 seconds with the same import counts. After recreating the PostgreSQL container with its existing volume, the restarted API returned three reconciled journal records for the demo tenant, a valid audit chain and a net sandbox settlement of $12,600.00. [Hosted PostgreSQL cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813139)

The standard CI run on `2fa7b6d` passed all six jobs. The default backend invocation passed 41 tests with five integration skips, the browser suite passed four tests, and the Python dependency audit reported no known vulnerabilities. The default Compose, enterprise and monitoring, and pgvector checks passed on the same commit. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813055) · [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813439) · [pgvector](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813522)

The fifth workflow, LiteLLM advisory, passed local inference, independent approval, schema validation and the controlled fallback checks. It used local Ollama inference. [LiteLLM advisory](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813155)

The cutover drill used synthetic data in an isolated database. See the [deployment runbook](DEPLOYMENT.md#postgresql-workflow-and-ledger-state) for the maintenance window and empty-target requirements.

## v0.3.0 release verification

The public `v0.3.0` tag points to `e8fa110570b6c03656f2fadf7be24f890d77ee51`. All five hosted workflows passed on that commit. [GitHub release](https://github.com/PiyushDas-2004/custodian-ai/releases/tag/v0.3.0)

- The packaged PostgreSQL 17.12 cutover passed in 2.02 seconds with the same import counts as the earlier drill. It also verified the existing volume after recreating the database container. [PostgreSQL cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49851750419)
- All six standard jobs passed, including 41 backend tests with five integration skips and four browser tests. Python dependency auditing reported no known vulnerabilities. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49851750096)
- The enterprise and monitoring, pgvector, and LiteLLM profiles passed. LiteLLM used local Ollama inference. [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49851749578) · [pgvector](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49851750141) · [LiteLLM advisory](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49851749857)

## Redis and Celery workflow processing

The local default backend suite passed 41 tests, with five optional integration skips. The SQLite-to-PostgreSQL cutover regression passed separately on PostgreSQL 17.12 in 14.07 seconds with the new per-invoice execution lock in place. Ruff, mypy, and workflow lint passed locally.

The first hosted attempt stopped before the test because the API started while PostgreSQL was still initializing. The workflow now waits for the PostgreSQL and Redis health checks before starting the API and workers. [Initial startup failure](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49854899541)

On 16 December 2026, the hosted Docker run passed `python scripts/distributed_smoke.py` in 14 seconds on `08166b6`. The stack ran PostgreSQL 17.12, Redis 8.8.6, Celery 5.7.0, one Beat scheduler, and two worker containers. [Hosted worker recovery](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855436641)

- A worker process exited before payment. Redis redelivered the task, and the scanner recovered the invoice after the test advanced its lease timestamp. The default lease remains five minutes.
- While Redis was stopped, concurrent approval submissions returned HTTP 200 and 409 and left one queued approval. After Redis restarted, a transient payment error triggered a retry. The worker then committed the payment and exited before acknowledging its task. Redis redelivered that task as well.
- Four additional replayed tasks left exactly one approval, two reconciled payments for two invoices, four balanced ledger entries, one payment audit event per invoice, and a valid audit chain.

All six workflows passed on `08166b6`. The standard workflow passed all six jobs, including 41 backend tests with five integration skips and four browser tests. The Python dependency audit reported no known vulnerabilities. The PostgreSQL cutover and pgvector profiles also passed. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855436772) · [PostgreSQL cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855488045) · [pgvector](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855490315)

The enterprise and monitoring profile passed on an independent run after an earlier attempt stalled in its Chromium step. The LiteLLM profile passed with local Ollama inference. [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49856737247) · [LiteLLM advisory](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49855494739)

The scenarios used synthetic invoices and a sandbox ledger. Production throughput, failover, and multi-replica API operation remain unverified. [Deployment runbook](DEPLOYMENT.md#distributed-redis-and-celery-workers)

## v0.4.0 release verification

The public `v0.4.0` tag points to `d1636994f525e5f9f9daa471c00a4bdf7c49b42a`. All six hosted workflows passed on that exact commit. [GitHub release](https://github.com/PiyushDas-2004/custodian-ai/releases/tag/v0.4.0)

- The packaged Redis and Celery recovery test passed in 13 seconds. Worker exits before and after payment, a broker outage, and four deliberate replays left one approval, two reconciled sandbox payments, four balanced ledger entries, and a valid audit chain. [Hosted worker recovery](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405596)
- All six standard jobs passed, including 41 backend tests with five integration skips and four browser tests. The Python dependency audit reported no known vulnerabilities. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405672)
- The PostgreSQL cutover, pgvector, enterprise and monitoring, and LiteLLM profiles passed. LiteLLM used local Ollama inference. [PostgreSQL cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405463) · [pgvector](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405783) · [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405864) · [LiteLLM advisory](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49858405627)

## Multi-replica API verification

On 17 December 2026, the local backend suite passed 41 tests with five optional integration skips. Ruff, mypy, and workflow lint also passed. The real multi-replica stack ran in GitHub Actions because the Windows development host has no Docker engine.

The first hosted attempt passed the concurrent approval and worker replay assertions. A request immediately after stopping an API replica failed while HAProxy was removing that backend. The corrected gateway redispatches once when the backend connection fails before it sends the request. [Initial run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49891541292)

The corrected `python scripts/distributed_smoke.py` run passed in 24 seconds on `43ccb38`. It used two API containers, two Celery workers, one Beat scheduler, HAProxy, PostgreSQL 17.12, and Redis 8.8.6. [Hosted multi-replica run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204527)

- A demo session issued by one replica worked on the other, and both replicas could read the shared invoice state. Four simultaneous approval submissions addressed directly to the two replicas returned one HTTP 200 and three HTTP 409 responses. Exactly one approval survived the Redis outage, worker exits, and four additional task replays.
- Four concurrent reversal requests across the two replicas all returned HTTP 200 with the same reversal reference. The gateway returned that reference again after an API replica stopped. Both replicas read the same reversed invoice after the stopped replica restarted.
- The final journal contained two original sandbox payments and one reversal, with six balanced ledger entries. Every record reconciled. The reversal entries offset the original, and the audit export retained a valid chain with two payment events and one reversal event.

All six hosted workflows passed on `43ccb38`, including all six standard CI jobs and the PostgreSQL cutover, pgvector, enterprise and monitoring, and local LiteLLM regressions. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204564) · [PostgreSQL cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204451) · [pgvector](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204505) · [Enterprise and monitoring](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204482) · [LiteLLM advisory](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49892204398)

Verification covers a single Compose host and a controlled API replica stop and restart. The gateway is a single instance. HTTP metrics and request limits are per API replica. Production throughput, multiple hosts, and automatic PostgreSQL, Redis, or gateway failover were outside the test. [Deployment runbook](DEPLOYMENT.md#multiple-api-replicas-on-one-compose-host)
