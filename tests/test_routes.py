"""Route / integration tests: guards, full workflow, downloads, isolation, errors."""

from __future__ import annotations

import io

from conftest import (
    INVOICE_HEADER,
    PAYMENT_HEADER,
    INVOICE_MAPPING,
    PAYMENT_MAPPING,
    make_csv,
    run_flow,
    upload,
)

INVOICES = make_csv(INVOICE_HEADER, [
    ["INV-1", "Sharma Traders", "2024-01-01", "1000"],
    ["INV-2", "Deccan Supplies", "2024-01-02", "2000"],
    ["INV-3", "Narmada Logistics", "2024-01-03", "3000"],
])
PAYMENTS = make_csv(PAYMENT_HEADER, [
    ["T1", "INV-1", "Sharma Traders", "2024-02-01", "1000"],
    ["T2", "INV-2", "Deccan Supplies", "2024-02-02", "500"],
    ["T3", "INV-404", "Narmada Logistics", "2024-02-03", "900"],
])


# ---------------------------------------------------------------------------
# Static pages
# ---------------------------------------------------------------------------

def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Reconcile invoices against payments" in response.data
    assert b"Workflow" in response.data


def test_about_page_documents_the_rules(client):
    response = client.get("/about")
    body = response.data.decode()
    assert response.status_code == 200
    for heading in ("Matching rules", "Status definitions", "Duplicate policy", "Limitations"):
        assert heading in body


def test_sample_templates_are_downloadable(client):
    for kind in ("invoices", "payments"):
        response = client.get(f"/sample/{kind}.csv")
        assert response.status_code == 200
        assert response.mimetype == "text/csv"


def test_static_stylesheet_is_served(client):
    response = client.get("/static/css/style.css")
    assert response.status_code == 200
    assert b"--navy-900" in response.data


# ---------------------------------------------------------------------------
# Guards: pages that need prerequisites
# ---------------------------------------------------------------------------

def test_dashboard_redirects_before_a_run(client):
    response = client.get("/dashboard", follow_redirects=True)
    assert b"Run a reconciliation" in response.data


def test_exceptions_redirects_before_a_run(client):
    response = client.get("/exceptions", follow_redirects=True)
    assert b"Run a reconciliation" in response.data


def test_downloads_redirect_before_a_run(client):
    response = client.get("/downloads", follow_redirects=True)
    assert b"Run a reconciliation" in response.data


def test_mapping_requires_both_files(client):
    response = client.get("/mapping", follow_redirects=True)
    assert b"Upload both CSV files" in response.data


def test_partial_mapping_is_rejected_and_previous_mapping_is_kept(client):
    upload(client, "invoice", INVOICES, "invoices.csv")
    upload(client, "payment", PAYMENTS, "payments.csv")
    response = client.post("/mapping/invoice", data={"invoice_id": "InvoiceNumber"},
                           follow_redirects=True)
    assert b"is required and must be mapped" in response.data
    # The suggested mapping survives, so the user does not lose their work.
    body = client.get("/mapping").data.decode()
    assert "InvoiceAmount" in body


def test_reconcile_refuses_to_run_without_both_files(client):
    upload(client, "invoice", INVOICES, "invoices.csv")
    upload(client, "payment", PAYMENTS, "payments.csv")
    client.post("/upload/payment/remove", follow_redirects=True)
    response = client.post("/reconcile", data={"tolerance": "0.00"}, follow_redirects=True)
    assert b"Both files must be uploaded and mapped" in response.data


# ---------------------------------------------------------------------------
# Full workflow
# ---------------------------------------------------------------------------

def test_full_workflow_reaches_dashboard_and_totals_are_real(client):
    response = run_flow(client, INVOICES, PAYMENTS)
    body = response.data.decode()
    assert response.status_code == 200
    assert "Reconciliation dashboard" in body
    assert "Reconciliation complete" in body
    # KPI values computed from the three invoices / three payments above.
    assert "Total invoice value" in body
    assert "6000.00" in body                     # 1000 + 2000 + 3000
    assert "1500.00" in body                     # eligible payments
    assert "900.00" in body                      # unmatched value


def test_dashboard_lists_the_exception_for_the_unmatched_payment(client):
    run_flow(client, INVOICES, PAYMENTS)
    response = client.get("/exceptions")
    body = response.data.decode()
    assert "Unmatched payments" in body
    assert "INV-404" in body
    assert "REFERENCE_NOT_FOUND" in body


