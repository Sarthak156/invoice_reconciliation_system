"""The reconciliation engine: invoices + payments -> auditable results.

This module owns the *status decision*.  It orchestrates:

    parse -> duplicate detection -> matching -> invoice status -> summary

and it is deliberately free of Flask, HTML and pandas: it operates on the typed
records produced by :mod:`validation`, so it can be unit-tested directly with
small synthetic lists (see ``tests/test_reconciliation.py``).

Status rules (``tolerance`` = user configured monetary tolerance):

===================  ===============================================================
``UNPAID``           no eligible payment was matched and nothing is held back
``PARTIALLY PAID``   ``paid < invoice_amount - tolerance``
``PAID``             ``|paid - invoice_amount| <= tolerance``
``OVERPAID``         ``paid > invoice_amount + tolerance``
``REVIEW REQUIRED``  invalid invoice fields, duplicate invoice IDs, payments held
                     back for vendor mismatch / suspected duplication, or any
                     other unresolved exception
===================  ===============================================================

``REVIEW REQUIRED`` takes precedence: a doubtful invoice is never presented as
settled.  Amounts are still shown for those invoices so the reviewer can see
what has been received.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .duplicate_detection import DuplicateAnalysis, detect_duplicates
from .matching_engine import (
    R_AMBIGUOUS_REFERENCE,
    R_DUPLICATE_CONFIRMED,
    R_DUPLICATE_SUSPECTED,
    R_MISSING_REFERENCE,
    R_REFERENCE_NOT_FOUND,
    R_VENDOR_MISMATCH,
    MatchOutcome,
    match_payments,
)
from .models import (
    PAY_DUPLICATE_CONFIRMED,
    PAY_DUPLICATE_POTENTIAL,
    PAY_INVALID,
    PAY_MATCHED,
    PAY_UNMATCHED,
    STATUS_OVERPAID,
    STATUS_PAID,
    STATUS_PARTIALLY_PAID,
    STATUS_REVIEW,
    STATUS_UNPAID,
    InvoiceRecord,
    InvoiceResult,
    PaymentRecord,
    PaymentResult,
    ReconciliationConfig,
    ReconciliationResult,
)
from .money import money_sum, quantize
from .summary_metrics import build_summary
from .validation import build_invoice_records, build_payment_records, local_quality


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def reconcile(
    invoice_frame: pd.DataFrame,
    payment_frame: pd.DataFrame,
    invoice_mapping: Dict[str, str],
    payment_mapping: Dict[str, str],
    config: ReconciliationConfig,
    *,
    invoice_file: Optional[Dict[str, Any]] = None,
    payment_file: Optional[Dict[str, Any]] = None,
    run_id: Optional[str] = None,
) -> ReconciliationResult:
    """Run a full reconciliation and return a serialisable result object."""
    invoices = build_invoice_records(invoice_frame, invoice_mapping, config)
    payments = build_payment_records(payment_frame, payment_mapping, config)

    duplicates = detect_duplicates(payments)
    outcome = match_payments(invoices, payments, duplicates, config)

    invoice_results = _build_invoice_results(invoices, outcome, duplicates, config)
    payment_results = _build_payment_results(outcome, duplicates, config)

    summary = build_summary(
        invoices=invoice_results,
        payments=payment_results,
        duplicates=duplicates,
        config=config,
        raw_payment_count=len(payments),
    )

    data_quality = {
        "invoices": local_quality(invoices),
        "payments": local_quality(payments),
    }

    return ReconciliationResult(
        run_id=run_id or uuid.uuid4().hex[:12],
        created_at=datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        config=config,
        invoice_file=invoice_file or {},
        payment_file=payment_file or {},
        mapping={"invoice": dict(invoice_mapping), "payment": dict(payment_mapping)},
        invoices=invoice_results,
        payments=payment_results,
        summary=summary,
        data_quality=data_quality,
    )


# ---------------------------------------------------------------------------
# Invoice-level results
# ---------------------------------------------------------------------------

def _build_invoice_results(
    invoices: List[InvoiceRecord],
    outcome: MatchOutcome,
    duplicates: DuplicateAnalysis,
    config: ReconciliationConfig,
) -> List[InvoiceResult]:
    """Decide the status of each invoice and explain it."""
    results: List[InvoiceResult] = []
    tolerance = config.tolerance or Decimal("0.00")

    for invoice in invoices:
        allocated = outcome.by_invoice.get(invoice.row_number, [])
        held = outcome.held_by_invoice.get(invoice.row_number, [])

        paid = money_sum(m.record.amount for m in allocated if m.eligible)
        held_amount = money_sum(m.held_amount for m in held)
        matched_txns = [m.record.transaction_id or f"row {m.record.row_number}" for m in allocated]

        codes: List[str] = []
        notes: List[str] = []

        # -- structural problems -------------------------------------------
        if not invoice.valid:
            codes.append("INVALID_INVOICE_RECORD")
            notes.extend(invoice.issues)
        if invoice.invoice_key and outcome.ambiguous_invoice_keys.get(invoice.invoice_key, 0) > 1:
            codes.append("DUPLICATE_INVOICE_ID")
            notes.append(
                f"{outcome.ambiguous_invoice_keys[invoice.invoice_key]} invoice rows share the ID "
                f"'{invoice.invoice_id}'. Payments for this ID are not allocated to any of them."
            )
        if invoice.issues and invoice.valid:
            # date problems only; keep them visible
            for issue in invoice.issues:
                code = issue.split(":", 1)[0].strip()
                if code:
                    codes.append(code)
                    notes.append(issue)

        # -- held payments ---------------------------------------------------
        for match in held:
            for reason in match.reasons:
                if reason not in codes:
                    codes.append(reason)
            notes.extend(match.notes)
            if match.duplicate_kind and match.duplicate_kind.upper() not in codes:
                pass  # duplicate kind already represented by the reason code

        # -- amount logic ----------------------------------------------------
        amount = invoice.amount
        outstanding = Decimal("0.00")
        overpaid = Decimal("0.00")
        if amount is not None:
            difference = quantize(amount - paid)
            outstanding = difference if difference > 0 else Decimal("0.00")
            overpaid = -difference if difference < 0 else Decimal("0.00")

        status = STATUS_REVIEW if codes else _decide_status(amount, paid, tolerance)

        # Advisory exceptions that do not force REVIEW
        if status != STATUS_REVIEW:
            if status == STATUS_PARTIALLY_PAID:
                codes.append("UNDERPAID")
                notes.append(
                    f"Received {paid:.2f} of {amount:.2f}; {outstanding:.2f} still outstanding."
                )
            elif status == STATUS_OVERPAID:
                codes.append("OVERPAID")
                notes.append(f"Received {paid:.2f} against {amount:.2f}; overpaid by {overpaid:.2f}.")
            elif status == STATUS_UNPAID:
                notes.append("No eligible payment was matched to this invoice.")
        else:
            if amount is None:
                notes.append("Invoice amount is missing or invalid; status cannot be computed.")
            elif paid == Decimal("0.00"):
                notes.append("No payment allocated; invoice requires manual review.")
            else:
                notes.append(
                    f"{paid:.2f} received against {amount:.2f} but the invoice is not confirmed "
                    "as settled because of the exceptions above."
                )

        # dangling duplicate references for this invoice (suspected/confirmed)
        for match in allocated:
            if match.duplicate_kind == "SUSPECTED" and "SUSPECTED_DUPLICATE_COUNTED" not in codes:
                codes.append("SUSPECTED_DUPLICATE_COUNTED")
                notes.append(
                    "A payment counted for this invoice is a suspected duplicate; "
                    "duplicate policy is set to 'include'."
                )

        results.append(InvoiceResult(
            row_number=invoice.row_number,
            invoice_id=invoice.invoice_id,
            vendor=invoice.vendor,
            invoice_date=invoice.invoice_date,
            invoice_amount=amount,
            paid_amount=paid,
            outstanding_amount=outstanding,
            overpaid_amount=overpaid,
            held_amount=held_amount,
            matched_txn_count=len(allocated),
            status=status,
            exception_codes=_dedupe(codes),
            exception_notes=" | ".join(_dedupe(notes)),
            matched_transactions=matched_txns,
        ))
    return results


def _decide_status(amount: Optional[Decimal], paid: Decimal, tolerance: Decimal) -> str:
    """Pure status function - the heart of the reconciliation rules."""
    if amount is None:
        return STATUS_REVIEW
    if paid == Decimal("0.00"):
        return STATUS_UNPAID
    difference = quantize(paid - amount)
    if abs(difference) <= tolerance:
        return STATUS_PAID
    if difference < Decimal("0.00"):
        return STATUS_PARTIALLY_PAID
    return STATUS_OVERPAID


# ---------------------------------------------------------------------------
# Payment-level results
# ---------------------------------------------------------------------------

def _build_payment_results(
    outcome: MatchOutcome,
    duplicates: DuplicateAnalysis,
    config: ReconciliationConfig,
) -> List[PaymentResult]:
    """Turn match decisions into the auditable payment report rows."""
    results: List[PaymentResult] = []
    for match in outcome.matches:
        record = match.record
        codes = list(match.reasons)
        notes = list(match.notes)

        # advisory codes that do not change eligibility
        for note in match.notes:
            if "earlier than the invoice date" in note and "PAYMENT_BEFORE_INVOICE" not in codes:
                codes.append("PAYMENT_BEFORE_INVOICE")
            if "Counted because vendor hold is disabled" in note and "VENDOR_MISMATCH_COUNTED" not in codes:
                codes.append("VENDOR_MISMATCH_COUNTED")

        status = match.status
        if status == PAY_MATCHED and match.duplicate_kind == "SUSPECTED":
            notes.append("Suspected duplicate counted because the duplicate policy is 'include'.")

        duplicate_flag = ""
        if match.duplicate_kind == "CONFIRMED":
            duplicate_flag = "CONFIRMED"
            status = PAY_DUPLICATE_CONFIRMED
        elif match.duplicate_kind == "SUSPECTED":
            duplicate_flag = "SUSPECTED"

        if not record.valid:
            status = PAY_INVALID
        if status not in {PAY_MATCHED, PAY_UNMATCHED, PAY_INVALID,
                          PAY_DUPLICATE_CONFIRMED, PAY_DUPLICATE_POTENTIAL}:
            status = PAY_UNMATCHED

        group = duplicates.duplicate_rows.get(record.row_number)

        results.append(PaymentResult(
            row_number=record.row_number,
            transaction_id=record.transaction_id,
            invoice_reference=record.invoice_reference,
            vendor=record.vendor,
            payment_date=record.payment_date,
            amount=record.amount,
            transaction_reference=record.transaction_reference,
            matched_invoice_id=match.invoice.invoice_id if match.invoice else "",
            match_status=status,
            eligible=match.eligible,
            duplicate_flag=duplicate_flag,
            duplicate_group=group.group_key if group else "",
            exception_codes=_dedupe(codes),
            exception_notes=" | ".join(_dedupe(notes)),
        ))
    return results


# ---------------------------------------------------------------------------

def _dedupe(values: List[str]) -> List[str]:
    seen = set()
    output = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output
