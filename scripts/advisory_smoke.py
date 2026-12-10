"""Verify recorded advisory outcomes through the local Custodian API."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from workflow_smoke import Demo


def upload(demo: Demo, document: bytes, filename: str) -> str:
    boundary = uuid4().hex
    data = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode() + document + f"\r\n--{boundary}--\r\n".encode()
    request = Request(f"{demo.url}/api/invoices", data=data, headers={
        "Authorization": f"Bearer {demo.token}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    with urlopen(request, timeout=8) as response:
        if response.status != 202:
            raise RuntimeError("Invoice submission was not accepted")
        return json.load(response)["id"]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("model", "fallback", "unavailable"))
    parser.add_argument("invoice", type=Path)
    args = parser.parse_args()
    mode = args.scenario
    demo = Demo("http://127.0.0.1:8000")
    demo.assume("operator")
    document = args.invoice.read_bytes()
    if mode == "unavailable":
        require(b"INV-1002" in document, "Missing mismatch invoice fixture")
        document = document.replace(b"INV-1002", b"INV-1012")
    identifier = upload(demo, document, f"advisory-{mode}.pdf")
    case = demo.wait_case(identifier)
    advisory = (case.get("risk") or {}).get("advisory") or {}
    attempts = [attempt["status"] for attempt in advisory.get("attempts", [])]
    require(advisory.get("prompt_version") == "invoice-risk-advisory-1", "Missing advisory metadata")

    if mode == "model":
        require(case["status"] == "awaiting_approval", "Advisory bypassed or blocked independent review")
        require(advisory.get("mode") == "live" and advisory.get("alias") == "advisory-local"
                and attempts == ["validated"], f"Real local advisory did not validate: {advisory}")
        require((advisory.get("prompt_tokens") or 0) > 0 and (advisory.get("completion_tokens") or 0) > 0
                and advisory.get("estimated_cost_usd") == "0", "Missing local model usage or a nonzero cost")
        path = f"/api/invoices/{identifier}/decisions"
        decision = {"action": "approve", "reason": "Synthetic workflow verification with local advisory"}
        demo.request(path, decision, status=403)
        demo.assume("manager")
        demo.request(path, decision)
        require(demo.wait_case(identifier)["status"] == "paid", "Independent approval did not settle")
        payments = demo.request("/api/payments")["items"]
        require(any(item["invoice_id"] == identifier and item["reconciled"] for item in payments),
                "Local advisory workflow payment did not reconcile")
    else:
        require(case["status"] == "needs_information" and not case["payment_ref"],
                "Advisory overrode the deterministic evidence hold")
        if mode == "fallback":
            require(advisory.get("mode") == "live" and advisory.get("alias") == "advisory-valid"
                    and attempts == ["invalid_output", "validated"], f"Invalid primary was not rejected: {advisory}")
            require(advisory["prompt_tokens"] == 200 and advisory["completion_tokens"] == 20
                    and advisory["estimated_cost_usd"] == "0", "Incorrect total usage across attempts")
        else:
            require(advisory.get("mode") == "offline_fallback" and "observation" not in advisory
                    and attempts == ["gateway_error", "invalid_output"], f"Failed attempts were mishandled: {advisory}")

    demo.assume("auditor")
    audit = demo.request("/api/audit/export")
    require(audit["chain_valid"], "Invalid audit chain")
    evidence = next(event["detail"]["advisory"] for event in audit["events"]
                    if event["invoice_id"] == identifier and event["kind"] == "evidence_recorded")
    require("observation" not in evidence and evidence["attempts"] == advisory["attempts"],
            "Audit should record attempts and omit observation text")
    print(
        f"{mode}: {case['status']}, attempts={attempts}, "
        f"prompt={advisory.get('prompt_tokens')}, completion={advisory.get('completion_tokens')}, "
        f"estimated USD={advisory.get('estimated_cost_usd')}"
    )


if __name__ == "__main__":
    main()
