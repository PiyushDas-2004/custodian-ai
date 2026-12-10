# Policy retrieval

The bundled catalogue uses fictional policy clauses with explicit source identifiers and version and effective-date metadata. Query processing finds relevant evidence for a case. The authorization layer decides protected operations from structured policy inputs. Check that every returned citation points to the effective version of the authorized source and that retrieval can abstain on unsupported topics.

A compliance officer can publish an effective-dated, tenant-scoped version through the API. New versions participate in advisory lookups subject to their role visibility and effective date. The real settlement rules remain versioned separately and require an authorized code or policy change.

Keyword and semantic signals address different failures. Keyword retrieval is helpful for policy identifiers and field names, while semantic retrieval is helpful for related phrases. Benchmark relevance using a labeled set and include empty or mismatched queries. Tune ranking against the intended corpus. [pgvector hybrid search design](https://github.com/pgvector/pgvector#hybrid-search)

The pgvector adapter indexes the bundled catalogue and combines database vector ranking with local scoring. It restricts database candidates to already-eligible chunk IDs and falls back to local scoring if the index is absent or stale. Install the optional psycopg binary client and set `CUSTODIAN_POLICY_VECTOR_DSN` for native usage. See [vector deployment](DEPLOYMENT.md#vector-index).
