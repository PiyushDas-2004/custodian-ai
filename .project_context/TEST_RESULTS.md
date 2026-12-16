# Test results

The final backend suite passed 44 tests with no skips, 88.41% whole-backend statement coverage and 92.02% core coverage. The native OPA rules suite passed 10 tests. The loopback OPA application integration verified the seeded routing paths, independent approval, reversal and reconciliation.

The post-release profile suite passed both Chromium scenarios in 21.5 seconds, and all six hosted regression jobs passed on the verified source commit. [Profile run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578271049) · [Regression run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578270899)

Canonical executed tests and limitations are in [docs/TEST_REPORT.md](../docs/TEST_REPORT.md). [Evaluation report](../docs/EVALUATION_REPORT.md) captures offline accuracy, retrieval, rankings and latency. [Native benchmark](../docs/benchmarks/NATIVE_API.md) records localhost health endpoint parameters and results.

Release v0.2.0 was verified on `6022d32` by all four hosted workflows. The local upgrade smoke resumed a v0.1.0 checkpoint and reconciled a sandbox payment under v0.2.0. [Release verification](../docs/TEST_REPORT.md#v020-release-verification)

The CI follow-up moved OCR verification into the built API container. All three OCR fixtures and six standard jobs passed. Both browser profile scenarios passed on rerun. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48587552834) · [Profile rerun](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48586927967)

The hosted vector profile passed against PostgreSQL 17.12 and pgvector 1.0.0. It indexed 17 clauses with 256 dimensions and verified retrieval, access filtering, controlled outage behavior and persistent recovery. Standard CI and the enterprise and monitoring checks also passed. [Vector profile](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48589119748)

The live LiteLLM job passed with real local Ollama inference, independent approval, and both controlled fallback scenarios. All six standard CI jobs passed. No paid provider was used. [Gateway run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588) · [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545420)

The PostgreSQL 17.12 cutover imported three invoices, two recorded decisions, 32 checkpoints and 61 checkpoint writes in local and hosted tests. Both in-flight cases settled once. The hosted API verified audit and journal persistence after the PostgreSQL container was recreated. A separate local run resumed an invoice created by the published v0.2.0 tag. [Test report](../docs/TEST_REPORT.md#postgresql-workflow-and-ledger-state) · [Hosted cutover](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/49837813139)

All five hosted workflows passed on the exact public `v0.3.0` release commit. The packaged PostgreSQL cutover passed in 2.02 seconds and confirmed persistence after container replacement. [Release verification](../docs/TEST_REPORT.md#v030-release-verification)

The two-worker Redis and Celery smoke passed under hosted Docker. Worker loss before and after payment commit, a Redis outage, and four deliberate replays left one approval, two reconciled payments, four balanced ledger entries, and a valid audit chain. [Distributed verification](../docs/TEST_REPORT.md#redis-and-celery-workflow-processing)

All six hosted workflows passed on the public `v0.4.0` release commit. The packaged worker recovery test passed in 13 seconds and confirmed the same approval and ledger counts. [Release verification](../docs/TEST_REPORT.md#v040-release-verification)

The two-replica API test passed concurrent approvals and reversals, worker replay, and a replica stop and restart. The final journal contained two payments and one reversal, with six balanced ledger entries and a valid audit chain. [Multi-replica verification](../docs/TEST_REPORT.md#multi-replica-api-verification)
