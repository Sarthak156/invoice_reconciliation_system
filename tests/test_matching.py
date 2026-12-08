"""Unit tests for the deterministic payment -> invoice matching rules."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.duplicate_detection import detect_duplicates
from app.services.matching_engine import (
    R_AMBIGUOUS_REFERENCE,
    R_INVALID_FIELDS,
    R_REFERENCE_NOT_FOUND,
    R_VENDOR_MISMATCH,
    index_invoices,
    match_payments,
)
from app.services.models import InvoiceRecord, PaymentRecord, ReconciliationConfig


def invoice(row, inv_id, amount, vendor="", when=None):
    return InvoiceRecord(
        row_number=row, invoice_id=inv_id, invoice_key=inv_id.strip().upper(),
        vendor=vendor, vendor_key=vendor.strip().upper(),
        invoice_date=when, amount=Decimal(amount) if amount is not None else None,
        valid=amount is not None,
    )


def payment(row, txn, reference, amount, vendor="", when=None):
    return PaymentRecord(
        row_number=row, transaction_id=txn, transaction_key=txn.strip().upper(),
        invoice_reference=reference, reference_key=reference.strip().upper(),
        vendor=vendor, vendor_key=vendor.strip().upper(),
        payment_date=when, amount=Decimal(amount) if amount is not None else None,
        valid=amount is not None and reference.strip() != "",
    )


def match(invoices, payments, **cfg):
    config = ReconciliationConfig(**cfg)
    duplicates = detect_duplicates(payments)
    return match_payments(invoices, payments, duplicates, config), duplicates


def test_exact_reference_match():
    outcome, _ = match([invoice(1, "INV-1001", "1000")],
                       [payment(1, "T1", "INV-1001", "1000")])
    assert outcome.matches[0].eligible is True
    assert outcome.matches[0].invoice.row_number == 1


def test_reference_match_is_case_and_space_insensitive():
    outcome, _ = match([invoice(1, "INV-0007", "500")],
                       [payment(1, "T1", " inv-0007 ", "500")])
    assert outcome.matches[0].eligible is True
    assert outcome.matches[0].invoice.invoice_id == "INV-0007"


def test_reference_not_found_is_reported_not_guessed():
    outcome, _ = match([invoice(1, "INV-1", "100")],
                       [payment(1, "T1", "INV-999", "100")])
    record = outcome.matches[0]
    assert record.eligible is False
    assert record.reasons == [R_REFERENCE_NOT_FOUND]
    assert record.invoice is None


def test_vendor_mismatch_holds_payment_by_default():
    outcome, _ = match(
        [invoice(1, "INV-1", "100", vendor="Chambal Papers")],
        [payment(1, "T1", "INV-1", "100", vendor="Chambal Paper Mills")],
    )
    record = outcome.matches[0]
    assert record.eligible is False
    assert record.reasons == [R_VENDOR_MISMATCH]
    assert record.invoice.row_number == 1          # linked for reporting only
    assert outcome.by_invoice.get(1) is None       # but not allocated


def test_vendor_mismatch_can_be_counted_when_hold_disabled():
    outcome, _ = match(
        [invoice(1, "INV-1", "100", vendor="Chambal Papers")],
        [payment(1, "T1", "INV-1", "100", vendor="Other Vendor")],
        hold_vendor_mismatch=False,
    )
    assert outcome.matches[0].eligible is True


def test_vendor_check_can_be_switched_off_entirely():
    outcome, _ = match(
        [invoice(1, "INV-1", "100", vendor="A")],
        [payment(1, "T1", "INV-1", "100", vendor="B")],
        vendor_check=False,
    )
    assert outcome.matches[0].eligible is True


def test_vendor_name_alone_never_creates_a_match():
    outcome, _ = match([invoice(1, "INV-1", "100", vendor="Sharma Traders")],
                       [payment(1, "T1", "INV-999", "100", vendor="Sharma Traders")])
    assert outcome.matches[0].eligible is False
    assert outcome.matches[0].invoice is None


def test_blank_vendor_does_not_block_a_reference_match():
    outcome, _ = match([invoice(1, "INV-1", "100", vendor="")],
                       [payment(1, "T1", "INV-1", "100", vendor="Sharma")])
    assert outcome.matches[0].eligible is True


def test_duplicate_invoice_id_makes_the_reference_ambiguous():
    invoices = [invoice(1, "INV-1", "100"), invoice(2, "INV-1", "100")]
    outcome, _ = match(invoices, [payment(1, "T1", "INV-1", "100")])
    record = outcome.matches[0]
    assert record.eligible is False
    assert record.reasons == [R_AMBIGUOUS_REFERENCE]
    assert outcome.ambiguous_invoice_keys == {"INV-1": 2}


def test_invalid_payment_row_is_never_allocated():
    outcome, _ = match([invoice(1, "INV-1", "100")],
                       [payment(1, "T1", "", "100")])       # no reference
    record = outcome.matches[0]
    assert record.eligible is False
    assert R_INVALID_FIELDS in record.reasons


def test_multiple_partial_payments_all_allocate_to_the_same_invoice():
    outcome, _ = match(
        [invoice(1, "INV-1", "1000")],
        [payment(1, "T1", "INV-1", "400"),
         payment(2, "T2", "INV-1", "600")],
    )
    assert all(m.eligible for m in outcome.matches)
    assert len(outcome.by_invoice[1]) == 2


def test_payment_before_invoice_date_is_flagged_but_still_allocated():
    outcome, _ = match(
        [invoice(1, "INV-1", "100", when=date(2024, 3, 10))],
        [payment(1, "T1", "INV-1", "100", when=date(2024, 2, 1))],
    )
    record = outcome.matches[0]
    assert record.eligible is True
    assert any("earlier than the invoice date" in note for note in record.notes)


def test_index_invoices_groups_and_preserves_order():
    index = index_invoices([invoice(1, "A", "1"), invoice(2, "B", "2"), invoice(3, "A", "3")])
    assert [i.row_number for i in index["A"]] == [1, 3]
    assert len(index["B"]) == 1
