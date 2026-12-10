# System design

The backend is a modular application with a typed workflow, tenant-scoped persistence and deterministic authorization. The work queue and business state share a durability boundary. A single deployment can run the portfolio demo. Horizontal replicas require separate validation of checkpoint locking, job claims and settlement isolation.

## Main contracts

- **Intake** persists the original document and a queued case. The response identifies the durable case.
- **Assessment** produces typed extraction, validation, fraud, citations and risk findings. Run evidence must make the route reproducible.
- **Review** checks tenant, role, submitter separation, case status, policy requirements and a human reason. The decision drives resumption.
- **Settlement** rechecks permission and current policy, records one sandbox payment and balances journal lines by currency in a transaction.
- **Audit** links accepted transitions to a canonical hash chain. Verification requires a chain head from a trusted source to detect a rewritten chain.

## Failure boundaries

An OCR or extraction failure enters a recoverable review or failed state. Model outages may fall back to the offline path where safe. Authorization failures block settlement. API timeouts do not establish whether a transaction committed. Re-query the case before retrying. Use the same idempotency key if the operation supports a caller-provided key.

Accounts payable and three-way matching align the invoice, purchase order and receipt records before payment. [Oracle matching overview](https://docs.oracle.com/en/cloud/saas/financials/25d/fappp/matching-invoice-lines.html)
