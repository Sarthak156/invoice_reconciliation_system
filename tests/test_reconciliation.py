"""End-to-end engine tests: status decisions, tolerance, totals and safety.

All datasets are small and synthetic so the expected result can be verified by
reading the test.
"""

from __future__ import annotations

from decimal import Decimal

import pandas as pd
import pytest

from app.services.models import (
    STATUS_OVERPAID,
    STATUS_PAID,
    STATUS_PARTIALLY_PAID,
    STATUS_REVIEW,
    STATUS_UNPAID,
    ReconciliationConfig,
)
from app.services.reconciliation_engine import reconcile

INVOICE_MAPPING = {"invoice_id": "InvoiceNumber", "invoice_amount": "InvoiceAmount",
                   "vendor": "VendorName", "invoice_date": "InvoiceDate"}
PAYMENT_MAPPING = {"invoice_reference": "RemittanceRef", "payment_amount": "PaidAmount",
                   "transaction_id": "TxnID", "vendor": "VendorName", "payment_date": "PaymentDate"}


def frames(invoices, payments):
    inv = pd.DataFrame(
        [[i[0], i[1], i[2], i[3]] for i in invoices],
        columns=["InvoiceNumber", "VendorName", "InvoiceDate", "InvoiceAmount"],
        dtype=str,
    )
    pay = pd.DataFrame(
        [[p[0], p[1], p[2], p[3], p[4]] for p in payments],
        columns=["TxnID", "RemittanceRef", "VendorName", "PaymentDate", "PaidAmount"],
        dtype=str,
    )
    return inv, pay


def run(invoices, payments, **cfg):
    inv, pay = frames(invoices, payments)
    return reconcile(inv, pay, INVOICE_MAPPING, PAYMENT_MAPPING, ReconciliationConfig(**cfg))


def status_of(result, invoice_id, occurrence=0):
    matches = [i for i in result.invoices if i.invoice_id == invoice_id]
    return matches[occurrence].status


# ---------------------------------------------------------------------------
# Status decisions
# ---------------------------------------------------------------------------

def test_fully_paid_invoice():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000")])
    row = result.invoices[0]
    assert row.status == STATUS_PAID
    assert row.paid_amount == Decimal("1000.00")
    assert row.outstanding_amount == Decimal("0.00")


def test_unpaid_invoice():
    result = run([("INV-1", "A", "2024-01-01", "1000")], [])
    assert result.invoices[0].status == STATUS_UNPAID
    assert result.invoices[0].paid_amount == Decimal("0.00")
    assert result.invoices[0].outstanding_amount == Decimal("1000.00")


def test_partially_paid_invoice_accumulates_instalments():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "250"),
                  ("T2", "INV-1", "A", "2024-02-10", "250")])
    row = result.invoices[0]
    assert row.status == STATUS_PARTIALLY_PAID
    assert row.paid_amount == Decimal("500.00")
    assert row.outstanding_amount == Decimal("500.00")
    assert row.matched_txn_count == 2


def test_overpaid_invoice():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1200")])
    row = result.invoices[0]
    assert row.status == STATUS_OVERPAID
    assert row.overpaid_amount == Decimal("200.00")
    assert row.outstanding_amount == Decimal("0.00")


def test_invoice_is_not_paid_merely_because_a_payment_exists():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "999.99")])
    assert result.invoices[0].status == STATUS_PARTIALLY_PAID


# ---------------------------------------------------------------------------
# Tolerance boundaries
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("paid,tolerance,expected", [
    ("1000.00", "0.00", STATUS_PAID),
    ("999.99", "0.00", STATUS_PARTIALLY_PAID),
    ("999.99", "0.01", STATUS_PAID),
    ("1000.01", "0.01", STATUS_PAID),
    ("1000.02", "0.01", STATUS_OVERPAID),
    ("999.50", "0.50", STATUS_PAID),            # exactly at the tolerance boundary
    ("999.49", "0.50", STATUS_PARTIALLY_PAID),  # one paisa beyond it
    ("999.51", "0.50", STATUS_PAID),            # 0.49 short - inside the boundary
])
def test_tolerance_boundaries(paid, tolerance, expected):
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", paid)],
                 tolerance=Decimal(tolerance))
    assert result.invoices[0].status == expected


def test_decimal_arithmetic_avoids_float_error():
    """0.10 + 0.20 must equal 0.30 exactly, which float arithmetic cannot promise."""
    result = run([("INV-1", "A", "2024-01-01", "0.30")],
                 [("T1", "INV-1", "A", "2024-02-01", "0.10"),
                  ("T2", "INV-1", "A", "2024-02-01", "0.20")])
    assert result.invoices[0].status == STATUS_PAID


# ---------------------------------------------------------------------------
# Review precedence and duplicates
# ---------------------------------------------------------------------------

