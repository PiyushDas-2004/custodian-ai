# Resume and interview guide

## Resume entry

**Custodian AI — Governed Multi-Agent Accounts Payable Platform**

Built a local-first accounts payable workbench using Python, FastAPI, LangGraph, Next.js and a transactional sandbox ledger. It processes synthetic documents, flags risk, retrieves policy evidence and routes elevated cases to an independent reviewer.

- Implemented a typed multi-stage LangGraph workflow with durable checkpoints and human review for synthetic invoices.
- Built document ingestion and extraction for PDF and image invoices, with deterministic Decimal validation and three-way matching.
- Implemented explainable fraud rules, a reproducible synthetic evaluation pipeline and hybrid retrieval over effective-dated policy evidence.
- Enforced tenant and role permissions, segregation of duties, a transaction-safe sandbox journal, reversal controls and hash-linked audit evidence.
- Built a Next.js operations workbench and configured containerized deployment, metrics collection and CI verification.

Keywords include LangGraph, FastAPI, Next.js, Pydantic, SQLite, OIDC, Open Policy Agent, Retrieval-Augmented Generation, Isolation Forest, Docker Compose, Prometheus and Grafana. Quote measured results with their synthetic dataset and environment details. [Test report](TEST_REPORT.md) · [Evaluation report](EVALUATION_REPORT.md)

## Walkthroughs

**30 seconds.** Custodian AI is an accounts payable workbench for synthetic banking operations. It extracts invoice fields, checks invoices against purchase orders and receipts, provides fraud and policy evidence, and sends higher-risk invoices to an independent reviewer. Authorized settlements produce balanced sandbox entries and audit evidence.

**Two minutes.** Start with a fictional supplier invoice. The operator submits it to FastAPI, which persists the case for a worker. Walk through document parsing, deterministic verification, fraud scoring and policy retrieval. Compare the automatic and human-review routes. Show the SQL transaction that contains payment, journal and audit updates. Close with how a retry recovers and where deployment capabilities remain unverified.

**Five minutes.** Spend one minute on the problem and architecture, one on extraction and policy evidence, one on the graph checkpoint and review call, one on posting and audit, and one on local results and the highest-priority scale boundary. Show the hosted repository or local code only after verifying it exists.

**Fifteen minutes.**

| Time | Demonstration |
|---|---|
| 0–2 min | Problem, stakeholders, synthetic boundary and design priorities |
| 2–4 min | Submit a case and explain request validation, tenant scope and the durable queue |
| 4–7 min | Trace extraction, three-way match, fraud signals and policy citations |
| 7–10 min | Interrupt a high-value case, approve as a separate actor and explain recovery |
| 10–12 min | Show balanced settlement, replay protection, reversal and audit hashes |
| 12–14 min | Show tests, offline evaluation and metrics, labeling the measured environment |
| 14–15 min | Discuss the SQLite scale limit and enterprise integration gaps |

## Code walkthrough

1. Open [main.py](../backend/app/main.py). Find intake, bearer auth, review and event endpoints.
2. Open [workflow.py](../backend/app/workflow.py). Follow the stage graph, run claim, checkpoint and resume logic.
3. Open [intelligence.py](../backend/app/intelligence.py), [fraud](../backend/app/fraud/) and [RAG](../backend/app/rag/). Read one representative evidence output from each.
4. Open [governance.py](../backend/app/governance.py) and the [OPA rule](../infrastructure/opa/settlement.rego). Compare the local route and the optional deployment gate.
5. Open [payables.py](../backend/app/payables.py) and [database.py](../backend/app/database.py). Trace posting, reversal, database uniqueness and chain verification.
6. Open the [workbench](../frontend/app/page.tsx) and its [API client](../frontend/lib/api.ts). Trace a case from user action to persisted state.
7. Select a test from [backend tests](../backend/tests/) and trace the invariant it enforces.

## Project interview questions

### Workflow and LangGraph

