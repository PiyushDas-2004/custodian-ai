# File map

| Location | Purpose |
|---|---|
| `backend/app/main.py` | API, identity dependencies, data read routes, upload and review |
| `backend/app/workflow.py` | Typed graph, worker, checkpoint and resume |
| `backend/app/payables.py` and `backend/app/database.py` | Monetary validation, ledger, transactions and audit persistence |
| `backend/app/governance.py` | Identity and deterministic policy |
| `backend/app/intelligence.py`, `fraud/`, `rag/`, `model_advisory.py` | Extraction, evidence, risk and provider advisory adapter |
| `knowledge_base/`, `datasets/`, `ml/`, `evaluations/` | Policy corpus, synthetic generator, training and evaluations |
| `frontend/` | Workbench, proxy and interface tests |
| `infrastructure/` and `docker-compose.yml` | Optional profiles and deployment |
| `docs/` | Architecture, reports and onboarding |
| `.github/workflows/ci.yml` | Automated checks |
