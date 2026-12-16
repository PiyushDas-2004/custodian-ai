# Database design

The core deployment persists cases, workflow state and financial evidence in SQLite by default. PostgreSQL can store the same state through `CUSTODIAN_STATE_DSN`. A tenant scopes cases, identities and queries. Settlement preserves the original posting and creates offsetting entries for a reversal.

| Data | Persisted in | Constraints |
|---|---|---|
| Case and queue lease | `invoices` | Case IDs and tenant-scoped list indexes |
| Duplicate invoice registry | `invoice_numbers` | Tenant, vendor and canonical invoice number are unique |
| Procurement evidence | `vendors`, `purchase_orders`, `receipts` | Tenant-scoped references and receipt quantity |
| Reviews | `decisions` | Case reference and actor, role and reason |
| Settlement and reversal | `payments`, `settled_receipts`, `ledger` | Unique original settlement per case, unique tenant and receipt, one reversal per original payment and unique posting accounts |
| Monitoring and governance | `agent_runs`, `audit`, `notifications`, `switches` | Tenant-scoped queries and ordered audit sequence |
| Execution recovery | Sibling SQLite database or LangGraph PostgreSQL tables | One LangGraph thread per durable case ID |

## Settlement invariants

- A case has at most one active original settlement.
- A debit and a credit balance in its currency and use exact monetary values.
- Payment, financial entries, case transition and auditable evidence commit together.
- A retry returns a stored result or conflicts with a completed operation.
- Reconciliation reports consistency between settlement state and posted entries.

Store raw files and persistence only on a writable private volume. Use a database-aware snapshot for live backups and verify the audit chain after restoring. [Architecture](ARCHITECTURE.md)

For PostgreSQL, a transaction-level advisory lock serializes application writes, matching the write ordering used by SQLite. Database constraints enforce unique original settlements and reversals. The offline importer preserves application IDs, audit hashes, graph checkpoint IDs, and in-flight interrupt writes. [Cutover instructions](DEPLOYMENT.md#postgresql-workflow-and-ledger-state)
