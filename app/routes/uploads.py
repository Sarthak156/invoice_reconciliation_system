"""Upload, file preview/validation and column-mapping routes."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, url_for,
)

from ..services.csv_loader import CSVLoadError, load_csv, validate_upload_name
from ..services.mapping import (
    FIELD_CATALOGUE,
    INVOICE,
    PAYMENT,
    build_mapping,
    suggest_mapping,
)
from ..services.validation import quality_report, validate_mapping as validate_saved_mapping
from ..workspace import INVOICE as K_INVOICE, PAYMENT as K_PAYMENT
from .helpers import current_state, current_workspace, file_meta, load_frame

bp = Blueprint("uploads", __name__)

KIND_LABELS = {K_INVOICE: "invoice", K_PAYMENT: "payment"}


def _meta_key(kind: str) -> str:
    return "invoice_file" if kind == K_INVOICE else "payment_file"


def _mapping_key(kind: str) -> str:
    return "invoice_mapping" if kind == K_INVOICE else "payment_mapping"


def _save(state) -> None:
    current_workspace().save_state(state)


# ---------------------------------------------------------------------------
# Upload page
# ---------------------------------------------------------------------------

@bp.route("/upload")
def upload():
    state = current_state()
    return render_template(
        "upload.html",
        invoice_meta=state.invoice_file,
        payment_meta=state.payment_file,
    )


@bp.route("/upload/<kind>", methods=["POST"])
def upload_file(kind: str):
    """Accept one CSV, validate it and store it in the session workspace."""
    if kind not in KIND_LABELS:
        flash("Unknown upload type.", "error")
        return redirect(url_for("uploads.upload"))

    state = current_state()
    workspace = current_workspace()
    upload_stream = request.files.get("file")

    if upload_stream is None or upload_stream.filename == "":
        flash("Please choose a CSV file before uploading.", "error")
        return redirect(url_for("uploads.upload"))

    try:
        validate_upload_name(upload_stream.filename)
        raw = upload_stream.read()
        loaded = load_csv(raw, label=f"{KIND_LABELS[kind]} file")
    except CSVLoadError as error:
        flash(error.message, "error")
        for detail in error.details:
            flash(detail, "error")
        return redirect(url_for("uploads.upload"))
    except Exception as error:               # pragma: no cover - defensive
        current_app.logger.exception("Upload failed")
        flash(f"The file could not be processed: {error}", "error")
        return redirect(url_for("uploads.upload"))

    workspace.store_upload(kind, raw)

    safe_name = Path(upload_stream.filename).name
    meta: Dict[str, Any] = {
        "filename": safe_name,
        "rows": loaded.row_count,
        "columns": loaded.columns,
        "size_bytes": len(raw),
        "encoding": loaded.encoding,
        "delimiter": loaded.delimiter,
        "uploaded_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "warnings": loaded.warnings,
    }
    state.set(_meta_key(kind), meta)

    # Suggested mapping is only a starting point; the user confirms it.
    suggested = suggest_mapping(INVOICE if kind == K_INVOICE else PAYMENT, loaded.columns)
    state.set(_mapping_key(kind), suggested)

    # Any previous run is now invalid: remove it so nothing stale can be shown.
    workspace.clear_results()
    state.set("run", None)
    _save(state)

    mapped = len(suggested)
    flash(
        f"{KIND_LABELS[kind].capitalize()} file '{safe_name}' uploaded - "
        f"{loaded.row_count:,} rows, {len(loaded.columns)} columns. "
        f"{mapped} column(s) auto-mapped for review.",
        "success",
    )
    for warning in loaded.warnings:
        flash(warning, "warning")
    return redirect(url_for("uploads.preview"))


@bp.route("/upload/<kind>/remove", methods=["POST"])
def remove_file(kind: str):
    if kind not in KIND_LABELS:
        flash("Unknown upload type.", "error")
        return redirect(url_for("uploads.upload"))
    state = current_state()
    workspace = current_workspace()
    workspace.remove_upload(kind)
    state.set(_meta_key(kind), None)
    state.set(_mapping_key(kind), {})
    workspace.clear_results()
    state.set("run", None)
    _save(state)
    flash(f"{KIND_LABELS[kind].capitalize()} file removed and results cleared.", "success")
    return redirect(url_for("uploads.upload"))


# ---------------------------------------------------------------------------
# Preview and validation
# ---------------------------------------------------------------------------

@bp.route("/preview")
def preview():
    state = current_state()
    sections: List[Dict[str, Any]] = []

    for kind in (K_INVOICE, K_PAYMENT):
        meta = state.invoice_file if kind == K_INVOICE else state.payment_file
        section: Dict[str, Any] = {"kind": kind, "label": KIND_LABELS[kind], "meta": meta}
        if meta and current_workspace().has_upload(kind):
            try:
                loaded = load_frame(kind)
                report = quality_report(loaded.frame, loaded.columns)
                section.update({
                    "loaded": loaded,
                    "preview": loaded.preview,
                    "report": report,
                    "blank_columns": [c for c, n in report.blank_counts.items() if n > 0],
                    "has_error": report.error_count > 0,
                })
            except CSVLoadError as error:
                section["load_error"] = error.message
            except Exception as error:        # pragma: no cover - defensive
                section["load_error"] = f"The file could not be re-read: {error}"
        sections.append(section)

    return render_template("preview.html", sections=sections)


# ---------------------------------------------------------------------------
# Column mapping
# ---------------------------------------------------------------------------

@bp.route("/mapping")
def mapping():
    state = current_state()
    if not state.has_files():
        flash("Upload both CSV files before mapping columns.", "warning")
        return redirect(url_for("uploads.upload"))

    blocks = []
    for kind in (K_INVOICE, K_PAYMENT):
        meta = file_meta(state, kind)
        if not meta:
            continue
        saved = state.invoice_mapping if kind == K_INVOICE else state.payment_mapping
        blocks.append({
            "kind": kind,
            "label": KIND_LABELS[kind],
            "meta": meta,
            "fields": FIELD_CATALOGUE[INVOICE if kind == K_INVOICE else PAYMENT],
            "saved": saved,
            "errors": validate_saved_mapping(saved, INVOICE if kind == K_INVOICE else PAYMENT,
                                             meta["columns"]),
        })
    return render_template("mapping.html", blocks=blocks)


@bp.route("/mapping/<kind>", methods=["POST"])
def save_mapping(kind: str):
    if kind not in KIND_LABELS:
        flash("Unknown file type.", "error")
        return redirect(url_for("uploads.mapping"))

    state = current_state()
    meta = file_meta(state, kind)
    if not meta:
        flash("Upload the file before mapping its columns.", "error")
        return redirect(url_for("uploads.upload"))

    logical = INVOICE if kind == K_INVOICE else PAYMENT
    new_mapping, errors = build_mapping(logical, meta["columns"], request.form)
    if errors:
        for error in errors:
            flash(error, "error")
        return redirect(url_for("uploads.mapping"))

    state.set(_mapping_key(kind), new_mapping)
    # Mapping changed: previous results no longer describe these files.
    current_workspace().clear_results()
    state.set("run", None)
    _save(state)

    label = KIND_LABELS[kind]
    flash(f"{label.capitalize()} column mapping saved ({len(new_mapping)} field(s) mapped).", "success")
    other_mapped = bool(state.invoice_mapping and state.payment_mapping)
    if other_mapped:
        flash("Both mappings are complete. Continue to the reconciliation setup.", "info")
        return redirect(url_for("reconciliation.configure"))
    return redirect(url_for("uploads.mapping"))
