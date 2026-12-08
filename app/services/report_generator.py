"""Export builders: five CSVs (always) and one optional PDF (when available).

Exports are generated on demand from the *stored result document of the latest
successful run*, so a download can never contain data from an earlier upload.
Every value comes from the reconciliation engine - nothing is recomputed here,
which keeps the screen and the file in agreement.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Dict, List, Optional

from .money import format_amount

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _as_dict(result: Any) -> Dict[str, Any]:
    """Accept either a ReconciliationResult or its serialised dictionary."""
    if isinstance(result, dict):
        return result
    if hasattr(result, "to_dict"):
        return result.to_dict()
    raise TypeError("Unsupported result object for export.")


def _csv_bytes(header: List[str], rows: List[List[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    # UTF-8 BOM keeps Excel happy with non-ASCII vendor names.
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


# ---------------------------------------------------------------------------
# CSV builders
# ---------------------------------------------------------------------------

INVOICE_HEADER = [
    "Row", "Invoice ID", "Vendor", "Invoice Date", "Invoice Amount", "Paid Amount",
    "Outstanding Amount", "Overpaid Amount", "Held Amount", "Matched Transactions",
    "Reconciliation Status", "Exception Codes", "Exception Notes",
]


def build_invoice_csv(result: Any) -> bytes:
    data = _as_dict(result)
    rows = []
    for inv in data["invoices"]:
        rows.append([
            inv["row_number"], inv["invoice_id"], inv["vendor"], inv["invoice_date"],
            inv["invoice_amount"], inv["paid_amount"], inv["outstanding_amount"],
            inv["overpaid_amount"], inv["held_amount"], inv["matched_txn_count"],
            inv["status"], "; ".join(inv["exception_codes"]), inv["exception_notes"],
        ])
    return _csv_bytes(INVOICE_HEADER, rows)


PAYMENT_HEADER = [
    "Row", "Transaction ID", "Invoice Reference", "Vendor", "Payment Date", "Amount",
    "Transaction Reference", "Matched Invoice ID", "Matching Status", "Counted In Totals",
    "Duplicate Flag", "Duplicate Group", "Exception Codes", "Exception Notes",
]


def build_payment_csv(result: Any) -> bytes:
    data = _as_dict(result)
    rows = []
    for pay in data["payments"]:
        rows.append([
            pay["row_number"], pay["transaction_id"], pay["invoice_reference"], pay["vendor"],
            pay["payment_date"], pay["amount"], pay["transaction_reference"],
            pay["matched_invoice_id"], pay["match_status"],
            "YES" if pay["eligible"] else "NO", pay["duplicate_flag"],
            pay["duplicate_group"], "; ".join(pay["exception_codes"]), pay["exception_notes"],
        ])
    return _csv_bytes(PAYMENT_HEADER, rows)


UNMATCHED_HEADER = [
    "Row", "Transaction ID", "Invoice Reference", "Vendor", "Payment Date", "Amount",
    "Reason Code", "Reason / Notes",
]


def build_unmatched_csv(result: Any) -> bytes:
    """Payments that could not be confidently associated with an invoice.

    Duplicate rows are reported in ``duplicate_payments.csv`` instead, so the
    two files never double count the same exception.
    """
    data = _as_dict(result)
    rows = []
    for pay in data["payments"]:
        if pay["eligible"] or pay["duplicate_flag"]:
            continue
        rows.append([
            pay["row_number"], pay["transaction_id"], pay["invoice_reference"], pay["vendor"],
            pay["payment_date"], pay["amount"],
            "; ".join(pay["exception_codes"]), pay["exception_notes"],
        ])
    return _csv_bytes(UNMATCHED_HEADER, rows)


DUPLICATE_HEADER = [
    "Row", "Duplicate Category", "Transaction ID", "Invoice Reference", "Vendor",
    "Payment Date", "Amount", "Duplicate Group", "Counted In Totals", "Details",
]


def build_duplicate_csv(result: Any) -> bytes:
    data = _as_dict(result)
    rows = []
    for pay in data["payments"]:
        flag = pay["duplicate_flag"]
        if flag not in {"CONFIRMED", "SUSPECTED"}:
            continue
        category = ("CONFIRMED - duplicate transaction ID" if flag == "CONFIRMED"
                    else "SUSPECTED - same reference, vendor, amount and date")
        rows.append([
            pay["row_number"], category, pay["transaction_id"], pay["invoice_reference"],
            pay["vendor"], pay["payment_date"], pay["amount"], pay["duplicate_group"],
            "YES" if pay["eligible"] else "NO", pay["exception_notes"],
        ])
    return _csv_bytes(DUPLICATE_HEADER, rows)


SUMMARY_HEADER = ["Section", "Metric", "Value", "Definition"]


def build_summary_csv(result: Any) -> bytes:
    data = _as_dict(result)
    kpis = data["summary"]["kpis"]
    definitions = {
        "total_invoice_records": "Number of invoice rows uploaded.",
        "total_payment_records": "Number of payment rows uploaded (all rows, including duplicates).",
        "total_invoice_value": "Sum of valid invoice amounts.",
        "total_raw_payment_value": "Sum of every parsable payment amount before duplicate policy.",
        "total_eligible_payment_value": "Sum of payments actually allocated to invoices.",
        "total_held_payment_value": "Sum of payments held back (duplicates, vendor conflicts, invalid rows).",
        "total_paid_allocated_value": "Sum of allocated payments as recorded against invoices.",
        "total_outstanding_value": "Sum of unpaid balances on UNPAID / PARTIALLY PAID / REVIEW invoices.",
        "total_overpaid_value": "Sum of amounts received above the invoice amount.",
        "paid_invoices": "Invoices whose payments equal the amount within tolerance.",
        "unpaid_invoices": "Invoices with no allocated payment and no held payment.",
        "partially_paid_invoices": "Invoices paid below the amount beyond tolerance.",
        "overpaid_invoices": "Invoices paid above the amount beyond tolerance.",
        "review_invoices": "Invoices with an unresolved exception.",
        "confirmed_duplicate_rows": "Rows sharing an already-used transaction ID (excluded from totals).",
        "suspected_duplicate_rows": "Rows with identical reference/vendor/amount/date but a different transaction ID.",
        "duplicate_payment_records": "All duplicate rows (confirmed + suspected).",
        "unmatched_payment_records": "Payments with no confident invoice match.",
        "unmatched_payment_value": "Value of the unmatched payments.",
        "payment_rows_with_exceptions": "Payment rows carrying at least one exception code.",
        "invoice_value_held": "Invoice value whose payments are held back pending review.",
        "reconciliation_rate_pct": "PAID invoices as a percentage of all invoice records.",
        "eligible_payment_share_pct": "Eligible payment rows as a percentage of all payment rows.",
        "tolerance": "Monetary tolerance used for the PAID / OVERPAID comparison.",
    }
    rows: List[List[Any]] = []
    for key, value in kpis.items():
        rows.append(["KPI", key, value, definitions.get(key, "")])
    for status, count in data["summary"]["status_counts"].items():
        rows.append(["Invoices by status", status, count, "Invoices classified as this status."])
    for name, value in data["summary"]["amounts"].items():
        rows.append(["Amount", name, value, "Monetary total from the current run."])
    rows.append(["Run", "run_id", data["run_id"], "Identifier of the reconciliation run."])
    rows.append(["Run", "generated_at", data["created_at"], "Timestamp of the run (local time)."])
    rows.append(["Run", "invoice_file", data.get("invoice_file", {}).get("filename", ""),
                 "Uploaded invoice file name."])
    rows.append(["Run", "payment_file", data.get("payment_file", {}).get("filename", ""),
                 "Uploaded payment file name."])
    for key, value in data.get("config", {}).items():
        rows.append(["Configuration", key, value, "Rule setting used for this run."])
    return _csv_bytes(SUMMARY_HEADER, rows)


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

def build_pdf(result: Any) -> Optional[bytes]:
    """Render a formatted PDF report. Returns ``None`` if ReportLab is absent."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import (
            PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
        )
    except ImportError:      # pragma: no cover - depends on optional dependency
        return None

    data = _as_dict(result)
    kpis = data["summary"]["kpis"]
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
        title="Invoice Reconciliation Report",
        author="Invoice Reconciliation and Payment Audit System",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("Small", parent=body, fontSize=8, leading=10, textColor=colors.HexColor("#475569"))
    heading = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13, spaceBefore=10, spaceAfter=4,
                             textColor=colors.HexColor("#0f2540"))

    story: List[Any] = []
    story.append(Paragraph("Invoice Reconciliation and Payment Audit Report", heading))
    story.append(Paragraph(
        "Generated by the Invoice Reconciliation and Payment Audit System (educational mini project). "
        "All figures below are computed from the uploaded files for the run identified here.", small))
    story.append(Spacer(1, 6))

    meta = [
        ["Run ID", data["run_id"]],
        ["Generated at", data["created_at"]],
        ["Invoice file", f"{data.get('invoice_file', {}).get('filename', '-')} "
                         f"({data.get('invoice_file', {}).get('rows', 0)} rows)"],
        ["Payment file", f"{data.get('payment_file', {}).get('filename', '-')} "
                         f"({data.get('payment_file', {}).get('rows', 0)} rows)"],
        ["Monetary tolerance", str(data.get("config", {}).get("tolerance", "0.00"))],
        ["Duplicate policy", f"suspected duplicates: {data.get('config', {}).get('potential_duplicate_policy', 'hold')}"],
    ]
    story.append(_table(meta, [45 * mm, 120 * mm], header=False, colors=colors))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Summary metrics", heading))
    summary_rows = [
        ["Metric", "Value"],
        ["Invoice records", f"{kpis['total_invoice_records']:,}"],
        ["Payment records", f"{kpis['total_payment_records']:,}"],
        ["Total invoice value", kpis["total_invoice_value"]],
        ["Total raw payment value", kpis["total_raw_payment_value"]],
        ["Eligible (allocated) payment value", kpis["total_eligible_payment_value"]],
        ["Held / unallocated payment value", kpis["total_held_payment_value"]],
        ["Outstanding value", kpis["total_outstanding_value"]],
        ["Overpaid value", kpis["total_overpaid_value"]],
    ]
    story.append(_table(summary_rows, [90 * mm, 75 * mm], header=True, colors=colors))
    story.append(Spacer(1, 8))

    story.append(Paragraph("2. Invoice status distribution", heading))
    status_rows = [["Status", "Invoices"]] + [[k, f"{v:,}"] for k, v in data["summary"]["status_counts"].items()]
    story.append(_table(status_rows, [90 * mm, 75 * mm], header=True, colors=colors))
    story.append(Spacer(1, 8))

    story.append(Paragraph("3. Exception counts", heading))
    categories = data["summary"]["exception_categories"]
    if categories["labels"]:
        exception_rows = [["Exception category", "Occurrences"]]
        exception_rows += [[label, str(count)] for label, count in zip(categories["labels"], categories["values"])]
    else:
        exception_rows = [["Exception category", "Occurrences"], ["No exceptions recorded", "0"]]
    story.append(_table(exception_rows, [90 * mm, 75 * mm], header=True, colors=colors))
    story.append(Spacer(1, 8))

    story.append(Paragraph("4. Duplicate payments", heading))
    dup = data["summary"]["duplicate_summary"]
    story.append(Paragraph(
        f"Confirmed duplicate rows: {dup['confirmed_rows']} (excluded from totals). "
        f"Suspected duplicate rows: {dup['suspected_rows']} "
        f"(policy: {dup['policy']}). Held value: {dup['held_value']}.", body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("5. Method", heading))
    for line in [
        "Payments are matched to invoices by exact, normalised invoice reference only; "
        "no fuzzy or vendor-name-based matching is performed.",
        "Repeated transaction IDs are confirmed duplicates; only the first occurrence is counted.",
        "Rows sharing reference, vendor, amount and date are suspected duplicates and are "
        "held back for review under the default policy.",
        "Invoice status uses Decimal arithmetic: PAID when |paid - amount| <= tolerance, "
        "PARTIALLY PAID when paid < amount - tolerance, OVERPAID when paid > amount + tolerance, "
        "UNPAID when nothing is allocated, REVIEW REQUIRED when an exception is open.",
        "Vendor mismatch, ambiguous references, missing references and invalid fields are "
        "reported instead of being guessed.",
    ]:
        story.append(Paragraph(f"&bull; {line}", body))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6. Limitations", heading))
    story.append(Paragraph(
        "This report is produced by an educational application. It is not a certified accounting or "
        "audit system and must not be used as the sole basis for financial decisions. Figures depend "
        "entirely on the accuracy and completeness of the uploaded CSV files.", small))

    def _footer(canvas, doc_):      # noqa: ANN001 - ReportLab callback signature
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(18 * mm, 10 * mm,
                          f"Invoice Reconciliation and Payment Audit System - run {data['run_id']}")
        canvas.drawRightString(192 * mm, 10 * mm, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _table(rows, widths, *, header: bool, colors):
    from reportlab.platypus import Table, TableStyle
    table = Table(rows, colWidths=widths)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2540")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ]
    else:
        style += [("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold")]
    table.setStyle(TableStyle(style))
    return table


# ---------------------------------------------------------------------------
# Artifact registry used by the routes
# ---------------------------------------------------------------------------

ARTIFACTS: Dict[str, Dict[str, Any]] = {
    "invoice_reconciliation": {
        "filename": "invoice_reconciliation.csv",
        "label": "Invoice reconciliation",
        "description": "One row per invoice: amounts, matched payment count, status and exception notes.",
        "builder": build_invoice_csv,
        "mimetype": "text/csv",
    },
    "payment_reconciliation": {
        "filename": "payment_reconciliation.csv",
        "label": "Payment reconciliation",
        "description": "One row per payment: matched invoice, duplicate flag, status and exception notes.",
        "builder": build_payment_csv,
        "mimetype": "text/csv",
    },
    "unmatched_payments": {
        "filename": "unmatched_payments.csv",
        "label": "Unmatched payments",
        "description": "Payments that could not be confidently matched (excludes duplicates, which have their own file).",
        "builder": build_unmatched_csv,
        "mimetype": "text/csv",
    },
    "duplicate_payments": {
        "filename": "duplicate_payments.csv",
        "label": "Duplicate payments",
        "description": "Confirmed duplicates and suspected duplicates, clearly distinguished.",
        "builder": build_duplicate_csv,
        "mimetype": "text/csv",
    },
    "reconciliation_summary": {
        "filename": "reconciliation_summary.csv",
        "label": "Reconciliation summary",
        "description": "Every KPI with its definition, plus status counts, totals and run configuration.",
        "builder": build_summary_csv,
        "mimetype": "text/csv",
    },
    "reconciliation_report": {
        "filename": "reconciliation_report.pdf",
        "label": "Formatted PDF report",
        "description": "Printable summary with methodology and exception counts.",
        "builder": build_pdf,
        "mimetype": "application/pdf",
    },
}


def build_artifact(key: str, result: Any) -> Optional[bytes]:
    spec = ARTIFACTS.get(key)
    if not spec:
        raise KeyError(f"Unknown artifact '{key}'")
    return spec["builder"](result)
