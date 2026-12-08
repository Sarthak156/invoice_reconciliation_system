"""KPI / summary metric calculation.

Every number shown on the dashboard is produced here from the current
reconciliation result objects - there are no constants, no demo values and no
carry-over between runs.

Metric definitions (also printed on the dashboard and in ``docs/METHODOLOGY.md``):

``total_invoice_value``
    Sum of invoice amounts that parsed as valid money.  Rows with a missing or
    invalid amount are excluded from the value but still counted in
    ``total_invoice_records``.
``total_raw_payment_value``
    Sum of *every* parsable payment amount, including duplicates and unmatched
    rows.  This is what the bank statement shows.
``total_eligible_payment_value``
    Sum of payment amounts actually allocated to an invoice under the current
    duplicate / vendor policies.  This is what the reconciliation trusts.
``total_held_payment_value``
    Payments that exist and are parsable but were held back (duplicates,
    vendor conflicts, invalid rows).  ``raw = eligible + held`` apart from
    rounding, which is guaranteed by construction.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
from typing import Any, Dict, List

from .duplicate_detection import DuplicateAnalysis
from .models import (
    STATUS_OVERPAID,
    STATUS_PAID,
    STATUS_PARTIALLY_PAID,
    STATUS_REVIEW,
    STATUS_UNPAID,
    InvoiceResult,
    PaymentResult,
    ReconciliationConfig,
)
from .money import format_amount, money_sum, quantize, to_json_number


def build_summary(
    *,
    invoices: List[InvoiceResult],
    payments: List[PaymentResult],
    duplicates: DuplicateAnalysis,
    config: ReconciliationConfig,
    raw_payment_count: int,
) -> Dict[str, Any]:
    """Compute every KPI, chart series and breakdown the UI needs."""
    status_counts = Counter(i.status for i in invoices)
    invoice_value = money_sum(i.invoice_amount for i in invoices)
    paid_value = money_sum(i.paid_amount for i in invoices)
    outstanding_value = money_sum(i.outstanding_amount for i in invoices)
    overpaid_value = money_sum(i.overpaid_amount for i in invoices)
    held_invoice_value = money_sum(i.held_amount for i in invoices)

    raw_payment_value = money_sum(p.amount for p in payments)
    eligible_payments = [p for p in payments if p.eligible]
    eligible_value = money_sum(p.amount for p in eligible_payments)
    held_payments = [p for p in payments if not p.eligible]
    held_value = money_sum(p.amount for p in held_payments)

    unmatched = [p for p in payments if p.match_status == "UNMATCHED"]
    # "Unmatched" is deliberately narrower than "held": a duplicate payment is
    # held back but is *not* unmatched, so the two totals never double count.
    unmatched_value = money_sum(p.amount for p in unmatched)
    duplicates_flagged = [p for p in payments if p.duplicate_flag in {"CONFIRMED", "SUSPECTED"}]

    review_invoices = [i for i in invoices if i.status == STATUS_REVIEW]
    payment_exception_rows = [p for p in payments if p.exception_codes]

    kpis = {
        "total_invoice_records": len(invoices),
        "total_payment_records": raw_payment_count,
        "total_invoice_value": format_amount(invoice_value),
        "total_raw_payment_value": format_amount(raw_payment_value),
        "total_eligible_payment_value": format_amount(eligible_value),
        "total_held_payment_value": format_amount(held_value),
        "total_paid_allocated_value": format_amount(paid_value),
        "total_outstanding_value": format_amount(outstanding_value),
        "total_overpaid_value": format_amount(overpaid_value),
        "paid_invoices": status_counts.get(STATUS_PAID, 0),
        "unpaid_invoices": status_counts.get(STATUS_UNPAID, 0),
        "partially_paid_invoices": status_counts.get(STATUS_PARTIALLY_PAID, 0),
        "overpaid_invoices": status_counts.get(STATUS_OVERPAID, 0),
        "review_invoices": len(review_invoices),
        "confirmed_duplicate_rows": duplicates.confirmed_row_count,
        "suspected_duplicate_rows": duplicates.suspected_row_count,
        "duplicate_payment_records": len(duplicates_flagged),
        "unmatched_payment_records": len(unmatched),
        "unmatched_payment_value": format_amount(unmatched_value),
        "payment_rows_with_exceptions": len(payment_exception_rows),
        "invoice_value_held": format_amount(held_invoice_value),
        "reconciliation_rate_pct": _rate(status_counts.get(STATUS_PAID, 0), len(invoices)),
        "eligible_payment_share_pct": _rate(len(eligible_payments), len(payments)),
        "tolerance": format_amount(config.tolerance),
    }

    return {
        "kpis": kpis,
        "status_counts": {
            "PAID": status_counts.get(STATUS_PAID, 0),
            "PARTIALLY PAID": status_counts.get(STATUS_PARTIALLY_PAID, 0),
            "UNPAID": status_counts.get(STATUS_UNPAID, 0),
            "OVERPAID": status_counts.get(STATUS_OVERPAID, 0),
            "REVIEW REQUIRED": status_counts.get(STATUS_REVIEW, 0),
        },
        "amounts": {
            "invoice_value": format_amount(invoice_value),
            "allocated_value": format_amount(paid_value),
            "outstanding_value": format_amount(outstanding_value),
            "overpaid_value": format_amount(overpaid_value),
            "raw_payment_value": format_amount(raw_payment_value),
            "eligible_payment_value": format_amount(eligible_value),
            "held_payment_value": format_amount(held_value),
        },
        "charts": _chart_payloads(invoices, payments, status_counts),
        "exception_categories": _exception_categories(invoices, payments),
        "vendor_outstanding": _vendor_outstanding(invoices),
        "duplicate_summary": {
            "confirmed_groups": len(duplicates.confirmed_groups),
            "confirmed_rows": duplicates.confirmed_row_count,
            "suspected_groups": len(duplicates.suspected_groups),
            "suspected_rows": duplicates.suspected_row_count,
            "held_value": format_amount(duplicates.held_amount),
            "policy": config.potential_duplicate_policy,
        },
        "payment_status_counts": dict(Counter(p.match_status for p in payments)),
        "config": config.to_dict(),
    }


def _chart_payloads(
    invoices: List[InvoiceResult],
    payments: List[PaymentResult],
    status_counts: Counter,
) -> Dict[str, Any]:
    """Pre-shaped JSON series for Chart.js (numbers only, no Decimals)."""
    order = [STATUS_PAID, STATUS_PARTIALLY_PAID, STATUS_UNPAID, STATUS_OVERPAID, STATUS_REVIEW]
    return {
        "status_distribution": {
            "labels": order,
            "values": [status_counts.get(s, 0) for s in order],
        },
        "value_by_status": {
            "labels": order,
            "invoice_values": [
                to_json_number(money_sum(i.invoice_amount for i in invoices if i.status == s))
                for s in order
            ],
            "paid_values": [
                to_json_number(money_sum(i.paid_amount for i in invoices if i.status == s))
                for s in order
            ],
        },
        "matched_vs_unmatched": {
            "labels": ["Matched (eligible)", "Unmatched", "Duplicate confirmed",
                       "Duplicate suspected", "Invalid record"],
            "values": [
                sum(1 for p in payments if p.eligible),
                sum(1 for p in payments if p.match_status == "UNMATCHED"),
                sum(1 for p in payments if p.match_status == "DUPLICATE - CONFIRMED TRANSACTION ID"),
                sum(1 for p in payments if p.match_status == "DUPLICATE - SUSPECTED"),
                sum(1 for p in payments if p.match_status == "INVALID RECORD"),
            ],
        },
        "payment_value_split": {
            "labels": ["Eligible (allocated)", "Held / unmatched"],
            "values": [
                to_json_number(money_sum(p.amount for p in payments if p.eligible)),
                to_json_number(money_sum(p.amount for p in payments if not p.eligible)),
            ],
        },
    }


def _exception_categories(invoices: List[InvoiceResult], payments: List[PaymentResult]) -> Dict[str, Any]:
    """Aggregate exception codes so the chart and table agree exactly."""
    label_map = {
        "REFERENCE_NOT_FOUND": "Invoice reference not found",
        "MISSING_REFERENCE": "Missing invoice reference",
        "MISSING_INVOICE_REFERENCE": "Missing invoice reference",
        "VENDOR_MISMATCH": "Vendor mismatch",
        "AMBIGUOUS_INVOICE_REFERENCE": "Ambiguous invoice reference",
        "INVALID_PAYMENT_FIELDS": "Invalid payment fields",
        "DUPLICATE_TRANSACTION_ID": "Duplicate transaction ID",
        "SUSPECTED_DUPLICATE_HELD": "Suspected duplicate (held)",
        "PAYMENT_BEFORE_INVOICE": "Payment dated before invoice",
        "UNDERPAID": "Underpaid invoice",
        "OVERPAID": "Overpaid invoice",
        "INVALID_INVOICE_RECORD": "Invalid invoice record",
        "DUPLICATE_INVOICE_ID": "Duplicate invoice ID",
        "INVALID_INVOICE_DATE": "Invalid invoice date",
        "INVALID_PAYMENT_DATE": "Invalid payment date",
        "SUSPECTED_DUPLICATE_COUNTED": "Suspected duplicate (counted)",
        "VENDOR_MISMATCH_COUNTED": "Vendor mismatch (counted)",
        "MISSING_PAYMENT_AMOUNT": "Missing payment amount",
        "INVALID_PAYMENT_AMOUNT": "Invalid payment amount",
        "MISSING_INVOICE_AMOUNT": "Missing invoice amount",
        "INVALID_INVOICE_AMOUNT": "Invalid invoice amount",
        "MISSING_INVOICE_ID": "Missing invoice ID",
        "ZERO_PAYMENT_AMOUNT": "Zero payment amount",
        "ZERO_INVOICE_AMOUNT": "Zero invoice amount",
        "NEGATIVE_PAYMENT_AMOUNT": "Negative payment amount",
        "NEGATIVE_INVOICE_AMOUNT": "Negative invoice amount",
        "MISSING_AMOUNT": "Missing amount",
    }
    counts: Counter = Counter()
    for item in list(invoices) + list(payments):
        for code in item.exception_codes:
            counts[code] += 1

    labels = [label_map.get(code, code.replace("_", " ").title()) for code, _ in counts.most_common()]
    values = [count for _, count in counts.most_common()]
    return {
        "labels": labels,
        "values": values,
        "codes": [code for code, _ in counts.most_common()],
        "total": sum(values),
    }


def _vendor_outstanding(invoices: List[InvoiceResult]) -> Dict[str, Any]:
    """Outstanding amount per vendor (empty when the invoice file has no vendor)."""
    totals: Dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for invoice in invoices:
        vendor = (invoice.vendor or "").strip()
        if not vendor or invoice.outstanding_amount <= 0:
            continue
        totals[vendor] += invoice.outstanding_amount
    ordered = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:12]
    return {
        "labels": [name for name, _ in ordered],
        "values": [to_json_number(value) for _, value in ordered],
        "available": bool(ordered),
    }


def _rate(numerator: int, denominator: int) -> float:
    if not denominator:
        return 0.0
    return round(100.0 * numerator / denominator, 1)
