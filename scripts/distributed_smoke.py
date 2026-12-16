"""Verify retries and broker recovery against the disposable integration stack."""

import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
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


def race(replicas, request):
    targets = replicas * 2
    barrier = Barrier(len(targets), timeout=5)

    def submit(replica):
        barrier.wait()
        return request(replica)

    with ThreadPoolExecutor(max_workers=len(targets)) as executor:
        return list(executor.map(submit, targets))


def wait_ready(demo):
    deadline = monotonic() + 25
    while monotonic() < deadline:
        try:
            with urlopen(f"{demo.url}/ready", timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, TimeoutError):
            pass
        sleep(0.2)
    raise TimeoutError(f"API not ready at {demo.url}")


def main():
    if os.environ.get("CUSTODIAN_TEST_DISTRIBUTED") != "1":
        raise ValueError("Use only the disposable distributed CI stack")
    assert len(compose("ps", "-q", "worker").splitlines()) == 2
    api_containers = compose("ps", "-q", "api").splitlines()
    assert len(api_containers) == 2
    replicas = [Demo(f"http://{compose('port', '--index', str(index), 'api', '8000').strip()}")
                for index in (1, 2)]
    assert replicas[0].url != replicas[1].url
    demo = Demo("http://127.0.0.1:8000")
    for endpoint in [demo, *replicas]:
        wait_ready(endpoint)
    replicas[0].assume("operator")
    demo.token = replicas[1].token = replicas[0].token
    assert demo.request("/api/invoices")["total"] == 0
    cases = {item["filename"]: item["id"] for item in replicas[1].request("/api/demo/seed", {}, status=202)["items"]}
    assert replicas[0].request("/api/invoices")["total"] == len(cases)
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
    replicas[1].assume("manager")
    demo.token = replicas[0].token = replicas[1].token
    assert sorted(race(replicas, lambda replica: approve(replica, high))) == [200, 409, 409, 409]
    for replica in replicas:
        assert replica.request(f"/api/invoices/{high}")["status"] == "queued"
    print("Four concurrent approvals across two API replicas returned one HTTP 200 and three HTTP 409 responses.")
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

    original = next(row for row in payments if row["invoice_id"] == high)
    reversal_path = f"/api/payments/{original['reference']}/reverse"
    reason = {"reason": "Synthetic concurrent reversal verification"}
    replicas[0].assume("compliance")
    demo.token = replicas[1].token = replicas[0].token
    reversals = race(replicas, lambda replica: replica.request(reversal_path, reason))
    assert all(result == reversals[0] for result in reversals)
    reference = reversals[0]["reference"]
    assert reference.startswith("REV-")

    subprocess.run(["docker", "stop", "--time", "5", api_containers[0]], check=True, timeout=20,
                   stdout=subprocess.DEVNULL)
    wait_ready(demo)
    assert demo.request(reversal_path, reason) == reversals[0]
    reversed_case = demo.request(f"/api/invoices/{high}")
    assert reversed_case["status"] == "reversed"
    assert [entry["action"] for entry in reversed_case["review"]["history"]] == ["approve"]
    compose("up", "--no-build", "-d", "--wait", "--scale", "api=2", "api")
    for index in (1, 2):
        replica = Demo(f"http://{compose('port', '--index', str(index), 'api', '8000').strip()}")
        replica.token = demo.token
        assert replica.request(f"/api/invoices/{high}") == reversed_case
    payments_after = demo.request("/api/payments")["items"]
    assert len(payments_after) == 3
    assert all(row["reconciled"] and len(row["ledger"]) == 2
               and sum(entry["cents"] for entry in row["ledger"]) == 0 for row in payments_after)
    reversal = next(row for row in payments_after if row["reference"] == reference)
    assert reversal["reverses"] == original["reference"]
    assert {entry["account"]: entry["cents"] for entry in reversal["ledger"]} == {
        entry["account"]: -entry["cents"] for entry in original["ledger"]
    }
    audit_after = demo.request("/api/audit/export")
    assert audit_after["chain_valid"]
    assert audit_after["events"][:len(audit["events"])] == audit["events"]
    assert sum(event["kind"] == "sandbox_payment" for event in audit_after["events"]) == 2
    assert sum(event["kind"] == "sandbox_reversal" for event in audit_after["events"]) == 1
    print("Four concurrent reversals and a gateway replay after replica stop returned the same reference.")
    print("Verified three reconciled payment and reversal records, six balanced ledger entries, and a valid audit chain.")


if __name__ == "__main__":
    main()
