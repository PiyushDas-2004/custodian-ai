import json
import os
from uuid import uuid4

import pytest

from app.rag import index_catalog, search


@pytest.mark.skipif(
    not os.environ.get("CUSTODIAN_TEST_POLICY_VECTOR_DSN"),
    reason="Configure a scratch PostgreSQL/pgvector instance for this integration test.",
)
def test_pgvector_index_and_tenant_isolation(tmp_path, monkeypatch):
    dsn = os.environ["CUSTODIAN_TEST_POLICY_VECTOR_DSN"]
    tenant = f"test-{uuid4()}"
    path = tmp_path / "catalog.json"
    records = [
        {"id": "PUBLIC", "title": "Routine invoice review", "version": 1, "effective": "2025-01-01",
         "clauses": [{"clause": "1", "text": "Invoice review checks payment evidence."}]},
        {"id": "TENANT", "title": "Restricted payment evidence", "version": 1, "effective": "2025-01-01",
         "tenant": tenant, "roles": ["compliance"],
         "clauses": [{"clause": "1", "text": "Unique redwood payment evidence."}]},
    ]
    path.write_text(json.dumps(records), encoding="utf-8")
    monkeypatch.setenv("CUSTODIAN_POLICY_CATALOG", str(path))
    monkeypatch.setenv("CUSTODIAN_POLICY_VECTOR_DSN", dsn)
    assert index_catalog(dsn) == 2
    assert index_catalog(dsn) == 2
    assert search("unique redwood", tenant, "compliance")[0]["id"] == "TENANT"
    assert search("unique redwood", tenant, "operator") == []
    assert search("unique redwood", "other", "compliance") == []
    assert search("invoice", "other", "operator")[0]["id"] == "PUBLIC"
    supplemental = {
        "_tenant": tenant, "id": "EXTRA", "title": "Tenant invoice standards", "version": 1,
        "clause": "1", "text": "Specific invoice payment policy.",
    }
    assert {match["id"] for match in search(
        "invoice", tenant, "compliance", extra_chunks=[supplemental],
    )} == {"EXTRA", "PUBLIC"}
    assert {match["id"] for match in search(
        "invoice", "other", "compliance", extra_chunks=[supplemental],
    )} == {"PUBLIC"}

    records[0]["clauses"][0]["text"] = "Invoice review verifies the receipt and vendor master."
    path.write_text(json.dumps(records), encoding="utf-8")
    with pytest.raises(RuntimeError, match="index is stale"):
        search("invoice", "other", "operator")
    index_catalog(dsn)
    assert "receipt" in search("invoice", "other", "operator")[0]["text"]
