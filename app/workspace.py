"""Per-session temporary workspace (the application is database-free).

Each browser session receives a random 32-character identifier that is stored in
the signed Flask session cookie.  All artefacts for that session - the two
uploaded CSVs, the column mapping, the configuration and the latest result
document - live under ``instance/sessions/<id>/``.

Consequences (documented in the README):

* one user's upload can never be read by another user: the directory name is
  derived from the signed cookie only, and every path is validated;
* no invoice or payment record is exposed on a public URL - downloads are served
  by a route that checks the session, and the spreadsheet files themselves are
  never inside the static folder;
* a new upload or a new reconciliation run deletes the previous result file, so
  stale results cannot masquerade as current ones;
* nothing is retained indefinitely: session folders older than
  ``SESSION_TTL_HOURS`` are deleted on application start-up and whenever a new
  session is created.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

SESSION_TTL_HOURS = 12
_SID_RE = re.compile(r"^[a-f0-9]{32}$")

INVOICE = "invoice"
PAYMENT = "payment"


class WorkspaceError(Exception):
    """Raised when workspace state is missing or inconsistent."""


def new_session_id() -> str:
    return uuid.uuid4().hex


def is_valid_sid(sid: Optional[str]) -> bool:
    return bool(sid and _SID_RE.match(sid))


@dataclass
class SessionState:
    """Mutable state document for one session."""

    sid: str
    data: Dict[str, Any] = field(default_factory=dict)

    # -- primitive helpers --------------------------------------------------
    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    # -- domain helpers -----------------------------------------------------
    @property
    def invoice_file(self) -> Optional[Dict[str, Any]]:
        return self.data.get("invoice_file")

    @property
    def payment_file(self) -> Optional[Dict[str, Any]]:
        return self.data.get("payment_file")

    def has_files(self) -> bool:
        return bool(self.invoice_file and self.payment_file)

    @property
    def invoice_mapping(self) -> Dict[str, str]:
        return self.data.get("invoice_mapping") or {}

    @property
    def payment_mapping(self) -> Dict[str, str]:
        return self.data.get("payment_mapping") or {}

    def has_mapping(self) -> bool:
        return bool(self.invoice_mapping and self.payment_mapping)

    @property
    def config(self) -> Dict[str, Any]:
        return self.data.get("config") or {}

    @property
    def run(self) -> Optional[Dict[str, Any]]:
        return self.data.get("run")

    def run_id(self) -> Optional[str]:
        run = self.run
        return run.get("run_id") if run else None


class Workspace:
    """File system access for a single session."""

    def __init__(self, root: Path, sid: str):
        if not is_valid_sid(sid):
            raise WorkspaceError("Invalid session identifier.")
        self.sid = sid
        self.root = Path(root)
        self.dir = self.root / sid
        self.dir.mkdir(parents=True, exist_ok=True)

    # -- paths --------------------------------------------------------------
    def file_path(self, kind: str) -> Path:
        if kind not in {INVOICE, PAYMENT}:
            raise WorkspaceError("Unknown file kind.")
        return self.dir / f"{kind}.csv"

    @property
    def state_path(self) -> Path:
        return self.dir / "state.json"

    def results_path(self, run_id: str) -> Path:
        if not run_id or not re.match(r"^[A-Za-z0-9\-]{1,64}$", run_id):
            raise WorkspaceError("Invalid run identifier.")
        return self.dir / f"results_{run_id}.json"

    # -- state --------------------------------------------------------------
    def load_state(self) -> SessionState:
        if self.state_path.exists():
            try:
                with open(self.state_path, "r", encoding="utf-8") as handle:
                    return SessionState(self.sid, json.load(handle))
            except (json.JSONDecodeError, OSError):
                # A corrupt state file must not crash the app; start clean.
                return SessionState(self.sid, {})
        return SessionState(self.sid, {})

    def save_state(self, state: SessionState) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(state.data, handle, indent=2, sort_keys=True)
        os.replace(tmp, self.state_path)

    # -- uploaded files -----------------------------------------------------
    def store_upload(self, kind: str, raw: bytes) -> Path:
        path = self.file_path(kind)
        with open(path, "wb") as handle:
            handle.write(raw)
        return path

    def has_upload(self, kind: str) -> bool:
        return self.file_path(kind).exists()

    def read_upload(self, kind: str) -> bytes:
        path = self.file_path(kind)
        if not path.exists():
            raise WorkspaceError("The uploaded file is no longer available. Please upload it again.")
        return path.read_bytes()

    def remove_upload(self, kind: str) -> None:
        path = self.file_path(kind)
        if path.exists():
            path.unlink()

    # -- results ------------------------------------------------------------
    def clear_results(self) -> None:
        for path in self.dir.glob("results_*.json"):
            try:
                path.unlink()
            except OSError:
                pass

    def save_results(self, run_id: str, payload: Dict[str, Any]) -> None:
        self.clear_results()
        path = self.results_path(run_id)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        os.replace(tmp, path)

    def load_results(self, run_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if not run_id:
            return None
        try:
            path = self.results_path(run_id)
        except WorkspaceError:
            return None
        if not path.exists():
            return None
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (json.JSONDecodeError, OSError):
            return None

    # -- lifecycle ----------------------------------------------------------
    def purge(self) -> None:
        if self.dir.exists():
            shutil.rmtree(self.dir, ignore_errors=True)

    def age_seconds(self) -> float:
        try:
            return time.time() - self.state_path.stat().st_mtime
        except OSError:
            try:
                return time.time() - self.dir.stat().st_mtime
            except OSError:
                return 0.0


def cleanup_expired(root: Path, ttl_hours: int = SESSION_TTL_HOURS) -> int:
    """Delete session folders that have not been touched for ``ttl_hours``."""
    root = Path(root)
    if not root.exists():
        return 0
    removed = 0
    cutoff = ttl_hours * 3600
    for child in root.iterdir():
        if not child.is_dir() or not is_valid_sid(child.name):
            continue
        try:
            newest = max(
                (p.stat().st_mtime for p in child.rglob("*") if p.is_file()),
                default=child.stat().st_mtime,
            )
        except OSError:
            continue
        if time.time() - newest > cutoff:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed
