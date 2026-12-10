# Implementation plan

1. Research the AP workflow, identity, policy, agent persistence, evaluation and observability. Define the synthetic demo contract and threat model.
2. Implement durable invoice intake, role enforcement, tenant scoping and a transactional sandbox ledger. Add recovery and review transitions.
3. Add document intelligence, three-way validation, hybrid fraud signals and effective-date filtering for policy evidence.
4. Wire the reviewer experience to backend state. Expose workflow and audit evidence, metrics and controls.
5. Verify representative green, review, blocked and restart paths. Exercise concurrency and tenant access denial. Run the model evaluation and retain its dataset assumptions.
6. Package the deployment, document limitations, review publication contents and verify remote access before attempting a push. Tag an initial release after the core acceptance criteria pass.

Use the repository checkpoints to track acceptance status. [Project state](../.project_context/PROJECT_STATE.md)
