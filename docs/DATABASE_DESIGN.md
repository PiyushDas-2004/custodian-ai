# Database design

The core deployment persists cases, workflow state and financial evidence in a local database. Model a tenant as the scope of a case, identity and its queries. Add uniqueness for settlement identifiers and the original invoice reference where appropriate. Preserve the original settlement and post offsetting entries for a reversal.

## Settlement invariants

- A case has at most one active original settlement.
- A debit and a credit balance in its currency and use exact monetary values.
- Payment, financial entries, case transition and auditable evidence commit together.
- A retry returns a stored result or conflicts with a completed operation.
- Reconciliation reports consistency between settlement state and posted entries.

Store raw files and persistence only on a writable private volume. Use a database-aware snapshot for live backups and verify the audit chain after restoring. [Architecture](ARCHITECTURE.md)
