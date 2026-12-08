"""Deterministic payment -> invoice matching.

Matching order (highest priority first), all case/whitespace normalised:

1. **Duplicate screening** - a confirmed duplicate transaction ID is never
   allocated, so it cannot inflate a reconciled total.
2. **Exact invoice reference** - the payment's remittance reference must equal
   an invoice ID exactly (after normalisation).  This is the *only* rule that
   creates an association; there is no fuzzy or approximate matching.
3. **Uniqueness check** - if the reference maps to more than one invoice row
   (duplicate invoice IDs) the payment is left unmatched and flagged
   ``AMBIGUOUS_INVOICE_REFERENCE`` rather than being guessed onto one row.
4. **Vendor consistency** - when both the invoice and the payment carry a
   vendor, the normalised values must agree.  A conflict holds the payment for
   review by default (``hold_vendor_mismatch``).
5. **Date sanity** - a payment dated before its invoice is flagged as an
   advisory exception (it does not change the status).

No unallocated payment is ever discarded: it is returned with an explicit
reason so it can be reported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from .duplicate_detection import CONFIRMED, SUSPECTED, DuplicateAnalysis
from .models import (
    PAY_DUPLICATE_CONFIRMED,
    PAY_DUPLICATE_POTENTIAL,
    PAY_INVALID,
    PAY_MATCHED,
    PAY_UNMATCHED,
    InvoiceRecord,
    PaymentRecord,
    ReconciliationConfig,
)

# Reason codes for unmatched payments (also used in exports).
R_REFERENCE_NOT_FOUND = "REFERENCE_NOT_FOUND"
R_AMBIGUOUS_REFERENCE = "AMBIGUOUS_INVOICE_REFERENCE"
R_VENDOR_MISMATCH = "VENDOR_MISMATCH"
R_INVALID_FIELDS = "INVALID_PAYMENT_FIELDS"
R_DUPLICATE_CONFIRMED = "DUPLICATE_TRANSACTION_ID"
R_DUPLICATE_SUSPECTED = "SUSPECTED_DUPLICATE_HELD"
R_MISSING_REFERENCE = "MISSING_INVOICE_REFERENCE"

REASON_TEXT = {
    R_REFERENCE_NOT_FOUND: "The invoice reference does not exist in the invoice file.",
    R_AMBIGUOUS_REFERENCE: "The invoice reference matches more than one invoice row, so the "
                           "payment cannot be allocated safely.",
    R_VENDOR_MISMATCH: "The payment vendor does not match the invoice vendor.",
    R_INVALID_FIELDS: "The payment row has missing or invalid fields.",
    R_DUPLICATE_CONFIRMED: "Duplicate transaction ID - the earlier row was already counted.",
    R_DUPLICATE_SUSPECTED: "Suspected duplicate payment held back for manual review.",
    R_MISSING_REFERENCE: "The payment carries no invoice reference.",
}


@dataclass
class PaymentMatch:
    record: PaymentRecord
    invoice: Optional[InvoiceRecord] = None
    status: str = PAY_UNMATCHED
    reasons: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    eligible: bool = False                 # counted in reconciled totals?
    held_amount: Decimal = Decimal("0.00")
    duplicate_kind: str = ""               # "" | CONFIRMED | SUSPECTED

    @property
    def primary_reason(self) -> str:
        return self.reasons[0] if self.reasons else ""


@dataclass
class MatchOutcome:
    matches: List[PaymentMatch] = field(default_factory=list)
    #: invoice row_number -> payments allocated to it
    by_invoice: Dict[int, List[PaymentMatch]] = field(default_factory=dict)
    #: invoice row_number -> held (unallocated but referencing) payment matches
    held_by_invoice: Dict[int, List[PaymentMatch]] = field(default_factory=dict)
    ambiguous_invoice_keys: Dict[str, int] = field(default_factory=dict)

    @property
    def unresolved_amount(self) -> Decimal:
        total = Decimal("0.00")
        for match in self.matches:
            if not match.eligible and match.record.amount is not None:
                total += match.record.amount
        return total


def index_invoices(invoices: List[InvoiceRecord]) -> Dict[str, List[InvoiceRecord]]:
    """Group invoice records by normalised ID, flagging duplicate IDs."""
    index: Dict[str, List[InvoiceRecord]] = {}
    for invoice in invoices:
        if not invoice.invoice_key:
            continue
        index.setdefault(invoice.invoice_key, []).append(invoice)
    return index


def match_payments(
    invoices: List[InvoiceRecord],
    payments: List[PaymentRecord],
    duplicates: DuplicateAnalysis,
    config: ReconciliationConfig,
) -> MatchOutcome:
    """Allocate every payment row to at most one invoice."""
    outcome = MatchOutcome()
    index = index_invoices(invoices)
    outcome.ambiguous_invoice_keys = {k: len(v) for k, v in index.items() if len(v) > 1}

    for payment in payments:
        match = PaymentMatch(record=payment)
        amount = payment.amount or Decimal("0.00")

        # -- 1. field validity ---------------------------------------------
        if not payment.valid:
            match.status = PAY_INVALID
            match.reasons = [R_INVALID_FIELDS]
            if not payment.reference_key:
                match.reasons.insert(0, R_MISSING_REFERENCE)
            match.notes.extend(payment.issues)
            match.held_amount = amount if payment.amount is not None else Decimal("0.00")
            outcome.matches.append(match)
            # An invalid row may still name an invoice; record it as held so the
            # invoice surfaces a review exception instead of looking clean.
            invoice = _single_invoice(index.get(payment.reference_key, []))
            if invoice is not None:
                match.invoice = invoice
                outcome.held_by_invoice.setdefault(invoice.row_number, []).append(match)
            continue

        # -- 2. duplicate screening ---------------------------------------
        duplicate_kind = duplicates.flag_for(payment.row_number)
        group = duplicates.duplicate_rows.get(payment.row_number)

        if duplicate_kind == CONFIRMED:
            match.status = PAY_DUPLICATE_CONFIRMED
            match.duplicate_kind = CONFIRMED
            match.reasons = [R_DUPLICATE_CONFIRMED]
            match.notes.append(group.reason if group else "Duplicate transaction ID.")
            match.held_amount = amount
            invoice = _single_invoice(index.get(payment.reference_key, []))
            if invoice is not None:
                match.invoice = invoice
                outcome.held_by_invoice.setdefault(invoice.row_number, []).append(match)
            outcome.matches.append(match)
            continue

        if duplicate_kind == SUSPECTED:
            match.duplicate_kind = SUSPECTED
            match.notes.append(group.reason if group else "Suspected duplicate payment.")
            if config.potential_duplicate_policy == "hold":
                match.status = PAY_DUPLICATE_POTENTIAL
                match.reasons = [R_DUPLICATE_SUSPECTED]
                match.held_amount = amount
                invoice = _single_invoice(index.get(payment.reference_key, []))
                if invoice is not None:
                    match.invoice = invoice
                    outcome.held_by_invoice.setdefault(invoice.row_number, []).append(match)
                outcome.matches.append(match)
                continue
            # policy == "include": fall through and count it, still flagged.

        # -- 3. exact reference resolution ---------------------------------
        candidates = index.get(payment.reference_key, [])
        if not candidates:
            match.status = PAY_UNMATCHED
            match.reasons = [R_REFERENCE_NOT_FOUND]
            match.notes.append(
                f"No invoice with ID '{payment.invoice_reference}' exists in the invoice file."
            )
            match.held_amount = amount
            outcome.matches.append(match)
            continue

        if len(candidates) > 1:
            match.status = PAY_UNMATCHED
            match.reasons = [R_AMBIGUOUS_REFERENCE]
            match.notes.append(
                f"{len(candidates)} invoice rows use the ID '{payment.invoice_reference}' "
                "(CSV rows " + ", ".join(str(c.row_number) for c in candidates) + ")."
            )
            match.held_amount = amount
            outcome.matches.append(match)
            continue

        invoice = candidates[0]
        match.invoice = invoice

        # -- 4. vendor consistency -----------------------------------------
        if (
            config.vendor_check
            and payment.vendor_key
            and invoice.vendor_key
            and payment.vendor_key != invoice.vendor_key
        ):
            note = (
                f"Payment vendor '{payment.vendor}' does not match invoice vendor "
                f"'{invoice.vendor}'."
            )
            if config.hold_vendor_mismatch:
                match.status = PAY_UNMATCHED
                match.reasons = [R_VENDOR_MISMATCH]
                match.notes.append(note + " The payment is held pending manual review.")
                match.held_amount = amount
                outcome.held_by_invoice.setdefault(invoice.row_number, []).append(match)
                outcome.matches.append(match)
                continue
            match.notes.append(note + " Counted because vendor hold is disabled.")

        # -- 5. date sanity -------------------------------------------------
        if (
            config.flag_payment_before_invoice
            and payment.payment_date
            and invoice.invoice_date
            and payment.payment_date < invoice.invoice_date
        ):
            match.notes.append(
                f"Payment date {payment.payment_date.isoformat()} is earlier than the invoice "
                f"date {invoice.invoice_date.isoformat()}."
            )

        # -- allocated -------------------------------------------------------
        match.status = PAY_MATCHED
        match.eligible = True
        outcome.by_invoice.setdefault(invoice.row_number, []).append(match)
        outcome.matches.append(match)

    return outcome


def _single_invoice(candidates: List[InvoiceRecord]) -> Optional[InvoiceRecord]:
    """Return the invoice only when the reference resolves uniquely."""
    if candidates and len(candidates) == 1:
        return candidates[0]
    return None
