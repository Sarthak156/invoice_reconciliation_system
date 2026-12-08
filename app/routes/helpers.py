"""Shared helpers for the route blueprints."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from flask import g, redirect, url_for

from ..services.money import format_amount
from ..workspace import INVOICE, PAYMENT


def current_state():
    return g.state


def current_workspace():
    return g.workspace


def load_result() -> Optional[Dict[str, Any]]:
    """Return the stored result document of the latest run, or ``None``.

    The run id recorded in session state is the only key used to fetch results,
    which is what prevents stale results from a previous upload being served.
    """
    state = g.state
    run_id = state.run_id()
    if not run_id:
        return None
    return g.workspace.load_results(run_id)


def load_frame(kind: str):
    """Re-read an uploaded CSV from the session workspace."""
    from ..services.csv_loader import load_csv

    raw = g.workspace.read_upload(kind)
    return load_csv(raw, label=f"{kind} file")


def require_files():
    """Redirect target when one or both files are missing."""
    if not g.state.has_files():
        return redirect(url_for("uploads.upload"))
    return None


def require_results():
    if not load_result():
        return redirect(url_for("reconciliation.configure"))
    return None


def file_meta(state, kind: str) -> Optional[Dict[str, Any]]:
    return state.invoice_file if kind == INVOICE else state.payment_file


def parse_filters(args) -> Dict[str, str]:
    return {
        "status": (args.get("status") or "").strip(),
        "vendor": (args.get("vendor") or "").strip(),
        "code": (args.get("code") or "").strip(),
        "q": (args.get("q") or "").strip(),
    }


def filter_invoices(invoices: List[Dict[str, Any]], filters: Dict[str, str]) -> List[Dict[str, Any]]:
    result = invoices
    if filters.get("status"):
        result = [i for i in result if i["status"] == filters["status"]]
    if filters.get("vendor"):
        needle = filters["vendor"].lower()
        result = [i for i in result if needle in (i["vendor"] or "").lower()]
    if filters.get("code"):
        result = [i for i in result if filters["code"] in i["exception_codes"]]
    if filters.get("q"):
        needle = filters["q"].lower()
        result = [
            i for i in result
            if needle in (i["invoice_id"] or "").lower()
            or needle in (i["vendor"] or "").lower()
            or needle in (i["exception_notes"] or "").lower()
        ]
    return result


def filter_payments(payments: List[Dict[str, Any]], filters: Dict[str, str]) -> List[Dict[str, Any]]:
    result = payments
    if filters.get("status"):
        result = [p for p in result if p["match_status"] == filters["status"]]
    if filters.get("vendor"):
        needle = filters["vendor"].lower()
        result = [p for p in result if needle in (p["vendor"] or "").lower()]
    if filters.get("code"):
        result = [p for p in result if filters["code"] in p["exception_codes"]]
    if filters.get("q"):
        needle = filters["q"].lower()
        result = [
            p for p in result
            if needle in (p["invoice_reference"] or "").lower()
            or needle in (p["transaction_id"] or "").lower()
            or needle in (p["vendor"] or "").lower()
            or needle in (p["exception_notes"] or "").lower()
        ]
    return result


def money_or_zero(value: Any):
    return format_amount(value) if value not in (None, "") else "0.00"
