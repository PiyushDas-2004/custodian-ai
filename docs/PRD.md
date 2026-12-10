# Product requirements

Custodian AI demonstrates accounts payable automation for financial operations teams using fictional organizations, invoices, suppliers and payment records. It addresses manual entry, duplicate invoices, purchase-order mismatches and approval delays while retaining evidence for reviewers. [Public project inspiration](https://www.krishnaik.in/project/sss)

| Role | Primary task |
|---|---|
| Finance operator | Submit documents and inspect pipeline findings |
| Finance manager | Decide eligible escalated cases and review ledger records |
| Compliance officer | Review fraud flags and policy escalations |
| Auditor | Reconstruct decisions and verify ledger and audit integrity |
| Read-only analyst | Review permitted operational information |
| Administrator | Manage operational controls |

## Acceptance gates

- Intake accepts supported files, validates the envelope and persists work before responding.
- Financial assertions use structured input and deterministic decimal arithmetic.
- A valid invoice can settle only in the synthetic ledger. Elevated amounts and uncertain evidence lead to review or rejection.
- Review binds a decision, actor and reason to the queued case. Submission and privileged approval require separate actors.
- Replays and retries cannot create a second settlement for an invoice. Reversals preserve the original record.
- Tenant boundaries hold across invoice files, policies, approvals, ledger, audit and aggregate queries.
- Evidence or availability failures block protected operations where the missing dependency is required.
- Documentation and release claims use observed results. [Test report](TEST_REPORT.md)

## Scope

The demo covers intake through sandbox settlement, evidence, and reconciliation. Business policies represent a fictional organization. Live models, infrastructure and quality gates each require their own verification. Live funds, bank networks and real customer records are outside project scope.
