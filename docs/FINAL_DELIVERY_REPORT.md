# Custodian AI delivery report

Custodian AI is a governance-first accounts payable workbench for synthetic invoice processing. The completed paths and component status are maintained in the [test report](TEST_REPORT.md), [evaluation report](EVALUATION_REPORT.md) and [limitations](LIMITATIONS.md).

| Item | Details |
|---|---|
| Native web and API | [Workbench](http://127.0.0.1:3000) and [API docs](http://127.0.0.1:8000/docs) when both servers run |
| Local container startup | `docker compose up --build -d --wait` on a supported Docker host |
| Monitoring profile | [Prometheus](http://127.0.0.1:9090) and [Grafana](http://127.0.0.1:3001) when enabled |
| Demo identity | Select a synthetic role with the local demo issuer. The demo uses temporary bearer tokens and no fixed password |
| Architecture | Next.js workbench, FastAPI API, LangGraph orchestration, SQLite business and checkpoint stores, versioned governance rules and optional OPA |
| Agent stages | Ten business stages and a separate human-review node |
| Provider use | Offline verification, zero provider requests |
| Source publication | Verification pending |

## Evidence

The backend passed **44 tests** in 53.14 seconds with no skips. Statement coverage was **88.28% overall** and **92.00%** across the database, governance, payments, API and workflow modules. The run included OCR over PNG, JPEG and scanned PDF fixtures and PostgreSQL wire-protocol pgvector checks with PGlite. The browser suite passed three tests. The Next.js production build, backend lint, type checks and pinned Python dependency audit passed.

OPA evaluation passed 10 policy tests. A native OPA sidecar denied an unauthorized review, permitted an independent manager review, and permitted a compliance reversal. Three resulting journal transactions reconciled and the exported audit chain verified. The native health endpoint handled 250 requests with no failures.

The offline model evaluation produced 27 exact matches across 27 extracted fields and 18 valid policy citations across 18 returned citations. Synthetic logistic regression achieved F1 0.839 on 836 vendor-disjoint test rows. See the evaluation protocol for the relationship between these fixtures and the reported metrics.

## References

[Architecture](ARCHITECTURE.md) · [Deployment](DEPLOYMENT.md) · [API reference](API_REFERENCE.md) · [Security assessment](SECURITY_ASSESSMENT.md) · [Interview guide](RESUME_AND_INTERVIEW_GUIDE.md)

**Resume description.** Built a governed multi-agent accounts payable platform with synthetic invoice parsing, fraud triage, policy citations, independent review, transactional sandbox payments and a tamper-evident audit trail.

**Next verification gates.** Run the container and identity profiles on a supported host, verify a public push and CI run, and test approved enterprise providers before enabling them in a shared environment.
