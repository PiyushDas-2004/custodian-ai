# Technical context

Use Python 3.12 and the backend lock. Install runtime and development requirements from `backend/`. The frontend lock is in `frontend/package-lock.json`. Native servers listen on ports 8000 and 3000 by default. The [configuration guide](../docs/DEPLOYMENT.md) lists profile and provider settings.

Use isolated SQLite files and a disposable PostgreSQL database for tests. SQLite keeps LangGraph checkpoints in a sibling file. PostgreSQL keeps checkpoints in LangGraph tables in the configured state database. Tenant-scoped transactional data and audit evidence live in the application database. Demo role tokens expire and are supported only in a trusted localhost demo.

There is no exterior payment integration. The posting path uses real invariants over fictional accounts. Preserve these properties while adjusting model, storage or deployment choices.
