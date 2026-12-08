"""Export tests: CSV structure, contents and consistency with the results."""

from __future__ import annotations

import csv
import io

import pytest

from app.services.models import ReconciliationConfig
from app.services.report_generator import (
    ARTIFACTS,
    build_duplicate_csv,
    build_invoice_csv,
    build_payment_csv,
    build_pdf,
    build_summary_csv,
    build_unmatched_csv,
)
from app.services.reconciliation_engine import reconcile

from conftest import INVOICE_HEADER, PAYMENT_HEADER, INVOICE_MAPPING, PAYMENT_MAPPING, make_csv
from app.services.csv_loader import load_csv

INVOICES = make_csv(INVOICE_HEADER, [
    ["INV-1", "Sharma Traders", "2024-01-01", "1000"],
    ["INV-2", "Deccan Supplies", "2024-01-02", "2000"],
    ["INV-3", "Narmada Logistics", "2024-01-03", "3000"],
])
PAYMENTS = make_csv(PAYMENT_HEADER, [
    ["T1", "INV-1", "Sharma Traders", "2024-02-01", "1000"],     # paid
    ["T2", "INV-2", "Deccan Supplies", "2024-02-02", "500"],      # partial
    ["T3", "INV-404", "Narmada Logistics", "2024-02-03", "900"],  # unmatched
    ["T3", "INV-1", "Sharma Traders", "2024-02-04", "1000"],      # confirmed duplicate
])


@pytest.fixture(scope="module")
def result():
    inv = load_csv(INVOICES, label="invoice")
    pay = load_csv(PAYMENTS, label="payment")
    return reconcile(inv.frame, pay.frame, INVOICE_MAPPING, PAYMENT_MAPPING, ReconciliationConfig())


def rows_of(payload: bytes):
    text = payload.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def test_invoice_csv_has_one_row_per_invoice(result):
    rows = rows_of(build_invoice_csv(result))
    assert rows[0][1] == "Invoice ID"
    assert len(rows) == len(result.invoices) + 1
    ids = [r[1] for r in rows[1:]]
    assert ids == ["INV-1", "INV-2", "INV-3"]
    statuses = {r[1]: r[10] for r in rows[1:]}
    assert statuses["INV-1"] == "REVIEW REQUIRED"     # duplicate payment held
    assert statuses["INV-2"] == "PARTIALLY PAID"
    assert statuses["INV-3"] == "UNPAID"


def test_payment_csv_records_eligibility(result):
    rows = rows_of(build_payment_csv(result))
    header = rows[0]
    counted_index = header.index("Counted In Totals")
    status_index = header.index("Matching Status")
    data = rows[1:]
    assert len(data) == len(result.payments)
    assert [r[counted_index] for r in data] == ["YES", "YES", "NO", "NO"]
    assert data[2][status_index] == "UNMATCHED"
    assert data[3][status_index].startswith("DUPLICATE")


def test_unmatched_csv_excludes_duplicates(result):
    rows = rows_of(build_unmatched_csv(result))
    assert rows[0][0] == "Row"
    body = rows[1:]
    assert len(body) == len(result.unmatched_payments)
    assert all("DUPLICATE" not in r[6] for r in body)
    assert body[0][2] == "INV-404"


def test_duplicate_csv_distinguishes_categories(result):
    rows = rows_of(build_duplicate_csv(result))
    body = rows[1:]
    assert len(body) == len(result.duplicate_payments) == 1
    assert body[0][1].startswith("CONFIRMED")
    assert body[0][8] == "NO"


def test_summary_csv_contains_every_kpi_with_a_definition(result):
    rows = rows_of(build_summary_csv(result))
    assert rows[0] == ["Section", "Metric", "Value", "Definition"]
    metrics = {r[1]: r[2] for r in rows[1:] if r[0] == "KPI"}
    assert metrics["total_invoice_records"] == "3"
    assert metrics["total_payment_records"] == "4"
    assert metrics["paid_invoices"] == "0"
    assert metrics["review_invoices"] == "1"
    empty_definitions = [r for r in rows[1:] if r[0] == "KPI" and not r[3]]
    assert empty_definitions == []
    assert any(r[0] == "Run" and r[1] == "run_id" for r in rows)


def test_all_artifacts_are_registered_and_build(result):
    expected = {
        "invoice_reconciliation.csv", "payment_reconciliation.csv",
        "unmatched_payments.csv", "duplicate_payments.csv", "reconciliation_summary.csv",
        "reconciliation_report.pdf",
    }
    assert {spec["filename"] for spec in ARTIFACTS.values()} == expected
    for key, spec in ARTIFACTS.items():
        payload = spec["builder"](result)
        if key == "reconciliation_report":
            continue          # covered by the PDF test (optional dependency)
        assert isinstance(payload, bytes) and len(payload) > 50


def test_pdf_is_generated_when_reportlab_is_available(result):
    payload = build_pdf(result)
    if payload is None:
        pytest.skip("ReportLab is not installed; the PDF export is optional.")
    assert payload[:4] == b"%PDF"
    assert len(payload) > 1000


def test_unknown_artifact_raises():
    with pytest.raises(KeyError):
        ARTIFACTS["nope"]
