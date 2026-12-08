"""Unit tests for duplicate payment detection and its handling policy."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.duplicate_detection import CONFIRMED, SUSPECTED, detect_duplicates
from app.services.matching_engine import match_payments
from app.services.models import InvoiceRecord, PaymentRecord, ReconciliationConfig


def payment(row, txn, reference, amount, vendor="V", when=date(2024, 2, 1)):
    return PaymentRecord(
        row_number=row, transaction_id=txn, transaction_key=txn.strip().upper(),
        invoice_reference=reference, reference_key=reference.strip().upper(),
        vendor=vendor, vendor_key=vendor.strip().upper(),
        payment_date=when, amount=Decimal(amount), valid=True,
    )


def invoice(row, inv_id, amount):
    return InvoiceRecord(
        row_number=row, invoice_id=inv_id, invoice_key=inv_id.upper(),
        vendor="V", vendor_key="V", invoice_date=date(2024, 1, 1), amount=Decimal(amount),
    )


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

def test_repeated_transaction_id_is_a_confirmed_duplicate():
    analysis = detect_duplicates([
        payment(1, "T-1", "INV-1", "500"),
        payment(2, "T-1", "INV-1", "500"),
        payment(3, "T-1", "INV-1", "500"),
    ])
    assert analysis.confirmed_row_count == 2
    assert analysis.duplicate_rows[2].kind == CONFIRMED
    assert analysis.duplicate_rows[3].kind == CONFIRMED
    assert analysis.duplicate_rows[2].retained_row == 1
    assert 1 not in analysis.duplicate_rows          # the first row is kept


def test_transaction_id_comparison_ignores_case_and_spaces():
    analysis = detect_duplicates([
        payment(1, "TXN-9", "INV-1", "100"),
        payment(2, " txn-9 ", "INV-1", "100"),
    ])
    assert analysis.confirmed_row_count == 1


def test_same_signature_with_different_ids_is_suspected_only():
    analysis = detect_duplicates([
        payment(1, "T-1", "INV-1", "100", when=date(2024, 2, 1)),
        payment(2, "T-2", "INV-1", "100", when=date(2024, 2, 1)),
    ])
    assert analysis.confirmed_row_count == 0
    assert analysis.suspected_row_count == 1
    assert analysis.duplicate_rows[2].kind == SUSPECTED


def test_different_dates_are_not_duplicates():
    analysis = detect_duplicates([
        payment(1, "T-1", "INV-1", "100", when=date(2024, 2, 1)),
        payment(2, "T-2", "INV-1", "100", when=date(2024, 2, 2)),
    ])
    assert analysis.groups == []


def test_different_amounts_are_not_duplicates():
    analysis = detect_duplicates([
        payment(1, "T-1", "INV-1", "100"),
        payment(2, "T-2", "INV-1", "250"),
    ])
    assert analysis.groups == []


def test_blank_transaction_ids_never_produce_confirmed_duplicates():
    analysis = detect_duplicates([
        payment(1, "", "INV-1", "100"),
        payment(2, "", "INV-2", "100"),
    ])
    assert analysis.confirmed_row_count == 0
    assert analysis.groups == []


def test_duplicate_groups_hold_the_expected_amount():
    analysis = detect_duplicates([
        payment(1, "T-1", "INV-1", "700"),
        payment(2, "T-1", "INV-1", "700"),
        payment(3, "T-3", "INV-2", "50"),
    ])
    assert analysis.held_amount == Decimal("700.00")


# ---------------------------------------------------------------------------
# Policy effect on allocation
# ---------------------------------------------------------------------------

def _allocate(payments, policy):
    analysis = detect_duplicates(payments)
    config = ReconciliationConfig(potential_duplicate_policy=policy)
    return match_payments([invoice(1, "INV-1", "300")], payments, analysis, config)


def test_confirmed_duplicate_is_excluded_under_both_policies():
    for policy in ("hold", "include"):
        outcome = _allocate([
            payment(1, "T-1", "INV-1", "300"),
            payment(2, "T-1", "INV-1", "300"),
        ], policy)
        eligible = [m for m in outcome.matches if m.eligible]
        assert len(eligible) == 1
        assert eligible[0].record.row_number == 1


def test_suspected_duplicate_is_held_under_default_policy():
    outcome = _allocate([
        payment(1, "T-1", "INV-1", "300"),
        payment(2, "T-2", "INV-1", "300"),
    ], "hold")
    eligible = [m for m in outcome.matches if m.eligible]
    assert len(eligible) == 1
    held = [m for m in outcome.matches if not m.eligible]
    assert len(held) == 1
    assert held[0].duplicate_kind == SUSPECTED


def test_suspected_duplicate_is_counted_when_policy_is_include():
    outcome = _allocate([
        payment(1, "T-1", "INV-1", "300"),
        payment(2, "T-2", "INV-1", "300"),
    ], "include")
    eligible = [m for m in outcome.matches if m.eligible]
    assert len(eligible) == 2
    assert eligible[1].duplicate_kind == SUSPECTED
