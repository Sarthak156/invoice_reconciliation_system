"""Normalisation helpers for identifiers, vendor names, dates and money.

Design rule: normalisation produces a *comparison key* while always keeping the
original value.  Nothing in this module overwrites the identifier the user
uploaded, and invoice IDs / transaction references are never converted to
numbers (which would destroy meaningful leading zeros such as ``INV-0007``).
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, List, Optional, Tuple

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^A-Z0-9 ]+")
_LEGAL_SUFFIX_RE = re.compile(
    r"\b(PVT|PRIVATE|LTD|LIMITED|LLP|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|PLC|GMBH)\b"
)

#: Date formats tried in order.  ``dayfirst`` decides which member of each
#: ambiguous pair (``03/04/2024``) is tried first; the choice is documented in
#: the UI and stored with the reconciliation run.
_ISO_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d")
_DMY_FORMATS = ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%d/%m/%y")
_MDY_FORMATS = ("%m/%d/%Y", "%m-%d-%Y", "%m.%d.%Y", "%b %d %Y", "%B %d %Y", "%m/%d/%y")


def clean_text(value: Any) -> str:
    """Strip surrounding whitespace and collapse internal runs of whitespace."""
    if value is None:
        return ""
    text = str(value)
    if text.strip().lower() in {"nan", "none", "null"}:
        return ""
    # Normalise non-breaking spaces, tabs and newlines to a single space.
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace("\t", " ")
    text = text.replace("\r", " ").replace("\n", " ")
    return _WHITESPACE_RE.sub(" ", text).strip()


def normalize_key(value: Any) -> str:
    """Comparison key for identifiers (invoice IDs, transaction IDs, refs).

    ``" inv-0007 "`` and ``"INV-0007"`` both become ``"INV-0007"`` so case and
    spacing differences do not cause false unmatched records, while the
    zero-padded text itself is preserved for display and export.
    """
    return clean_text(value).upper()


def normalize_vendor(value: Any, strip_legal_suffix: bool = False) -> str:
    """Comparison key for vendor names.

    Vendor keys are used **only** for consistency checks between an invoice and
    an already reference-matched payment.  They are never used to create a
    match, so a slightly misspelled vendor can never bind a payment to the
    wrong invoice.
    """
    text = clean_text(value).upper()
    text = _PUNCT_RE.sub(" ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip()
    if strip_legal_suffix:
        text = _LEGAL_SUFFIX_RE.sub(" ", text)
        text = _WHITESPACE_RE.sub(" ", text).strip()
    return text


def parse_date(value: Any, dayfirst: bool = False) -> Tuple[Optional[date], Optional[str]]:
    """Parse a date cell deterministically.

    Returns ``(date, error_code)`` where ``error_code`` is ``MISSING_DATE``,
    ``INVALID_DATE`` or ``None``.  Only an explicit list of formats is
    attempted, so the same input always produces the same result.
    """
    if value is None:
        return None, "MISSING_DATE"
    if isinstance(value, datetime):
        return value.date(), None
    if isinstance(value, date):
        return value, None

    text = clean_text(value)
    if text == "":
        return None, "MISSING_DATE"

    # Drop a trailing time component, e.g. "2024-03-01 10:22:00".
    text = re.split(r"[ T]", text)[0] if re.match(r"^\d{4}-\d{2}-\d{2}[ T]", text) else text

    ambiguous = _DMY_FORMATS + _MDY_FORMATS
    ordered: List[str] = list(_ISO_FORMATS) + (list(ambiguous) if dayfirst else list(reversed(ambiguous)))
    # ``reversed`` on the tuple list keeps DMY-before-MDY (or vice versa) but the
    # explicit tuples below make the precedence obvious:
    if dayfirst:
        ordered = list(_ISO_FORMATS) + list(_DMY_FORMATS) + list(_MDY_FORMATS)
    else:
        ordered = list(_ISO_FORMATS) + list(_MDY_FORMATS) + list(_DMY_FORMATS)

    for fmt in ordered:
        try:
            return datetime.strptime(text, fmt).date(), None
        except ValueError:
            continue
    return None, "INVALID_DATE"


def is_blank(value: Any) -> bool:
    """True when a CSV cell effectively carries no value."""
    return clean_text(value) == ""
