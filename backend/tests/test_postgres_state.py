import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import Database
from app.governance import new_session
from app.intelligence import demo_document
from app.main import create_app
from app.migrate_state import TABLES, import_state
from test_workflow import drain, login, review, status, upload


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def get(client, path, auth):
    response = client.get(path, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.skipif(not os.getenv("CUSTODIAN_TEST_STATE_DSN"), reason="requires a disposable PostgreSQL database")
def test_sqlite_postgres_cutover(tmp_path, monkeypatch):
    dsn = os.environ["CUSTODIAN_TEST_STATE_DSN"]
    monkeypatch.setenv("CUSTODIAN_ENGINE", "langgraph")
    monkeypatch.setenv("CUSTODIAN_DEMO", "1")
    monkeypatch.setenv("CUSTODIAN_MODEL_MODE", "offline")
    monkeypatch.delenv("CUSTODIAN_OPA_URL", raising=False)
    source = Database(tmp_path / "source.sqlite3")
    assert source.path is not None
    checkpoint_path = source.path.with_suffix(".checkpoints.sqlite3")
    with TestClient(create_app(source, start_worker=False)) as before:
        operator, manager, compliance, auditor = (login(before, role) for role in
                                                   ("operator", "manager", "compliance", "auditor"))
        with source.open(write=True) as connection:
            Database.seed_register(connection, "isolated-tenant")
            other_operator_token, _ = new_session(connection, "operator", "isolated-tenant")
            other_manager_token, _ = new_session(connection, "manager", "isolated-tenant")
        other_operator = {"Authorization": f"Bearer {other_operator_token}"}
        other_manager = {"Authorization": f"Bearer {other_manager_token}"}
        paid = upload(before, operator, "standard")
        pending = upload(before, operator, "high_value")
        approved = upload(before, other_operator, "high_value")
        drain(before)
        assert review(before, other_manager, approved).status_code == 200
        assert status(before, other_operator, approved)["status"] == "queued"
        original = status(before, operator, paid)["payment_ref"]
        reversal_path = f"/api/payments/{original}/reverse"
        reversal_body = {"reason": "Pre-cutover synthetic reversal"}
        result = before.post(reversal_path, json=reversal_body, headers=compliance)
        assert result.status_code == 200, result.text
        reversal = result.json()
        assert review(before, manager, pending, "escalate").status_code == 200
        waiting = status(before, compliance, pending)
        assert waiting["status"] == "awaiting_approval"
        assert waiting["route"] == "compliance"
        assert waiting["review"]["history"][0]["action"] == "escalate"
        audit_before = get(before, "/api/audit/export", auditor)
        payments_before = get(before, "/api/payments", auditor)
        assert audit_before["chain_valid"]
        assert payments_before["total"] == 2
        assert all(payment["reconciled"] for payment in payments_before["items"])
        config = {"configurable": {"thread_id": pending}}
        graph = before.app.state.workflow.graph
        snapshot_before = graph.get_state(config)
        history_before = list(graph.get_state_history(config))
        assert snapshot_before.tasks[0].interrupts

    originals = {path: fingerprint(path) for path in (source.path, checkpoint_path)}
    incomplete = tmp_path / "missing-checkpoints.sqlite3"
    shutil.copyfile(source.path, incomplete)
    with pytest.raises(ValueError, match="checkpoint is missing"):
        import_state(incomplete, dsn)

    invalid = tmp_path / "invalid-checkpoint.sqlite3"
    shutil.copyfile(source.path, invalid)
    with closing(sqlite3.connect(invalid.with_suffix(".checkpoints.sqlite3"))) as connection:
        with closing(sqlite3.connect(checkpoint_path)) as clean:
            clean.backup(connection)
        connection.execute("UPDATE checkpoints SET checkpoint_id='broken' WHERE thread_id=? "
                           "AND checkpoint_id=(SELECT min(checkpoint_id) FROM checkpoints WHERE thread_id=?)",
                           (paid, paid))
        connection.commit()
    with pytest.raises(ValueError, match="does not match its payload"):
        import_state(invalid, dsn)
    with Database(dsn=dsn).open() as connection:
        for table in (*TABLES, "checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table

    result = subprocess.run([sys.executable, "-m", "app.migrate_state", str(source.path), "--offline"],
                            cwd=Path(__file__).resolve().parents[1], env={**os.environ, "CUSTODIAN_STATE_DSN": dsn},
                            text=True, capture_output=True, check=True, timeout=90)
    counts = json.loads(result.stdout)
    print(f"PostgreSQL migration counts {json.dumps(counts, sort_keys=True)}")
    assert counts["invoices"] == 3 and counts["ledger"] == 4 and counts["decisions"] == 2
    assert counts["checkpoints"] >= 2 and counts["checkpoint_writes"] > 0
    assert {path: fingerprint(path) for path in originals} == originals
    with pytest.raises(ValueError, match="target already contains"):
        import_state(source.path, dsn)

    monkeypatch.setenv("CUSTODIAN_STATE_DSN", dsn)
    with TestClient(create_app(start_worker=False)) as after:
        target = after.app.state.db
        with source.open() as original_state, target.open() as migrated:
            for table in TABLES:
                assert {tuple(row) for row in original_state.execute(f"SELECT * FROM {table}")} == {
                    tuple(row) for row in migrated.execute(f"SELECT * FROM {table}")
                }, table
        graph = after.app.state.workflow.graph
        snapshot = graph.get_state(config)
        assert snapshot.tasks == snapshot_before.tasks
        assert snapshot.values == snapshot_before.values
        assert list(graph.get_state_history(config)) == history_before
        assert status(after, compliance, pending) == waiting
        assert get(after, "/api/audit/export", auditor) == audit_before
        assert get(after, "/api/payments", auditor) == payments_before
        assert get(after, "/api/overview", auditor)["paid_total"] == "0.00"
        assert get(after, "/api/invoices?q=high_value", operator)["total"] == 1
        assert get(after, "/api/audit?q=sandbox_reversal", auditor)["total"] == 1
        assert after.get(f"/api/invoices/{pending}/document", headers=operator).content == demo_document("high_value")
        assert after.get(f"/api/invoices/{pending}", headers=other_manager).status_code == 404
        assert status(after, other_operator, approved)["status"] == "queued"
        assert review(after, manager, pending).status_code == 403
        with ThreadPoolExecutor(max_workers=2) as executor:
            reviews = list(executor.map(lambda _: review(after, compliance, pending).status_code, range(2)))
        assert sorted(reviews) == [200, 409]

    # A second API instance after the decision exercises a separate saver and database connections.
    with TestClient(create_app(start_worker=False)) as restarted, TestClient(create_app(start_worker=False)) as peer:
        workers = (restarted.app.state.workflow, peer.app.state.workflow)
        with ThreadPoolExecutor(max_workers=2) as executor:
            assert list(executor.map(lambda workflow: workflow.run_once(), workers)) == [True, True]
        approved_detail = status(restarted, other_operator, approved)
        assert approved_detail["status"] == "paid", approved_detail
        assert [entry["action"] for entry in approved_detail["review"]["history"]] == ["approve"]
        assert get(restarted, "/api/payments", other_operator)["total"] == 1
        detail = status(restarted, operator, pending)
        assert detail["status"] == "paid", detail
        assert [entry["action"] for entry in detail["review"]["history"]] == ["approve", "escalate"]
        assert detail["review"]["history"][0]["id"] > waiting["review"]["history"][0]["id"]
        current = get(restarted, "/api/payments", auditor)
        assert current["total"] == 3 and all(payment["reconciled"] for payment in current["items"])
        assert sum(payment["invoice_id"] == pending for payment in current["items"]) == 1
        assert restarted.post(reversal_path, json=reversal_body, headers=compliance).json() == reversal
        audit = get(restarted, "/api/audit/export", auditor)
        assert audit["chain_valid"] and audit["events"][:len(audit_before["events"])] == audit_before["events"]
        assert get(restarted, "/api/overview", auditor)["paid_total"] == "12600.00"
        assert not restarted.app.state.workflow.run_once()
    assert {path: fingerprint(path) for path in originals} == originals