1. **What travels through the graph?** `State` contains the case ID, structured extraction, findings, integer cents, risk, citations, route and review outcome. Keep the original document in the business store.
2. **Why make supervisor a node?** It marks the entry check over persisted case status and stop state. The rest of the transitions are visible in a graph, so reviewers can trace paths without interpreting a supervisory prompt.
3. **How many graph nodes are there?** The ten named business stages run around a separate `human_review` node. An individual case follows only the nodes on its selected route.
4. **What is a thread in this project?** The LangGraph thread ID is the durable case ID. The same ID links persisted checkpoints to the invoice when a worker resumes.
5. **What does `interrupt()` return?** For the initial call it suspends graph execution. When the graph receives `Command(resume=...)`, the restarted node obtains the submitted value at the interrupt call.
6. **Why keep writes out of the waiting node?** An interrupted node can execute again. Replaying a write on re-entry risks duplicate side effects unless the write is idempotent.
7. **What does checkpoint recovery cover?** A restart can load prior graph state and pending tasks. The separate queue also needs to recover ownership of stale processing cases.
8. **Why is the queue separate from the graph state?** The case database is the business authority and supports queries over operational cases. The checkpointer stores execution progress for a particular thread.
9. **Which execution limits actually matter?** A recursion limit caps graph transitions. Queue attempt limits bound retries. Parser and gateway timeouts restrict external or expensive work.
10. **What happens after reviewer escalation?** The durable route changes to compliance while the case remains under review. Final reviewer permission is evaluated against the current stored route.

### Model gateway and context engineering

11. **What is the distinction between LangChain and LangGraph?** LangChain provides model and tool abstractions. LangGraph is the orchestration runtime. This project can use a gateway client for its model boundary while retaining LangGraph execution.
12. **What would native structured output add?** It can constrain generated JSON to an advisory schema at the provider. The API should keep validating the parsed Pydantic model because runtime and semantic failures can still occur.
13. **Which facts are sent to the live model?** Inspect `model_advisory.py`. The intended payload is a bounded aggregate evidence summary. Raw files, source-page text, credentials and journal authority stay in the application.
14. **How do model instructions and context differ?** Instructions specify the narrow advisory task. Evidence values are untrusted inputs. Model responses have no privileged action capability.
15. **How would tool calling fit?** A model could request a typed read-only lookup through a constrained dispatcher. The dispatcher would independently scope identity and data before calling the service.
16. **How is a model chosen?** An operator configures the allowed gateway alias. A fallback must also be allowed. Choose an alias using observed output accuracy, latency, context needs and cost.
17. **What happens when model output is invalid?** Validate it against the advisory schema and use the defined fallback path. Protected payment logic continues to require deterministic evidence and approval.
18. **What belongs in model traces?** Record alias, prompt version, duration, outcome, usage and a case correlation ID. Keep raw invoice and provider credentials out of telemetry.
19. **How do you estimate live cost?** Multiply input and output token counts by their per-million-token rates and sum. Track fallback consumption and compare estimates against gateway accounting.
20. **How would you A/B test a prompt?** Run fixed fixtures against versioned prompts, score schema validity and supported observations, then compare latency and tokens. Keep financial side effects off in the evaluation harness.

### Intake and accounts payable

21. **Why support PDF and images separately?** A digital PDF can expose text directly. Scans and images usually need OCR. Each path needs bounded parsing and useful evidence locations.
22. **How do you decide when OCR is needed?** Try PDF text extraction first. Use OCR for pages with insufficient text if the configured OCR executable is available.
23. **What is extraction confidence?** It summarizes extraction completeness or heuristics. It is distinct from fraud risk and from a calibrated probability of field correctness.
24. **What does three-way matching compare?** Supplier invoice claims are compared with purchase-order terms and recorded goods or service receipt. Compare quantities, amounts, vendor and currency before settlement.
25. **Why use Decimal and integer cents?** Decimal captures input monetary values without binary float approximation. Integer cents allow exact ledger entries and a zero-sum check.
26. **What happens when a date or currency is missing?** Validation produces a finding. The deterministic router can require information and leave financial execution blocked until required evidence exists.
27. **How are duplicate invoices distinguished from repeat uploads?** A duplicate business obligation is identified from tenant, vendor and normalized invoice number. A repeat file or request has a separate content or request identity.
28. **Why does validation re-check duplicate evidence near registration?** Two workers can observe the same prior absence. A write transaction and a unique registration serialize the decisive check.
29. **Would you support invoices in multiple currencies?** Add ISO currency minor-unit rules and explicit policy context. Balance each currency independently and model conversion as distinct journal transactions.
30. **How would you evaluate OCR?** Use ground-truth fields from known synthetic digital and scanned documents. Report accuracy by field and by input class, retaining the OCR engine and settings.

