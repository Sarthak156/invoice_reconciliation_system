"""Flask application factory.

Responsibilities of this module are deliberately narrow: create the app,
secure it, give every request a per-session workspace, register blueprints and
friendly error pages.  All reconciliation logic lives in ``app/services``.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, g, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect, CSRFError

from .config import Config
from .services.money import format_amount
from .workspace import (
    INVOICE,
    PAYMENT,
    SessionState,
    Workspace,
    cleanup_expired,
    is_valid_sid,
    new_session_id,
)

csrf = CSRFProtect()

#: Sidebar navigation definition: (endpoint, label, icon glyph, step number).
NAV_ITEMS = [
    ("main.index", "Overview", "home", 0),
    ("uploads.upload", "Upload files", "upload", 1),
    ("uploads.preview", "Preview & validate", "check", 2),
    ("uploads.mapping", "Column mapping", "columns", 3),
    ("reconciliation.configure", "Reconciliation setup", "sliders", 4),
    ("reconciliation.dashboard", "Dashboard", "chart", 5),
    ("reconciliation.exceptions", "Exceptions", "alert", 6),
    ("exports.downloads", "Download reports", "download", 7),
]

STEP_ENDPOINTS = [item[0] for item in NAV_ITEMS]

#: Maps every route endpoint onto the sidebar entry that should look active.
ACTIVE_MAP = {
    "main.index": "main.index",
    "main.about": "main.about",
    "uploads.upload": "uploads.upload",
    "uploads.upload_file": "uploads.upload",
    "uploads.remove_file": "uploads.upload",
    "uploads.preview": "uploads.preview",
    "uploads.mapping": "uploads.mapping",
    "uploads.save_mapping": "uploads.mapping",
    "reconciliation.configure": "reconciliation.configure",
    "reconciliation.run": "reconciliation.configure",
    "reconciliation.dashboard": "reconciliation.dashboard",
    "reconciliation.exceptions": "reconciliation.exceptions",
    "exports.downloads": "exports.downloads",
    "exports.download": "exports.downloads",
}


def create_app(config_object: type = Config) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_object)

    Path(app.config["SESSION_ROOT"]).mkdir(parents=True, exist_ok=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    csrf.init_app(app)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app.logger.setLevel(logging.INFO)

    # Housekeeping: drop session folders that nobody has touched recently.
    removed = cleanup_expired(app.config["SESSION_ROOT"])
    if removed:
        app.logger.info("Removed %s expired session workspace(s).", removed)

    _register_request_helpers(app)
    _register_blueprints(app)
    _register_error_handlers(app)
    _register_template_helpers(app)
    return app


# ---------------------------------------------------------------------------
# Per-request session workspace
# ---------------------------------------------------------------------------

def _register_request_helpers(app: Flask) -> None:
    @app.before_request
    def _attach_workspace() -> Optional[Any]:
        sid = session.get("sid")
        if not is_valid_sid(sid):
            sid = new_session_id()
            session["sid"] = sid
            session.permanent = False
            # A brand new session id may arrive with an old cookie value that was
            # cleared; nothing else to do here.
        try:
            workspace = Workspace(app.config["SESSION_ROOT"], sid)
        except Exception:                       # defensive: never 500 on state
            session.clear()
            sid = new_session_id()
            session["sid"] = sid
            workspace = Workspace(app.config["SESSION_ROOT"], sid)
        g.workspace = workspace
        g.state = workspace.load_state()
        return None

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.endpoint not in {"static"}:
            response.headers.setdefault("Cache-Control", "no-store, max-age=0")
        return response


def _register_blueprints(app: Flask) -> None:
    from .routes.main import bp as main_bp
    from .routes.uploads import bp as uploads_bp
    from .routes.reconciliation import bp as reconciliation_bp
    from .routes.exports import bp as exports_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(reconciliation_bp)
    app.register_blueprint(exports_bp)


# ---------------------------------------------------------------------------
# Error handling: readable pages, no stack traces
# ---------------------------------------------------------------------------

def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(CSRFError)
    def _csrf_error(error):                     # noqa: ANN001
        app.logger.warning("CSRF validation failed: %s", error.description)
        return render_template(
            "errors/error.html", code=400,
            title="Your session form expired",
            message=("The security token for this form is no longer valid. "
                     "Reload the page and submit the form again."),
        ), 400

    @app.errorhandler(413)
    def _too_large(error):                      # noqa: ANN001
        return render_template(
            "errors/error.html", code=413,
            title="Upload too large",
            message=("The uploaded data is larger than the 6 MB request limit. "
                     "Split the file or reduce the number of rows."),
        ), 413

    @app.errorhandler(404)
    def _not_found(error):                      # noqa: ANN001
        return render_template(
            "errors/error.html", code=404,
            title="Page not found",
            message="That page does not exist. Use the navigation to continue.",
        ), 404

    @app.errorhandler(500)
    def _server_error(error):                   # noqa: ANN001
        app.logger.exception("Unhandled server error: %s", error)
        return render_template(
            "errors/error.html", code=500,
            title="Something went wrong",
            message=("The application could not complete that request. "
                     "Try again, and if the problem persists clear the session data from the upload page."),
        ), 500

    @app.errorhandler(Exception)
    def _unhandled(error):                      # noqa: ANN001
        from werkzeug.exceptions import HTTPException
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("Unhandled exception")
        return render_template(
            "errors/error.html", code=500,
            title="Unexpected error",
            message="An unexpected error occurred while processing your request.",
        ), 500


# ---------------------------------------------------------------------------
# Template helpers and filters
# ---------------------------------------------------------------------------

def _register_template_helpers(app: Flask) -> None:
    @app.template_filter("money")
    def _money(value, blank="0.00"):
        if value in (None, ""):
            return blank
        try:
            return format_amount(value)
        except Exception:
            return str(value)

    @app.template_filter("thousands")
    def _thousands(value):
        try:
            return f"{int(value):,}"
        except (TypeError, ValueError):
            return value

    @app.context_processor
    def _inject_globals() -> Dict[str, Any]:
        state: Optional[SessionState] = getattr(g, "state", None)
        run = state.run if state else None
        current = request.endpoint or ""
        return {
            "nav_items": NAV_ITEMS,
            "current_endpoint": current,
            "active_nav": ACTIVE_MAP.get(current, ""),
            "state": state,
            "has_files": bool(state and state.has_files()),
            "has_mapping": bool(state and state.has_mapping()),
            "has_results": bool(run),
            "run_meta": run,
            "current_year": datetime.now(timezone.utc).astimezone().year,
            "sample_available": Path(app.config["SAMPLE_DIR"]).exists(),
        }
