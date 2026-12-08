"""Shared pytest fixtures.

Every fixture uses *synthetic* data created inside the test - no real financial
records and no dependency on ``sample_data/`` - so each expected value in the
assertions can be reasoned about by hand.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app                      # noqa: E402
from app.config import Config                   # noqa: E402
from app.services.models import ReconciliationConfig   # noqa: E402


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------

def make_csv(header: list, rows: list) -> bytes:
    """Build CSV bytes from a header list and a list of row lists."""
    lines = [",".join(header)]
    for row in rows:
        cells = []
        for value in row:
            text = "" if value is None else str(value)
            if "," in text or '"' in text:
                text = '"' + text.replace('"', '""') + '"'
            cells.append(text)
        lines.append(",".join(cells))
    return ("\n".join(lines) + "\n").encode("utf-8")


INVOICE_HEADER = ["InvoiceNumber", "VendorName", "InvoiceDate", "InvoiceAmount"]
PAYMENT_HEADER = ["TxnID", "RemittanceRef", "VendorName", "PaymentDate", "PaidAmount"]

INVOICE_MAPPING = {
    "invoice_id": "InvoiceNumber",
    "invoice_amount": "InvoiceAmount",
    "vendor": "VendorName",
    "invoice_date": "InvoiceDate",
}
PAYMENT_MAPPING = {
    "invoice_reference": "RemittanceRef",
    "payment_amount": "PaidAmount",
    "transaction_id": "TxnID",
    "vendor": "VendorName",
    "payment_date": "PaymentDate",
}


# ---------------------------------------------------------------------------
# Application fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def app(tmp_path):
    """Flask application with CSRF disabled and an isolated session workspace."""

    class TestingConfig(Config):
        TESTING = True
        WTF_CSRF_ENABLED = False
        SECRET_KEY = "test-secret-key"
        SESSION_ROOT = tmp_path / "sessions"
        MAX_CONTENT_LENGTH = 1 * 1024 * 1024     # keep the size-limit test fast

    application = create_app(TestingConfig)
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def csrf_client(app):
    """Client with CSRF protection switched back on (used by the CSRF test)."""
    app.config["WTF_CSRF_ENABLED"] = True
    yield app.test_client()
    app.config["WTF_CSRF_ENABLED"] = False


@pytest.fixture
def config():
    return ReconciliationConfig()


def upload(client, kind: str, data: bytes, filename: str = "file.csv"):
    """POST a CSV to the upload route."""
    return client.post(
        f"/upload/{kind}",
        data={"file": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def run_flow(client, invoice_csv: bytes, payment_csv: bytes, **form):
    """Upload both files, map both, and run the reconciliation."""
    upload(client, "invoice", invoice_csv, "invoices.csv")
    upload(client, "payment", payment_csv, "payments.csv")
    client.post("/mapping/invoice", data=INVOICE_MAPPING, follow_redirects=True)
    client.post("/mapping/payment", data=PAYMENT_MAPPING, follow_redirects=True)
    payload = {
        "tolerance": "0.00",
        "potential_duplicate_policy": "hold",
        "vendor_check": "on",
        "hold_vendor_mismatch": "on",
        "flag_payment_before_invoice": "on",
    }
    payload.update(form)
    return client.post("/reconcile", data=payload, follow_redirects=True)
