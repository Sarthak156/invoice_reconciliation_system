"""Upload route tests: valid files, rejected files, replacement and removal."""

from __future__ import annotations

import io

from conftest import INVOICE_HEADER, PAYMENT_HEADER, make_csv, upload

GOOD_INVOICES = make_csv(INVOICE_HEADER, [
    ["INV-1", "Sharma Traders", "2024-01-01", "1000"],
    ["INV-2", "Deccan Supplies", "2024-01-02", "2000"],
])
GOOD_PAYMENTS = make_csv(PAYMENT_HEADER, [
    ["T1", "INV-1", "Sharma Traders", "2024-02-01", "1000"],
])


def test_upload_page_renders_empty_state(client):
    response = client.get("/upload")
    assert response.status_code == 200
    assert b"Upload CSV files" in response.data
    assert b"Not uploaded" in response.data


def test_valid_invoice_upload_is_accepted_and_summarised(client):
    response = upload(client, "invoice", GOOD_INVOICES, "invoices.csv")
    assert response.status_code == 200
    body = response.data.decode()
    assert "invoices.csv" in body
    assert "2 rows" in body
    assert "uploaded" in body.lower()


def test_preview_shows_first_rows_and_column_names(client):
    upload(client, "invoice", GOOD_INVOICES, "invoices.csv")
    response = client.get("/preview")
    body = response.data.decode()
    assert response.status_code == 200
    assert "First 10 rows" in body
    assert "InvoiceNumber" in body
    assert "INV-1" in body


def test_wrong_extension_is_rejected(client):
    response = upload(client, "invoice", b"a,b\n1,2\n", "notes.xlsx")
    assert b"not supported" in response.data


def test_empty_file_is_rejected(client):
    response = upload(client, "invoice", b"", "empty.csv")
    assert b"empty" in response.data.lower()


def test_single_column_file_is_rejected(client):
    response = upload(client, "invoice", b"only\nvalue\n", "one.csv")
    assert b"only one column" in response.data.lower()


def test_file_without_data_rows_is_rejected(client):
    response = upload(client, "payment", b"TxnID,PaidAmount\n", "header_only.csv")
    assert b"no data rows" in response.data.lower()


def test_duplicate_header_is_rejected(client):
    response = upload(client, "invoice", b"Amount,Amount\n1,2\n", "dup.csv")
    assert b"duplicate column names" in response.data.lower()


def test_oversized_file_is_rejected(client, app):
    # The test configuration caps requests at 1 MB.
    big = b"InvoiceNumber,InvoiceAmount\n" + b"".join(
        b"INV-%06d,100.00\n" % i for i in range(60000)
    )
    assert len(big) > 1024 * 1024
    response = upload(client, "invoice", big, "big.csv")
    assert response.status_code in (200, 413)
    assert (b"exceeds" in response.data) or (b"too large" in response.data.lower()) \
        or response.status_code == 413


def test_replacing_a_file_updates_the_metadata(client):
    upload(client, "invoice", GOOD_INVOICES, "first.csv")
    response = upload(
        client, "invoice",
        make_csv(INVOICE_HEADER, [["INV-9", "New Vendor", "2024-03-01", "50"]]),
        "second.csv",
    )
    body = response.data.decode()
    assert "second.csv" in body
    assert "first.csv" not in body


def test_removing_a_file_clears_it(client):
    upload(client, "invoice", GOOD_INVOICES, "invoices.csv")
    response = client.post("/upload/invoice/remove", follow_redirects=True)
    assert b"removed" in response.data.lower()
    assert b"Not uploaded" in response.data


def test_missing_file_field_is_handled(client):
    response = client.post("/upload/invoice", data={}, follow_redirects=True)
    assert b"choose a csv file" in response.data.lower()


def test_unknown_kind_is_rejected(client):
    response = client.post("/upload/banana", follow_redirects=True)
    assert b"unknown upload type" in response.data.lower()
