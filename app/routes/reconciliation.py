"""Reconciliation setup, run, dashboard and exception routes."""

from __future__ import annotations

import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, url_for,
)

from ..services.mapping import INVOICE, PAYMENT
from ..services.models import (
    INVOICE_STATUSES,
    PAYMENT_STATUSES,
    ReconciliationConfig,
)
from ..services.money import parse_amount
from ..services.reconciliation_engine import reconcile
from ..services.validation import quality_report, validate_mapping
from ..workspace import INVOICE as K_INVOICE, PAYMENT as K_PAYMENT
from .helpers import (
    current_state,
    current_workspace,
    filter_invoices,
    filter_payments,
    load_frame,
    load_result,
    parse_filters,
)

bp = Blueprint("reconciliation", __name__)


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

@bp.route("/configure")
def configure():
    state = current_state()
    if not state.has_files():
        flash("Upload both CSV files first.", "warning")
        return redirect(url_for("uploads.upload"))

    missing = []
    if not state.invoice_mapping:
        missing.append("invoice")
    if not state.payment_mapping:
        missing.append("payment")
    if missing:
        flash("Map the columns for the " + " and ".join(missing) + " file before reconciling.", "warning")
        return redirect(url_for("uploads.mapping"))

    errors: List[str] = []
    errors += validate_mapping(state.invoice_mapping, INVOICE, state.invoice_file["columns"])
    errors += validate_mapping(state.payment_mapping, PAYMENT, state.payment_file["columns"])
    if errors:
        for error in errors:
            flash(error, "error")
        return redirect(url_for("uploads.mapping"))

    config = ReconciliationConfig.from_dict(state.config)
    return render_template("configure.html", config=config)


@bp.route("/reconcile", methods=["POST"])
def run():
    """Read both configured CSVs, run the engine and persist one result document."""
    state = current_state()
    workspace = current_workspace()
    if not state.has_files() or not state.has_mapping():
        flash("Both files must be uploaded and mapped before reconciliation.", "error")
        return redirect(url_for("uploads.upload"))

    # Defence in depth: re-validate the stored mapping against the stored columns
    # so a corrupted / edited session state cannot start a meaningless run.
    mapping_errors = (
        validate_mapping(state.invoice_mapping, INVOICE, state.invoice_file["columns"])
        + validate_mapping(state.payment_mapping, PAYMENT, state.payment_file["columns"])
    )
    if mapping_errors:
        for error in mapping_errors:
            flash(error, "error")
        flash("Fix the column mapping before running the reconciliation.", "warning")
        return redirect(url_for("uploads.mapping"))

    # -- configuration ------------------------------------------------------
    tolerance_raw = (request.form.get("tolerance") or "0.00").strip() or "0.00"
    tolerance, tolerance_error = parse_amount(tolerance_raw)
    if tolerance_error or tolerance is None:
        flash("The monetary tolerance must be a number (for example 0.00 or 1.50).", "error")
        return redirect(url_for("reconciliation.configure"))
    if tolerance < 0:
        flash("The monetary tolerance cannot be negative.", "error")
        return redirect(url_for("reconciliation.configure"))
    if tolerance > Decimal("1000"):
        flash("The monetary tolerance looks too large (maximum 1000.00).", "error")
        return redirect(url_for("reconciliation.configure"))

    policy = request.form.get("potential_duplicate_policy", "hold")
    if policy not in {"hold", "include"}:
        policy = "hold"

    config = ReconciliationConfig(
        tolerance=tolerance,
        dayfirst=request.form.get("dayfirst") == "on",
        vendor_check=request.form.get("vendor_check") == "on",
        hold_vendor_mismatch=request.form.get("hold_vendor_mismatch") == "on",
        potential_duplicate_policy=policy,
        flag_payment_before_invoice=request.form.get("flag_payment_before_invoice") == "on",
    )

    # -- load the current uploads ------------------------------------------
    try:
        invoice_loaded = load_frame(K_INVOICE)
        payment_loaded = load_frame(K_PAYMENT)
    except Exception as error:
        flash(f"An uploaded file could not be read again: {error}. Please upload it again.", "error")
        return redirect(url_for("uploads.upload"))

    # -- run ----------------------------------------------------------------
    run_id = uuid.uuid4().hex[:12]
    try:
        result = reconcile(
            invoice_loaded.frame,
            payment_loaded.frame,
            state.invoice_mapping,
            state.payment_mapping,
            config,
            invoice_file={
                "filename": state.invoice_file["filename"],
                "rows": invoice_loaded.row_count,
                "columns": invoice_loaded.columns,
            },
            payment_file={
                "filename": state.payment_file["filename"],
                "rows": payment_loaded.row_count,
                "columns": payment_loaded.columns,
            },
            run_id=run_id,
        )
    except Exception as error:                       # pragma: no cover - defensive
        current_app.logger.exception("Reconciliation failed")
        flash(f"Reconciliation could not be completed: {error}", "error")
        return redirect(url_for("reconciliation.configure"))

    payload = result.to_dict()
    payload["data_quality"]["file_reports"] = {
        "invoice": _report_summary(invoice_loaded),
        "payment": _report_summary(payment_loaded),
    }
    workspace.save_results(run_id, payload)
    state.set("run", {"run_id": run_id, "created_at": result.created_at})
    state.set("config", config.to_dict())
    workspace.save_state(state)

    kpis = payload["summary"]["kpis"]
    flash(
        f"Reconciliation complete - {kpis['total_invoice_records']:,} invoices, "
        f"{kpis['total_payment_records']:,} payments, "
        f"{kpis['review_invoices']:,} invoice(s) requiring review.",
        "success",
    )
    return redirect(url_for("reconciliation.dashboard"))


