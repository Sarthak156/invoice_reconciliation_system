"""Typed data structures shared by every layer of the application.

Keeping these in one module means the Flask routes, the reconciliation engine
and the export writers all speak the same language, and the structures can be
serialised to JSON (and therefore stored in the per-session workspace) without
any loss of information.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from .money import CENTS, format_amount, quantize


# ---------------------------------------------------------------------------
# Status and exception vocabulary (used verbatim in exports and the UI)
# ---------------------------------------------------------------------------

STATUS_PAID = "PAID"
STATUS_PARTIALLY_PAID = "PARTIALLY PAID"
STATUS_UNPAID = "UNPAID"
STATUS_OVERPAID = "OVERPAID"
STATUS_REVIEW = "REVIEW REQUIRED"

INVOICE_STATUSES = [STATUS_PAID, STATUS_PARTIALLY_PAID, STATUS_UNPAID, STATUS_OVERPAID, STATUS_REVIEW]

PAY_MATCHED = "MATCHED"
PAY_UNMATCHED = "UNMATCHED"
PAY_DUPLICATE_CONFIRMED = "DUPLICATE - CONFIRMED TRANSACTION ID"
PAY_DUPLICATE_POTENTIAL = "DUPLICATE - SUSPECTED"
PAY_INVALID = "INVALID RECORD"

PAYMENT_STATUSES = [PAY_MATCHED, PAY_UNMATCHED, PAY_DUPLICATE_CONFIRMED, PAY_DUPLICATE_POTENTIAL, PAY_INVALID]


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class ReconciliationConfig:
    """User-configurable reconciliation rules.

    Defaults implement the documented policy:
    tolerance 0.00, vendor consistency checks on, suspected duplicates held
    back pending review, payments dated before the invoice flagged.
    """

    tolerance: Decimal = Decimal("0.00")
    dayfirst: bool = False
    vendor_check: bool = True
    hold_vendor_mismatch: bool = True
    potential_duplicate_policy: str = "hold"  # "hold" | "include"
    flag_payment_before_invoice: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tolerance": format_amount(self.tolerance),
            "dayfirst": self.dayfirst,
            "vendor_check": self.vendor_check,
            "hold_vendor_mismatch": self.hold_vendor_mismatch,
            "potential_duplicate_policy": self.potential_duplicate_policy,
            "flag_payment_before_invoice": self.flag_payment_before_invoice,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReconciliationConfig":
        data = data or {}
        return cls(
            tolerance=Decimal(str(data.get("tolerance", "0.00") or "0.00")),
            dayfirst=bool(data.get("dayfirst", False)),
            vendor_check=bool(data.get("vendor_check", True)),
            hold_vendor_mismatch=bool(data.get("hold_vendor_mismatch", True)),
            potential_duplicate_policy=str(data.get("potential_duplicate_policy", "hold")),
            flag_payment_before_invoice=bool(data.get("flag_payment_before_invoice", True)),
        )


# ---------------------------------------------------------------------------
# Row-level records produced by parsing the uploaded CSVs
# ---------------------------------------------------------------------------

@dataclass
class InvoiceRecord:
    row_number: int                 # 1-based CSV data row (header excluded)
    invoice_id: str                 # original value, whitespace-trimmed
    invoice_key: str                # comparison key (upper-cased)
    vendor: str = ""
    vendor_key: str = ""
    invoice_date: Optional[date] = None
    amount: Optional[Decimal] = None
    currency: str = ""
    valid: bool = True
    issues: List[str] = field(default_factory=list)   # human-readable problems


@dataclass
class PaymentRecord:
    row_number: int
    transaction_id: str = ""
    transaction_key: str = ""
    invoice_reference: str = ""
    reference_key: str = ""
    vendor: str = ""
    vendor_key: str = ""
    payment_date: Optional[date] = None
    amount: Optional[Decimal] = None
    transaction_reference: str = ""
    currency: str = ""
    valid: bool = True
    issues: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

@dataclass
class InvoiceResult:
    row_number: int
    invoice_id: str
    vendor: str
    invoice_date: Optional[date]
    invoice_amount: Optional[Decimal]
    paid_amount: Decimal
    outstanding_amount: Decimal
    overpaid_amount: Decimal
    held_amount: Decimal             # payments refused pending manual review
    matched_txn_count: int
    status: str
    exception_codes: List[str] = field(default_factory=list)
    exception_notes: str = ""
    matched_transactions: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "row_number": self.row_number,
            "invoice_id": self.invoice_id,
            "vendor": self.vendor,
            "invoice_date": self.invoice_date.isoformat() if self.invoice_date else "",
            "invoice_amount": format_amount(self.invoice_amount),
            "paid_amount": format_amount(self.paid_amount),
            "outstanding_amount": format_amount(self.outstanding_amount),
            "overpaid_amount": format_amount(self.overpaid_amount),
            "held_amount": format_amount(self.held_amount),
            "matched_txn_count": self.matched_txn_count,
            "status": self.status,
            "exception_codes": list(self.exception_codes),
            "exception_notes": self.exception_notes,
            "matched_transactions": list(self.matched_transactions),
        }


@dataclass
class PaymentResult:
    row_number: int
    transaction_id: str
    invoice_reference: str
    vendor: str
    payment_date: Optional[date]
    amount: Optional[Decimal]
    transaction_reference: str = ""
    matched_invoice_id: str = ""
    match_status: str = PAY_UNMATCHED
    eligible: bool = False
    duplicate_flag: str = ""         # "" | "CONFIRMED" | "SUSPECTED"
    duplicate_group: str = ""
    exception_codes: List[str] = field(default_factory=list)
    exception_notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "row_number": self.row_number,
            "transaction_id": self.transaction_id,
            "invoice_reference": self.invoice_reference,
            "vendor": self.vendor,
            "payment_date": self.payment_date.isoformat() if self.payment_date else "",
            "amount": format_amount(self.amount),
            "transaction_reference": self.transaction_reference,
            "matched_invoice_id": self.matched_invoice_id,
            "match_status": self.match_status,
            "eligible": self.eligible,
            "duplicate_flag": self.duplicate_flag,
            "duplicate_group": self.duplicate_group,
            "exception_codes": list(self.exception_codes),
            "exception_notes": self.exception_notes,
        }


@dataclass
class ReconciliationResult:
    run_id: str
    created_at: str
    config: ReconciliationConfig
    invoice_file: Dict[str, Any]
    payment_file: Dict[str, Any]
    mapping: Dict[str, Dict[str, str]]
    invoices: List[InvoiceResult]
    payments: List[PaymentResult]
    summary: Dict[str, Any]
    data_quality: Dict[str, Any] = field(default_factory=dict)

    # -- convenience views -------------------------------------------------
    @property
    def unmatched_payments(self) -> List[PaymentResult]:
        return [p for p in self.payments if p.match_status == PAY_UNMATCHED]

    @property
    def duplicate_payments(self) -> List[PaymentResult]:
        return [p for p in self.payments if p.duplicate_flag in {"CONFIRMED", "SUSPECTED"}]

    @property
    def review_invoices(self) -> List[InvoiceResult]:
        return [i for i in self.invoices if i.status == STATUS_REVIEW]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "config": self.config.to_dict(),
            "invoice_file": self.invoice_file,
            "payment_file": self.payment_file,
            "mapping": self.mapping,
            "invoices": [i.to_dict() for i in self.invoices],
            "payments": [p.to_dict() for p in self.payments],
            "summary": self.summary,
            "data_quality": self.data_quality,
        }
