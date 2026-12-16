"""Verify the synthetic business path against a fresh loopback demo database."""

import json
import os
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class Demo:
    def __init__(self, url: str):
        parsed = urlparse(url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Use the URL of a fresh loopback demo API")
        self.url = url.rstrip("/")
        self.token = ""

    def request(self, path: str, data: dict | None = None, *, status: int = 200) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = None if data is None else json.dumps(data).encode()
        request = Request(self.url + path, data=body, headers=headers)
        try:
            result = urlopen(request, timeout=8)
        except HTTPError as error:
            result = error
        with result:
            if result.code != status:
                body = result.read(512).decode(errors="replace")
                raise RuntimeError(f"{path} returned {result.code}, expected {status}: {body}")
            return json.load(result)

    def assume(self, role: str) -> None:
        self.token = self.request("/api/auth/demo", {"role": role})["token"]

    def wait_case(self, identifier: str) -> dict:
        deadline = monotonic() + 20
        while monotonic() < deadline:
            case = self.request(f"/api/invoices/{identifier}")
            if case["status"] not in {"queued", "processing"}:
                return case
            sleep(0.1)
        raise TimeoutError(f"Invoice {identifier} did not reach a review or terminal state")


def main() -> None:
    demo = Demo(os.getenv("CUSTODIAN_SMOKE_API", "http://127.0.0.1:8000"))
    demo.assume("operator")
    if demo.request("/api/invoices")["total"]:
        raise RuntimeError("Workflow smoke requires a fresh synthetic database")
    started = monotonic()
    results = demo.request("/api/demo/seed", {}, status=202)["items"]
    ids = {item["filename"]: item["id"] for item in results}
    expected = {
        "standard": "paid",
        "high_value": "awaiting_approval",
        "mismatch": "needs_information",
        "suspicious": "rejected",
        "missing": "needs_information",
    }
    for case, target in expected.items():
        observed = demo.wait_case(ids[f"demo-{case}.pdf"])["status"]
        if observed != target:
            raise RuntimeError(f"Expected {target} for {case}, observed {observed}")
    print(f"Five synthetic cases routed in {monotonic() - started:.3f} seconds")
    elevated = ids["demo-high_value.pdf"]
    decision = f"/api/invoices/{elevated}/decisions"
    review = {"action": "approve", "reason": "Synthetic workflow verification"}
    demo.request(decision, review, status=403)
    demo.assume("manager")
    demo.request(decision, review)
    if demo.wait_case(elevated)["status"] != "paid":
        raise RuntimeError("Independent approval did not post a sandbox payment")
    payments = demo.request("/api/payments")["items"]
    if len(payments) != 2:
        raise RuntimeError("Expected two original payments")
    demo.assume("compliance")
    demo.request(f"/api/payments/{payments[0]['reference']}/reverse", {"reason": "Synthetic reversal verification"})
    payments = demo.request("/api/payments")["items"]
    if len(payments) != 3 or any(not item["reconciled"] for item in payments):
        raise RuntimeError("Expected two original payments and one reconciled reversal")
    if not demo.request("/api/audit/export")["chain_valid"]:
        raise RuntimeError("Audit chain verification failed")
    print("Unauthorized review denied; independent approval, reversal, reconciliation and audit verified")


if __name__ == "__main__":
    main()
