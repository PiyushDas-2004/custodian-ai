"""Verify retries and broker recovery against the disposable integration stack."""

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from workflow_smoke import Demo


def compose(*args):
    return subprocess.check_output(["docker", "compose", "--profile", "distributed", *args], text=True, timeout=120)


def await_logs(*markers):
    deadline = monotonic() + 50
    while monotonic() < deadline:
        logs = compose("logs", "--no-color", "worker")
        if all(marker in logs for marker in markers):
            return
        sleep(0.5)
    raise TimeoutError(f"Missing worker logs {markers}")


def approve(demo, identifier):
    request = Request(f"{demo.url}/api/invoices/{identifier}/decisions", method="POST",
                      data=json.dumps({"action": "approve", "reason": "Synthetic distributed retry verification"}).encode(),
                      headers={"Authorization": f"Bearer {demo.token}", "Content-Type": "application/json"})
    try:
        response = urlopen(request, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        return response.code


def main():
    if os.environ.get("CUSTODIAN_TEST_DISTRIBUTED") != "1":
        raise ValueError("Use only the disposable distributed CI stack")
    assert len(compose("ps", "-q", "worker").splitlines()) == 2
    demo = Demo("http://127.0.0.1:8000")
    demo.assume("operator")
    assert demo.request("/api/invoices")["total"] == 0
    cases = {item["filename"]: item["id"] for item in demo.request("/api/demo/seed", {}, status=202)["items"]}
    standard, high = (cases[f"demo-{scenario}.pdf"] for scenario in ("standard", "high_value"))
    await_logs(f"test-worker-loss-before-commit {standard}", f"test-broker-redelivery {standard}")
    assert demo.request(f"/api/invoices/{standard}")["status"] == "processing"
    assert not demo.request("/api/payments")["items"]
    # Advance only this fixture's lease rather than waiting five minutes in every CI run.
    compose("exec", "-T", "api", "python", "-c", """
import sys
from app.database import configured_db

with configured_db().open(write=True) as db:
    db.execute("UPDATE invoices SET active_at='2000-01-01T00:00:00.000+00:00' WHERE id=? AND status='processing'",
               (sys.argv[1],))
""", standard)
    assert demo.wait_case(standard)["status"] == "paid"
    assert demo.wait_case(high)["status"] == "awaiting_approval"
    print("Worker exited before payment. Broker redelivered the task and the scanner recovered the expired lease.")

    compose("stop", "-t", "5", "redis")
    demo.assume("manager")
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: approve(demo, high), range(2))) == [200, 409]
    assert demo.request(f"/api/invoices/{high}")["status"] == "queued"
    compose("up", "-d", "--wait", "redis")
    await_logs(f"test-retry-before-commit {high}", f"test-worker-loss-after-commit {high}",
               f"test-broker-redelivery {high}")
    detail = demo.wait_case(high)
    assert detail["status"] == "paid"
    assert [entry["action"] for entry in detail["review"]["history"]] == ["approve"]
    print("Approval committed during Redis outage. After reconnect, the worker retried and exited after payment commit.")

    task_ids = compose("exec", "-T", "api", "python", "-c", """
import sys
from app.tasks import process

for invoice_id in sys.argv[1:] * 2:
    print(process.delay(invoice_id).id)
""", standard, high).splitlines()
    assert len(task_ids) == 4
    await_logs(*(f"Task custodian.process[{task_id}] succeeded" for task_id in task_ids))
    demo.assume("auditor")
    payments = demo.request("/api/payments")["items"]
    assert len(payments) == 2 and {row["invoice_id"] for row in payments} == {standard, high}
    assert all(row["reconciled"] and len(row["ledger"]) == 2
               and sum(entry["cents"] for entry in row["ledger"]) == 0 for row in payments)
    audit = demo.request("/api/audit/export")
    assert audit["chain_valid"]
    for invoice in (standard, high):
        assert sum(event["kind"] == "sandbox_payment" and event["invoice_id"] == invoice
                   for event in audit["events"]) == 1
    events = [event for event in audit["events"] if event["invoice_id"] == high]
    assert sum(event["kind"] == "review_decision" for event in events) == 1
    assert sum(event["kind"] == "workflow_failure" and event["detail"]["retry"] for event in events) == 1
    print("Verified four replayed tasks, one approval, two reconciled payments, four ledger entries, and a valid audit chain.")


if __name__ == "__main__":
    main()
