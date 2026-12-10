import json
from datetime import date
from io import BytesIO

import httpx
import pytest
from PIL import Image

from app import intelligence, model_advisory
from app.fraud import assess
from app.rag import answer, catalog, search


@pytest.mark.parametrize(("scenario", "total", "missing", "unexpected"), [
    ("standard", "1050.00", [], False),
    ("high_value", "12600.00", [], False),
    ("mismatch", "1600.00", [], False),
    ("suspicious", "1050.00", [], False),
    ("missing", "1050.00", ["po_number"], False),
    ("duplicate", "1050.00", [], False),
    ("injection", "1050.00", [], True),
])
def test_synthetic_pdf(scenario, total, missing, unexpected):
    pdf = intelligence.demo_document(scenario)
    first_page = intelligence.read_document(pdf, "Invoice.PDF")
    invoice = intelligence.extract_invoice(first_page)
    assert invoice["total"] == total
    assert invoice["missing_fields"] == missing
    assert invoice["unexpected_content"] is unexpected
    assert invoice["evidence"]["total"] == [{"page": 1, "line": 11 if not missing else 10}]
    assert not invoice.get("notes")


def test_mixed_pages_and_conflicting_evidence():
    result = intelligence.extract_invoice(
        ["Invoice\nInvoice Number: INV-1001\nTotal: 100.00", "Page 2 of 2\nTotal: 200.00\nItem: part | 1 | 100.00"],
    )
    assert result["line_items"] == [{"description": "part", "quantity": "1", "unit_price": "100.00"}]
    assert result["conflicting_fields"] == ["total"]
    assert result["total"] is None
    assert result["evidence"]["line_items"] == [{"page": 2, "line": 3}]


@pytest.mark.parametrize(("data", "name"), [
    (b"", "blank.pdf"), (b"Fictional invoice", "invoice.pdf"),
    (b"%PDF-1.4\nunsupported", "invoice.pdf"),
    (b"%PDF-1.4\nunsupported", "invoice.jpeg"), (b"anything", "invoice.html"),
])
def test_document_rejects_invalid_container(data, name):
    with pytest.raises(intelligence.DocumentError):
        intelligence.read_document(data, name)


@pytest.mark.parametrize("format_name", ["PNG", "JPEG"])
def test_raster_dispatch(monkeypatch, format_name):
    buf = BytesIO()
    Image.new("RGB", (50, 20), "white").save(buf, format_name)
    monkeypatch.setattr(intelligence, "_ocr", lambda image: f"Invoice Number: INV-{image.width}")
    assert intelligence.read_document(buf.getvalue(), f"sample.{format_name.lower()}") == ["Invoice Number: INV-50"]


def test_fraud_history_and_deterministic_signals():
    invoice = {
        "invoice_number": "INV-5000", "vendor_id": "V-10", "total": "4950.00",
        "payment_details": "SANDBOX-10", "po_number": "PO-10", "invoice_date": "2026-12-03",
    }
    history = [
        {**invoice, "invoice_number": "INV-5001", "payment_details": "SANDBOX-11",
         "invoice_date": "2026-12-02"},
        {**invoice, "vendor_id": "V-OTHER"},
    ]
    result = assess(invoice, [], history)
    assert result["score"] == 100
    assert result["category"] == "high"
    assert result["evidence"]["vendor_history_count"] == 1
    assert any("approval limit" in item for item in result["indicators"])
    assert any("payment reference" in item for item in result["indicators"])


def test_policy_scope_version_and_abstention(monkeypatch, tmp_path):
    policy = tmp_path / "policies.json"
    policy.write_text(json.dumps([
        {"id": "TEST", "title": "Ownership", "version": 1, "effective": "2024-01-01",
         "clauses": [{"clause": "1", "text": "Ownership predecessor."}]},
        {"id": "TEST", "title": "Ownership", "version": 2, "effective": "2025-01-01",
         "roles": ["admin"], "clauses": [{"clause": "1", "text": "Updated new ownership."}]},
        {"id": "LIMITED", "title": "Tenant marker", "version": 1, "effective": "2024-01-01",
         "tenant": "A", "clauses": [{"clause": "1", "text": "Synthetic tenant evidence."}]},
    ]), encoding="utf-8")
    monkeypatch.setenv("CUSTODIAN_POLICY_CATALOG", str(policy))
    assert catalog("B", "operator", as_of=date(2025, 1, 2)) == []
    earlier = catalog("B", "operator", as_of=date(2024, 5, 1))
    assert earlier[0]["version"] == 1
    assert search("ownership", "B", "admin", as_of=date(2025, 5, 1))[0]["version"] == 2
    assert search("synthetic tenant evidence", "A", "operator")[0]["id"] == "LIMITED"
    assert answer("rainbows", "B", "operator")["status"] == "insufficient_evidence"


@pytest.mark.parametrize("schema_enabled", [False, True])
def test_advisory_minimized_context_and_invalid_primary_fallback(monkeypatch, schema_enabled):
    monkeypatch.setenv("CUSTODIAN_MODEL_MODE", "live")
    monkeypatch.setenv("CUSTODIAN_LLM_JSON_SCHEMA", "1" if schema_enabled else "0")
    monkeypatch.setenv("CUSTODIAN_LLM_URL", "http://gateway.local/v1")
    monkeypatch.setenv("CUSTODIAN_LLM_KEY", "synthetic-fixture-key")
    monkeypatch.setenv("CUSTODIAN_LLM_ALLOWLIST", "primary,backup")
    monkeypatch.setenv("CUSTODIAN_LLM_MODEL", "primary")
    monkeypatch.setenv("CUSTODIAN_LLM_FALLBACK", "backup")
    client = httpx.Client
    requests = []

    def gateway(request):
        body = json.loads(request.content)
        requests.append(body)
        assert "SYNTHETIC-FIXTURE-SENTINEL" not in request.content.decode()
        assert body["max_tokens"] == 180
        if schema_enabled:
            spec = body["response_format"]
            assert spec["type"] == "json_schema"
            assert spec["json_schema"]["strict"] is True
            assert set(spec["json_schema"]["schema"]["required"]) == {"observation", "evidence_tag"}
        else:
            assert body["response_format"] == {"type": "json_object"}
        output = {"observation": "Review tier is low.", "evidence_tag": "review_index"}
        if body["model"] == "primary":
            output["approve"] = True
        return httpx.Response(200, json={
            "choices": [{"message": {"content": json.dumps(output)}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        })

    monkeypatch.setattr(model_advisory.httpx, "Client", lambda **kw: client(
        transport=httpx.MockTransport(gateway), **kw,
    ))
    report = model_advisory.summarize(
        {"invoice_number": "SYNTHETIC-FIXTURE-SENTINEL"},
        {"score": 0, "category": "low", "indicators": []},
    )
    assert report["mode"] == "live"
    assert report["alias"] == "backup"
    assert report["prompt_tokens"] == 200
    assert report["attempts"][0]["status"] == "invalid_output"
    assert len(requests) == 2
