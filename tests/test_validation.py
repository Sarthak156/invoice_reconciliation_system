"""Unit tests for money parsing, dates, normalisation, mapping and quality checks."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.services.mapping import INVOICE, PAYMENT, build_mapping, suggest_mapping
from app.services.money import format_amount, money_sum, parse_amount, quantize
from app.services.normalization import clean_text, normalize_key, normalize_vendor, parse_date
from app.services.validation import (
    build_invoice_records,
    build_payment_records,
    local_quality,
    quality_report,
    validate_mapping,
)
from app.services.models import ReconciliationConfig
from app.services.csv_loader import CSVLoadError, load_csv

from conftest import INVOICE_HEADER, INVOICE_MAPPING, make_csv


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("1000", "1000.00"),
    ("1000.5", "1000.50"),
    ("1,234.56", "1234.56"),
    (" 2 500.75 ", "2500.75"),
    ("₹4,500.00", "4500.00"),
    ("$99.99", "99.99"),
    ("(250.00)", "-250.00"),
    ("-75.25", "-75.25"),
    ("INR 1200", "1200.00"),
])
def test_parse_amount_accepts_common_formats(raw, expected):
    value, error = parse_amount(raw)
    assert error is None
    assert value == Decimal(expected)
    assert isinstance(value, Decimal)


@pytest.mark.parametrize("raw,error_code", [
    ("", "MISSING_AMOUNT"),
    ("   ", "MISSING_AMOUNT"),
    ("N/A", "MISSING_AMOUNT"),
    ("abc", "INVALID_AMOUNT"),
    ("12.3.4", "INVALID_AMOUNT"),
    ("-", "MISSING_AMOUNT"),
])
def test_parse_amount_rejects_rubbish(raw, error_code):
    value, error = parse_amount(raw)
    assert value is None
    assert error == error_code


def test_money_uses_decimal_not_binary_float():
    total = money_sum([Decimal("0.10"), Decimal("0.20")])
    assert total == Decimal("0.30")
    assert quantize(Decimal("2.005")) == Decimal("2.01")     # commercial rounding
    assert format_amount(Decimal("1234.5")) == "1234.50"


# ---------------------------------------------------------------------------
# Dates and identifiers
# ---------------------------------------------------------------------------

def test_parse_date_iso_always_wins():
    assert parse_date("2024-03-01")[0] == date(2024, 3, 1)


def test_parse_date_dayfirst_switch():
    assert parse_date("03/04/2024", dayfirst=False)[0] == date(2024, 3, 4)
    assert parse_date("03/04/2024", dayfirst=True)[0] == date(2024, 4, 3)


def test_parse_date_invalid_reports_code():
    value, error = parse_date("31/02/2024")
    assert value is None
    assert error == "INVALID_DATE"


def test_identifiers_keep_leading_zeros_and_normalise_case():
    assert clean_text("  INV-0007  ") == "INV-0007"
    assert normalize_key("  inv-0007 ") == "INV-0007"
    assert normalize_key("INV  0007") == "INV 0007"       # inner spacing collapsed, not removed
    assert normalize_vendor("  Sharma Traders  Pvt. Ltd.") == "SHARMA TRADERS PVT LTD"


# ---------------------------------------------------------------------------
# CSV loader
# ---------------------------------------------------------------------------

def test_loader_reads_semicolon_delimiter_and_keeps_text():
    raw = b"Invoice ID;Amount\nINV-0001;1.234,50\n"
    loaded = load_csv(raw, label="invoice")
    assert loaded.delimiter == ";"
    assert loaded.columns == ["Invoice ID", "Amount"]
    # Values stay text: no numeric coercion of the identifier.
    assert loaded.frame.iloc[0]["Invoice ID"] == "INV-0001"


@pytest.mark.parametrize("raw", [b"", b"\n\n", b"   "])
def test_loader_rejects_empty_files(raw):
    with pytest.raises(CSVLoadError):
        load_csv(raw, label="invoice")


def test_loader_rejects_single_column():
    with pytest.raises(CSVLoadError):
        load_csv(b"onlyonecolumn\nvalue\n", label="invoice")


def test_loader_rejects_duplicate_headers():
    with pytest.raises(CSVLoadError):
        load_csv(b"Amount,Amount\n1,2\n", label="invoice")


def test_loader_rejects_header_without_rows():
    with pytest.raises(CSVLoadError):
        load_csv(b"Invoice,Amount\n", label="invoice")


def test_loader_enforces_row_limit():
    rows = "\n".join(f"INV-{i},100.00" for i in range(50))
    with pytest.raises(CSVLoadError):
        load_csv(("Invoice,Amount\n" + rows).encode(), label="invoice", max_rows=10)


def test_loader_reports_blank_rows_as_warning():
    loaded = load_csv(b"Invoice,Amount\nINV-1,100\n\n\n", label="invoice")
    assert loaded.row_count == 1
    assert any("blank row" in w for w in loaded.warnings)


# ---------------------------------------------------------------------------
# Quality report
# ---------------------------------------------------------------------------

def test_quality_report_counts_duplicates_and_blanks():
    loaded = load_csv(make_csv(INVOICE_HEADER, [
        ["INV-1", "A", "2024-01-01", "100"],
        ["INV-1", "A", "2024-01-01", "100"],
        ["INV-2", "", "2024-01-02", "200"],
    ]), label="invoice")
    report = quality_report(loaded.frame, loaded.columns)
    assert report.row_count == 3
    assert report.duplicate_rows == 1
    assert report.blank_counts["VendorName"] == 1
    assert any(i["code"] == "DUPLICATE_ROWS" for i in report.issues)
    assert report.warning_count >= 1


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------

def test_suggest_mapping_matches_different_naming_styles():
    mapping = suggest_mapping(INVOICE, ["Invoice Number", "Total", "Supplier", "Bill Date"])
    assert mapping["invoice_id"] == "Invoice Number"
    assert mapping["invoice_amount"] == "Total"
    assert mapping["vendor"] == "Supplier"


def test_build_mapping_rejects_required_field_left_out():
    mapping, errors = build_mapping(INVOICE, ["InvoiceNumber", "InvoiceAmount"],
                                    {"invoice_id": "InvoiceNumber"})
    assert "invoice_amount" not in mapping
    assert any("Invoice amount" in e for e in errors)


def test_build_mapping_rejects_reused_column():
    _, errors = build_mapping(
        INVOICE,
        ["InvoiceNumber", "InvoiceAmount"],
        {"invoice_id": "InvoiceNumber", "invoice_amount": "InvoiceNumber", "vendor": "InvoiceAmount"},
    )
    assert any("more than one field" in e for e in errors)


def test_validate_mapping_flags_missing_column():
    errors = validate_mapping({"invoice_id": "Ghost"}, INVOICE, ["InvoiceNumber"])
    assert any("Ghost" in e for e in errors)


# ---------------------------------------------------------------------------
# Record building
# ---------------------------------------------------------------------------

def test_invoice_records_flag_invalid_amount_but_keep_the_row():
    loaded = load_csv(make_csv(INVOICE_HEADER, [
        ["INV-1", "A", "2024-01-01", "1000"],
        ["INV-2", "B", "2024-01-02", "N/A"],
        ["INV-3", "C", "not-a-date", "300"],
        ["", "D", "2024-01-04", "400"],
    ]), label="invoice")
    records = build_invoice_records(loaded.frame, INVOICE_MAPPING, ReconciliationConfig())

    assert len(records) == 4                      # nothing silently dropped
    assert records[0].valid is True
    assert records[0].amount == Decimal("1000.00")
    assert records[1].valid is False
    assert any("MISSING_INVOICE_AMOUNT" in i for i in records[1].issues)
    assert records[2].valid is True               # bad date is a warning, not fatal
    assert any("INVALID_INVOICE_DATE" in i for i in records[2].issues)
    assert records[3].valid is False
    assert any("MISSING_INVOICE_ID" in i for i in records[3].issues)


def test_payment_records_flag_negative_and_missing_reference():
    header = ["TxnID", "RemittanceRef", "VendorName", "PaymentDate", "PaidAmount"]
    mapping = {
        "transaction_id": "TxnID", "invoice_reference": "RemittanceRef",
        "payment_amount": "PaidAmount", "vendor": "VendorName", "payment_date": "PaymentDate",
    }
    loaded = load_csv(make_csv(header, [
        ["T1", "INV-1", "A", "2024-02-01", "-500"],
        ["T2", "", "A", "2024-02-01", "100"],
    ]), label="payment")
    records = build_payment_records(loaded.frame, mapping, ReconciliationConfig())
    assert records[0].valid is False
    assert any("NEGATIVE_PAYMENT_AMOUNT" in i for i in records[0].issues)
    assert records[1].valid is False
    assert any("MISSING_REFERENCE" in i for i in records[1].issues)


def test_local_quality_aggregates_codes():
    loaded = load_csv(make_csv(INVOICE_HEADER, [
        ["INV-1", "A", "2024-01-01", "1000"],
        ["INV-2", "B", "2024-01-02", "bad"],
    ]), label="invoice")
    records = build_invoice_records(loaded.frame, INVOICE_MAPPING, ReconciliationConfig())
    quality = local_quality(records)
    assert quality["records"] == 2
    assert quality["invalid_records"] == 1
    assert quality["codes"]["INVALID_INVOICE_AMOUNT"] == 1
