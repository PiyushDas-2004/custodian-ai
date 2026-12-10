"""Generate fixed-seed, entirely fictional accounts-payable training events."""

from __future__ import annotations

import argparse
import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any


def generate(size: int = 1000, seed: int = 42) -> dict[str, list[dict[str, Any]]]:
    if not 50 <= size <= 100_000:
        raise ValueError("Synthetic dataset size must be between 50 and 100,000 invoices.")
    rng = random.Random(seed)
    start = date(2025, 1, 1)
    vendors = []
    invoices = []
    orders = []
    receipts = []
    approvals = []
    payments = []
    for index in range(max(20, size // 15)):
        vendor = {
            "id": f"SYN-V-{index:05d}", "reference": f"SANDBOX-SYN-{index:05d}",
            "created": (start - timedelta(days=rng.randint(0, 500))).isoformat(),
            "typical_amount": round(rng.lognormvariate(7.6, 0.8), 2),
            "blocked": rng.random() < 0.025,
        }
        vendors.append(vendor)
    for i in range(size):
        number = f"SYN-I-{i:06d}"
        vendor = rng.choice(vendors)
        invoice_date = start + timedelta(days=i * 350 // size)
        age = (invoice_date - date.fromisoformat(vendor["created"])).days
        baseline = vendor["typical_amount"]
        fraud = rng.random() < (0.18 if vendor["blocked"] else 0.10)
        altered = rng.random() < (0.32 if fraud else 0.035)
        similarity = rng.betavariate(5, 3) if fraud else rng.betavariate(2, 5)
        recent_count = max(0, round(rng.gauss(4 if fraud else 2, 2)))
        intended = round(max(20, baseline * rng.lognormvariate(0, 0.45)), 2)
        multiplier = rng.choice([1.0, 1.0, 1.4, 2.2, 3.1]) if fraud else rng.choice([1.0, 1.0, 1.0, 1.1])
        cents = round(intended * 100 * multiplier)
        if fraud and rng.random() < 0.14:
            cents = rng.randint(425_000, 499_900)
        po_variance = abs(cents / 100 - intended) / intended
        invoice = {
            "invoice_number": number, "vendor_id": vendor["id"], "invoice_date": invoice_date.isoformat(),
            "due_date": (invoice_date + timedelta(days=30)).isoformat(), "currency": "USD",
            "po_number": f"SYN-PO-{i:06d}", "amount_cents": cents, "vendor_age_days": age,
            "typical_amount": baseline, "recent_count": recent_count,
            "payment_changed": altered, "reference_similarity": round(similarity, 4),
            "payment_details": f"SANDBOX-ALT-{i:06d}" if altered else vendor["reference"],
            "po_variance": round(po_variance, 4), "fraud": int(fraud),
        }
        invoices.append(invoice)
        orders.append({
            "id": invoice["po_number"], "vendor_id": vendor["id"], "expected_cents": round(intended * 100),
            "currency": "USD", "quantity": 1,
        })
        receipts.append({
            "id": f"SYN-GR-{i:06d}", "po_number": invoice["po_number"],
            "received_quantity": 0 if rng.random() < 0.02 else 1,
        })
        if altered or po_variance > 0.05 or cents > 500_000 or vendor["blocked"]:
            approvals.append({
                "invoice_number": number, "reviewer": f"SYN-REVIEWER-{i % 5:02d}",
                "action": "rejected" if fraud or vendor["blocked"] else "approved",
            })
        if not altered and po_variance <= 0.05 and not vendor["blocked"]:
            payments.append({
                "invoice_number": number, "reference": f"SYN-PAY-{i:06d}", "amount_cents": cents,
                "currency": "USD", "mode": "sandbox",
            })
    return {
        "vendors": vendors, "invoices": invoices, "purchase_orders": orders,
        "goods_receipts": receipts, "approval_records": approvals, "payments": payments,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("data/synthetic.json"))
    args = parser.parse_args()
    dataset = generate(args.size, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({table: len(records) for table, records in dataset.items()}))


if __name__ == "__main__":
    main()
