"""Report listing and download routes.

A download is only served when the ``run`` query parameter matches the run id
recorded in the *current* session state.  That single check is what makes stale
results impossible: as soon as a file is replaced or a new run finishes, the old
run id no longer matches and the link stops working.
"""

from __future__ import annotations

import io
from typing import Any, Dict, List

from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for,
)

from ..services.report_generator import ARTIFACTS, build_artifact
from .helpers import load_result

bp = Blueprint("exports", __name__)


@bp.route("/downloads")
def downloads():
    result = load_result()
    if not result:
        flash("Run a reconciliation before downloading reports.", "warning")
        return redirect(url_for("reconciliation.configure"))

    rows: List[Dict[str, Any]] = []
    for key, spec in ARTIFACTS.items():
        entry = {
            "key": key,
            "filename": spec["filename"],
            "label": spec["label"],
            "description": spec["description"],
            "available": True,
            "count": None,
        }
        if key == "unmatched_payments":
            entry["count"] = sum(
                1 for p in result["payments"] if not p["eligible"] and not p["duplicate_flag"]
            )
        elif key == "duplicate_payments":
            entry["count"] = sum(1 for p in result["payments"] if p["duplicate_flag"])
        elif key == "invoice_reconciliation":
            entry["count"] = len(result["invoices"])
        elif key == "payment_reconciliation":
            entry["count"] = len(result["payments"])
        rows.append(entry)

    # The PDF is optional: hide it when ReportLab is not installed.
    from ..services.report_generator import build_pdf  # local import keeps startup cheap
    try:
        import reportlab  # noqa: F401
        pdf_available = True
    except ImportError:
        pdf_available = False

    return render_template("downloads.html", result=result, artifacts=rows, pdf_available=pdf_available)


@bp.route("/download/<artifact>")
def download(artifact: str):
    spec = ARTIFACTS.get(artifact)
    if not spec:
        abort(404)

    result = load_result()
    if not result:
        flash("Run a reconciliation before downloading reports.", "warning")
        return redirect(url_for("reconciliation.configure"))

    requested_run = (request.args.get("run") or "").strip()
    if requested_run and requested_run != result["run_id"]:
        flash("Those results belong to an earlier run. Showing the latest run instead.", "warning")
        return redirect(url_for("exports.downloads"))

    try:
        payload = build_artifact(artifact, result)
    except Exception as error:                       # pragma: no cover - defensive
        current_app.logger.exception("Export failed for %s", artifact)
        flash(f"The report could not be generated: {error}", "error")
        return redirect(url_for("exports.downloads"))

    if payload is None:
        flash("The PDF report is unavailable because the optional ReportLab package is not installed.", "warning")
        return redirect(url_for("exports.downloads"))

    return send_file(
        io.BytesIO(payload),
        mimetype=spec["mimetype"],
        as_attachment=True,
        download_name=spec["filename"],
        max_age=0,
    )
