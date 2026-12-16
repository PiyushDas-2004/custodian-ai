# API reference

Start the API and use [Swagger UI](http://127.0.0.1:8000/docs) or [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) for current request and response schemas. Resources are under `/api`. The status endpoints `/health`, `/ready` and `/metrics` are at the server root.

Use a bearer access token for application resources. In demo mode, `POST /api/auth/demo` accepts a synthetic role. In identity-provider mode, use a scoped access token with the configured issuer, audience, tenant and role claims.

| Operation | Endpoint |
|---|---|
| Intake and list | `POST /api/invoices` and `GET /api/invoices` |
| Live case status | `GET /api/invoices/{id}/events` |
| Invoice details and review history | `GET /api/invoices/{id}` |
| Review | `POST /api/invoices/{id}/decisions` |
| Dashboards and agent runs | `GET /api/overview` and `GET /api/runs` |
| Policy catalogue and create a version | `GET /api/policies` and `POST /api/policies` |
| Policy versions and grounded search | `GET /api/policies/versions` and `GET /api/policies/search?q=...` |
| Sandbox ledger and reversal | `GET /api/payments` and `POST /api/payments/{reference}/reverse` |
| Audit search and export | `GET /api/audit?q=...&kind=...` and `GET /api/audit/export` |
| Emergency stop | `POST /api/controls/stop` |

Intake returns 202 after persisting the case. Reviews apply a reason and decision to the selected case. Treat conflicts as a signal to refresh its state. Overview aggregates status, agent activity, active-stage processing time, model tokens and estimated model expense. An estimated provider cost does not establish billed spend.

Invoice details include `review.actions` for the current caller and route. The API checks authorization again when a decision is submitted, including OPA when enabled. Review history contains action, role, reason, and timestamp for the submitter, managers, Compliance, and auditors within the invoice's tenant. Callers outside that visibility rule receive `review.history: null`.
