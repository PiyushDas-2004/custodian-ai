from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import Database
from app.governance import Denied, Principal, check_review, new_session
from app.intelligence import demo_document
from app.main import create_app
from app.payables import post_payment


def login(client, role):
    response = client.post("/api/auth/demo", json={"role": role})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def upload(client, auth, scenario):
    response = client.post("/api/invoices", headers=auth,
                           files={"file": (scenario + ".pdf", demo_document(scenario), "application/pdf")})
    assert response.status_code == 202, response.text
    return response.json()["id"]


def status(client, auth, uid):
    response = client.get(f"/api/invoices/{uid}", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def review(client, auth, uid, action="approve"):
    return client.post(f"/api/invoices/{uid}/decisions", headers=auth,
                       json={"action": action, "reason": "Synthetic case reviewed"})


def drain(client):
    for _ in range(12):
        if not client.app.state.workflow.run_once():
            return
    pytest.fail("Workflow queue did not drain")


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("CUSTODIAN_ENGINE", "langgraph")
    monkeypatch.setenv("CUSTODIAN_DEMO", "1")
    monkeypatch.setenv("CUSTODIAN_RETRY_DELAY_MS", "0")
    monkeypatch.delenv("CUSTODIAN_OPA_URL", raising=False)
    db = Database(tmp_path / "payables.sqlite3")
    with TestClient(create_app(db, start_worker=False)) as client:
        yield client, db


@pytest.mark.parametrize(("scenario", "expected"), [
    ("standard", "paid"), ("high_value", "awaiting_approval"), ("missing", "needs_information"),
    ("mismatch", "needs_information"), ("suspicious", "rejected"), ("injection", "needs_information"),
])
def test_document_routes(local, scenario, expected):
    client, _ = local
    auth = login(client, "operator")
    uid = upload(client, auth, scenario)
    drain(client)
    result = status(client, auth, uid)
    assert result["status"] == expected, result
    assert result["risk"]["score_type"] == "triage_score"
    assert result["citations"]
    assert "DEMO_SENTINEL" not in str(result)
    runs = client.get("/api/runs", headers=auth).json()
    assert runs["total"] >= 8
    assert all(row["invoice_id"] == uid and row["duration_ms"] >= 0 for row in runs["items"])
    assert client.get(f"/api/invoices/{uid}/document", headers=auth).content == demo_document(scenario)
    event = client.get(f"/api/invoices/{uid}/events", headers=auth)
    assert event.status_code == 200 and expected in event.text


@pytest.mark.parametrize(("action", "expected"), [
    ("approve", "paid"), ("reject", "rejected"), ("request_info", "needs_information"),
])
def test_manager_decisions_after_restart(local, action, expected):
    client, db = local
    operator = login(client, "operator")
    manager = login(client, "manager")
    uid = upload(client, operator, "high_value")
    drain(client)
    assert status(client, operator, uid)["status"] == "awaiting_approval"
    assert status(client, operator, uid)["review"] == {"actions": [], "history": []}
    assert status(client, manager, uid)["review"]["actions"] == ["approve", "reject", "request_info", "escalate"]
    assert status(client, login(client, "compliance"), uid)["review"]["actions"] == []
    assert review(client, operator, uid).status_code == 403
    with TestClient(create_app(db, start_worker=False)) as restarted:
        assert review(restarted, manager, uid, action).status_code == 200
        drain(restarted)
        detail = status(restarted, operator, uid)
        assert detail["status"] == expected
        assert detail["review"]["actions"] == []
        assert [(entry["action"], entry["role"], entry["reason"]) for entry in detail["review"]["history"]] == [
            (action, "manager", "Synthetic case reviewed"),
        ]
        assert status(restarted, login(restarted, "analyst"), uid)["review"]["history"] is None
        assert review(restarted, manager, uid, action).status_code == 409


def test_ledger_reversal_and_audit_reconstruction(local):
    client, db = local
    operator = login(client, "operator")
    auditor = login(client, "auditor")
    compliance = login(client, "compliance")
    uid = upload(client, operator, "standard")
    drain(client)
    invoice = status(client, operator, uid)
    ref = invoice["payment_ref"]
    assert ref.startswith("SIM-")
    with db.open(write=True) as connection:
        row = connection.execute("SELECT * FROM invoices WHERE id=?", (uid,)).fetchone()
        assert post_payment(connection, row, engine="langgraph") == ref
    reversed_url = f"/api/payments/{ref}/reverse"
    data = {"reason": "Synthetic reversal exercise"}
    assert client.post(reversed_url, json=data, headers=operator).status_code == 403
    first = client.post(reversed_url, json=data, headers=compliance).json()
    second = client.post(reversed_url, json=data, headers=compliance).json()
    assert first == second
    payments = client.get("/api/payments", headers=auditor).json()
    assert payments["total"] == 2 and all(row["reconciled"] for row in payments["items"])
    assert sum(entry["cents"] for row in payments["items"] for entry in row["ledger"]) == 0
    assert client.get("/api/overview", headers=auditor).json()["paid_total"] == "0.00"
    assert status(client, operator, uid)["status"] == "reversed"
    assert client.get("/api/audit/export", headers=operator).status_code == 403
    audit = client.get("/api/audit/export", headers=auditor).json()
    assert audit["chain_valid"]
    assert {item["kind"] for item in audit["events"] if item["invoice_id"] == uid} >= {
        "invoice_received", "evidence_recorded", "sandbox_payment", "sandbox_reversal",
    }
    with db.open(write=True) as connection:
        connection.execute("UPDATE audit SET detail='{}' WHERE kind='evidence_recorded'")
    assert not client.get("/api/audit/export", headers=auditor).json()["chain_valid"]


def test_duplicate_invoice_and_receipt(local):
    client, _ = local
    auth = login(client, "operator")
    first = upload(client, auth, "standard")
    duplicate = upload(client, auth, "duplicate")
    different_number = demo_document("standard").replace(b"INV-1001", b"INV-8080")
    response = client.post("/api/invoices", headers=auth,
                           files={"file": ("another.pdf", different_number, "application/pdf")})
    assert response.status_code == 202
    other_number = response.json()["id"]
    drain(client)
    assert status(client, auth, first)["status"] == "paid"
    assert status(client, auth, duplicate)["status"] == "rejected"
    assert status(client, auth, other_number)["status"] == "failed"
    assert client.get("/api/payments", headers=auth).json()["total"] == 1


def test_cross_tenant_and_input_authorization(local):
    client, db = local
    operator = login(client, "operator")
    analyst = login(client, "analyst")
    uid = upload(client, operator, "standard")
    with db.open(write=True) as connection:
        token, _ = new_session(connection, "operator", "separate-fictional-tenant")
    other = {"Authorization": f"Bearer {token}"}
    assert client.get(f"/api/invoices/{uid}", headers=other).status_code == 404
    assert client.get(f"/api/invoices/{uid}/document", headers=other).status_code == 404
    assert client.get("/api/invoices", headers=other).json()["total"] == 0
    assert client.get("/api/invoices", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get("/api/invoices").status_code == 401
    bad_file = {"file": ("evidence.pdf", b"plain text", "application/pdf")}
    assert client.post("/api/invoices", headers=analyst, files=bad_file).status_code == 403
    assert client.post("/api/invoices", headers=operator, files=bad_file).status_code == 415
    assert client.get(f"/api/invoices/{uid}/document", headers=analyst).status_code == 403
    assert client.post("/api/controls/stop", headers=operator, json={"stopped": True}).status_code == 403


def test_separation_of_duties_and_unapproved_payout(local):
    client, db = local
    operator = login(client, "operator")
    uid = upload(client, operator, "high_value")
    drain(client)
    with db.open(write=True) as connection:
        row = connection.execute("SELECT * FROM invoices WHERE id=?", (uid,)).fetchone()
        with pytest.raises(Denied, match="Independent"):
            check_review(row, Principal(row["submitted_by"], row["tenant"], "manager"), "approve")
        connection.execute("UPDATE invoices SET status='processing' WHERE id=?", (uid,))
        with pytest.raises(Denied, match="approval is absent"):
            post_payment(connection, row, engine="test")
    assert client.get("/api/payments", headers=operator).json()["total"] == 0


def test_concurrent_approval_and_escalation(local):
    client, _ = local
    operator = login(client, "operator")
    manager = login(client, "manager")
    compliance = login(client, "compliance")
    uid = upload(client, operator, "high_value")
    drain(client)
    assert review(client, manager, uid, "escalate").json()["route"] == "compliance"
    assert review(client, manager, uid).status_code == 403
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = sorted(pool.map(lambda _: review(client, compliance, uid).status_code, range(2)))
    assert codes == [200, 409]
    drain(client)
    assert client.get("/api/payments", headers=operator).json()["total"] == 1


@pytest.mark.parametrize("returns", ["offline", "deny"])
def test_external_policy_fails_closed(local, monkeypatch, returns):
    client, _ = local
    operator = login(client, "operator")
    auditor = login(client, "auditor")
    uid = upload(client, operator, "standard")
    monkeypatch.setenv("CUSTODIAN_OPA_URL", "https://example.invalid/policy")
    def policy(*args, **kwargs):
        if returns == "deny":
            return httpx.Response(200, json={"result": False}, request=httpx.Request("POST", args[0]))
        raise httpx.ConnectError("Service unavailable")
    monkeypatch.setattr(httpx, "post", policy)
    drain(client)
    assert status(client, operator, uid)["status"] == "failed"
    assert client.get("/api/payments", headers=operator).json()["total"] == 0
    audit = client.get("/api/audit", headers=auditor).json()["items"]
    if returns == "offline":
        failures = [item for item in audit if item["kind"] == "workflow_failure"]
        assert len(failures) == 3
        assert all(item["detail"]["category"] == "policy_unavailable" for item in failures)


def test_stop_resumes_and_lease_recovery(local):
    client, db = local
    operator = login(client, "operator")
    admin = login(client, "admin")
    uid = upload(client, operator, "standard")
    assert client.post("/api/controls/stop", headers=admin, json={"stopped": True}).json()["stopped"]
    assert not client.app.state.workflow.run_once()
    assert status(client, operator, uid)["status"] == "queued"
    assert not client.post("/api/controls/stop", headers=admin, json={"stopped": False}).json()["stopped"]
    with db.open(write=True) as connection:
        connection.execute("UPDATE invoices SET status='processing',attempts=1,active_at=? WHERE id=?",
                           ("2022-01-01T00:00:00+00:00", uid))
    drain(client)
    assert status(client, operator, uid)["status"] == "paid"
    assert "custodian_invoices" in client.get("/metrics").text


def test_oidc_valid_signed_token(local, monkeypatch):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    client, _ = local
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer = "https://identity.example.invalid/realms/demo"
    monkeypatch.setenv("CUSTODIAN_DEMO", "0")
    monkeypatch.setenv("CUSTODIAN_OIDC_ISSUER", issuer)
    monkeypatch.setenv("CUSTODIAN_OIDC_JWKS", issuer + "/certs")
    monkeypatch.setenv("CUSTODIAN_OIDC_AUDIENCE", "custodian-api")
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_key_from_jwt", lambda self, token: type(
        "Key", (), {"key": private_key.public_key()},
    )())
    import time
    token = jwt.encode({"iss": issuer, "aud": "custodian-api", "sub": "test-user", "tenant": "alpha",
                        "realm_access": {"roles": ["auditor"]}, "iat": int(time.time()), "exp": int(time.time()) + 60},
                       private_key, algorithm="RS256")
    response = client.get("/api/audit", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert client.post("/api/auth/demo", json={"role": "operator"}).status_code == 404


def test_local_mode_has_same_approval_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("CUSTODIAN_ENGINE", "local")
    monkeypatch.setenv("CUSTODIAN_DEMO", "1")
    db = Database(tmp_path / "local.sqlite3")
    with TestClient(create_app(db, start_worker=False)) as client:
        operator = login(client, "operator")
        uid = upload(client, operator, "high_value")
        drain(client)
        assert status(client, operator, uid)["status"] == "awaiting_approval"
        assert review(client, login(client, "manager"), uid).status_code == 200
        drain(client)
        assert status(client, operator, uid)["status"] == "paid"


def test_versioned_policy_publication_access_and_abstention(local):
    client, db = local
    operator = login(client, "operator")
    compliance = login(client, "compliance")
    first = {"id": "TEN-PROCEDURE", "title": "Fictional Quillstone Procedure", "version": 1,
             "effective": "2020-02-01", "roles": ["compliance"],
             "clauses": [{"clause": "1.1", "text": "Quillstone cases require a fictional blue receipt."}]}
    assert client.post("/api/policies", headers=operator, json=first).status_code == 403
    assert client.post("/api/policies", headers=compliance, json=first).status_code == 201
    assert client.post("/api/policies", headers=compliance, json=first).status_code == 409
    assert client.post("/api/policies", headers=compliance, json={
        **first, "version": 2, "effective": "2099-01-01", "title": "Scheduled Quillstone Procedure",
    }).status_code == 201
    with db.open(write=True) as connection:
        token, _ = new_session(connection, "compliance", "another-tenant")
    other = {"Authorization": f"Bearer {token}"}
    for identity in (operator, other):
        result = client.get("/api/policies/search?q=Quillstone", headers=identity).json()
        assert result["answer"]["status"] == "insufficient_evidence"
    result = client.get("/api/policies/search?q=Quillstone", headers=compliance).json()
    assert result["items"][0]["version"] == 1
    assert result["answer"]["status"] == "grounded"
    assert client.get("/api/policies/versions", headers=compliance).json()["total"] == 2
    assert client.get("/api/policies/versions", headers=other).json()["total"] == 0


def test_background_worker_and_integrated_demo_seed(tmp_path, monkeypatch):
    monkeypatch.setenv("CUSTODIAN_ENGINE", "langgraph")
    monkeypatch.setenv("CUSTODIAN_DEMO", "1")
    db = Database(tmp_path / "background.sqlite3")
    with TestClient(create_app(db)) as client:
        operator = login(client, "operator")
        assert client.get("/ready").json()["status"] == "ready"
        assert client.get("/health").json()["engine"] == "langgraph"
        response = client.post("/api/demo/seed", headers=operator)
        assert response.status_code == 202
        assert response.json()["total"] == 5
        assert client.post("/api/demo/seed", headers=operator).json()["total"] == 0
        deadline = monotonic() + 20
        while monotonic() < deadline:
            overview = client.get("/api/overview", headers=operator).json()
            if overview["counts"].get("queued", 0) + overview["counts"].get("processing", 0) == 0:
                break
            sleep(0.12)
        assert overview["counts"] == {"awaiting_approval": 1, "needs_information": 2, "paid": 1, "rejected": 1}
        assert overview["average_processing_ms"] > 0
        assert overview["agent_counts"]["completed"] >= 40
        assert overview["model_tokens"] == 0


def test_unreadable_document_holds_for_information(local):
    client, _ = local
    operator = login(client, "operator")
    response = client.post("/api/invoices", headers=operator,
                           files={"file": ("incomplete.pdf", b"%PDF-1.4\n", "application/pdf")})
    assert response.status_code == 202
    drain(client)
    invoice = status(client, operator, response.json()["id"])
    assert invoice["status"] == "needs_information"
    assert any(item["code"] == "DOCUMENT_UNREADABLE" for item in invoice["findings"])
    assert client.get("/api/payments", headers=operator).json()["total"] == 0
