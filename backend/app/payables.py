import hashlib
import re
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from app.database import notify, now, record, row_dict, stopped
from app.governance import PAYMENT_ROLE, REVIEW_ROLES, Denied, external_policy, route_for

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("100000000")


def money(value: object) -> Decimal:
    amount = Decimal(str(value))
    if not amount.is_finite() or abs(amount) > MAX_AMOUNT or amount != amount.quantize(CENT):
        raise ValueError("Invalid monetary amount")
    return amount


def cents_of(value: object) -> int:
    return int(money(value) * 100)


def amount_text(cents: int) -> str:
    return f"{Decimal(cents) / 100:.2f}"


def finding(code: str, message: str, severity: str = "error") -> dict:
    return {"code": code, "message": message, "severity": severity}


def validate(db: sqlite3.Connection, tenant: str, invoice_id: str, fields: dict) -> tuple[list[dict], int]:
    findings = []
    mandatory = ("invoice_number", "vendor_id", "invoice_date", "due_date", "currency",
                 "po_number", "line_items", "total", "payment_details", "tax", "discount")
    missing = [key for key in mandatory if fields.get(key) in (None, "", [])]
    if missing:
        findings.append(finding("MISSING_FIELDS", "Missing evidence: " + ", ".join(missing)))
    vendor = db.execute("SELECT * FROM vendors WHERE tenant=? AND id=?",
                        (tenant, str(fields.get("vendor_id")))).fetchone()
    if vendor is None:
        findings.append(finding("VENDOR_UNKNOWN", "Vendor was not found in the tenant register"))
    else:
        if vendor["status"] != "active":
            findings.append(finding("VENDOR_BLOCKED", "Vendor is blocked in the tenant register"))
        if vendor["account_ref"] != fields.get("payment_details"):
            findings.append(finding("ACCOUNT_CHANGED", "Payment reference differs from the vendor register"))
    number = str(fields.get("invoice_number") or "").strip().upper()
    if number and (not re.fullmatch(r"[A-Z0-9][A-Z0-9_. /-]{0,63}", number)):
        findings.append(finding("NUMBER_INVALID", "Invalid invoice number"))
    if vendor and number and db.execute(
        "SELECT 1 FROM invoice_numbers WHERE tenant=? AND vendor=? AND number=? AND invoice<>?",
        (tenant, vendor["id"], number, invoice_id),
    ).fetchone():
        findings.append(finding("DUPLICATE", "Vendor invoice number has already been registered"))

    po = db.execute(
        "SELECT p.*, r.quantity received FROM purchase_orders p LEFT JOIN receipts r "
        "ON r.tenant=p.tenant AND r.po=p.id WHERE p.tenant=? AND p.id=?",
        (tenant, str(fields.get("po_number"))),
    ).fetchone()
    currency = fields.get("currency")
    if currency != "USD":
        findings.append(finding("CURRENCY", "The demo ledger supports USD only"))
    if po is None or not vendor or po["vendor"] != vendor["id"] or po["currency"] != currency:
        findings.append(finding("PO_MISMATCH", "Purchase order vendor, currency or reference disagrees"))
    elif po["received"] != po["quantity"]:
        findings.append(finding("RECEIPT_MISMATCH", "Goods received do not match the purchase order"))

    total_cents = 0
    try:
        lines = fields.get("line_items") or []
        quantity = sum((Decimal(str(line["quantity"])) for line in lines), Decimal(0))
        subtotal = sum((Decimal(str(line["quantity"])) * money(line["unit_price"]) for line in lines), Decimal(0))
        tax = money(fields["tax"])
        discount = money(fields["discount"])
        total = money(fields["total"])
        total_cents = cents_of(total)
        if len(lines) != 1 or po is None or quantity != po["quantity"] or subtotal * 100 != po["price_cents"] * po["quantity"]:
            findings.append(finding("LINE_MATCH", "Invoice line does not agree with the ordered quantity and unit price"))
        if not 0 <= discount <= subtotal or not 0 <= tax or total <= 0 or subtotal - discount + tax != total:
            findings.append(finding("TOTAL_MISMATCH", "Invoice total differs from line subtotal, discount and tax"))
        if ((subtotal - discount) * Decimal("0.05")).quantize(CENT) != tax:
            findings.append(finding("TAX_MISMATCH", "Tax differs from the fictional 5% purchase tax"))
    except (KeyError, TypeError, ValueError, InvalidOperation):
        findings.append(finding("AMOUNT_INVALID", "Monetary evidence is missing or invalid"))
    try:
        terms = (date.fromisoformat(fields["due_date"]) - date.fromisoformat(fields["invoice_date"])).days
        if terms != 30:
            findings.append(finding("PAYMENT_TERMS", "The fictional vendor register uses 30-day payment terms"))
    except (KeyError, TypeError, ValueError):
        findings.append(finding("INVALID_DATE", "Invoice and due dates must be ISO calendar dates"))
    if fields.get("unexpected_content"):
        findings.append(finding("DOCUMENT_REVIEW", "Unrecognized document content requires evidence review"))
    return findings, total_cents