def test_mapping_page_shows_dropdowns_for_each_field(client):
    upload(client, "invoice", INVOICES, "invoices.csv")
    upload(client, "payment", PAYMENTS, "payments.csv")
    body = client.get("/mapping").data.decode()
    assert "Invoice reference (remittance reference)" in body
    assert "InvoiceAmount" in body


def test_mapping_rejects_a_column_that_is_not_in_the_file(client):
    upload(client, "invoice", INVOICES, "invoices.csv")
    response = client.post("/mapping/invoice", data={
        "invoice_id": "InvoiceNumber",
        "invoice_amount": "GhostColumn",
    }, follow_redirects=True)
    assert b"not present in the uploaded file" in response.data


def test_tolerance_validation_rejects_text(client):
    upload(client, "invoice", INVOICES, "invoices.csv")
    upload(client, "payment", PAYMENTS, "payments.csv")
    client.post("/mapping/invoice", data=INVOICE_MAPPING)
    client.post("/mapping/payment", data=PAYMENT_MAPPING)
    response = client.post("/reconcile", data={"tolerance": "abc"}, follow_redirects=True)
    assert b"must be a number" in response.data


def test_duplicate_policy_is_recorded_in_the_result(client):
    run_flow(client, INVOICES, PAYMENTS, potential_duplicate_policy="include")
    body = client.get("/downloads").data.decode()
    assert "potential_duplicate_policy" in body
    assert "include" in body


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

def test_every_csv_report_downloads(client):
    run_flow(client, INVOICES, PAYMENTS)
    for name in ("invoice_reconciliation", "payment_reconciliation", "unmatched_payments",
                 "duplicate_payments", "reconciliation_summary"):
        response = client.get(f"/download/{name}")
        assert response.status_code == 200
        assert "attachment" in response.headers["Content-Disposition"]
        assert len(response.data) > 40


def test_pdf_download_or_graceful_message(client):
    run_flow(client, INVOICES, PAYMENTS)
    response = client.get("/download/reconciliation_report", follow_redirects=True)
    assert response.status_code == 200


def test_unknown_artifact_returns_404(client):
    run_flow(client, INVOICES, PAYMENTS)
    assert client.get("/download/whatever").status_code == 404


def test_stale_run_id_redirects_instead_of_serving_old_data(client):
    run_flow(client, INVOICES, PAYMENTS)
    response = client.get("/download/invoice_reconciliation?run=deadbeef1234",
                          follow_redirects=True)
    assert b"earlier run" in response.data


def test_new_upload_invalidates_the_previous_run(client):
    run_flow(client, INVOICES, PAYMENTS)
    assert b"Reconciliation dashboard" in client.get("/dashboard").data
    upload(client, "payment", make_csv(PAYMENT_HEADER, [
        ["T9", "INV-1", "Sharma Traders", "2024-03-01", "1000"],
    ]), "payments_v2.csv")
    response = client.get("/dashboard", follow_redirects=True)
    assert b"Run a reconciliation" in response.data      # previous results were removed


# ---------------------------------------------------------------------------
# Session isolation
# ---------------------------------------------------------------------------

def test_two_sessions_do_not_share_results_or_files(app):
    client_a = app.test_client()
    client_b = app.test_client()

    run_flow(client_a, INVOICES, PAYMENTS)
    assert b"Reconciliation dashboard" in client_a.get("/dashboard").data

    # A second browser has its own workspace: no files, no results.
    assert b"Run a reconciliation" in client_b.get("/dashboard", follow_redirects=True).data
    assert b"Not uploaded" in client_b.get("/upload").data


def test_session_reset_removes_everything(client):
    run_flow(client, INVOICES, PAYMENTS)
    response = client.post("/session/reset", follow_redirects=True)
    assert b"Session data cleared" in response.data
    assert b"Not uploaded" in client.get("/upload").data
    assert b"Run a reconciliation" in client.get("/dashboard", follow_redirects=True).data


# ---------------------------------------------------------------------------
# CSRF and error pages
# ---------------------------------------------------------------------------

def test_post_without_csrf_token_is_rejected(csrf_client):
    response = csrf_client.post("/upload/invoice", data={}, follow_redirects=False)
    assert response.status_code == 400
    assert b"security token" in response.data.lower() or b"session form expired" in response.data.lower()


def test_404_page_is_friendly(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert b"Page not found" in response.data


def test_security_headers_are_present(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in response.headers["Cache-Control"]