def test_confirmed_duplicate_excludes_extra_row_and_forces_review():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T1", "INV-1", "A", "2024-02-01", "1000")])
    invoice = result.invoices[0]
    assert invoice.status == STATUS_REVIEW
    assert invoice.paid_amount == Decimal("1000.00")     # counted once only
    assert invoice.held_amount == Decimal("1000.00")
    assert "DUPLICATE_TRANSACTION_ID" in invoice.exception_codes
    duplicate_row = [p for p in result.payments if p.row_number == 2][0]
    assert duplicate_row.eligible is False
    assert duplicate_row.duplicate_flag == "CONFIRMED"


def test_suspected_duplicate_hold_policy_forces_review():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T2", "INV-1", "A", "2024-02-01", "1000")])
    invoice = result.invoices[0]
    assert invoice.status == STATUS_REVIEW
    assert invoice.paid_amount == Decimal("1000.00")


def test_suspected_duplicate_include_policy_keeps_the_amount_counted():
    result = run([("INV-1", "A", "2024-01-01", "2000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T2", "INV-1", "A", "2024-02-01", "1000")],
                 potential_duplicate_policy="include")
    invoice = result.invoices[0]
    assert invoice.paid_amount == Decimal("2000.00")
    assert invoice.status == STATUS_PAID
    assert "SUSPECTED_DUPLICATE_COUNTED" in invoice.exception_codes


def test_vendor_mismatch_produces_review_and_holds_the_amount():
    result = run([("INV-1", "Chambal Papers", "2024-01-01", "1000")],
                 [("T1", "INV-1", "Chambal Paper Mills", "2024-02-01", "1000")])
    invoice = result.invoices[0]
    assert invoice.status == STATUS_REVIEW
    assert invoice.paid_amount == Decimal("0.00")
    assert invoice.held_amount == Decimal("1000.00")
    assert "VENDOR_MISMATCH" in invoice.exception_codes


def test_duplicate_invoice_id_marks_both_rows_for_review():
    result = run([("INV-1", "A", "2024-01-01", "1000"),
                  ("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000")])
    assert all(i.status == STATUS_REVIEW for i in result.invoices)
    assert all("DUPLICATE_INVOICE_ID" in i.exception_codes for i in result.invoices)
    payment = result.payments[0]
    assert payment.match_status == "UNMATCHED"
    assert "AMBIGUOUS_INVOICE_REFERENCE" in payment.exception_codes


def test_invalid_invoice_amount_forces_review():
    result = run([("INV-1", "A", "2024-01-01", "not-a-number")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000")])
    assert result.invoices[0].status == STATUS_REVIEW
    assert "INVALID_INVOICE_RECORD" in result.invoices[0].exception_codes


def test_missing_reference_payment_is_unmatched_and_reported():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "", "A", "2024-02-01", "1000")])
    assert result.invoices[0].status == STATUS_UNPAID
    payment = result.payments[0]
    assert payment.match_status == "INVALID RECORD"
    assert "MISSING_INVOICE_REFERENCE" in payment.exception_codes


def test_unmatched_payment_keeps_the_invoice_unpaid():
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-404", "A", "2024-02-01", "1000")])
    assert result.invoices[0].status == STATUS_UNPAID
    assert result.payments[0].match_status == "UNMATCHED"
    assert result.summary["kpis"]["unmatched_payment_records"] == 1


# ---------------------------------------------------------------------------
# Totals and invariants
# ---------------------------------------------------------------------------

def test_no_payment_is_counted_twice_in_the_totals():
    result = run([("INV-1", "A", "2024-01-01", "1000"),
                  ("INV-2", "B", "2024-01-02", "500")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T2", "INV-2", "B", "2024-02-02", "500")])
    kpis = result.summary["kpis"]
    assert kpis["total_raw_payment_value"] == "2500.00"
    assert kpis["total_eligible_payment_value"] == "1500.00"
    assert kpis["total_held_payment_value"] == "1000.00"
    eligible_total = Decimal(kpis["total_eligible_payment_value"])
    held_total = Decimal(kpis["total_held_payment_value"])
    assert eligible_total + held_total == Decimal(kpis["total_raw_payment_value"])


def test_summary_counts_match_the_invoice_rows():
    result = run([("INV-1", "A", "2024-01-01", "1000"),
                  ("INV-2", "A", "2024-01-02", "500"),
                  ("INV-3", "A", "2024-01-03", "250")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000"),
                  ("T2", "INV-2", "A", "2024-02-02", "100")])
    counts = result.summary["status_counts"]
    assert counts["PAID"] == 1
    assert counts["PARTIALLY PAID"] == 1
    assert counts["UNPAID"] == 1
    assert sum(counts.values()) == len(result.invoices)
    assert result.summary["kpis"]["total_invoice_value"] == "1750.00"


def test_result_is_json_serialisable():
    import json
    result = run([("INV-1", "A", "2024-01-01", "1000")],
                 [("T1", "INV-1", "A", "2024-02-01", "1000")])
    payload = json.dumps(result.to_dict())
    assert '"PAID"' in payload
    assert "1000.00" in payload