def approval_valid(db: sqlite3.Connection, invoice: sqlite3.Row) -> bool:
    last = db.execute(
        "SELECT * FROM decisions WHERE tenant=? AND invoice_id=? ORDER BY id DESC LIMIT 1",
        (invoice["tenant"], invoice["id"]),
    ).fetchone()
    return bool(last and last["action"] == "approve" and last["actor"] != invoice["submitted_by"]
                and last["role"] in REVIEW_ROLES.get(invoice["route"], set()))


def post_payment(db: sqlite3.Connection, invoice: sqlite3.Row, *, engine: str) -> str:
    tenant = invoice["tenant"]
    invoice_id = invoice["id"]
    current = db.execute("SELECT * FROM invoices WHERE tenant=? AND id=?", (tenant, invoice_id)).fetchone()
    if current is None or stopped(db, tenant):
        raise Denied("Settlement is unavailable for this tenant")
    existing = db.execute(
        "SELECT reference FROM payments WHERE tenant=? AND invoice_id=? AND reverses IS NULL", (tenant, invoice_id),
    ).fetchone()
    if existing and current["status"] == "paid":
        return str(existing["reference"])
    if current["status"] != "processing" or not current["evidence_at"] or current["route"] not in PAYMENT_ROLE:
        raise Denied("Invoice lacks a payable workflow decision")
    evidence = row_dict(current)
    findings, cents = validate(db, tenant, invoice_id, evidence["extracted"] or {})
    route = route_for(cents, findings, evidence["risk"], evidence["citations"])
    approved = approval_valid(db, current)
    if route != current["route"] and not (current["route"] == "compliance" and route in REVIEW_ROLES):
        raise Denied("Settlement evidence changed")
    if route not in PAYMENT_ROLE or (current["route"] != "automatic" and not approved):
        raise Denied("Required financial approval is absent")
    po = evidence["extracted"]["po_number"]
    if db.execute("SELECT 1 FROM settled_receipts WHERE tenant=? AND po=?", (tenant, po)).fetchone():
        raise Denied("The purchase order receipt has already been settled")
    external_policy("payment", route=current["route"], cents=cents, approved=approved,
                    actor="payment-agent", currency="USD")
    reference = "SIM-" + uuid4().hex[:16].upper()
    key = hashlib.sha256(f"pay:{tenant}:{invoice_id}".encode()).hexdigest()
    timestamp = now()
    db.execute("INSERT INTO payments VALUES(?,?,?,?,?,?,?,?)",
               (reference, tenant, invoice_id, cents, "USD", key, None, timestamp))
    db.execute("INSERT INTO settled_receipts VALUES(?,?,?)", (tenant, po, reference))
    db.executemany("INSERT INTO ledger(payment,account,cents) VALUES(?,?,?)",
                   [(reference, "Accounts payable", cents), (reference, "Sandbox cash", -cents)])
    db.execute("UPDATE invoices SET status='paid',payment_ref=?,updated_at=? WHERE id=?",
               (reference, timestamp, invoice_id))
    record(db, tenant, invoice_id, "payment-agent", "sandbox_payment",
           {"reference": reference, "amount": amount_text(cents), "currency": "USD", "engine": engine})
    notify(db, tenant, invoice_id, "paid", "Sandbox payment posted")
    return reference


def reverse_payment(db: sqlite3.Connection, tenant: str, reference: str, actor: str, reason: str) -> str:
    if stopped(db, tenant):
        raise Denied("Settlement is stopped")
    original = db.execute("SELECT * FROM payments WHERE tenant=? AND reference=? AND reverses IS NULL",
                          (tenant, reference)).fetchone()
    if not original:
        raise LookupError("Payment not found")
    prior = db.execute("SELECT reference FROM payments WHERE reverses=?", (reference,)).fetchone()
    if prior:
        return str(prior["reference"])
    external_policy("reversal", role="compliance", currency="USD")
    reversal = "REV-" + uuid4().hex[:16].upper()
    db.execute("INSERT INTO payments VALUES(?,?,?,?,?,?,?,?)",
               (reversal, tenant, original["invoice_id"], original["cents"], original["currency"],
                f"reverse:{reference}", reference, now()))
    db.execute("INSERT INTO ledger(payment,account,cents) SELECT ?,account,-cents FROM ledger WHERE payment=?",
               (reversal, reference))
    db.execute("UPDATE invoices SET status='reversed',updated_at=? WHERE id=?", (now(), original["invoice_id"]))
    record(db, tenant, original["invoice_id"], actor, "sandbox_reversal",
           {"reference": reversal, "reverses": reference, "reason": reason})
    return reversal
