# Deployment

## Local stack

Install Docker with the Compose v2 plugin. From the repository root, run:

```sh
docker compose up --build -d --wait
python scripts/smoke.py
```

On Windows, run `pwsh -File scripts/compose.ps1 up` followed by `pwsh -File scripts/compose.ps1 check`. Browse the [workbench](http://127.0.0.1:3000) or [interactive API](http://127.0.0.1:8000/docs). Port bindings are local-only. The named data volume persists across `docker compose down` and the next startup.

## Native development

Use Python 3.12 and Node 22.13 or later. Node 22.24.0 was verified with the frontend lock. Set up Python in a dedicated environment. Install Tesseract and make its executable available on PATH if exercising scanned PDFs or image invoices.

Where the Tesseract CLI is unavailable on Windows, you can install `tesserocr==2.13.0` and set `TESSDATA_PREFIX` to an absolute directory containing the official English model `eng.traineddata`. The application isolates fallback OCR in a subprocess. [Official Tesseract models](https://github.com/tesseract-ocr/tessdata_fast)

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a separate terminal:

```sh
cd frontend
npm ci
npm run dev
```

The frontend proxies its API calls to `http://127.0.0.1:8000` in native development and `http://api:8000` with Compose. Express the upstream override using `FRONTEND_BACKEND_URL`. Use a writable local path in `CUSTODIAN_DB` to choose persistent application state.

For a fresh synthetic database, run `python scripts/workflow_smoke.py` from the repository root to check routing, approval, reversal, reconciliation and audit integrity. The command creates demo records and refuses to run on a previously seeded tenant.

## Monitoring

Set `GRAFANA_ADMIN_PASSWORD` in your shell or local `.env` before starting the monitoring profile.

```sh
docker compose --profile monitoring up -d --wait
```

[Prometheus](http://127.0.0.1:9090) scrapes the API every 15 seconds. Sign in to Grafana as `custodian-admin` with your configured password, then open the provisioned operations dashboard. After generating traffic, allow two scrapes for the request-rate and latency panels. [Prometheus target status](http://127.0.0.1:9090/targets) · [Grafana operations dashboard](http://127.0.0.1:3001/d/custodian-operations/custodian-ai-operations)

## Identity and policy

Set `KEYCLOAK_ADMIN_PASSWORD` before starting the enterprise profile. The admin username is `custodian-admin`. Create users with a password and complete profile, assign exactly one application realm role, and set the administrator-managed **Custodian tenant** attribute. The imported `custodian` realm uses PKCE S256, adds the `custodian-api` audience, and maps the tenant into the access token. [Keycloak admin console](http://localhost:8080/admin/)

With containers, set `CUSTODIAN_DEMO=0`, `CUSTODIAN_OIDC_ISSUER=http://localhost:8080/realms/custodian`, `CUSTODIAN_OIDC_JWKS=http://keycloak:8080/realms/custodian/protocol/openid-connect/certs`, and `CUSTODIAN_OIDC_AUDIENCE=custodian-api`. Open the workbench and select **Sign in with Keycloak**. The browser uses the public issuer and the API reads signing keys over the Compose network. The default public client is `custodian-web`. [Workbench](http://127.0.0.1:3000) · [Keycloak hostname configuration](https://www.keycloak.org/server/hostname)

For a persistent realm imported under v0.1.0, apply the realm changes in the admin console. Under **Realm settings → User profile**, add `tenant` as an administrator-viewable and administrator-editable string. Verify that the client uses exactly the workbench root URLs for redirect and post-logout redirect, and PKCE S256. Keycloak keeps existing realms when starting with `--import-realm`. Before Keycloak starts, Compose fixes ownership on the existing H2 volume so the non-root Keycloak process can access it.

Set `CUSTODIAN_OPA_URL=http://opa:8181/v1/data/custodian/allow` to require OPA decisions for protected actions. Start using `docker compose --profile enterprise up --build -d --wait`. Treat an unavailable or undefined decision as a denial. Keep OPA on the internal Compose network.

## Vector index

The `vector` profile provides an internal PostgreSQL/pgvector service for the policy catalogue. Set a local `CUSTODIAN_VECTOR_PASSWORD` and set `CUSTODIAN_POLICY_VECTOR_DSN` to a PostgreSQL URL with user `custodian_vector`, host `vector-db`, port 5432 and database `custodian_policy`. URL-encode the password in the DSN. The application state backend is configured separately.

```sh
docker compose --profile vector up -d --wait vector-db
docker compose --profile vector up --build -d --wait
docker compose exec api python -m app.rag
```

Run the indexer after changing the bundled catalogue. PostgreSQL computes exact cosine distances for eligible bundled clauses. Tenant-published additions are scored locally and merged into the ranking. With a vector DSN configured, a missing, stale, or unreachable index returns HTTP 503 for dependent searches. Start PostgreSQL or rebuild the index to restore those searches. Omit the DSN to use the local ranker for all clauses. PostgreSQL stays on the internal Compose network and its named volume preserves the index across container replacement.

## PostgreSQL workflow and ledger state

SQLite is the default. Set `CUSTODIAN_STATE_DSN` to run cases, approval history, the sandbox ledger, audit, and LangGraph checkpoints on PostgreSQL. The optional `postgres` profile supplies PostgreSQL 17.12 with a private `state-data` volume. Set `CUSTODIAN_STATE_PASSWORD` in the untracked `.env` file and set `CUSTODIAN_STATE_DSN` to `postgresql://custodian_state:<url-encoded-password>@state-db:5432/custodian_state`. For a managed instance, supply its DSN and use a dedicated database with permission to initialize the application and checkpoint tables. The `vector` profile can run alongside this configuration.

For a new deployment, start the database before starting the API.

```sh
docker compose --profile postgres up -d --wait state-db
docker compose up -d --build --wait api web
```

For an existing SQLite deployment, use a maintenance window and an empty PostgreSQL destination.

1. Stop every API and worker using either store. With Compose, run `docker compose stop web api` and let the containers finish shutting down. Back up the application database and its companion checkpoint database together. If copying live-format SQLite files, retain any accompanying WAL files with their databases.
2. Set the PostgreSQL variables above. Run the following from the same Compose project that owns the SQLite data volume. Compose stores the source at `/data/custodian.db` with `/data/custodian.checkpoints.sqlite3` beside it. Use `--engine local` and `CUSTODIAN_ENGINE=local` if the source uses the local state machine.

   ```sh
   docker compose --profile postgres up -d --wait state-db
   docker compose build api
   docker compose run --rm --no-deps api python -m app.migrate_state /data/custodian.db --offline
   ```

   For a native deployment, install `backend/requirements.txt`, set the destination DSN, and run `python -m app.migrate_state /path/to/custodian.sqlite3 --offline` from `backend`.

3. Save the JSON row counts printed by the import. Start `api` and `web` using `docker compose up -d --wait api web`. Check `/ready`, verify the audit export, and confirm that previously paused invoices and any recorded review decisions are visible before reopening access.

Application rows and translated LangGraph checkpoints commit together. The importer opens the SQLite files read-only, requires an empty target, and rejects missing workflow state and incompatible engine choices for in-flight cases. Keep the SQLite backup for rollback before reopening access. After PostgreSQL accepts writes, switching the DSN back would discard those changes from the active deployment. Plan recovery from a PostgreSQL backup at that point. PostgreSQL currently serializes writes with a transaction-level advisory lock to preserve settlement and audit ordering.

## Distributed Redis and Celery workers

The optional `distributed` profile runs Redis, one Celery Beat scheduler, and scalable Celery workers against PostgreSQL. Set the PostgreSQL variables above and add `CUSTODIAN_DISPATCH=celery`, `CUSTODIAN_REDIS_PASSWORD`, and `CUSTODIAN_REDIS_URL=redis://:<url-encoded-password>@redis:6379/0` to the untracked `.env`. If switching an existing deployment, stop its API and workers first. For existing SQLite data, finish the PostgreSQL cutover above before enabling distributed dispatch.

```sh
docker compose --profile distributed up -d --wait state-db redis
docker compose build api
docker compose --profile distributed up --no-build -d --wait --scale worker=2 api web beat worker
```

Run one Beat instance per deployment. Use the same state DSN and workflow configuration for all workers. Redis and PostgreSQL use the internal Compose network. A native deployment can use a private `rediss://` endpoint and run `celery -A app.tasks:app worker --loglevel=INFO` and `celery -A app.tasks:app beat --loglevel=INFO` from `backend`.

The API commits intake and approvals to PostgreSQL. Beat schedules scans for eligible invoices every two seconds, and broker messages carry only invoice IDs and task metadata. Each worker takes a PostgreSQL session advisory lock for the invoice before claiming it. A task delivered again checks current invoice state before execution. The existing retry budget, independent approval checks, and database settlement constraints still apply. An interrupted claim can be reclaimed after its five-minute lease, and dispatch resumes after the broker returns. PostgreSQL state and checkpoints are the records needed to recover pending work.

Use a dedicated Redis broker and a PostgreSQL connection that supports session advisory locks. The default local dispatcher remains available through `CUSTODIAN_DISPATCH=local`. The distributed profile uses a single scheduler and broker and retains the serialized PostgreSQL write path. Production throughput, broker failover, and database failover remain unverified.

### Multiple API replicas on one Compose host

Use the replica overlay with the distributed profile and Docker Compose 2.24.4 or newer. The overlay enables Celery dispatch on each API, removes the per-container host port and SQLite volume, and publishes a single loopback API address through HAProxy. The gateway resolves replicas on the Compose network and routes requests to replicas that pass `/ready`. Use the same Compose files for subsequent start and stop commands.

```sh
docker compose -f docker-compose.yml -f infrastructure/distributed/compose.replicas.yml --profile distributed up -d --wait state-db redis
docker compose -f docker-compose.yml -f infrastructure/distributed/compose.replicas.yml --profile distributed build api web
docker compose -f docker-compose.yml -f infrastructure/distributed/compose.replicas.yml --profile distributed up --no-build -d --wait --scale api=2 --scale worker=2 api api-gateway web beat worker
```

The API is available at `http://127.0.0.1:8000`. API replicas share PostgreSQL-backed demo sessions and invoice state. The gateway can retry a failed backend connection once before sending the request. Each replica keeps its own HTTP metrics and in-memory request limits. The gateway is a single instance for loopback use. Its configuration supports up to eight API replicas, and the integration exercises two. Production ingress, TLS, throughput, and database, broker, or gateway high availability are outside this verification.

Hosted CI verified the documented startup sequence and retrieval after database container replacement. [Test report](TEST_REPORT.md#postgresql-and-pgvector-compose-profile)

## Live model mode

Use an approved running LiteLLM deployment. Add provider keys there and expose model aliases allowed for this project. Set `CUSTODIAN_MODEL_MODE=live`, `CUSTODIAN_LLM_URL` to the gateway base including `/v1`, `CUSTODIAN_LLM_KEY` to an approved gateway credential, `CUSTODIAN_LLM_MODEL` and `CUSTODIAN_LLM_ALLOWLIST` to configured aliases, and optionally `CUSTODIAN_LLM_FALLBACK` to a second allowed alias. Gateway routing selects a configured OpenAI-compatible, Groq or other provider. Run offline unless provider usage and its costs have been authorized.

Set `CUSTODIAN_LLM_JSON_SCHEMA=1` when the gateway and all configured aliases support OpenAI-compatible JSON Schema response formatting. This constrains generation to the advisory schema. Custodian always validates returned content before using it, including in the default JSON-object mode.

The optional `LiteLLM advisory gateway` workflow can be run manually in GitHub Actions. It verifies a signed LiteLLM image, serves public Qwen weights on local Ollama, and injects deterministic errors using a local fixture. The Compose overlay at `infrastructure/litellm/compose.test.yml` is a disposable test setup and uses generated credentials. [Verified no-cost run](https://github.com/PiyushDas-2004/custodian-ai/actions/runs/48593545588)

## Model experiments

Training can log metrics and artifacts to MLflow using the optional tracking flag. Install the client and see `python -m ml.training.train --help` for the current evaluation and experiment flags. Keep training and tracking separate from the runtime container. Only load an app-generated model artifact that you control when configuring `CUSTODIAN_FRAUD_MODEL`.

## Shared-host design

Use TLS, dedicated workload identities, scoped provider egress, per-environment secrets, restricted monitoring access and isolated persistent volumes. Back up and restore application state with a database-aware procedure. Validate reconciliation and audit continuity after restore. A shared replica deployment requires serializable financial updates and tested job leases. Deploy cloud infrastructure only when explicitly authorized.
