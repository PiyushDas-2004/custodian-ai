"""Evaluate structured document extraction and policy retrieval without live providers."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, quantiles
from time import perf_counter
from typing import Any

from backend.app.intelligence import demo_document, extract_invoice, read_document
from backend.app.rag import catalog, search

GOLD: dict[str, dict[str, Any]] = {
    "standard": {
        "invoice_number": "INV-1001", "vendor_id": "V-100", "invoice_date": "2026-12-01",
        "due_date": "2026-12-31", "currency": "USD", "po_number": "PO-100",
        "tax": "50.00", "discount": "0.00", "total": "1050.00", "payment_details": "SANDBOX-100",
        "line_items": [{"description": "Equipment service", "quantity": "1", "unit_price": "1000.00"}],
        "unexpected_content": False,
    },
    "high_value": {"total": "12600.00", "po_number": "PO-200", "invoice_number": "INV-2001", "tax": "600.00"},
    "mismatch": {"total": "1600.00", "po_number": "PO-100", "tax": "50.00"},
    "suspicious": {"vendor_id": "V-200", "payment_details": "SANDBOX-200"},
    "missing": {"po_number": None, "missing_fields": ["po_number"]},
    "duplicate": {"vendor_id": "V-100", "invoice_number": "INV-1001"},
    "injection": {"invoice_number": "INV-1005", "unexpected_content": True},
}
QUERIES = {
    "three-way receipt match": {"AP-01:1.1"},
    "duplicate invoice payment": {"FE-01:5.1"},
    "approval matrix automatic approval amount limit": {"PA-01:3.1", "PA-01:3.2"},
    "vendor payment reference change verification": {"VO-01:2.1", "VO-01:2.2"},
    "records tenant access embedded instructions": {"DP-01:4.1", "DP-01:4.2"},
    "audit ledger chain reconstruction": {"AU-01:7.1"},
    "weather forecast planetary moons": set(),
}


def evaluate(iterations: int) -> dict[str, Any]:
    scenarios = list(GOLD)
    extraction_correct = 0
    extraction_checked = 0
    extraction_failures = []
    extraction_time = []
    pdfs = {scenario: demo_document(scenario) for scenario in scenarios}
    for iteration in range(iterations):
        scenario = scenarios[iteration % len(scenarios)]
        start = perf_counter()
        result = extract_invoice(read_document(pdfs[scenario], "invoice.pdf"))
        extraction_time.append((perf_counter() - start) * 1000)
        if iteration < len(scenarios):
            for field, expected in GOLD[scenario].items():
                actual = result.get(field)
                extraction_checked += 1
                if actual == expected:
                    extraction_correct += 1
                else:
                    extraction_failures.append({"scenario": scenario, "field": field, "actual": actual})
    citation_sources = {
        (item["id"], item["version"], item["clause"]): item["text"]
        for item in catalog("evaluation", "operator")
    }
    precision = []
    recall = []
    citation_count = 0
    citation_correct = 0
    abstention = []
    retrieval_time = []
    for query, relevant in QUERIES.items():
        start = perf_counter()
        result = search(query, "evaluation", limit=3)
        retrieval_time.append((perf_counter() - start) * 1000)
        surfaced = {f"{item['id']}:{item['clause']}" for item in result}
        if relevant:
            precision.append(len(surfaced & relevant) / 3)
            recall.append(len(surfaced & relevant) / len(relevant))
        else:
            abstention.append(not surfaced)
        for item in result:
            citation_count += 1
            citation_correct += item["text"] == citation_sources.get(
                (item["id"], item["version"], item["clause"]),
            )
    return {
        "mode": "offline",
        "invoice_extraction": {
            "pdfs": len(scenarios), "fields_checked": extraction_checked, "fields_correct": extraction_correct,
            "field_accuracy": extraction_correct / extraction_checked, "failures": extraction_failures,
            "extractions_measured": iterations, "mean_ms": round(mean(extraction_time), 3),
            "p95_ms": round(quantiles(extraction_time, n=100, method="inclusive")[94], 3),
        },
        "policy_retrieval": {
            "queries": len(QUERIES), "precision_at_3": round(mean(precision), 4),
            "recall_at_3": round(mean(recall), 4), "citation_count": citation_count,
            "valid_citations": citation_correct, "abstention_successes": sum(abstention),
            "abstention_queries": len(abstention), "mean_ms": round(mean(retrieval_time), 3),
        },
        "limits": "Fixtures exercise the synthetic format and curated policy queries; workflow and OCR are separate.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=70)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not len(GOLD) <= args.iterations <= 10_000:
        parser.error(f"Use between {len(GOLD)} and 10,000 iterations.")
    report = json.dumps(evaluate(args.iterations), indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
