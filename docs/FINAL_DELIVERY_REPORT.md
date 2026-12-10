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
| Provider use | Offline workflow verification and live LiteLLM verification with local Ollama. No paid provider calls. [Gateway run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588) |
| Source publication | Public GitHub repository, `main` push verified. [custodian-ai](https://github.com/PiyushDas-2004/custodian-ai) |
| Releases | [GitHub release notes](https://github.com/PiyushDas-2004/custodian-ai/releases) |
| Profile follow-up after v0.1.0 | Keycloak sign-in, OPA-gated settlement, Prometheus scraping and six Grafana panels passed in hosted Docker. [Profile test run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48578271049) |
| CI | Six hosted checks passed covering the backend, frontend, Chromium browser, OPA, Docker Compose and secret scanning. [Verified run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48517913863) |

## Evidence

The backend passed **44 tests** in 59.70 seconds with no skips. Statement coverage was **88.41% overall** and **92.02%** across the database, governance, payments, API and workflow modules. The run included OCR over PNG, JPEG and scanned PDF fixtures and PostgreSQL wire-protocol pgvector checks with PGlite. The browser suite passed **four tests** in 49.3 seconds. The Next.js production build passed, and the pinned Python and production npm audit runs reported no known vulnerabilities.

OPA evaluation passed 10 policy tests. A native OPA sidecar denied an unauthorized review, permitted an independent manager review, and permitted a compliance reversal. Three resulting journal transactions reconciled and the exported audit chain verified. The native health endpoint handled 250 requests with no failures.

The offline model evaluation produced 27 exact matches across 27 extracted fields and 18 valid policy citations across 18 returned citations. Synthetic logistic regression achieved F1 0.839 on 836 vendor-disjoint test rows. A local MLflow experiment logged the evaluation and registered version 1 of the model. [Evaluation protocol](EVALUATION_REPORT.md)

## References

[Architecture](ARCHITECTURE.md) · [Deployment](DEPLOYMENT.md) · [API reference](API_REFERENCE.md) · [Security assessment](SECURITY_ASSESSMENT.md) · [Interview guide](RESUME_AND_INTERVIEW_GUIDE.md)

[Operations overview](screenshots/operations-overview.png) · [Invoice approval](screenshots/invoice-approval.png) · [Governance centre](screenshots/governance-centre.png)

**Resume description.** Built a governed multi-agent accounts payable platform with synthetic invoice parsing, fraud triage, policy citations, independent review, transactional sandbox payments and a tamper-evident audit trail.

**Compose verification.** Hosted CI verified the default, enterprise, monitoring, PostgreSQL/pgvector and local LiteLLM configurations. [Vector run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48589119748) · [Gateway run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588) · [Limitations](LIMITATIONS.md)
