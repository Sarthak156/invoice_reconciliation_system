"""Headless reconciliation of the synthetic sample files.

Useful for a viva demonstration without a browser, and for regenerating the
verification figures quoted in ``docs/PROJECT_REPORT.md`` and
``docs/TESTING.md``::

    python scripts/reconcile_sample.py

It writes the five CSV reports to ``results/`` and prints the KPI table to the
console.  Nothing here is hard-coded: the figures come from the engine.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.csv_loader import load_csv                      # noqa: E402
from app.services.mapping import INVOICE, PAYMENT, suggest_mapping  # noqa: E402
from app.services.models import ReconciliationConfig              # noqa: E402
from app.services.reconciliation_engine import reconcile          # noqa: E402
from app.services.report_generator import (                       # noqa: E402
    build_duplicate_csv,
    build_invoice_csv,
    build_pdf,
    build_payment_csv,
    build_summary_csv,
    build_unmatched_csv,
)


def main() -> int:
    sample = PROJECT_ROOT / "sample_data"
    invoice_path = sample / "sample_invoices.csv"
    payment_path = sample / "sample_payments.csv"

    if not invoice_path.exists() or not payment_path.exists():
        print("Sample files not found in sample_data/.", file=sys.stderr)
        return 1

    invoice_loaded = load_csv(invoice_path, label="invoice file")
    payment_loaded = load_csv(payment_path, label="payment file")

    invoice_mapping = suggest_mapping(INVOICE, invoice_loaded.columns)
    payment_mapping = suggest_mapping(PAYMENT, payment_loaded.columns)
    print("Invoice column mapping :", invoice_mapping)
    print("Payment column mapping :", payment_mapping)

    result = reconcile(
        invoice_loaded.frame,
        payment_loaded.frame,
        invoice_mapping,
        payment_mapping,
        ReconciliationConfig(),
        invoice_file={"filename": invoice_path.name, "rows": invoice_loaded.row_count,
                      "columns": invoice_loaded.columns},
        payment_file={"filename": payment_path.name, "rows": payment_loaded.row_count,
                      "columns": payment_loaded.columns},
    )

    out_dir = PROJECT_ROOT / "results"
    out_dir.mkdir(exist_ok=True)
    files = {
        "invoice_reconciliation.csv": build_invoice_csv(result),
        "payment_reconciliation.csv": build_payment_csv(result),
        "unmatched_payments.csv": build_unmatched_csv(result),
        "duplicate_payments.csv": build_duplicate_csv(result),
        "reconciliation_summary.csv": build_summary_csv(result),
    }
    for name, payload in files.items():
        (out_dir / name).write_bytes(payload)
    pdf = build_pdf(result)
    if pdf:
        (out_dir / "reconciliation_report.pdf").write_bytes(pdf)

    kpis = result.summary["kpis"]
    print("\n=== Invoice results ===")
    for invoice in result.invoices:
        print(f"  row {invoice.row_number:>2} {invoice.invoice_id:<10} "
              f"amount={str(invoice.invoice_amount):>10} paid={invoice.paid_amount:>10} "
              f"outstanding={invoice.outstanding_amount:>9} overpaid={invoice.overpaid_amount:>8} "
              f"txns={invoice.matched_txn_count} {invoice.status:<16} {','.join(invoice.exception_codes)}")

    print("\n=== Payment results ===")
    for payment in result.payments:
        print(f"  row {payment.row_number:>2} {payment.transaction_id or '-':<10} "
              f"ref={payment.invoice_reference or '-':<10} amount={str(payment.amount):>9} "
              f"counted={'yes' if payment.eligible else 'no ':>3} {payment.match_status:<40} "
              f"{','.join(payment.exception_codes)}")

    print("\n=== KPI summary ===")
    for key, value in kpis.items():
        print(f"  {key:<32} {value}")

    print("\n=== Status counts ===", result.summary["status_counts"])
    print("=== Duplicate summary ===", result.summary["duplicate_summary"])
    print(f"\nReports written to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
