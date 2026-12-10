# Technology decisions

| Concern | Choice and rationale |
|---|---|
| API | FastAPI and Pydantic offer one typed request boundary and generated OpenAPI |
| Runtime | LangGraph is the intended checkpointed runtime. Keep a deterministic core that can be tested without model credentials |
| Storage | Use local durable relational state for the offline demo. Validate PostgreSQL/pgvector independently before claiming enterprise compatibility |
| Monetary arithmetic | Use decimal input and integer minor units in the journal to permit exact balancing |
| Retrieval | Combine keyword scoring and semantic signals with tenant, effective-date and version filtering. Treat evidence as separate from authorization |
| Identity | Centralize role checks. Use OIDC claims with issuer, audience, expiry and signing-key validation when a configured identity provider is available |
| Policy | Keep final decisions in deterministic, versioned rules. Use OPA for independent policy evaluation where integrated and verified |
| Asynchrony | Prefer durable job state over ephemeral request-scoped tasks. Use external queue infrastructure if throughput and worker isolation justify it |
| AI providers | Offline mode keeps the demo reproducible. Provider-specific structured outputs remain advisory and get revalidated inside the API boundary |
| Evaluation | Compare rules and anomaly models on synthetic, held-out cases. Preserve splits by vendor where a leakage path exists |

## Research

- Durable execution requires persisted checkpoints and a stable thread identifier. Interrupt resumes re-enter the waiting node, so side effects before an interrupt require idempotency. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
- Structured model outputs and typed tools still require service-layer validation and authorization. [LangChain structured output](https://docs.langchain.com/oss/python/langchain/structured-output), [LiteLLM documentation](https://docs.litellm.ai/docs/)
- Filter the candidate set before returning policy passages. Evaluate hybrid search against known-relevant clauses. [pgvector hybrid search](https://github.com/pgvector/pgvector#hybrid-search)
- Institutional governance, zero-trust decisions and prompt injection prevention inform the trust boundaries. [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework), [NIST Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final), [OPA documentation](https://www.openpolicyagent.org/docs), [OWASP LLM guidance](https://genai.owasp.org/)
- Keep tracing tags low-cardinality and correlate events by internal identifiers in logs. [OpenTelemetry concepts](https://opentelemetry.io/docs/concepts/), [Prometheus instrumentation](https://prometheus.io/docs/practices/instrumentation/)
- Use ranking and alert-volume metrics to choose an anomaly threshold. Analyze grouped splits for entity leakage. [Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html), [GroupKFold](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html), [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/)

## Host baseline

The Windows host has Python 3.12.7 and Node 20.14.0. The isolated backend lock uses FastAPI 0.166.0, Pydantic 2.14.4, LangGraph 1.3.1, SQLite checkpoint adapter 3.1.3 and Uvicorn 0.56.0. Registry metadata and a local install verified the Python 3.12 combination. The repository's manifests distinguish runtime pins from development dependencies. [FastAPI releases](https://pypi.org/project/fastapi/) · [LangGraph releases](https://pypi.org/project/langgraph/) · [Next.js runtime requirements](https://nextjs.org/docs/app/getting-started/installation)
