"""Application configuration.

Secrets are never hard-coded: ``IR_SECRET_KEY`` is read from the environment
(``.env.example`` documents it).  For a local classroom run the app generates a
random key once and stores it in ``instance/secret_key`` so that sessions
survive a restart without shipping a secret in the repository.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"
SESSION_ROOT = INSTANCE_DIR / "sessions"
SAMPLE_DIR = BASE_DIR / "sample_data"


def _load_secret_key() -> str:
    key = os.environ.get("IR_SECRET_KEY", "").strip()
    if key:
        return key
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    key_file = INSTANCE_DIR / "secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    key_file.write_text(generated, encoding="utf-8")
    try:
        os.chmod(key_file, 0o600)
    except OSError:
        pass
    return generated


class Config:
    SECRET_KEY = _load_secret_key()
    SESSION_ROOT = SESSION_ROOT
    SAMPLE_DIR = SAMPLE_DIR

    #: Hard cap enforced by Flask before the request body is even parsed.
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024          # 6 MB (per request)

    #: Cookie hardening.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False                # local http://127.0.0.1 development

    #: CSRF tokens are valid for the browser session, not a fixed short window,
    #: because a student may leave the mapping form open for a while.
    WTF_CSRF_TIME_LIMIT = None
    WTF_CSRF_SSL_STRICT = False

    JSON_SORT_KEYS = False
    TEMPLATES_AUTO_RELOAD = True


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test-secret-key"