def _report_summary(loaded) -> Dict[str, Any]:
    report = quality_report(loaded.frame, loaded.columns)
    return {
        "rows": report.row_count,
        "columns": report.column_count,
        "duplicate_rows": report.duplicate_rows,
        "issues": report.issues,
        "info": report.info,
    }


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@bp.route("/dashboard")
def dashboard():
    result = load_result()
    if not result:
        flash("Run a reconciliation to see the dashboard.", "warning")
        return redirect(url_for("reconciliation.configure"))

    filters = parse_filters(request.args)
    invoices = filter_invoices(result["invoices"], filters)
    summary = result["summary"]

    # One JSON payload for the chart layer: the pre-shaped series plus the two
    # aggregate breakdowns that the dashboard also visualises.
    chart_payload = dict(summary["charts"])
    chart_payload["exception_categories"] = summary["exception_categories"]
    chart_payload["vendor_outstanding"] = summary["vendor_outstanding"]

    return render_template(
        "dashboard.html",
        result=result,
        summary=summary,
        charts=chart_payload,
        filters=filters,
        invoices=invoices[:300],
        invoices_total=len(result["invoices"]),
        invoices_shown=len(invoices),
        payments=result["payments"][:250],
        payments_total=len(result["payments"]),
        statuses=INVOICE_STATUSES,
        payment_statuses=PAYMENT_STATUSES,
        kpis=summary["kpis"],
    )


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

@bp.route("/exceptions")
def exceptions():
    result = load_result()
    if not result:
        flash("Run a reconciliation to see exceptions.", "warning")
        return redirect(url_for("reconciliation.configure"))

    filters = parse_filters(request.args)
    invoices = filter_invoices(result["invoices"], filters)
    payments = filter_payments(result["payments"], filters)

    # Rows that need a human: review invoices and payment rows with exceptions.
    review_invoices = [i for i in invoices if i["status"] == "REVIEW REQUIRED" or i["exception_codes"]]
    problem_payments = [p for p in payments if p["exception_codes"]]

    categories = result["summary"]["exception_categories"]
    glossary = list(zip(categories["codes"], categories["labels"], categories["values"]))

    return render_template(
        "exceptions.html",
        glossary=glossary,
        result=result,
        filters=filters,
        summary=result["summary"],
        review_invoices=review_invoices,
        problem_payments=problem_payments,
        unmatched=[p for p in payments if p["match_status"] == "UNMATCHED"],
        duplicates=[p for p in payments if p["duplicate_flag"]],
        statuses=INVOICE_STATUSES,
        payment_statuses=PAYMENT_STATUSES,
        codes=result["summary"]["exception_categories"]["codes"],
    )
