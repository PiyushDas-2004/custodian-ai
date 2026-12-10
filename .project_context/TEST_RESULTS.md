# Test results

The final backend suite passed 44 tests with no skips, 88.41% whole-backend statement coverage and 92.02% core coverage. The native OPA rules suite passed 10 tests. The loopback OPA application integration verified the seeded routing paths, independent approval, reversal and reconciliation.

The post-release profile suite passed both Chromium scenarios in 21.5 seconds, and all six hosted regression jobs passed on the verified source commit. [Profile run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578271049) · [Regression run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578270899)

Canonical executed tests and limitations are in [docs/TEST_REPORT.md](../docs/TEST_REPORT.md). [Evaluation report](../docs/EVALUATION_REPORT.md) captures offline accuracy, retrieval, rankings and latency. [Native benchmark](../docs/benchmarks/NATIVE_API.md) records localhost health endpoint parameters and results.

The CI follow-up moved OCR verification into the built API container. All three OCR fixtures and six standard jobs passed. Both browser profile scenarios passed on rerun. [Standard CI](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48587552834) · [Profile rerun](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48586927967)
