"""Data-quality reporting and row-level parsing/validation.

Two distinct jobs live here:

1. :func:`quality_report` – a *file level* health check shown on the preview
   page (duplicate rows, blank cells, unparseable dates/amounts).  It never
   changes data; it only describes it.
2. :func:`build_invoice_records` / :func:`build_payment_records` – turn mapped
   CSV columns into typed records, collecting an issue list per record instead
   of raising.  Invalid rows are **kept** and flagged; nothing is dropped
   silently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional

import pandas as pd

from .mapping import INVOICE, PAYMENT, REQUIRED_FIELDS, field_label
from .models import InvoiceRecord, PaymentRecord, ReconciliationConfig
from .money import parse_amount
from .normalization import clean_text, normalize_key, normalize_vendor, parse_date


# ---------------------------------------------------------------------------
# File-level quality report
# ---------------------------------------------------------------------------

@dataclass
class QualityReport:
    row_count: int
    column_count: int
    duplicate_rows: int
    columns: List[str]
    blank_counts: Dict[str, int]
    issues: List[Dict[str, str]] = field(default_factory=list)   # severity/code/message
    info: List[str] = field(default_factory=list)
    repeated_values: Dict[str, int] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i["severity"] == "error")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i["severity"] == "warning")

    @property
    def is_clean(self) -> bool:
        return not self.issues


def quality_report(frame: pd.DataFrame, columns: List[str]) -> QualityReport:
    """Describe the health of a parsed file (no data is modified)."""
    blank_counts = {col: int((frame[col].map(lambda v: clean_text(v) == "")).sum()) for col in columns}
    duplicate_rows = int(frame.duplicated(keep="first").sum())

    issues: List[Dict[str, str]] = []
    info: List[str] = []

    if duplicate_rows:
        issues.append({
            "severity": "warning",
            "code": "DUPLICATE_ROWS",
            "message": f"{duplicate_rows} row(s) are exact duplicates of an earlier row.",
        })

    mostly_blank = [c for c, n in blank_counts.items() if n and n / max(len(frame), 1) >= 0.5]
    for col in mostly_blank:
        issues.append({
            "severity": "warning",
            "code": "MOSTLY_BLANK_COLUMN",
            "message": f"Column '{col}' is blank in {blank_counts[col]} of {len(frame)} rows.",
        })

    if len(frame) == 1:
        issues.append({
            "severity": "warning",
            "code": "SINGLE_ROW",
            "message": "The file contains a single data row. Results will be limited.",
        })

    repeated = {}
    for col in columns:
        keys = frame[col].map(normalize_key)
        counts = keys[keys != ""].value_counts()
        repeats = counts[counts > 1]
        if not repeats.empty:
            repeated[col] = int(repeats.sum() - len(repeats))
    if repeated:
        worst = sorted(repeated.items(), key=lambda kv: kv[1], reverse=True)[:3]
        detail = ", ".join(f"'{c}' ({n} repeat(s))" for c, n in worst)
        info.append(f"Repeated values detected in: {detail}. Repetition is expected for vendor or date columns; check identifier columns carefully.")

    return QualityReport(
        row_count=len(frame),
        column_count=len(columns),
        duplicate_rows=duplicate_rows,
        columns=list(columns),
        blank_counts=blank_counts,
        issues=issues,
        info=info,
        repeated_values=repeated,
    )


# ---------------------------------------------------------------------------
# Mapped-field validation (before parsing)
# ---------------------------------------------------------------------------

def validate_mapping(mapping: Dict[str, str], kind: str, columns: List[str]) -> List[str]:
    """Verify that a saved mapping still fits the parsed columns."""
    errors: List[str] = []
    for key in REQUIRED_FIELDS.get(kind, []):
        if key not in mapping:
            errors.append(f"'{field_label(kind, key)}' must be mapped before reconciliation.")
    for key, col in mapping.items():
        if col not in columns:
            errors.append(f"Column '{col}' mapped to {field_label(kind, key)} is missing from the file.")
    return errors


# ---------------------------------------------------------------------------
# Record building
# ---------------------------------------------------------------------------

def _cell(row: pd.Series, mapping: Dict[str, str], key: str) -> str:
    column = mapping.get(key)
    if not column:
        return ""
    return clean_text(row.get(column, ""))


def build_invoice_records(
    frame: pd.DataFrame,
    mapping: Dict[str, str],
    config: ReconciliationConfig,
) -> List[InvoiceRecord]:
    """Convert the mapped invoice CSV into typed records.

    Business rules applied here (all documented in ``docs/METHODOLOGY.md``):

    * a missing invoice ID  -> record kept, flagged ``MISSING_INVOICE_ID``;
    * a missing/invalid/negative amount -> record kept, flagged, amount ``None``;
    * an unparseable date -> record kept, date ``None``, flagged (warning only).
    """
    records: List[InvoiceRecord] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=1):
        raw_id = _cell(row, mapping, "invoice_id")
        amount, amount_error = parse_amount(_cell(row, mapping, "invoice_amount"))
        invoice_date, date_error = parse_date(_cell(row, mapping, "invoice_date"), config.dayfirst)
        vendor_raw = _cell(row, mapping, "vendor")

        issues: List[str] = []
        valid = True

        if raw_id == "":
            issues.append("MISSING_INVOICE_ID: invoice identifier is blank")
            valid = False
        if amount_error == "MISSING_AMOUNT":
            issues.append("MISSING_INVOICE_AMOUNT: invoice amount is blank")
            valid = False
        elif amount_error == "INVALID_AMOUNT":
            issues.append("INVALID_INVOICE_AMOUNT: invoice amount is not a number")
            valid = False
        elif amount_error == "AMOUNT_TOO_LARGE":
            issues.append("INVALID_INVOICE_AMOUNT: invoice amount is implausibly large")
            valid = False
        elif amount is not None and amount < Decimal("0.00"):
            issues.append("NEGATIVE_INVOICE_AMOUNT: credit-note style negative amount is not supported")
            valid = False
        elif amount is not None and amount == Decimal("0.00"):
            issues.append("ZERO_INVOICE_AMOUNT: invoice amount is zero")
            valid = False

        if date_error == "INVALID_DATE":
            issues.append("INVALID_INVOICE_DATE: invoice date could not be parsed")

        records.append(InvoiceRecord(
            row_number=position,
            invoice_id=raw_id,
            invoice_key=normalize_key(raw_id),
            vendor=vendor_raw,
            vendor_key=normalize_vendor(vendor_raw),
            invoice_date=invoice_date,
            amount=amount if valid or amount is None else None,
            currency=_cell(row, mapping, "currency"),
            valid=valid,
            issues=issues,
        ))
    return records


def build_payment_records(
    frame: pd.DataFrame,
    mapping: Dict[str, str],
    config: ReconciliationConfig,
) -> List[PaymentRecord]:
    """Convert the mapped payment CSV into typed records.

    Rules: a missing invoice reference or a missing/invalid/negative amount makes
    the record ineligible for allocation, but it is still reported (it is never
    silently discarded).  Duplicate rows are *not* removed here - duplicate
    handling is a documented step in :mod:`duplicate_detection`.
    """
    records: List[PaymentRecord] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=1):
        txn_id = _cell(row, mapping, "transaction_id")
        reference = _cell(row, mapping, "invoice_reference")
        amount, amount_error = parse_amount(_cell(row, mapping, "payment_amount"))
        payment_date, date_error = parse_date(_cell(row, mapping, "payment_date"), config.dayfirst)
        vendor_raw = _cell(row, mapping, "vendor")

        issues: List[str] = []
        valid = True

        if reference == "":
            issues.append("MISSING_REFERENCE: no invoice reference on the payment")
            valid = False
        if amount_error == "MISSING_AMOUNT":
            issues.append("MISSING_PAYMENT_AMOUNT: payment amount is blank")
            valid = False
        elif amount_error == "INVALID_AMOUNT":
            issues.append("INVALID_PAYMENT_AMOUNT: payment amount is not a number")
            valid = False
        elif amount_error == "AMOUNT_TOO_LARGE":
            issues.append("INVALID_PAYMENT_AMOUNT: payment amount is implausibly large")
            valid = False
        elif amount is not None and amount < Decimal("0.00"):
            issues.append("NEGATIVE_PAYMENT_AMOUNT: negative (refund) amount is not supported")
            valid = False
        elif amount is not None and amount == Decimal("0.00"):
            issues.append("ZERO_PAYMENT_AMOUNT: payment amount is zero")
            valid = False

        if date_error == "INVALID_DATE":
            issues.append("INVALID_PAYMENT_DATE: payment date could not be parsed")

        records.append(PaymentRecord(
            row_number=position,
            transaction_id=txn_id,
            transaction_key=normalize_key(txn_id),
            invoice_reference=reference,
            reference_key=normalize_key(reference),
            vendor=vendor_raw,
            vendor_key=normalize_vendor(vendor_raw),
            payment_date=payment_date,
            amount=amount if valid or amount is None else None,
            transaction_reference=_cell(row, mapping, "transaction_reference"),
            currency=_cell(row, mapping, "currency"),
            valid=valid,
            issues=issues,
        ))
    return records


def local_quality(records) -> Dict[str, Any]:
    """Summarise the per-record issues collected while parsing."""
    code_counts: Dict[str, int] = {}
    rows_with_issues = 0
    invalid_rows = 0
    for record in records:
        if record.issues:
            rows_with_issues += 1
        if hasattr(record, "valid") and not record.valid:
            invalid_rows += 1
        for issue in record.issues:
            code = issue.split(":", 1)[0].strip()
            if code:
                code_counts[code] = code_counts.get(code, 0) + 1
    return {
        "records": len(records),
        "rows_with_issues": rows_with_issues,
        "invalid_records": invalid_rows,
        "codes": dict(sorted(code_counts.items(), key=lambda kv: -kv[1])),
    }


def record_issues(records) -> List[Dict[str, Any]]:
    """Flatten per-record issues into rows for the validation tables."""
    rows: List[Dict[str, Any]] = []
    for record in records:
        for issue in record.issues:
            code, _, message = issue.partition(":")
            rows.append({
                "row_number": record.row_number,
                "code": code.strip(),
                "message": (message.strip() or code.strip()),
            })
    return rows
