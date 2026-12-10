"""Hybrid fraud signals for fictional invoices."""

from __future__ import annotations

import math
import os
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any

FEATURE_NAMES = (
    "log_amount", "relative_amount", "recent_count", "vendor_age_log",
    "payment_change", "reference_similarity", "po_variance", "near_limit",
)
FEATURE_VERSION = "synthetic-ap-v1"


def feature_row(
    amount: float, median_amount: float, recent_count: int, vendor_age_days: int,
    payment_change: bool, similarity: float, po_variance: float, near_limit: bool,
) -> list[float]:
    return [
        math.log1p(max(amount, 0)), min(amount / max(median_amount, 1), 20.0),
        float(min(max(recent_count, 0), 40)), math.log1p(max(vendor_age_days, 0)),
        float(payment_change), similarity, min(5.0, max(0.0, po_variance)), float(near_limit),
    ]


def _amount(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value))
        return amount if amount.is_finite() and 0 <= amount <= 10**14 else Decimal()
    except InvalidOperation:
        return Decimal()


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


@lru_cache(maxsize=2)
def _load_model(path: str, updated: int) -> dict[str, Any]:
    import joblib

    # This path is deployment configuration. Never deserialize an uploaded model.
    model = joblib.load(path)
    if model["feature_version"] != FEATURE_VERSION:
        raise ValueError("Fraud model feature version does not match the application.")
    return model


def _statistical_score(amount: Decimal, amounts: list[Decimal]) -> float | None:
    if len(amounts) < 5:
        return None
    middle = median(amounts)
    deviation = median([abs(value - middle) for value in amounts])
    scale = max(deviation * Decimal("1.4826"), middle * Decimal("0.10"), Decimal(1))
    return round(float(max(Decimal(), (amount - middle) / scale)), 4)


def assess(
    extracted: dict[str, Any], findings: list[dict[str, Any]], history: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate the current invoice against earlier visible, same-vendor invoices."""
    invoice_number = str(extracted.get("invoice_number") or "")
    vendor = extracted.get("vendor_id")
    invoice_date = _date(extracted.get("invoice_date"))
    payment_reference = extracted.get("payment_details")
    total = _amount(extracted.get("total"))
    cutoff = invoice_date - timedelta(days=min(7, invoice_date.toordinal() - 1)) if invoice_date else None
    prior = [invoice for invoice in history if vendor and invoice.get("vendor_id") == vendor]
    prior_amounts = [_amount(invoice.get("total")) for invoice in prior if invoice.get("total")]
    recent = []
    for invoice in prior:
        previous_date = _date(invoice.get("invoice_date"))
        if cutoff and previous_date and invoice_date and cutoff <= previous_date <= invoice_date:
            recent.append(invoice)
    similarity = max(
        (SequenceMatcher(
            None, invoice_number, str(invoice.get("invoice_number") or ""), autojunk=False,
        ).ratio() for invoice in prior if invoice_number),
        default=0.0,
    )
    issue_codes = {str(finding.get("code", "")).lower() for finding in findings}
    exact = bool(invoice_number and similarity == 1.0) or "duplicate" in issue_codes
    changed = bool(
        payment_reference and prior and prior[0].get("payment_details")
        and payment_reference != prior[0].get("payment_details")
    ) or "account_changed" in issue_codes
    blocked = any("blocked" in code for code in issue_codes)
    po_issue = any("mismatch" in code and ("po" in code or "receipt" in code) for code in issue_codes)
    manipulation = any("total" in code or "tax" in code for code in issue_codes)
    limit = _amount(extracted.get("auto_approval_limit")) or Decimal(5000)
    near_limit = limit * Decimal("0.85") <= total < limit
    split = near_limit and any(
        limit * Decimal("0.85") <= _amount(invoice.get("total")) < limit
        and (invoice.get("po_number") == extracted.get("po_number") or len(recent) >= 3)
        for invoice in recent
    )
    age_days = max(0, (invoice_date - created).days) if (
        (created := _date(extracted.get("vendor_created_at"))) and invoice_date
    ) else 365
    robust_score = _statistical_score(total, prior_amounts)
    signals = [
        (exact, 70, "Exact invoice number already seen for this vendor."),
        (0.8 <= similarity < 1.0 and any(_amount(item.get("total")) == total for item in prior),
         20, "A similar invoice number and amount were already seen for this vendor."),
        (changed, 60, "The payment reference differs from the last recorded invoice."),
        (blocked, 80, "The vendor is blocked in the vendor master."),
        (po_issue, 30, "Purchase order or receipt validation found a mismatch."),
        (manipulation, 30, "Tax or total validation found an inconsistency."),
        (len(recent) >= 5, 25, "At least five earlier invoices fall within seven days."),
        (split, 35, "Multiple recent invoices fall just below the approval limit."),
        (age_days < 30, 25, "The vendor is less than thirty days old at invoice issuance."),
        (robust_score is not None and robust_score >= 5, 30, "The total exceeds recent vendor norms."),
    ]
    indicators = [label for present, _, label in signals if present]
    score = sum(weight for present, weight, _ in signals if present)
    anomaly_score = robust_score
    anomaly_kind = "one_sided_robust_vendor_deviation" if robust_score is not None else None
    features = feature_row(
        float(total), float(median(prior_amounts)) if prior_amounts else float(total),
        len(recent), age_days, changed, similarity, float(po_issue or manipulation), near_limit,
    )
    path = os.environ.get("CUSTODIAN_FRAUD_MODEL")
    model_version = None
    model_unavailable = False
    model_explanation = []
    if path:
        try:
            model = _load_model(path, Path(path).stat().st_mtime_ns)
            anomaly_score = round(float(-model["isolation_forest"].decision_function([features])[0]), 6)
            anomaly_kind = "inverted_isolation_forest_margin"
            model_version = model["feature_version"]
            if anomaly_score > 0:
                score += 20
                indicators.append("Isolation Forest found an unusual combination of features.")
            classifier = model["classifier"]
            cutoff = model["classifier_cutoff"]
            if classifier.decision_function([features])[0] >= cutoff:
                score += 15
                indicators.append("The supervised model matched synthetic anomaly patterns.")
            scaled = classifier.named_steps["standardscaler"].transform([features])[0]
            coefficients = classifier.named_steps["logisticregression"].coef_[0]
            contributions = sorted(
                zip(FEATURE_NAMES, scaled * coefficients), key=lambda item: -abs(item[1]),
            )
            model_explanation = [
                {"feature": name, "log_odds_contribution": round(float(value), 4)}
                for name, value in contributions[:3]
            ]
        except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError):
            model_unavailable = True
            score = max(score, 40)
            indicators.append("Configured fraud model unavailable. Manual review is required.")
    score = min(score, 100)
    category = "high" if score >= 65 else "medium" if score >= 30 else "low"
    return {
        "score": score,
        "category": category,
        "score_kind": "weighted_review_index",
        "indicators": indicators,
        "anomaly_score": anomaly_score,
        "anomaly_kind": anomaly_kind,
        "evidence": {
            "vendor_history_count": len(prior), "recent_count": len(recent),
            "reference_similarity": round(similarity, 3), "near_approval_limit": near_limit,
        },
        "model_version": model_version,
        "model_unavailable": model_unavailable,
        "model_explanation": model_explanation,
    }
