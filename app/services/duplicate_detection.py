"""Duplicate payment detection.

Two clearly separated categories are produced, because they carry different
evidential weight:

``CONFIRMED``
    The same payment **transaction ID** appears on more than one row (compared
    after whitespace/case normalisation).  A transaction ID is meant to be
    unique, so every occurrence after the first is treated as a confirmed
    duplicate and is always excluded from reconciled totals.

``SUSPECTED``
    Different rows share the same invoice reference, vendor, amount **and**
    payment date while carrying different (or blank) transaction IDs.  This is
    consistent with a double-booked payment, but it is also consistent with two
    genuine equal instalments on the same day.  It is therefore only a
    *suspicion*: the default policy holds the amount back and raises a review
    exception instead of asserting fraud.

Nothing is deleted.  Every duplicate row remains in the payment result set and
in the downloadable ``duplicate_payments.csv``.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from .models import PaymentRecord

CONFIRMED = "CONFIRMED"
SUSPECTED = "SUSPECTED"


@dataclass
class DuplicateGroup:
    kind: str                       # CONFIRMED | SUSPECTED
    group_key: str
    reason: str
    retained_row: int               # first occurrence, kept as the real payment
    duplicate_rows: List[int] = field(default_factory=list)
    amount: Optional[Decimal] = None
    invoice_reference: str = ""

    @property
    def held_amount(self) -> Decimal:
        """Value held back by the duplicates in this group."""
        if self.amount is None:
            return Decimal("0.00")
        return self.amount * len(self.duplicate_rows)


@dataclass
class DuplicateAnalysis:
    groups: List[DuplicateGroup] = field(default_factory=list)
    #: row_number -> DuplicateGroup, for the rows that are *not* the retained one
    duplicate_rows: Dict[int, DuplicateGroup] = field(default_factory=dict)

    def flag_for(self, row_number: int) -> Optional[str]:
        group = self.duplicate_rows.get(row_number)
        return group.kind if group else None

    @property
    def confirmed_groups(self) -> List[DuplicateGroup]:
        return [g for g in self.groups if g.kind == CONFIRMED]

    @property
    def suspected_groups(self) -> List[DuplicateGroup]:
        return [g for g in self.groups if g.kind == SUSPECTED]

    @property
    def confirmed_row_count(self) -> int:
        return sum(len(g.duplicate_rows) for g in self.confirmed_groups)

    @property
    def suspected_row_count(self) -> int:
        return sum(len(g.duplicate_rows) for g in self.suspected_groups)

    @property
    def held_amount(self) -> Decimal:
        total = Decimal("0.00")
        for group in self.groups:
            total += group.held_amount
        return total


def detect_duplicates(payments: List[PaymentRecord]) -> DuplicateAnalysis:
    """Find confirmed and suspected duplicate payments.

    Detection runs on *all* parsed payment rows (including rows that are later
    found ineligible) so that the audit trail is complete; the caller decides
    which rows are actually allocatable.
    """
    analysis = DuplicateAnalysis()

    # ------------------------------------------------------------------
    # 1. Confirmed duplicates: repeated transaction IDs
    # ------------------------------------------------------------------
    by_txn: "OrderedDict[str, List[PaymentRecord]]" = OrderedDict()
    for payment in payments:
        if payment.transaction_key:
            by_txn.setdefault(payment.transaction_key, []).append(payment)

    confirmed_keys = set()
    for key, rows in by_txn.items():
        if len(rows) < 2:
            continue
        confirmed_keys.add(key)
        retained = rows[0]
        group = DuplicateGroup(
            kind=CONFIRMED,
            group_key=f"TXN:{key}",
            reason=(
                f"Transaction ID '{retained.transaction_id}' appears on "
                f"{len(rows)} rows. Only the first row (CSV row {retained.row_number}) "
                "is counted; the later rows are excluded as confirmed duplicates."
            ),
            retained_row=retained.row_number,
            duplicate_rows=[r.row_number for r in rows[1:]],
            amount=retained.amount,
            invoice_reference=retained.invoice_reference,
        )
        analysis.groups.append(group)
        for row_number in group.duplicate_rows:
            analysis.duplicate_rows[row_number] = group

    # ------------------------------------------------------------------
    # 2. Suspected duplicates: same reference + vendor + amount + date
    # ------------------------------------------------------------------
    by_signature: "OrderedDict[tuple, List[PaymentRecord]]" = OrderedDict()
    for payment in payments:
        if payment.amount is None or payment.payment_date is None:
            continue                       # cannot compare reliably
        if payment.row_number in analysis.duplicate_rows:
            continue                       # already a confirmed duplicate
        if not payment.reference_key:
            continue
        signature = (
            payment.reference_key,
            payment.vendor_key,
            str(payment.amount),
            payment.payment_date.isoformat(),
        )
        by_signature.setdefault(signature, []).append(payment)

    for signature, rows in by_signature.items():
        if len(rows) < 2:
            continue
        # Distinct transaction IDs -> the row genuinely reports a different
        # transaction.  Identical IDs would already have been caught above.
        retained = rows[0]
        group = DuplicateGroup(
            kind=SUSPECTED,
            group_key="SIG:" + "|".join(signature),
            reason=(
                f"{len(rows)} payments share the same invoice reference "
                f"'{retained.invoice_reference}', vendor, amount and date "
                f"({retained.payment_date.isoformat()}) but different transaction IDs. "
                "Possibly a double-booked payment, possibly genuine equal instalments."
            ),
            retained_row=retained.row_number,
            duplicate_rows=[r.row_number for r in rows[1:]],
            amount=retained.amount,
            invoice_reference=retained.invoice_reference,
        )
        analysis.groups.append(group)
        for row_number in group.duplicate_rows:
            analysis.duplicate_rows[row_number] = group

    return analysis
