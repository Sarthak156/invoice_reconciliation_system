"""Home, project overview, methodology page, sample downloads and session reset."""

from __future__ import annotations

from pathlib import Path

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, send_file, session, url_for,
)

from ..workspace import Workspace, new_session_id
from .helpers import load_result

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    """Landing page: what the project does and where the user stands."""
    result = load_result()
    state = g.state
    steps = [
        {"number": 1, "title": "Upload the invoice CSV",
         "done": bool(state.invoice_file),
         "detail": state.invoice_file["filename"] if state.invoice_file else "No invoice file yet"},
        {"number": 2, "title": "Upload the payment CSV",
         "done": bool(state.payment_file),
         "detail": state.payment_file["filename"] if state.payment_file else "No payment file yet"},
        {"number": 3, "title": "Preview, map columns and validate",
         "done": bool(state.has_mapping()),
         "detail": "Confirm which CSV column means which field"},
        {"number": 4, "title": "Reconcile and review",
         "done": bool(result),
         "detail": "Run the engine, read the dashboard, download the reports"},
    ]
    next_step = url_for("uploads.upload")
    if state.has_files() and not state.has_mapping():
        next_step = url_for("uploads.mapping")
    elif state.has_files() and state.has_mapping():
        next_step = url_for("reconciliation.configure")
    if result:
        next_step = url_for("reconciliation.dashboard")

    return render_template("index.html", steps=steps, result=result, next_step=next_step)


@bp.route("/about")
def about():
    """Methodology and about-project page (single page, anchored sections)."""
    return render_template("about.html")


@bp.route("/sample/<kind>.csv")
def sample_file(kind: str):
    """Serve the labelled synthetic sample templates from ``sample_data/``."""
    if kind not in {"invoices", "payments"}:
        return redirect(url_for("main.index"))
    path = Path(current_app.config["SAMPLE_DIR"]) / f"sample_{kind}.csv"
    if not path.exists():
        flash("The sample template is not available in this installation.", "warning")
        return redirect(url_for("uploads.upload"))
    return send_file(path, mimetype="text/csv", as_attachment=True,
                     download_name=path.name)


@bp.route("/session/reset", methods=["POST"])
def reset_session():
    """Delete every artefact of the current session immediately."""
    try:
        g.workspace.purge()
    except Exception:                        # pragma: no cover - defensive
        pass
    session.clear()
    new_sid = new_session_id()
    session["sid"] = new_sid
    # Recreate an empty workspace so the next request has somewhere to write.
    Workspace(current_app.config["SESSION_ROOT"], new_sid)
    flash("Session data cleared. All uploaded files and results were deleted.", "success")
    return redirect(url_for("main.index"))
