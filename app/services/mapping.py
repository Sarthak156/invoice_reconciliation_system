"""Logical field definitions and CSV column mapping.

Different accounting exports use different header names for the same concept
(``InvoiceNumber``, ``Invoice ID``, ``inv_no`` ...).  Users therefore map each
logical field to one of the columns present in their file.  This module holds
the field catalogue, the required/optional flags, and a deterministic
suggestion helper used to pre-select the most likely column.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional

INVOICE = "invoice"
PAYMENT = "payment"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    required: bool
    help_text: str
    synonyms: tuple = ()


INVOICE_FIELDS: List[FieldSpec] = [
    FieldSpec("invoice_id", "Invoice ID / Invoice number", True,
              "Unique identifier of the invoice. Used as the primary matching key. "
              "Leading zeros are preserved.",
              ("invoice id", "invoiceid", "invoice number", "invoicenumber", "invoice no",
               "invoice_no", "inv no", "inv_no", "invno", "invoice", "id", "bill no",
               "document number", "invoice number ref", "billnumber", "voucher no")),
    FieldSpec("invoice_amount", "Invoice amount", True,
              "Gross amount due on the invoice. Must be a non-negative number.",
              ("invoice amount", "amount", "total", "invoice total", "gross amount",
               "value", "amt", "amount due", "bill amount")),
    FieldSpec("vendor", "Vendor ID or vendor name", False,
              "Used for a consistency check on already reference-matched payments. "
              "It never creates a match on its own.",
              ("vendor", "vendor name", "vendor id", "supplier", "supplier name",
               "vendor_name", "party", "customer", "creditor")),
    FieldSpec("invoice_date", "Invoice date", False,
              "Optional. Rows with unparseable dates are still reconciled but flagged.",
              ("invoice date", "date", "invoice_date", "bill date", "issue date",
               "document date")),
    FieldSpec("currency", "Currency", False,
              "Optional ISO currency code, recorded for information only.",
              ("currency", "ccy", "curr", "currency code")),
]

PAYMENT_FIELDS: List[FieldSpec] = [
    FieldSpec("invoice_reference", "Invoice reference (remittance reference)", True,
              "The invoice the payment is meant to settle. This is the only field "
              "used to associate a payment with an invoice.",
              ("invoice reference", "invoice ref", "reference", "remittance", "remittance reference",
               "invoice no", "invoice number", "invoice_id", "invoiceid", "ref", "document no",
               "against invoice")),
    FieldSpec("payment_amount", "Payment amount", True,
              "Amount received. Must be a non-negative number.",
              ("payment amount", "amount", "paid amount", "amount paid", "received amount",
               "value", "amt", "net amount", "payment")),
    FieldSpec("transaction_id", "Payment transaction ID", False,
              "Strongly recommended: required to detect confirmed duplicate transactions.",
              ("transaction id", "transaction_id", "txn id", "txnid", "payment id", "payment_id",
               "utr", "cheque no", "check no", "voucher no", "receipt no", "id")),
    FieldSpec("vendor", "Vendor ID or vendor name", False,
              "Compared with the invoice vendor when both values are present.",
              ("vendor", "vendor name", "vendor id", "supplier", "supplier name",
               "vendor_name", "party", "payer")),
    FieldSpec("payment_date", "Payment date", False,
              "Optional. Used for duplicate detection and for the "
              "'payment dated before invoice' warning.",
              ("payment date", "date", "paid date", "value date", "posting date", "txn date")),
    FieldSpec("transaction_reference", "Transaction / bank reference", False,
              "Optional bank or UTR reference, kept for the audit trail.",
              ("transaction reference", "bank reference", "utr", "reference no", "narration",
               "remarks", "cheque reference")),
    FieldSpec("currency", "Currency", False,
              "Optional ISO currency code, recorded for information only.",
              ("currency", "ccy", "curr", "currency code")),
]

FIELD_CATALOGUE: Dict[str, List[FieldSpec]] = {INVOICE: INVOICE_FIELDS, PAYMENT: PAYMENT_FIELDS}

#: Field keys that must be mapped before reconciliation can start.
REQUIRED_FIELDS: Dict[str, List[str]] = {
    INVOICE: [f.key for f in INVOICE_FIELDS if f.required],
    PAYMENT: [f.key for f in PAYMENT_FIELDS if f.required],
}


def _norm_header(text: str) -> str:
    """Reduce a header to its alphanumeric core.

    ``"Invoice Amount"``, ``"InvoiceAmount"`` and ``"invoice_amount"`` all become
    ``"invoiceamount"``, so the suggestion engine is not fooled by the naming
    style an export happens to use.
    """
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def suggest_mapping(kind: str, columns: List[str]) -> Dict[str, str]:
    """Guess a mapping from the CSV header names.

    The guess is only a starting point for the mapping form: the user always
    reviews and confirms (or overrides) it before reconciliation runs.
    """
    specs = FIELD_CATALOGUE.get(kind, [])
    normalised = {col: _norm_header(col) for col in columns}
    mapping: Dict[str, str] = {}
    used: set = set()

    for spec in specs:
        target = _norm_header(spec.label)
        synonyms = {_norm_header(s) for s in spec.synonyms} | {target}
        # 1) exact header match, 2) header contained in a synonym / vice versa
        for col, norm in normalised.items():
            if col in used:
                continue
            if norm in synonyms:
                mapping[spec.key] = col
                used.add(col)
                break
        else:
            for col, norm in normalised.items():
                if col in used or not norm:
                    continue
                if any(norm == s or norm.startswith(s) or s.startswith(norm) for s in synonyms
                       if len(min(norm, s, key=len)) >= 4):
                    mapping[spec.key] = col
                    used.add(col)
                    break
    return mapping


def build_mapping(kind: str, columns: List[str], form_data, *, validate_required: bool = True):
    """Turn submitted form values into a clean ``{field_key: column_name}`` dict.

    Returns ``(mapping, errors)``.  A blank selection simply means "not mapped".
    """
    specs = FIELD_CATALOGUE.get(kind, [])
    mapping: Dict[str, str] = {}
    errors: List[str] = []

    for spec in specs:
        value = (form_data.get(spec.key) or "").strip()
        if value == "":
            continue
        if value not in columns:
            errors.append(
                f"Column '{value}' selected for {spec.label} is not present in the uploaded file."
            )
            continue
        if value in mapping.values():
            errors.append(
                f"Column '{value}' was selected for more than one field. "
                "Each CSV column may be mapped once."
            )
            continue
        mapping[spec.key] = value

    if validate_required:
        for key in REQUIRED_FIELDS.get(kind, []):
            if key not in mapping:
                label = next(f.label for f in specs if f.key == key)
                errors.append(f"'{label}' is required and must be mapped to a CSV column.")

    return mapping, errors


def field_label(kind: str, key: str) -> str:
    for spec in FIELD_CATALOGUE.get(kind, []):
        if spec.key == key:
            return spec.label
    return key