### Retrieval and vectors

31. **What counts as grounded evidence?** A returned clause identifies a source and version and includes enough text to substantiate the route context. Retrieval rank alone cannot prove a clause applies.
32. **Why combine lexical and semantic scores?** Lexical retrieval recognizes exact policy IDs and AP terminology. Semantic features allow related phrases. Both contribute evidence when a query lacks one of those signals.
33. **What does the offline vector component encode?** Use the local embedding implementation to inspect how terms map into a fixed-dimensional vector. A deterministic embedding makes offline runs reproducible.
34. **Where do you enforce access control in retrieval?** Filter eligible versions by tenant and role before ranking. Also filter by the transaction's effective date to prevent outdated clauses from appearing.
35. **What does abstention look like?** When no relevant authorized clause passes retrieval, omit the citation and route missing evidence according to policy.
36. **Why keep authorization outside RAG?** Policy retrieval ranks explanatory text. Authorization checks current trusted inputs and explicit versioned financial rules, so a highly ranked passage cannot grant authority.
37. **How would pgvector help?** It stores embeddings near source metadata, allowing SQL predicates and vector similarity in the same query. Approximate indexes are sensible after measuring scale and recall.
38. **Why evaluate recall after adding filters?** ANN search can reject early candidates after applying selective filters. Verify top-k recall over eligible clauses and compare to exact matching.
39. **How would you version the policy corpus?** Assign stable document identifiers, append effective-dated versions, retain provenance and explicit end dates, and link audit citations to the exact version.
40. **What makes a useful retrieval test?** Label the expected effective clause for realistic questions. Check top-k recall, precision, tenant filtering, outdated-version exclusion and abstention.

### Fraud and evaluation

41. **Why mix rules and models?** Rules encode clear business constraints such as a duplicate number. Models surface unusual combinations of otherwise valid features.
42. **What does an Isolation Forest learn?** It partitions feature space randomly. Rare observations tend to need fewer splits to isolate. The score ranks unusual observations under the fitted distribution.
43. **Why can risk differ from model anomaly?** Risk also includes deterministic evidence and policy consequences. A known blocked vendor can merit rejection even if its amount or frequency is common.
44. **Why split the dataset by vendor?** Invoices from the same vendor share attributes and behavior. Keeping a vendor in one partition reduces identity leakage and overoptimistic performance.
45. **What does average precision tell you?** It summarizes precision-recall ranking across thresholds and is useful when positive cases are rare. Report prevalence to interpret it.
46. **How would you pick an operational threshold?** Evaluate missed cases against false-alert volume at different thresholds and choose one within review capacity. Check results by vendor and scenario.
47. **When is false-positive rate valuable?** It measures flagged legitimate cases divided by all legitimate cases. Multiply by expected daily legitimate volume to plan investigation staffing.
48. **How would you explain an anomaly?** Show deterministic findings and the feature values or deviations that influenced triage. Use validated model attribution where implemented.
49. **Where does Custodian use SHAP?** The optional training run uses a linear explainer on vendor-disjoint test cases. The runtime instead exposes a lightweight per-case contribution list from the standardized logistic features. Use attribution to explain a prediction and examine test behavior.
50. **What would MLflow track?** Generator seed, grouped split configuration, model parameters, metrics, model version and artifact lineage. Record whether a run was actually registered and deployed.

### Identity, policy and security

51. **What is the demo identity boundary?** A loopback-only issuer creates short-lived opaque tokens for fictional roles, and persistence stores their digests. Disable the demo issuer when evaluating OIDC.
52. **What does the OIDC adapter validate?** It checks issuer, audience, timing and identity claims, and verifies the signature against the configured JWKS and algorithm. It requires one recognized role and a tenant claim.
53. **Why derive tenant from an identity claim?** A query or form value is caller-controlled. Trusted identity scope is part of authorization for each object and data view.
54. **What is segregation of duties here?** The stored request submitter and reviewer must be distinct. The reviewer must also hold the role required for the current route.
55. **Why check policy twice?** Initial routing chooses the case path. Execution reloads trusted current state before modifying the ledger. This limits time-of-check versus time-of-use failures.
56. **How is OPA optional and still fail-closed?** Without an OPA URL the deterministic application rules govern the demo. When configured, OPA becomes a required extra gate and unknown or unavailable decisions block the action.
57. **What does the emergency stop control?** The tenant-scoped switch blocks dispatch and protected operations that recheck it. Its scope and propagation should be explicit when adding worker replicas.
58. **How does upload validation protect document access?** Check file size and known signatures, bound extraction, store bytes without using the filename as a filesystem path, and serve originals through a role and tenant check.
59. **How do you evaluate prompt injection defense here?** Use synthetic instructions embedded in an invoice and assert that they stay outside the authorized action fields. Test that routing and posting still depend on validation and reviewer policy.
60. **How would you secure an Internet-facing edition?** Put OIDC and TLS at the boundary, isolate parser and worker execution, add tenant-aware quotas, restrict egress and record externally anchored audit evidence.

### Database, ledger and API

61. **Why use a modular monolith?** Financial changes, durable jobs and audit writes can share a transaction in the local deployment. Separate services only where isolation or scale justifies distributed recovery.
62. **What makes a payment idempotent?** Tie its identity to the case and enforce uniqueness within a settlement transaction. A retry checks the durable result instead of assuming a timed-out request failed.
63. **What is a balanced journal?** Each simulated original payment debits accounts payable and credits sandbox cash by equal amounts. A reversal applies the opposite signs.
64. **What evidence establishes reconciliation?** The payment amount and expected account directions match the component journal lines. Aggregate balance alone could hide offsetting mistakes in individual payments.
65. **How does a hash chain work?** Canonical event data and the previous hash produce the next hash. A verifier rebuilds the sequence and flags inconsistency.
66. **What can an audit chain miss?** An actor with full storage control can recompute a changed chain. Retain independently trusted chain heads or signed external records to detect full rewrites or truncation.
67. **What does the API return after intake?** A 202 response identifies the persisted case. The browser can query state or subscribe to its authenticated event stream.
68. **What does the SSE stream guarantee?** It reports snapshots while a case is active. Persistent case state and audit rows remain the recovery source after a disconnect.
69. **What changes in a PostgreSQL migration?** Review SQLite-specific queries and locking, implement migrations and per-tenant constraints, and exercise payment, queue and audit consistency with multiple transactions.
70. **When would Redis or Celery help?** Redis can back distributed rate limits or a broker. Celery helps dispatch independent workers, but acknowledged delivery needs durable deduplication and reconciliation with database state.

### Operations, testing and system design

71. **What do liveness and readiness check?** Liveness confirms that the API responds. Readiness additionally tests database access. Evaluate external dependencies separately when they are optional.
72. **Why do Prometheus metrics avoid invoice IDs?** Resource IDs make time-series cardinality unbounded and can expose tenant information. Keep per-case correlation in restricted logs or audit records.
73. **What is worth measuring in OpenTelemetry spans?** Measure API ingress, document parsing, case claims, checkpoint work, gateway calls and settlement transactions. Use bounded labels and verify capture across asynchronous execution.
74. **What makes the local benchmark meaningful?** It reports requests, clients, failures, throughput and percentiles for a specified endpoint. Health request measurements describe transport and API overhead only.
75. **What do CI checks cover?** Inspect the workflow for dependency installation, lint and type checks, tests, build and container smoke, and secret and dependency scans. Report actual CI runs separately from configuration.
76. **How would you test process death mid-payment?** Interrupt the worker after statement execution in a temporary database, reopen the store, retry the case, and verify one payment, balanced entries and consistent audit evidence.
77. **How would you add more workers?** Use durable lease ownership and fencing, migrate to a store with stronger concurrency support, and prove retries and transaction isolation under realistically parallel work.
78. **What breaks if policy storage is unavailable?** Where policy evidence is required, stop or requeue the protected operation. Keep a clear status and avoid representing an undefined decision as permission.
79. **What is the hardest trade-off to defend?** SQLite and a local worker make the demo inexpensive and reproducible, while constraining workload isolation and horizontal scale. Tie a migration decision to contention and recovery evidence.
80. **What must happen before real financial use?** A separate production design needs security and regulatory review, robust identity and retention, payment control integration, validated datasets and operational controls. This synthetic implementation provides an engineering demonstration.
